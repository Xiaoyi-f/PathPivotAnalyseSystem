import asyncio
import json
from typing import Any, TypedDict

from app.core.config import (
    CONFIDENCE_GATE,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_CONCURRENCY,
    LLM_MODEL,
    LLM_TIMEOUT,
)
from app.core.log import get_logger

logger = get_logger("agent")

SYSTEM_PROMPT = """
你是景枢知途 PathPivot 的岗位图谱研判 Agent
任务 判断一个技能社区能否独立成为一个新兴岗位
判定要求
1 只依据给定的技能共现数据 不编造公司 薪资与时间
2 岗位名用中文 6 到 16 字 不要带括号解释
3 岗位名优先参考 suggested_job 字段 技能明显不符时才改写
4 置信度取 0 到 1 之间 模块度低或成员技能互不相关时给低分
5 若技能组合属于市面上早就存在的成熟岗位 例如 Java 后端 前端开发 测试 运维
  则 is_job 必须为 false 并在 verdict 里写出它属于存量岗位
6 只有当技能组合是最近才成型的跨领域新组合时才允许 is_job 为 true
7 输出必须是单个 JSON 对象 不要 Markdown 不要额外文字 不要推理过程
8 不要输出 reasoning_content 字段
JSON 字段
is_job 布尔
title 岗位名
alias 别名数组 最多 3 个
confidence 数字
verdict 一句话结论 30 字以内
core_skills 核心技能数组 最多 6 个
salary_hint 薪资区间 参考格式 25-40K 无依据时给空字符串
"""

# 思维链字段 部分中转会额外返回 一律丢弃 不参与解析
DROP_KEYS = ("reasoning_content", "reasoning", "analysis")


class AgentState(TypedDict, total=False):

    facts: dict
    draft: dict
    result: dict


_semaphore: asyncio.Semaphore | None = None
_llm: Any = None


def _get_semaphore() -> asyncio.Semaphore:
    # 单进程并发闸门 中转限流时自动排队而不是整体失败
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(max(LLM_CONCURRENCY, 1))
    return _semaphore


def _build_llm() -> Any:
    # 延迟加载 大模型不可用时不阻塞服务启动
    global _llm
    if _llm is not None:
        return _llm
    from langchain_openai import ChatOpenAI

    _llm = ChatOpenAI(
        model=LLM_MODEL,
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        temperature=0.2,
        timeout=LLM_TIMEOUT,
        max_retries=1,
    )
    return _llm


def reset_llm() -> None:
    # 配置热更新或测试隔离时重建客户端
    global _llm
    _llm = None


def _extract_json(raw: str) -> dict | None:
    text = (raw or "").strip()
    if not text:
        return None
    # 绝大多数情况整体就是 JSON 先用最快路径
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    # 混入说明文字时按括号配对扫描 取第一个可解析的完整对象
    start = -1
    depth = 0
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    data = json.loads(text[start : index + 1])
                except json.JSONDecodeError:
                    start = -1
                    continue
                if isinstance(data, dict):
                    return data
                start = -1
    return None


def _clean(draft: dict) -> dict:
    return {key: value for key, value in draft.items() if key not in DROP_KEYS}


# 大模型不可用时的确定性兜底 保证链路不中断 同时打上可追溯标记
def heuristic_judge(facts: dict) -> dict:
    skills = list(facts.get("skills") or [])
    return {
        "is_job": float(facts.get("modularity") or 0) >= 0.32,
        "title": str(facts.get("suggested_job") or "综合技能岗位"),
        "alias": skills[1:3],
        "confidence": float(facts.get("confidence") or 0.5),
        "verdict": "启发式判定 大模型未参与",
        "core_skills": skills[:6],
        "salary_hint": "",
        "fallback": True,
        "model": "heuristic",
    }


def _payload_of(facts: dict) -> dict:
    return {
        "community_id": facts.get("id"),
        "skills": facts.get("skills"),
        "size": facts.get("size"),
        "modularity": facts.get("modularity"),
        "cohesion": facts.get("cohesion"),
        "sample_size": facts.get("sample_size"),
        "demand_index": facts.get("demand_index"),
        "growth": facts.get("skill_growth"),
        "suggested_job": facts.get("suggested_job"),
        "mature_hint": facts.get("mature_hint"),
    }


