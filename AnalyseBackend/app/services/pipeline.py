import time
from collections import defaultdict
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import COOCCUR_SUPPORT, CONFIDENCE_GATE, LLM_BASE_URL, LLM_MODEL
from app.core.exception import BusinessException
from app.core.log import get_logger
from app.core.redis_client import acquire_lock, release_lock
from app.core.security import new_token
from app.db import neo4j as graph_db
from app.models.community import CommunitySkill, SkillCommunity
from app.models.emerging import EmergingJob, Evidence
from app.models.review import ReviewTask
from app.models.rule import Rule, RuleHit
from app.models.run import AlgorithmRun
from app.services import agent as agent_service
from app.services import community as community_service
from app.services import ingest as ingest_service
from app.services import mature as mature_service
from app.services import rule_engine
from app.services import trend as trend_service
from app.services.serializers import dt_str

logger = get_logger("pipeline")

LOCK_KEY = "lock:pipeline:analyse"

# 证据类型 与前端时间线配色一一对应
KIND_CRAWL = "crawl"
KIND_COOCCUR = "co_occurrence"
KIND_COMMUNITY = "community"
KIND_RULE = "rule"
KIND_AGENT = "agent"
KIND_TREND = "trend"
KIND_MATURE = "mature"


def _run_id(category: str, batch: str) -> str:
    return f"run_{category}_{batch}"


def _add_run(
    session: AsyncSession,
    category: str,
    name: str,
    batch: str,
    started: datetime,
    duration_ms: int,
    input_nodes: int,
    output_count: int,
    metrics: dict,
    trace_id: str,
    status: str = "success",
) -> None:
    session.add(
        AlgorithmRun(
            id=_run_id(category, f"{batch}_{int(time.time() * 1000) % 100000}"),
            name=name,
            category=category,
            status=status,
            started_at=started,
            finished_at=datetime.now(),
            duration_ms=duration_ms,
            input_nodes=input_nodes,
            output_count=output_count,
            metrics=metrics,
            trace_id=trace_id,
        )
    )


# 重建模式清空图谱与派生表 人工决策一并失效
async def reset_all(session: AsyncSession) -> None:
    await graph_db.run_write_async("MATCH (n) DETACH DELETE n")
    for model in (
        CommunitySkill,
        SkillCommunity,
        Evidence,
        EmergingJob,
        ReviewTask,
        RuleHit,
        AlgorithmRun,
    ):
        await session.execute(delete(model))
    # 命中记录已清空 规则上的累计计数同步归零避免与明细不一致
    for rule in (await session.execute(select(Rule))).scalars().all():
        rule.hit_count = 0
    await session.commit()
    logger.warning("图谱与派生数据已清空")


async def _skill_volumes(session: AsyncSession) -> dict[str, int]:
    from sqlalchemy import text

    rows = (
        await session.execute(
            text("SELECT skill, COUNT(DISTINCT jd_id) AS volume FROM jd_skill GROUP BY skill")
        )
    ).mappings().all()
    return {str(row["skill"]): int(row["volume"]) for row in rows}


