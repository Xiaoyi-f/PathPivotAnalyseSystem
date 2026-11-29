import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.jd import JDRecord, JDSkill

# 存量岗位族词典 只收录长期存在的岗位族 不收录最近两年才出现的角色
# 顺序即优先级 一个标题命中第一条即归类
FAMILY_LEXICON: list[tuple[str, tuple[str, ...]]] = [
    ("Java 后端", ("java", "spring")),
    ("Go 后端", ("golang", "go后端", "go开发", "go 开发", "go工程师", "go语言")),
    ("Python 后端", ("python", "django", "flask", "fastapi")),
    ("C++ 研发", ("c++", "c/c++", "cpp")),
    ("C# 研发", ("c#", ".net", "unity")),
    ("PHP 研发", ("php",)),
    ("前端开发", ("前端", "web", "h5", "vue", "react", "小程序")),
    ("移动端开发", ("android", "ios", "安卓", "鸿蒙", "客户端开发")),
    ("测试工程师", ("测试", "qa", "质量保障")),
    ("运维与云原生", ("运维", "sre", "devops", "云原生", "dba", "数据库管理员")),
    ("大数据开发", ("大数据", "数仓", "数据开发", "etl", "数据平台")),
    ("数据分析", ("数据分析", "数据挖掘", "bi工程师", "数据科学")),
    ("算法工程师", ("算法", "机器学习", "深度学习", "nlp", "视觉", "语音", "推荐系统")),
    ("嵌入式与硬件", ("嵌入式", "硬件", "单片机", "fpga", "电子", "电气", "机械", "机电")),
    ("产品经理", ("产品经理", "产品专员", "产品助理")),
    ("项目管理与实施", ("项目经理", "实施", "交付", "顾问")),
    ("运营", ("运营",)),
    ("设计", ("设计", "美术", "美工")),
    ("销售与商务", ("销售", "商务", "客户经理")),
    ("职能支持", ("财务", "会计", "人力", "hr", "行政", "法务", "采购")),
    ("信息安全", ("安全", "渗透")),
]

# 新一代技能特征词 命中即视为跨领域新组合 不受存量岗位族否决
NEWGEN_TERMS: tuple[str, ...] = (
    "大模型",
    "llm",
    "rag",
    "agent",
    "智能体",
    "prompt",
    "aigc",
    "微调",
    "langchain",
    "langgraph",
    "llamaindex",
    "向量数据库",
    "多模态",
    "diffusion",
    "mcp",
    "具身智能",
    "自动驾驶",
    "ai原生",
)

# 一条岗位族至少要有这么多条 JD 才算有统计意义
MATURE_FAMILY_MIN_POSTINGS = 20
# 社区技能落在同一存量族的头部技能里的比例达到该值 判为存量岗位组合
MATURE_COVERAGE_GATE = 0.6
MATURE_TOP_SKILLS = 10
MATURE_SKILL_MIN_HITS = 3


def _is_ascii(token: str) -> bool:
    return all(ord(char) < 128 for char in token)


def _hit(keyword: str, title: str) -> bool:
    if _is_ascii(keyword):
        return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", title) is not None
    return keyword in title


def family_of(title: str) -> str | None:
    text_value = (title or "").lower()
    if not text_value:
        return None
    for family, keywords in FAMILY_LEXICON:
        if any(_hit(keyword, text_value) for keyword in keywords):
            return family
    return None


def _is_newgen(skill: str) -> bool:
    lowered = str(skill or "").lower()
    return any(_hit(term, lowered) for term in NEWGEN_TERMS)