async def _invoke_llm(facts: dict) -> dict:
    payload = _payload_of(facts)
    try:
        llm = _build_llm()
    except Exception as exc:
        logger.warning(f"Agent 客户端构建失败 使用兜底 community={facts.get('id')} error={exc}")
        return heuristic_judge(facts)

    messages = [
        ("system", SYSTEM_PROMPT),
        ("human", f"技能社区数据 {json.dumps(payload, ensure_ascii=False)}"),
    ]
    try:
        async with _get_semaphore():
            message = await llm.ainvoke(messages)
    except Exception as exc:
        logger.warning(f"Agent 调用失败 使用兜底 community={facts.get('id')} error={exc}")
        return heuristic_judge(facts)

    content = message.content if isinstance(message.content, str) else str(message.content)
    draft = _extract_json(content)
    if draft is None:
        logger.warning(f"Agent 输出无法解析 使用兜底 community={facts.get('id')}")
        return heuristic_judge(facts)

    draft = _clean(draft)
    draft.setdefault("fallback", False)
    draft.setdefault("model", LLM_MODEL)
    return draft


async def _analyze_node(state: AgentState) -> AgentState:
    facts = state["facts"]
    draft = await _invoke_llm(facts)
    return {"facts": facts, "draft": draft}


def _validate_node(state: AgentState) -> AgentState:
    facts = state["facts"]
    draft = dict(state.get("draft") or {})
    fallback = heuristic_judge(facts)

    title = str(draft.get("title") or fallback["title"]).strip()[:32]
    try:
        confidence = float(draft.get("confidence", fallback["confidence"]))
    except (TypeError, ValueError):
        confidence = fallback["confidence"]
    confidence = round(min(max(confidence, 0.0), 1.0), 4)

    alias = draft.get("alias") if isinstance(draft.get("alias"), list) else []
    core_skills = draft.get("core_skills") if isinstance(draft.get("core_skills"), list) else []
    result = {
        "is_job": bool(draft.get("is_job", fallback["is_job"])),
        "title": title or fallback["title"],
        "alias": [str(item)[:24] for item in alias][:3],
        "confidence": confidence,
        "verdict": str(draft.get("verdict") or fallback["verdict"])[:120],
        "core_skills": [str(item)[:32] for item in core_skills][:6] or fallback["core_skills"][:6],
        "salary_hint": str(draft.get("salary_hint") or "")[:32],
        "need_review": confidence < CONFIDENCE_GATE,
        "fallback": bool(draft.get("fallback")),
        "model": str(draft.get("model") or LLM_MODEL),
    }
    return {"facts": facts, "draft": draft, "result": result}


# 研判图 分析 校验两段 状态在进程内传递
def _build_graph() -> Any:
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(AgentState)
    graph.add_node("analyze", _analyze_node)
    graph.add_node("validate", _validate_node)
    graph.add_edge(START, "analyze")
    graph.add_edge("analyze", "validate")
    graph.add_edge("validate", END)
    return graph.compile()


_graph = None


def _get_graph() -> Any:
    global _graph
    if _graph is None:
        _graph = _build_graph()
    return _graph


async def judge_community(facts: dict) -> dict:
    try:
        state = await _get_graph().ainvoke({"facts": facts})
        result = dict(state.get("result") or heuristic_judge(facts))
        result.setdefault("fallback", False)
        result.setdefault("model", LLM_MODEL)
        return result
    except Exception as exc:
        logger.warning(f"研判图执行失败 走兜底 community={facts.get('id')} error={exc}")
        result = heuristic_judge(facts)
        result["need_review"] = True
        return result


# 批量研判 并发跑 单个失败不影响其余
async def judge_batch(facts_list: list[dict]) -> dict[str, dict]:
    if not facts_list:
        return {}
    results = await asyncio.gather(
        *(judge_community(facts) for facts in facts_list), return_exceptions=True
    )
    verdicts: dict[str, dict] = {}
    for facts, result in zip(facts_list, results):
        if isinstance(result, BaseException):
            logger.warning(f"批量研判单项异常 community={facts.get('id')} error={result}")
            item = heuristic_judge(facts)
            item["need_review"] = True
            verdicts[facts["id"]] = item
        else:
            verdicts[facts["id"]] = result
    return verdicts


# 探活 供启动自检与 /analyse/agent/health 使用
async def ping_llm() -> dict:
    started = asyncio.get_event_loop().time()
    try:
        llm = _build_llm()
        async with _get_semaphore():
            message = await llm.ainvoke(
                [("system", "只回答一个字 好"), ("human", "回复 好")]
            )
        content = message.content if isinstance(message.content, str) else str(message.content)
        return {
            "ok": True,
            "model": LLM_MODEL,
            "baseUrl": LLM_BASE_URL,
            "latencyMs": int((asyncio.get_event_loop().time() - started) * 1000),
            "sample": content.strip()[:40],
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": LLM_MODEL,
            "baseUrl": LLM_BASE_URL,
            "latencyMs": int((asyncio.get_event_loop().time() - started) * 1000),
            "error": str(exc)[:200],
        }