# 立即跑一次 社区发现全量重算 本次未出现的旧社区要清理 否则旧社区残留会导致
# 岗位名撞名 成员提及量口径错位 以及前端看到已消失的社区
# 关联人工已定性新兴岗位的社区保留 尊重人工决策
async def _purge_stale_communities(session: AsyncSession, current_ids: set[str]) -> int:
    # 人工已确认或已发布的岗位必须保留 其社区不被清理
    # rejected 表示人工否决非新兴岗位 needs_review/draft 尚未定性 均可随社区消失而清理
    protected: set[str] = set()
    for job in (await session.execute(select(EmergingJob))).scalars().all():
        if job.status in ("confirmed", "published"):
            protected.add(job.community_id)

    stale = [
        item
        for item in (await session.execute(select(SkillCommunity))).scalars().all()
        if item.id not in current_ids and item.id not in protected
    ]
    if not stale:
        return 0

    stale_ids = [item.id for item in stale]
    stale_jobs = (
        await session.execute(
            select(EmergingJob).where(EmergingJob.community_id.in_(stale_ids))
        )
    ).scalars().all()
    job_ids = [job.id for job in stale_jobs]

    await session.execute(
        delete(CommunitySkill).where(CommunitySkill.community_id.in_(stale_ids))
    )
    await session.execute(
        delete(Evidence).where(
            Evidence.target_type == "community", Evidence.target_id.in_(stale_ids)
        )
    )
    await session.execute(
        delete(ReviewTask).where(
            ReviewTask.target_type == "community", ReviewTask.target_id.in_(stale_ids)
        )
    )
    if job_ids:
        await session.execute(
            delete(Evidence).where(
                Evidence.target_type == "emerging", Evidence.target_id.in_(job_ids)
            )
        )
        await session.execute(
            delete(ReviewTask).where(
                ReviewTask.target_type == "emerging", ReviewTask.target_id.in_(job_ids)
            )
        )
        await session.execute(delete(EmergingJob).where(EmergingJob.id.in_(job_ids)))
    await session.execute(delete(SkillCommunity).where(SkillCommunity.id.in_(stale_ids)))

    # 图谱同步 删除对应业务节点 避免图库与关系库不一致
    try:
        await graph_db.run_write_async(
            "UNWIND $ids AS id MATCH (c:Community {community_id: id}) DETACH DELETE c",
            ids=stale_ids,
        )
        if job_ids:
            await graph_db.run_write_async(
                "UNWIND $ids AS id MATCH (e:EmergingJob {emerging_id: id}) DETACH DELETE e",
                ids=job_ids,
            )
    except Exception as exc:
        logger.warning(f"图谱节点清理失败 {exc}")

    logger.info(f"清理已消失社区 {len(stale_ids)} 个 关联岗位 {len(job_ids)} 个")
    return len(stale_ids)


async def _build_facts(
    communities: list[dict], volumes: dict[str, int], rules: list[Rule]
) -> list[dict]:
    facts_list: list[dict] = []
    for item in communities:
        skills = list(item["skills"])
        core_skills = [skill for skill in skills if volumes.get(skill, 0) >= 5]
        facts = {
            **item,
            "core_skill_count": max(len(core_skills), min(len(skills), 3)),
            "confidence": rule_engine.confidence_of({**item, "size": item["size"]}),
            "skill_volumes": {skill: int(volumes.get(skill, 0)) for skill in skills},
        }
        matched = rule_engine.match_rules(rules, facts)
        if matched:
            action = matched[0].action
            facts["rule_names"] = [rule.name for rule in matched]
        else:
            action = rule_engine.fallback_action(facts)
            facts["rule_names"] = []
        facts["action"] = action
        facts_list.append(facts)
    return facts_list


def _evidence_id(target_id: str, kind: str, batch: str) -> str:
    return f"ev_{target_id}_{kind}_{batch}"