# 从真实 JD 库构建存量岗位族基线 标题归类 + 族内技能热度
async def build_baseline(session: AsyncSession) -> dict[str, dict[str, Any]]:
    rows = (await session.execute(select(JDRecord.id, JDRecord.title))).all()
    id_family: dict[int, str] = {}
    postings: dict[str, int] = {}
    for jd_id, title in rows:
        family = family_of(str(title or ""))
        if family is None:
            continue
        id_family[int(jd_id)] = family
        postings[family] = postings.get(family, 0) + 1

    if not id_family:
        return {}

    skill_rows = (await session.execute(select(JDSkill.jd_id, JDSkill.skill))).all()

    counts: dict[str, dict[str, int]] = {family: {} for family in postings}
    overall: dict[str, int] = {}
    for jd_id, skill in skill_rows:
        name = str(skill)
        overall[name] = overall.get(name, 0) + 1
        family = id_family.get(int(jd_id))
        if family is None:
            continue
        counts[family][name] = counts[family].get(name, 0) + 1

    # 岗位族特征技能用提升度挑选 只保留该族显著高于全局平均的技能
    # 直接取高频会把 Java Python Go 这类通用词混进前端族 导致误判
    total_jd = max(len(rows), 1)
    baseline: dict[str, dict[str, Any]] = {}
    for family, total in postings.items():
        skill_counter = counts.get(family) or {}
        scored: list[tuple[str, float, int]] = []
        for name, hits in skill_counter.items():
            if hits < MATURE_SKILL_MIN_HITS:
                continue
            global_rate = overall.get(name, 0) / total_jd
            if global_rate <= 0:
                continue
            lift = (hits / max(total, 1)) / global_rate
            scored.append((name, lift, hits))
        scored.sort(key=lambda item: (item[1], item[2]), reverse=True)
        baseline[family] = {
            "family": family,
            "postings": int(total),
            "topSkills": [name for name, _, _ in scored[:MATURE_TOP_SKILLS]],
            "skillHits": {name: hits for name, _, hits in scored[:MATURE_TOP_SKILLS]},
            "skillLift": {name: round(lift, 3) for name, lift, _ in scored[:MATURE_TOP_SKILLS]},
        }
    return baseline


# 判定一个技能社区是否只是存量岗位的技能堆叠
def assess(skills: list[str], baseline: dict[str, dict[str, Any]]) -> dict[str, Any]:
    members = [str(item).strip() for item in (skills or []) if str(item).strip()]
    novelty = sorted({item for item in members if _is_newgen(item)})
    total = max(len(members), 1)

    best: dict[str, Any] | None = None
    for info in baseline.values():
        if int(info["postings"]) < MATURE_FAMILY_MIN_POSTINGS:
            continue
        top = set(info["topSkills"])
        matched = [item for item in members if item in top]
        coverage = round(len(matched) / total, 4)
        if best is None or coverage > best["coverage"]:
            best = {
                "family": info["family"],
                "postings": int(info["postings"]),
                "coverage": coverage,
                "matchedSkills": matched,
                "missingSkills": [item for item in members if item not in top],
            }

    if best is None:
        return {
            "isMature": False,
            "family": "",
            "postings": 0,
            "coverage": 0.0,
            "matchedSkills": [],
            "missingSkills": members,
            "noveltySkills": novelty,
            "reason": "缺少可比对的存量岗位族基线 按新组合处理",
        }

    covered = best["coverage"] >= MATURE_COVERAGE_GATE
    is_mature = covered and not novelty
    if is_mature:
        reason = (
            f"技能组合被存量岗位族 {best['family']} 覆盖 "
            f"{round(best['coverage'] * 100)}%（{best['postings']} 条存量 JD）"
            f" 且无新一代技能特征 判为存量岗位 不晋升新兴岗位"
        )
    elif covered and novelty:
        reason = (
            f"存量岗位族 {best['family']} 覆盖 {round(best['coverage'] * 100)}% "
            f"但含新一代技能 {' '.join(novelty[:3])} 按跨领域新组合放行"
        )
    else:
        reason = (
            f"最高覆盖族 {best['family']} 仅 {round(best['coverage'] * 100)}% "
            f"低于阈值 {round(MATURE_COVERAGE_GATE * 100)}% 按新组合处理"
        )

    return {
        "isMature": is_mature,
        "family": best["family"],
        "postings": best["postings"],
        "coverage": best["coverage"],
        "matchedSkills": best["matchedSkills"],
        "missingSkills": best["missingSkills"],
        "noveltySkills": novelty,
        "reason": reason,
    }


def catalog() -> dict[str, Any]:
    # 前端规则页与复核页展示口径用
    return {
        "families": [
            {"family": family, "keywords": list(keywords)} for family, keywords in FAMILY_LEXICON
        ],
        "newgenTerms": list(NEWGEN_TERMS),
        "coverageGate": MATURE_COVERAGE_GATE,
        "minPostings": MATURE_FAMILY_MIN_POSTINGS,
        "topSkills": MATURE_TOP_SKILLS,
    }
