import json
from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import CONFIDENCE_GATE, LLM_BASE_URL, LLM_CONCURRENCY, LLM_MODEL, LLM_TIMEOUT
from app.core.deps import current_user
from app.core.exception import BusinessException
from app.core.log import get_logger
from app.core.redis_client import get_redis
from app.core import scheduler
from app.db.session import get_session
from app.schemas.analyse import (
    CommunityQuery,
    EmergingQuery,
    PipelineRunRequest,
    ReviewDecideRequest,
    ReviewQuery,
    RuleQuery,
    RuleSaveRequest,
)
from app.schemas.response import ApiResponse
from app.services import analyse as analyse_service
from app.services import agent as agent_service
from app.services import mature as mature_service
from app.services import review as review_service
from app.services import rule_admin
from app.services import rule_meta
from app.services import trend as trend_service

logger = get_logger("api")

router = APIRouter(prefix="/analyse", tags=["analyse"], dependencies=[Depends(current_user)])

CACHE_TTL = 60


def _cache_key(name: str) -> str:
    return f"cache:analyse:{name}"


def _read_cache(name: str) -> Any | None:
    try:
        raw = get_redis().get(_cache_key(name))
        return json.loads(raw) if raw else None
    except Exception as exc:
        logger.warning(f"缓存读取失败 回退到实时查询 {exc}")
        return None


def _write_cache(name: str, payload: Any) -> None:
    try:
        get_redis().setex(_cache_key(name), CACHE_TTL, json.dumps(payload, ensure_ascii=False))
    except Exception as exc:
        logger.warning(f"缓存写入失败 {exc}")


# 写操作后让概览与趋势立即失效 避免前端看到旧指标
def clear_cache() -> None:
    try:
        client = get_redis()
        for name in ("overview", "trend"):
            client.delete(_cache_key(name))
    except Exception as exc:
        logger.warning(f"缓存清理失败 等待自然过期 {exc}")