async def _write_community_evidence(
    session: AsyncSession, facts: dict, batch: str, algorithm: str
) -> None:
    target = facts["id"]
    skills = facts["skills"]
    # 每轮先清掉上一批证据 避免同一社区证据无限累积
    await session.execute(
        delete(Evidence).where(
            Evidence.target_type == "community", Evidence.target_id == target
        )
    )
    session.add_all(
        [
            Evidence(
                id=_evidence_id(target, KIND_CRAWL, batch),
                target_type="community",
                target_id=target,
                kind=KIND_CRAWL,
                title=f"岗位样本 {facts['sample_size']} 条",
                summary=f"社区成员技能覆盖 {facts['sample_size']} 条 JD 样本 来源 maindb.captured_jd",
                source="maindb.captured_jd → jd_record",
                source_url="mysql://maindb/captured_jd",
                weight=round(min(facts["sample_size"] / 200, 1.0), 2),
                meta={"sampleSize": facts["sample_size"], "skills": len(skills)},
            ),
            Evidence(
                id=_evidence_id(target, KIND_COOCCUR, batch),
                target_type="community",
                target_id=target,
                kind=KIND_COOCCUR,
                title=f"技能共现边 {len(skills) - 1} 条",
                summary=f"核心技能 {' '.join(skills[:4])} 在同一批 JD 中共现 最小支持度 {COOCCUR_SUPPORT}",
                source="Neo4j CO_OCCUR",
                source_url=f"neo4j://Skill/{target}",
                weight=facts["cohesion"],
                meta={"cohesion": facts["cohesion"], "support": COOCCUR_SUPPORT},
            ),
            Evidence(
                id=_evidence_id(target, KIND_COMMUNITY, batch),
                target_type="community",
                target_id=target,
                kind=KIND_COMMUNITY,
                title=f"{algorithm} 社区发现",
                summary=f"模块度 {facts['modularity']} 内聚度 {facts['cohesion']} 规模 {facts['size']}",
                source=algorithm,
                source_url=f"neo4j://gds/leiden/{target}",
                weight=facts["modularity"],
                meta={"modularity": facts["modularity"], "size": facts["size"]},
            ),
            Evidence(
                id=_evidence_id(target, KIND_RULE, batch),
                target_type="community",
                target_id=target,
                kind=KIND_RULE,
                title=f"规则命中 {len(facts.get('rule_names') or [])} 条",
                summary=", ".join(facts.get("rule_names") or []) or "无规则命中 走兜底判定",
                source="rule engine",
                source_url=f"mysql://rule/{target}",
                weight=0.6,
                meta={"rules": facts.get("rule_names") or [], "action": facts["action"]},
            ),
        ]
    )

    # 存量岗位比对单独一条证据 人工复核时能直接看到被哪个岗位族否决
    mature = facts.get("mature") or {}
    if mature:
        session.add(
            Evidence(
                id=_evidence_id(target, KIND_MATURE, batch),
                target_type="community",
                target_id=target,
                kind=KIND_MATURE,
                title=(
                    f"存量岗位族 {mature.get('family')} 覆盖 {round(float(mature.get('coverage') or 0) * 100)}%"
                    if mature.get("isMature")
                    else f"存量岗位比对未否决 最高覆盖 {round(float(mature.get('coverage') or 0) * 100)}%"
                ),
                summary=mature.get("reason") or "",
                source="mature job baseline",
                source_url="mysql://jd_record/job_family",
                weight=float(mature.get("coverage") or 0.0),
                meta={
                    "isMature": bool(mature.get("isMature")),
                    "family": mature.get("family") or "",
                    "postings": mature.get("postings") or 0,
                    "coverage": mature.get("coverage") or 0.0,
                    "matchedSkills": mature.get("matchedSkills") or [],
                    "noveltySkills": mature.get("noveltySkills") or [],
                },
            )
        )


async def _write_emerging_evidence(
    session: AsyncSession, job: EmergingJob, facts: dict, verdict: dict, batch: str
) -> None:
    # 复制社区四层证据 让时间线从岗位样本一路串到 Agent 研判
    community_rows = (
        await session.execute(
            select(Evidence).where(
                Evidence.target_type == "community", Evidence.target_id == facts["id"]
            )
        )
    ).scalars().all()

    # 同类型只保留最新一条 历史批次残留不会造成主键冲突
    latest: dict[str, Evidence] = {}
    for row in community_rows:
        current = latest.get(row.kind)
        if current is None or row.at >= current.at:
            latest[row.kind] = row

    for row in latest.values():
        session.add(
            Evidence(
                id=_evidence_id(job.id, row.kind, batch),
                target_type="emerging",
                target_id=job.id,
                kind=row.kind,
                title=row.title,
                summary=row.summary,
                source=row.source,
                source_url=row.source_url,
                weight=row.weight,
                at=row.at,
                meta=row.meta,
            )
        )
    session.add_all(
        [
            Evidence(
                id=_evidence_id(job.id, KIND_AGENT, batch),
                target_type="emerging",
                target_id=job.id,
                kind=KIND_AGENT,
                title="Agent 研判结论",
                summary=verdict.get("verdict") or "",
                source=f"langchain/langgraph://emerging_job_agent@{verdict.get('model') or LLM_MODEL}",
                source_url=f"langchain/langgraph://emerging_job_agent/{batch}",
                weight=float(verdict.get("confidence") or 0.0),
                meta={
                    "model": verdict.get("model") or LLM_MODEL,
                    "baseUrl": LLM_BASE_URL,
                    "runId": batch,
                    "isJob": bool(verdict.get("is_job")),
                    # 兜底标记 前端据此显示模型不可用 覆盖率统计也据此剔除
                    "fallback": bool(verdict.get("fallback")),
                    "needReview": bool(verdict.get("need_review")),
                },
            ),
            Evidence(
                id=_evidence_id(job.id, KIND_TREND, batch),
                target_type="emerging",
                target_id=job.id,
                kind=KIND_TREND,
                title=f"需求指数 {job.demand_index}",
                summary=(
                    f"社区核心技能抓取日份额变化 {round(float(facts.get('skill_growth', 0.0)) * 100, 1)}%"
                    f" 覆盖 {facts['sample_size']} 条 JD 样本"
                ),
                source="trend pipeline",
                source_url=f"mysql://jd_skill/{job.community_id}",
                weight=round(min(job.demand_index / 100, 1.0), 2),
                meta={"demandIndex": job.demand_index, "growth": facts.get("skill_growth", 0.0)},
            ),
        ]
    )


async def _upsert_community(
    session: AsyncSession, facts: dict, algorithm: str, batch: str
) -> SkillCommunity:
    existing = await session.get(SkillCommunity, facts["id"])
    status_map = {"promote": "candidate", "review": "needs_review", "discard": "filtered"}
    status = status_map.get(facts["action"], "candidate")
    evidence_count = 4 + (1 if facts.get("mature") else 0)

    if existing is None:
        record = SkillCommunity(
            id=facts["id"],
            name=facts["name"],
            algorithm=algorithm,
            modularity=facts["modularity"],
            cohesion=facts["cohesion"],
            size=facts["size"],
            suggested_job=facts["suggested_job"],
            status=status,
            confidence=facts["confidence"],
            evidence_count=evidence_count,
            sample_size=facts["sample_size"],
            skill_growth=facts["skill_growth"],
            matched_rules=facts.get("rule_names") or [],
            description=(
                f"核心技能 {' '.join(facts['skills'][:5])} 共现形成 覆盖 {facts['sample_size']} 条 JD"
            ),
            first_seen_at=datetime.now(),
            last_run_at=datetime.now(),
        )
        session.add(record)
    else:
        record = existing
        record.name = facts["name"]
        record.algorithm = algorithm
        record.modularity = facts["modularity"]
        record.cohesion = facts["cohesion"]
        record.size = facts["size"]
        record.confidence = facts["confidence"]
        record.sample_size = facts["sample_size"]
        record.skill_growth = facts["skill_growth"]
        record.matched_rules = facts.get("rule_names") or []
        record.evidence_count = evidence_count
        record.last_run_at = datetime.now()
        # 人工已定性的社区不回退状态与岗位名
        if record.status not in ("promoted", "rejected"):
            record.status = status
            record.suggested_job = facts["suggested_job"]

    await session.execute(
        delete(CommunitySkill).where(CommunitySkill.community_id == facts["id"])
    )
    # 权重取该技能在社区内的真实提及量占比 无提及时退化为顺序权重
    members = list(facts["skills"])
    skill_volumes = facts.get("skill_volumes") or {}
    volume_total = sum(int(skill_volumes.get(skill, 0)) for skill in members)
    total = max(len(members), 1)
    session.add_all(
        [
            CommunitySkill(
                community_id=facts["id"],
                skill_name=skill,
                weight=(
                    round(int(skill_volumes.get(skill, 0)) / volume_total, 3)
                    if volume_total
                    else round((total - index) / total, 3)
                ),
                volume=int(skill_volumes.get(skill, 0)),
            )
            for index, skill in enumerate(members)
        ]
    )
    await session.flush()
    return record


async def _upsert_emerging(
    session: AsyncSession, facts: dict, verdict: dict, batch: str, algorithm: str
) -> EmergingJob:
    job_id = f"em_{facts['id'][4:]}"
    existing = await session.get(EmergingJob, job_id)
    confidence = float(verdict.get("confidence") or facts["confidence"])

    if existing is not None and existing.status in ("confirmed", "rejected", "published"):
        # 人工已定性的岗位只刷新指标 不改状态
        existing.confidence = confidence
        existing.demand_index = facts["demand_index"]
        existing.growth_rate = facts["skill_growth"]
        existing.skill_core = verdict.get("core_skills") or facts["skills"][:6]
        existing.updated_at = datetime.now()
        # 证据链按批次重建 但保留人工复核证据 让追溯反映最新研判模型与置信度
        await session.execute(
            delete(Evidence).where(
                Evidence.target_type == "emerging",
                Evidence.target_id == job_id,
                Evidence.kind != "human",
            )
        )
        await _write_emerging_evidence(session, existing, facts, verdict, batch)
        await session.flush()
        return existing

    if verdict.get("is_job") and confidence >= CONFIDENCE_GATE:
        status = "confirmed"
    elif verdict.get("is_job"):
        status = "needs_review"
    else:
        status = "draft"

    job = EmergingJob(
        id=job_id,
        title=verdict.get("title") or facts["suggested_job"],
        alias=verdict.get("alias") or [],
        community_id=facts["id"],
        community_name=facts["name"],
        confidence=confidence,
        status=status,
        skill_core=verdict.get("core_skills") or facts["skills"][:6],
        demand_index=facts["demand_index"],
        growth_rate=facts["skill_growth"],
        salary_hint=verdict.get("salary_hint") or "",
        agent_verdict=verdict.get("verdict") or "",
        rule_hits=facts.get("rule_names") or [],
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )
    if existing is None:
        session.add(job)
    else:
        for field, value in job.model_dump(exclude={"id", "created_at"}).items():
            setattr(existing, field, value)
        job = existing
    await session.flush()

    # 证据链按批次重建 保证时间线不重复累积
    await session.execute(
        delete(Evidence).where(
            Evidence.target_type == "emerging", Evidence.target_id == job_id
        )
    )
    await _write_emerging_evidence(session, job, facts, verdict, batch)
    return job