@router.get("/overview", response_model=ApiResponse[dict])
async def overview(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    cached = _read_cache("overview")
    if cached is not None:
        return ApiResponse[dict](data=cached)
    data = await analyse_service.get_overview(session)
    _write_cache("overview", data)
    return ApiResponse[dict](data=data)


@router.get("/graph", response_model=ApiResponse[dict])
async def graph(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    data = await analyse_service.get_graph(session)
    return ApiResponse[dict](data=data)


@router.get("/communities", response_model=ApiResponse[dict])
async def communities(
    query: CommunityQuery = Depends(),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.list_communities(
        session, query.pageNum, query.pageSize, query.community, query.status, query.algorithm
    )
    return ApiResponse[dict](data=data)


@router.get("/communities/{community_id}", response_model=ApiResponse[dict])
async def community_detail(
    community_id: str,
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.get_community_detail(session, community_id)
    if data is None:
        raise BusinessException(40400, "技能社区不存在")
    return ApiResponse[dict](data=data)


@router.get("/emerging", response_model=ApiResponse[dict])
async def emerging(
    query: EmergingQuery = Depends(),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.list_emerging(
        session, query.pageNum, query.pageSize, query.title, query.status
    )
    return ApiResponse[dict](data=data)


@router.get("/emerging/{job_id}", response_model=ApiResponse[dict])
async def emerging_detail(
    job_id: str,
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.get_emerging_detail(session, job_id)
    if data is None:
        raise BusinessException(40400, "新兴岗位不存在")
    return ApiResponse[dict](data=data)


@router.get("/reviews", response_model=ApiResponse[dict])
async def reviews(
    query: ReviewQuery = Depends(),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.list_reviews(
        session,
        query.pageNum,
        query.pageSize,
        query.status,
        query.targetType,
        query.priority,
    )
    return ApiResponse[dict](data=data)


@router.post("/reviews/{task_id}/decide", response_model=ApiResponse[dict])
async def decide_review(
    task_id: str,
    payload: ReviewDecideRequest,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    reviewer = str(user.get("nickname") or user.get("username") or "分析员")
    data = await review_service.decide(session, task_id, payload, reviewer)
    clear_cache()
    return ApiResponse[dict](data=data)


@router.get("/rules", response_model=ApiResponse[dict])
async def rules(
    query: RuleQuery = Depends(),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    data = await analyse_service.list_rules(
        session, query.pageNum, query.pageSize, query.name, query.enabled
    )
    return ApiResponse[dict](data=data)


@router.get("/rules/fields", response_model=ApiResponse[dict])
async def rule_fields() -> ApiResponse[dict]:
    return ApiResponse[dict](data=rule_meta.field_catalog())


@router.post("/rules", response_model=ApiResponse[dict])
async def save_rule(
    payload: RuleSaveRequest,
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    errors = rule_meta.validate_conditions(payload.conditions)
    if errors:
        raise BusinessException(40000, errors[0], "条件不合法")
    record = await rule_admin.save_rule(session, payload)
    return ApiResponse[dict](
        data={
            "id": record.id,
            "name": record.name,
            "enabled": record.enabled,
            "priority": record.priority,
            "action": record.action,
            "conditions": record.conditions,
        }
    )


@router.delete("/rules/{rule_id}", response_model=ApiResponse[dict])
async def delete_rule(
    rule_id: str,
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    await rule_admin.delete_rule(session, rule_id)
    return ApiResponse[dict](data={"id": rule_id})


@router.patch("/rules/{rule_id}/toggle", response_model=ApiResponse[dict])
async def toggle_rule(
    rule_id: str,
    enabled: bool | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[dict]:
    record = await rule_admin.toggle_rule(session, rule_id, enabled)
    return ApiResponse[dict](data={"id": record.id, "enabled": record.enabled})


@router.get("/algorithm", response_model=ApiResponse[dict])
async def algorithm(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    data = await analyse_service.get_algorithm(session)
    return ApiResponse[dict](data=data)


@router.get("/trend", response_model=ApiResponse[dict])
async def trend(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    cached = _read_cache("trend")
    if cached is not None:
        return ApiResponse[dict](data=cached)
    data = await trend_service.build_trend(session)
    _write_cache("trend", data)
    return ApiResponse[dict](data=data)


@router.post("/pipeline/run", response_model=ApiResponse[dict])
async def run_pipeline(
    payload: PipelineRunRequest = Body(default=PipelineRunRequest()),
) -> ApiResponse[dict]:
    # 后台异步执行 立即返回任务快照 前端轮询 /analyse/schedule 读进度
    data = await scheduler.submit_manual(rebuild=payload.rebuild)
    return ApiResponse[dict](data=data)


@router.get("/pipeline/last", response_model=ApiResponse[dict])
async def last_pipeline(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    data = await analyse_service.get_algorithm(session)
    batches = data["runs"][:3]
    return ApiResponse[dict](data={"list": batches, "total": len(batches)})


# 算法执行时机 前端算法页与总览页直接读这个接口
@router.get("/schedule", response_model=ApiResponse[dict])
async def schedule_info() -> ApiResponse[dict]:
    return ApiResponse[dict](data=scheduler.describe())


# 大模型连通性探活 换中转或排查 Agent 故障时先用它确认链路
@router.get("/agent/health", response_model=ApiResponse[dict])
async def agent_health() -> ApiResponse[dict]:
    data = await agent_service.ping_llm()
    return ApiResponse[dict](data=data)


# 大模型探活后台任务 前端点探活后轮询 /analyse/schedule 读结果
@router.post("/agent/probe", response_model=ApiResponse[dict])
async def agent_probe() -> ApiResponse[dict]:
    data = await scheduler.submit_probe()
    return ApiResponse[dict](data=data)


@router.get("/agent/facts", response_model=ApiResponse[dict])
async def agent_facts() -> ApiResponse[dict]:
    return ApiResponse[dict](
        data={
            "model": LLM_MODEL,
            "baseUrl": LLM_BASE_URL,
            "timeout": LLM_TIMEOUT,
            "concurrency": LLM_CONCURRENCY,
            "protocol": "OpenAI 兼容 POST {baseUrl}/chat/completions",
            "confidenceGate": CONFIDENCE_GATE,
        }
    )


# 存量岗位族基线 规则页与复核页展示比对口径
@router.get("/mature/families", response_model=ApiResponse[dict])
async def mature_families(session: AsyncSession = Depends(get_session)) -> ApiResponse[dict]:
    baseline = await mature_service.build_baseline(session)
    return ApiResponse[dict](
        data={
            "catalog": mature_service.catalog(),
            "families": sorted(baseline.values(), key=lambda item: -item["postings"]),
        }
    )