async def _ensure_review(
    session: AsyncSession, target_type: str, target_id: str, title: str, reason: str, confidence: float
) -> None:
    existing = (
        await session.execute(
            select(ReviewTask).where(
                ReviewTask.target_type == target_type,
                ReviewTask.target_id == target_id,
                ReviewTask.status == "pending",
            )
        )
    ).scalars().first()
    if existing is not None:
        existing.confidence = confidence
        existing.reason = reason
        return

    if confidence < 0.5:
        priority = "high"
    elif confidence < 0.7:
        priority = "medium"
    else:
        priority = "low"

    task_id = f"rv_{target_id[-8:]}_{int(time.time())}"
    session.add(
        ReviewTask(
            id=task_id,
            target_type=target_type,
            target_id=target_id,
            title=title,
            reason=reason,
            priority=priority,
            confidence=confidence,
            evidence_preview=[reason[:60]],
            suggested_label=title,
            status="pending",
            created_at=datetime.now(),
        )
    )


# 存量岗位族否决后 把历史遗留的新兴岗位降级为 rejected 不再以新兴岗位示人
# 人工已发布或已明确否决的条目不动 尊重人工决策
async def _demote_emerging(
    session: AsyncSession, facts: dict, mature: dict, batch: str
) -> bool:
    job_id = f"em_{facts['id'][4:]}"
    job = await session.get(EmergingJob, job_id)

    # 该岗位已被存量否决 关闭遗留的待复核任务 不再占用人工队列
    # 无论岗位当前状态如何都要清理 历史遗留的 pending 复核一并关闭
    await session.execute(
        delete(ReviewTask).where(
            ReviewTask.target_type == "emerging",
            ReviewTask.target_id == job_id,
            ReviewTask.status == "pending",
        )
    )

    if job is None or job.status in ("published", "rejected"):
        return False

    job.status = "rejected"
    job.agent_verdict = mature.get("reason") or "存量岗位组合 已被否决"
    job.updated_at = datetime.now()

    # 追加一条存量否决证据 复核时能看到被哪个岗位族否决
    await session.execute(
        delete(Evidence).where(
            Evidence.target_type == "emerging",
            Evidence.target_id == job_id,
            Evidence.kind == KIND_MATURE,
        )
    )
    session.add(
        Evidence(
            id=_evidence_id(job_id, KIND_MATURE, batch),
            target_type="emerging",
            target_id=job_id,
            kind=KIND_MATURE,
            title=f"存量岗位族否决 {mature.get('family')}",
            summary=mature.get("reason") or "",
            source="mature job baseline",
            source_url="mysql://jd_record/job_family",
            weight=float(mature.get("coverage") or 0.0),
            meta={
                "isMature": True,
                "family": mature.get("family") or "",
                "postings": mature.get("postings") or 0,
                "coverage": mature.get("coverage") or 0.0,
                "matchedSkills": mature.get("matchedSkills") or [],
            },
        )
    )
    return True


COMMUNITY_UPSERT = """
UNWIND $rows AS row
MERGE (c:Community {community_id: row.id})
SET c.name = row.name, c.suggested_job = row.suggested_job, c.status = row.status,
    c.confidence = row.confidence, c.modularity = row.modularity, c.size = row.size
WITH c, row
UNWIND row.skills AS skill_name
MATCH (s:Skill {name: skill_name})
MERGE (s)-[r:BELONGS_TO]->(c)
SET r.weight = row.cohesion
"""

EMERGING_UPSERT = """
UNWIND $rows AS row
MERGE (e:EmergingJob {emerging_id: row.id})
SET e.title = row.title, e.confidence = row.confidence, e.status = row.status,
    e.demand_index = row.demand_index
WITH e, row
MATCH (c:Community {community_id: row.community_id})
MERGE (c)-[r:PROMOTED_AS]->(e)
SET r.weight = row.confidence
"""

# 既有岗位到新兴岗位的演化边 取技能重叠最多的岗位
EVOLVED_BUILD = """
MATCH (c:Community)<-[:BELONGS_TO]-(s:Skill)<-[:REQUIRES]-(j:Job)
MATCH (c)-[:PROMOTED_AS]->(e:EmergingJob)
WITH e, j, count(DISTINCT s) AS hits
WHERE hits >= 2
WITH e, j, hits ORDER BY hits DESC
WITH e, collect(j)[0] AS job, max(hits) AS hits
MERGE (job)-[r:EVOLVED_FROM]->(e)
SET r.weight = toFloat(hits) / 10.0
RETURN count(r) AS edges
"""


async def sync_graph_nodes(session: AsyncSession) -> dict:
    communities = (await session.execute(select(SkillCommunity))).scalars().all()
    emerging = (await session.execute(select(EmergingJob))).scalars().all()
    member_rows = (
        await session.execute(select(CommunitySkill.community_id, CommunitySkill.skill_name))
    ).all()

    skill_map: dict[str, list[str]] = defaultdict(list)
    for community_id, skill_name in member_rows:
        skill_map[str(community_id)].append(str(skill_name))

    community_rows = [
        {
            "id": item.id,
            "name": item.name,
            "suggested_job": item.suggested_job,
            "status": item.status,
            "confidence": float(item.confidence),
            "modularity": float(item.modularity),
            "size": len(skill_map.get(item.id, [])),
            "cohesion": float(item.cohesion),
            "skills": skill_map.get(item.id, []),
        }
        for item in communities
    ]
    emerging_rows = [
        {
            "id": item.id,
            "title": item.title,
            "confidence": float(item.confidence),
            "status": item.status,
            "demand_index": int(item.demand_index),
            "community_id": item.community_id,
        }
        for item in emerging
    ]

    if community_rows:
        await graph_db.run_write_async(COMMUNITY_UPSERT, rows=community_rows)
    if emerging_rows:
        await graph_db.run_write_async(EMERGING_UPSERT, rows=emerging_rows)
        evolved = await graph_db.run_write_async(EVOLVED_BUILD)
        logger.info(f"演化边写入 {evolved[0]['edges'] if evolved else 0} 条")

    logger.info(f"图谱业务节点同步完成 communities={len(community_rows)} emerging={len(emerging_rows)}")
    return {"communities": len(community_rows), "emerging": len(emerging_rows)}


async def run_pipeline(
    session: AsyncSession,
    trigger: str = "manual",
    rebuild: bool = False,
    progress_cb=None,
) -> dict:
    token = new_token()
    if not acquire_lock(LOCK_KEY, token, 900):
        raise BusinessException(40009, "分析任务正在执行 请稍后重试")

    def _progress(step: str, pct: int) -> None:
        if progress_cb is not None:
            progress_cb(step, pct)

    started_all = time.monotonic()
    batch = datetime.now().strftime("%Y%m%d%H%M%S")
    steps: list[dict] = []

    try:
        if rebuild:
            await reset_all(session)

        # 1. JD 接入与图谱重建
        step_start = datetime.now()
        clock = time.monotonic()
        counts = await ingest_service.run_ingest(session, COOCCUR_SUPPORT)
        duration = int((time.monotonic() - clock) * 1000)
        _add_run(
            session,
            "graph",
            "岗位数据接入与技能共现构图",
            batch,
            step_start,
            duration,
            counts["jobs"],
            counts["nodes"],
            {
                "jobs": counts["jobs"],
                "skills": counts["skills"],
                "cooccur": counts["cooccur"],
                "relationships": counts["relationships"],
            },
            f"neo4j://graph/ingest/{batch}",
        )
        steps.append({"name": "岗位数据接入", "durationMs": duration, "output": counts["jobs"]})
        _progress("岗位数据接入与构图", 6)

        # 2. 社区发现
        step_start = datetime.now()
        clock = time.monotonic()
        communities, algorithm, global_q = await community_service.detect_communities(session)
        duration = int((time.monotonic() - clock) * 1000)
        modularity_avg = (
            round(sum(item["modularity"] for item in communities) / len(communities), 4)
            if communities
            else 0.0
        )
        _add_run(
            session,
            "community",
            f"{algorithm} 社区发现",
            batch,
            step_start,
            duration,
            counts["skills"],
            len(communities),
            {
                "communities": len(communities),
                "modularityAvg": modularity_avg,
                "modularityGlobal": global_q,
            },
            f"neo4j://gds/leiden/{batch}",
        )
        steps.append({"name": "社区发现", "durationMs": duration, "output": len(communities)})
        _progress("社区发现", 16)

        # 2.1 清理本次社区发现未覆盖的旧社区 防止增量跑数据累积与岗位名撞名
        await _purge_stale_communities(session, {item["id"] for item in communities})

        # 3. 规则筛选
        step_start = datetime.now()
        clock = time.monotonic()
        rules = (await session.execute(select(Rule))).scalars().all()
        volumes = await _skill_volumes(session)
        facts_list = await _build_facts(communities, volumes, list(rules))

        # 规则命中落库 支撑今日命中数与规则热度
        # 每轮全量重算 先清空上一轮命中 避免重复跑 pipeline 累积虚增
        await session.execute(delete(RuleHit))
        for rule in rules:
            rule.hit_count = 0

        rule_map = {rule.name: rule for rule in rules}
        for facts in facts_list:
            for rule_name in facts.get("rule_names") or []:
                target_rule = rule_map.get(rule_name)
                if target_rule is None:
                    continue
                session.add(
                    RuleHit(
                        rule_id=target_rule.id,
                        rule_name=rule_name,
                        target_type="community",
                        target_id=facts["id"],
                    )
                )
                target_rule.hit_count += 1
        await session.flush()
        duration = int((time.monotonic() - clock) * 1000)
        action_count = {
            "promote": sum(1 for item in facts_list if item["action"] == "promote"),
            "review": sum(1 for item in facts_list if item["action"] == "review"),
            "discard": sum(1 for item in facts_list if item["action"] == "discard"),
        }
        _add_run(
            session,
            "rule",
            "规则引擎批跑",
            batch,
            step_start,
            duration,
            len(communities),
            sum(1 for item in facts_list if item["action"] != "discard"),
            action_count,
            f"rule://batch/{batch}",
        )
        steps.append({"name": "规则筛选", "durationMs": duration, "output": action_count["promote"]})
        _progress("规则筛选", 30)

        # 3.1 存量岗位族比对 老岗位的技能堆叠不允许再被当成新兴岗位
        step_start = datetime.now()
        clock = time.monotonic()
        baseline = await mature_service.build_baseline(session)
        for facts in facts_list:
            facts["mature"] = mature_service.assess(facts["skills"], baseline)
            # 把存量族线索一并交给大模型 让判定与代码门口径一致
            facts["mature_hint"] = facts["mature"]["reason"]
        mature_count = sum(1 for item in facts_list if item["mature"]["isMature"])
        duration = int((time.monotonic() - clock) * 1000)
        _add_run(
            session,
            "mature",
            "存量岗位族比对",
            batch,
            step_start,
            duration,
            len(facts_list),
            mature_count,
            {
                "families": len(baseline),
                "postings": sum(int(item["postings"]) for item in baseline.values()),
                "matureFiltered": mature_count,
            },
            f"mysql://jd_record/job_family/{batch}",
        )
        steps.append({"name": "存量岗位比对", "durationMs": duration, "output": mature_count})
        _progress("存量岗位族比对", 40)

        # 4. Agent 研判 只对候选与复核项调用 控制时延 并发受闸门限制
        step_start = datetime.now()
        clock = time.monotonic()
        candidates = [
            item
            for item in facts_list
            if item["action"] != "discard" and not item["mature"]["isMature"]
        ]
        verdicts = await agent_service.judge_batch(candidates)
        duration = int((time.monotonic() - clock) * 1000)
        high_conf = sum(1 for item in verdicts.values() if item["confidence"] >= CONFIDENCE_GATE)
        fallback_count = sum(1 for item in verdicts.values() if item.get("fallback"))
        # Agent 健康只看是否兜底 低置信度转复核是正常流程 不算 Agent 异常
        if fallback_count and fallback_count == len(verdicts):
            agent_status = "failed"
        elif fallback_count:
            agent_status = "partial"
        else:
            agent_status = "success"
        _add_run(
            session,
            "agent",
            "langchain/langgraph Agent 研判",
            batch,
            step_start,
            duration,
            len(verdicts),
            len(verdicts),
            {
                "highConfidence": high_conf,
                "toReview": len(verdicts) - high_conf,
                "fallback": fallback_count,
                "model": LLM_MODEL,
                "baseUrl": LLM_BASE_URL,
            },
            f"langchain/langgraph://emerging_job_agent/{batch}",
            status=agent_status,
        )
        steps.append({"name": "Agent 研判", "durationMs": duration, "output": len(verdicts)})
        _progress("Agent 研判", 70)

        # 5. 落库 社区 岗位 证据 复核
        emerging_count = 0
        review_count = 0
        mature_skipped = 0
        for facts in facts_list:
            record = await _upsert_community(session, facts, algorithm, batch)
            await _write_community_evidence(session, facts, batch, algorithm)

            # 存量岗位组合 只留社区与证据 不晋升新兴岗位也不占用复核队列
            if facts["mature"]["isMature"]:
                if record.status not in ("promoted", "rejected"):
                    record.status = "filtered"
                # 历史遗留的新兴岗位同步降级 不再以新兴岗位示人
                await _demote_emerging(session, facts, facts["mature"], batch)
                mature_skipped += 1
                continue

            if facts["action"] == "discard":
                continue

            verdict = verdicts.get(facts["id"])
            if verdict is None:
                continue
            job = await _upsert_emerging(session, facts, verdict, batch, algorithm)
            emerging_count += 1

            if job.status == "needs_review":
                await _ensure_review(
                    session,
                    "emerging",
                    job.id,
                    job.title,
                    f"Agent 判定{verdict.get('verdict') or '置信度不足'} 置信度 {int(job.confidence * 100)}%",
                    job.confidence,
                )
                review_count += 1
            elif job.status == "draft":
                await _ensure_review(
                    session,
                    "community",
                    record.id,
                    record.suggested_job or record.name,
                    f"社区规模 {record.size} 样本 {record.sample_size} 暂不足以独立成岗",
                    record.confidence,
                )
                review_count += 1

        await session.commit()
        steps.append({"name": "证据链落库", "durationMs": 0, "output": emerging_count})
        _progress("证据链落库", 85)

        # 5.1 业务节点同步到图谱 社区与新兴岗位都要能在大屏追溯
        clock = time.monotonic()
        graph_stat = await sync_graph_nodes(session)
        steps.append(
            {
                "name": "图谱节点同步",
                "durationMs": int((time.monotonic() - clock) * 1000),
                "output": graph_stat["emerging"],
            }
        )
        _progress("图谱节点同步", 92)

        # 6. 趋势聚合与信号刷新
        step_start = datetime.now()
        clock = time.monotonic()
        trend_data = await trend_service.build_trend(session)
        await trend_service.refresh_signals(session, trend_data["signals"])
        duration = int((time.monotonic() - clock) * 1000)
        _add_run(
            session,
            "trend",
            "方向趋势聚合",
            batch,
            step_start,
            duration,
            len(trend_data["risingSkills"]),
            len(trend_data["domains"]),
            {
                "rising": len(trend_data["risingSkills"]),
                "fading": len(trend_data["fadingSkills"]),
                "signals": len(trend_data["signals"]),
            },
            f"trend://agg/{batch}",
        )
        await session.commit()
        steps.append({"name": "趋势聚合", "durationMs": duration, "output": len(trend_data["signals"])})
        _progress("趋势聚合", 100)

        logger.info(
            f"分析链路完成 trigger={trigger} communities={len(communities)} "
            f"emerging={emerging_count} reviews={review_count} matureSkipped={mature_skipped}"
        )
        return {
            "batch": batch,
            "trigger": trigger,
            "algorithm": algorithm,
            "communities": len(communities),
            "emerging": emerging_count,
            "reviews": review_count,
            "matureSkipped": mature_skipped,
            "ruleHits": action_count,
            "elapsedMs": int((time.monotonic() - started_all) * 1000),
            "steps": steps,
            "finishedAt": dt_str(datetime.now()),
        }
    except Exception:
        await session.rollback()
        raise
    finally:
        release_lock(LOCK_KEY, token)
