from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scheduler
from app.core.config import LLM_MODEL
from app.db import neo4j as graph_db
from app.models.community import CommunitySkill, SkillCommunity
from app.models.emerging import EmergingJob, Evidence
from app.models.review import ReviewTask
from app.models.rule import Rule, RuleHit
from app.models.run import AlgorithmRun
from app.models.jd import JDRecord, JDSkill
from app.services.serializers import dt_str

# 图谱快照节点上限 避免一次渲染上千节点
GRAPH_SKILL_LIMIT = 24
GRAPH_JOB_LIMIT = 10


def _community_vo(record: SkillCommunity, skills: list[str]) -> dict:
    return {
        "id": record.id,
        "name": record.name,
        "algorithm": record.algorithm,
        "modularity": round(record.modularity, 4),
        "cohesion": round(record.cohesion, 4),
        "size": record.size,
        "skills": skills,
        "suggestedJob": record.suggested_job,
        "matchedRules": record.matched_rules or [],
        "status": record.status,
        "confidence": round(record.confidence, 4),
        "evidenceCount": record.evidence_count,
        "sampleSize": record.sample_size,
        "firstSeenAt": dt_str(record.first_seen_at),
        "lastRunAt": dt_str(record.last_run_at),
        "description": record.description,
    }


def _emerging_vo(record: EmergingJob) -> dict:
    return {
        "id": record.id,
        "title": record.title,
        "alias": record.alias or [],
        "communityId": record.community_id,
        "communityName": record.community_name,
        "confidence": round(record.confidence, 4),
        "status": record.status,
        "skillCore": record.skill_core or [],
        "demandIndex": record.demand_index,
        "growthRate": round(record.growth_rate, 4),
        "salaryHint": record.salary_hint,
        "ruleHits": record.rule_hits or [],
        "agentVerdict": record.agent_verdict,
        "reviewer": record.reviewer,
        "reviewNote": record.review_note,
        "createdAt": dt_str(record.created_at),
        "updatedAt": dt_str(record.updated_at),
    }


def _evidence_vo(record: Evidence) -> dict:
    return {
        "id": record.id,
        "kind": record.kind,
        "title": record.title,
        "summary": record.summary,
        "source": record.source,
        "sourceUrl": record.source_url,
        "weight": round(record.weight, 2),
        "at": dt_str(record.at),
        "meta": record.meta or {},
    }


def _review_vo(record: ReviewTask) -> dict:
    return {
        "id": record.id,
        "targetType": record.target_type,
        "targetId": record.target_id,
        "title": record.title,
        "reason": record.reason,
        "priority": record.priority,
        "confidence": round(record.confidence, 4),
        "evidencePreview": record.evidence_preview or [],
        "suggestedLabel": record.suggested_label,
        "status": record.status,
        "decision": record.decision,
        "note": record.note,
        "reviewer": record.reviewer,
        "createdAt": dt_str(record.created_at),
        "decidedAt": dt_str(record.decided_at),
    }


def _rule_vo(record: Rule) -> dict:
    return {
        "id": record.id,
        "name": record.name,
        "enabled": record.enabled,
        "priority": record.priority,
        "description": record.description,
        "conditions": record.conditions or [],
        "action": record.action,
        "hitCount": record.hit_count,
        "updatedAt": dt_str(record.updated_at),
    }


def _run_vo(record: AlgorithmRun) -> dict:
    return {
        "id": record.id,
        "name": record.name,
        "category": record.category,
        "status": record.status,
        "startedAt": dt_str(record.started_at),
        "finishedAt": dt_str(record.finished_at),
        "durationMs": record.duration_ms,
        "inputNodes": record.input_nodes,
        "outputCount": record.output_count,
        "metrics": record.metrics or {},
        "traceId": record.trace_id,
    }


async def _count(session: AsyncSession, statement: Any) -> int:
    return int((await session.scalar(statement)) or 0)


async def graph_counts() -> dict:
    rows = await graph_db.run_read_async(
        "MATCH (n) WITH count(n) AS nodes "
        "CALL { MATCH ()-[r]->() RETURN count(r) AS rels } "
        "RETURN nodes, rels"
    )
    if not rows:
        return {"nodes": 0, "edges": 0}
    return {"nodes": int(rows[0]["nodes"]), "edges": int(rows[0]["rels"])}


# 一条新兴岗位要算证据完整 六类证据缺一不可
REQUIRED_KINDS = ("crawl", "co_occurrence", "community", "rule", "agent", "trend")


async def evidence_health(session: AsyncSession) -> dict:
    # 只统计未否决的新兴岗位 被存量比对或人工否决的条目不参与覆盖率
    active_ids = set(
        (
            await session.execute(
                select(EmergingJob.id).where(EmergingJob.status != "rejected")
            )
        ).scalars().all()
    )
    if not active_ids:
        return {
            "targets": 0,
            "complete": 0,
            "completeIds": [],
            "agentTotal": 0,
            "agentFallback": 0,
            "fallbackIds": [],
            "missing": {kind: 0 for kind in REQUIRED_KINDS},
            "required": list(REQUIRED_KINDS),
        }

    rows = (
        await session.execute(
            select(Evidence).where(
                Evidence.target_type == "emerging", Evidence.target_id.in_(active_ids)
            )
        )
    ).scalars().all()
    kinds_map: dict[str, set[str]] = defaultdict(set)
    fallback_targets: set[str] = set()
    agent_total = 0
    for row in rows:
        kinds_map[row.target_id].add(row.kind)
        if row.kind == "agent":
            agent_total += 1
            if (row.meta or {}).get("fallback"):
                fallback_targets.add(row.target_id)
    complete_targets = [
        target_id
        for target_id, kinds in kinds_map.items()
        if all(kind in kinds for kind in REQUIRED_KINDS) and target_id not in fallback_targets
    ]
    missing: dict[str, int] = defaultdict(int)
    for kinds in kinds_map.values():
        for kind in REQUIRED_KINDS:
            if kind not in kinds:
                missing[kind] += 1
    return {
        "targets": len(kinds_map),
        "complete": len(complete_targets),
        "completeIds": complete_targets,
        "agentTotal": agent_total,
        "agentFallback": len(fallback_targets),
        "fallbackIds": sorted(fallback_targets),
        "missing": dict(missing),
        "required": list(REQUIRED_KINDS),
    }


async def get_overview(session: AsyncSession) -> dict:
    counts = await graph_counts()
    community_total = await _count(
        session, select(func.count()).select_from(SkillCommunity).where(SkillCommunity.status != "filtered")
    )
    emerging_total = await _count(
        session,
        select(func.count()).select_from(EmergingJob).where(EmergingJob.status != "rejected"),
    )
    pending_total = await _count(
        session, select(func.count()).select_from(ReviewTask).where(ReviewTask.status == "pending")
    )
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    rule_hits = await _count(
        session, select(func.count()).select_from(RuleHit).where(RuleHit.hit_at >= today_start)
    )
    skill_total = await _count(
        session, select(func.count(func.distinct(JDSkill.skill))).select_from(JDSkill)
    )
    jd_total = await _count(session, select(func.count()).select_from(JDRecord))
    health_evidence = await evidence_health(session)
    # 覆盖率按证据完整度算 六类证据齐全且 Agent 真实参与才计入
    # 只统计有没有证据行会把大模型兜底的条目也算满 掩盖 Agent 故障
    coverage = (
        round(health_evidence["complete"] / emerging_total, 4) if emerging_total else 0.0
    )
    agent_success = (
        round((health_evidence["agentTotal"] - health_evidence["agentFallback"]) / health_evidence["agentTotal"], 4)
        if health_evidence["agentTotal"]
        else 0.0
    )

    enabled_rules = await _count(
        session, select(func.count()).select_from(Rule).where(Rule.enabled.is_(True))
    )

    chain = [
        {
            "name": "岗位数据接入",
            "desc": f"{jd_total} 条 JD 入库",
            "status": "ok" if jd_total else "warn",
        },
        {
            "name": "技能抽取",
            "desc": f"技能 {skill_total} 个",
            "status": "ok" if skill_total else "warn",
        },
        {"name": "Neo4j 构图", "desc": f"{counts['nodes']} 节点 / {counts['edges']} 关系", "status": "ok"},
        {
            "name": "社区发现",
            "desc": f"{community_total} 个有效社区",
            "status": "ok" if community_total else "warn",
        },
        {
            "name": "规则筛选",
            "desc": f"{enabled_rules} 条启用",
            "status": "ok" if enabled_rules else "warn",
        },
        {
            "name": "Agent 研判",
            "desc": (
                f"{LLM_MODEL} 成功 {health_evidence['agentTotal'] - health_evidence['agentFallback']} 条"
                if health_evidence["agentTotal"]
                else "尚未执行"
            ),
            "status": "warn" if health_evidence["agentFallback"] or not health_evidence["agentTotal"] else "ok",
        },
        {
            "name": "证据链",
            "desc": f"{health_evidence['complete']}/{emerging_total} 条完整 需六类证据齐全",
            "status": "ok" if coverage >= 0.8 else "warn",
        },
        {
            "name": "人工复核",
            "desc": f"{pending_total} 待办",
            "status": "warn" if pending_total else "ok",
        },
    ]

    recent_rows = (
        await session.execute(
            select(EmergingJob).order_by(EmergingJob.updated_at.desc()).limit(5)
        )
    ).scalars().all()

    run_rows = (
        await session.execute(select(AlgorithmRun).order_by(AlgorithmRun.started_at.desc()).limit(40))
    ).scalars().all()
    latest: dict[str, AlgorithmRun] = {}
    for run in run_rows:
        latest.setdefault(run.category, run)
    health = [
        {
            "name": run.name,
            "category": run.category,
            "durationMs": run.duration_ms,
            "lastRunAt": dt_str(run.started_at),
            "status": run.status,
        }
        for run in latest.values()
    ]

    return {
        "kpi": {
            "graphNodes": counts["nodes"],
            "relationships": counts["edges"],
            "jds": jd_total,
            "skills": skill_total,
            "communities": community_total,
            "emergingJobs": emerging_total,
            "pendingReviews": pending_total,
            "ruleHitsToday": rule_hits,
            "evidenceCoverage": coverage,
            "evidenceComplete": health_evidence["complete"],
            "evidenceMissing": health_evidence["missing"],
            "agentFallback": health_evidence["agentFallback"],
            "agentSuccessRate": agent_success,
        },
        "chain": chain,
        "evidence": {
            "coverage": coverage,
            "complete": health_evidence["complete"],
            "total": emerging_total,
            "required": health_evidence["required"],
            "missing": health_evidence["missing"],
            "fallbackIds": health_evidence["fallbackIds"],
            "hint": "覆盖率 = 六类证据齐全且 Agent 非兜底的岗位数 / 新兴岗位总数",
        },
        "emergingRecent": [_emerging_vo(row) for row in recent_rows],
        "health": health,
        "schedule": scheduler.describe(),
        "pipeline": {
            "subtitle": "岗位数据 → Neo4j 构图 → GDS 社区发现 → 规则筛选 → 存量岗位比对 → langchain/langgraph → 人工复核"
        },
    }


async def get_graph(session: AsyncSession) -> dict:
    skills = await graph_db.run_read_async(
        "MATCH (s:Skill) RETURN s.name AS name, s.volume AS volume, s.growth AS growth "
        "ORDER BY s.volume DESC LIMIT $limit",
        limit=GRAPH_SKILL_LIMIT,
    )
    jobs = await graph_db.run_read_async(
        "MATCH (j:Job)-[r:REQUIRES]->() RETURN j.job_id AS job_id, j.title AS title, "
        "count(r) AS degree ORDER BY degree DESC LIMIT $limit",
        limit=GRAPH_JOB_LIMIT,
    )
    community_rows = (
        await session.execute(select(SkillCommunity).order_by(SkillCommunity.modularity.desc()).limit(12))
    ).scalars().all()
    emerging_rows = (
        await session.execute(select(EmergingJob).order_by(EmergingJob.confidence.desc()).limit(12))
    ).scalars().all()

    nodes: list[dict] = []
    node_ids: set[str] = set()

    for job in jobs:
        node_id = f"job_{job['job_id']}"
        node_ids.add(node_id)
        nodes.append(
            {
                "id": node_id,
                "name": str(job["title"] or job["job_id"])[:24],
                "type": "job",
                "category": 0,
                "value": int(job["degree"] or 0),
                "symbolSize": 42,
            }
        )

    for skill in skills:
        name = str(skill["name"])
        node_ids.add(name)
        volume = int(skill["volume"] or 0)
        nodes.append(
            {
                "id": name,
                "name": name,
                "type": "skill",
                "category": 1,
                "value": volume,
                "symbolSize": min(20 + volume, 56),
                "growth": round(float(skill["growth"] or 0.0), 4),
            }
        )

    for community in community_rows:
        node_ids.add(community.id)
        nodes.append(
            {
                "id": community.id,
                "name": community.suggested_job or community.name,
                "type": "community",
                "category": 2,
                "value": community.size,
                "symbolSize": min(34 + community.size * 2, 64),
                "communityId": community.id,
                "confidence": round(community.confidence, 4),
                "status": community.status,
            }
        )

    for job in emerging_rows:
        node_ids.add(job.id)
        nodes.append(
            {
                "id": job.id,
                "name": job.title,
                "type": "emerging",
                "category": 3,
                "value": job.demand_index,
                "symbolSize": min(28 + int(job.confidence * 30), 62),
                "communityId": job.community_id,
                "confidence": round(job.confidence, 4),
                "status": job.status,
            }
        )

    edges: list[dict] = []
    cooccur = await graph_db.run_read_async(
        "MATCH (a:Skill)-[r:CO_OCCUR]->(b:Skill) "
        "WHERE a.name IN $names AND b.name IN $names "
        "RETURN a.name AS source, b.name AS target, r.weight AS weight LIMIT 200",
        names=[node["id"] for node in nodes if node["type"] == "skill"],
    )
    for edge in cooccur:
        edges.append(
            {
                "id": f"co_{edge['source']}_{edge['target']}",
                "source": edge["source"],
                "target": edge["target"],
                "type": "CO_OCCUR",
                "weight": round(float(edge["weight"] or 1.0), 3),
            }
        )

    requires = await graph_db.run_read_async(
        "MATCH (j:Job)-[r:REQUIRES]->(s:Skill) "
        "WHERE j.job_id IN $job_ids AND s.name IN $names "
        "RETURN j.job_id AS job_id, s.name AS skill, r.weight AS weight LIMIT 400",
        job_ids=[node["id"].replace("job_", "") for node in nodes if node["type"] == "job"],
        names=[node["id"] for node in nodes if node["type"] == "skill"],
    )
    for edge in requires:
        edges.append(
            {
                "id": f"req_{edge['job_id']}_{edge['skill']}",
                "source": f"job_{edge['job_id']}",
                "target": edge["skill"],
                "type": "REQUIRES",
                "weight": round(float(edge["weight"] or 1.0), 3),
            }
        )

    for community in community_rows:
        for job in emerging_rows:
            if job.community_id == community.id:
                edges.append(
                    {
                        "id": f"pro_{community.id}_{job.id}",
                        "source": community.id,
                        "target": job.id,
                        "type": "PROMOTED_AS",
                        "weight": round(job.confidence, 3),
                    }
                )
        member_skills = (
            await session.execute(
                select(CommunitySkill.skill_name).where(CommunitySkill.community_id == community.id).limit(6)
            )
        ).scalars().all()
        for skill in member_skills:
            if skill in node_ids:
                edges.append(
                    {
                        "id": f"bel_{community.id}_{skill}",
                        "source": skill,
                        "target": community.id,
                        "type": "BELONGS_TO",
                        "weight": round(community.cohesion, 3),
                    }
                )

    return {
        "nodes": nodes,
        "edges": edges,
        "kpi": {
            "nodes": len(nodes),
            "edges": len(edges),
            "communities": len(community_rows),
            "emerging": len(emerging_rows),
        },
        "window": {
            "skills": GRAPH_SKILL_LIMIT,
            "jobs": GRAPH_JOB_LIMIT,
            "hint": "按技能提及量与岗位关联度截断 避免一次渲染上千节点",
        },
    }


async def list_communities(
    session: AsyncSession,
    page_num: int,
    page_size: int,
    keyword: str | None,
    status: str | None,
    algorithm: str | None = None,
) -> dict:
    statement = select(SkillCommunity)
    count_statement = select(func.count()).select_from(SkillCommunity)
    if keyword:
        statement = statement.where(SkillCommunity.name.like(f"%{keyword}%"))
        count_statement = count_statement.where(SkillCommunity.name.like(f"%{keyword}%"))
    if status:
        statement = statement.where(SkillCommunity.status == status)
        count_statement = count_statement.where(SkillCommunity.status == status)
    if algorithm:
        statement = statement.where(SkillCommunity.algorithm.like(f"%{algorithm}%"))
        count_statement = count_statement.where(SkillCommunity.algorithm.like(f"%{algorithm}%"))

    total = await _count(session, count_statement)
    rows = (
        await session.execute(
            statement.order_by(SkillCommunity.modularity.desc())
            .offset((page_num - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    ids = [row.id for row in rows]
    skill_map: dict[str, list[str]] = defaultdict(list)
    if ids:
        skill_rows = (
            await session.execute(
                select(CommunitySkill.community_id, CommunitySkill.skill_name)
                .where(CommunitySkill.community_id.in_(ids))
                .order_by(CommunitySkill.weight.desc())
            )
        ).all()
        for community_id, skill_name in skill_rows:
            skill_map[str(community_id)].append(str(skill_name))

    return {
        "list": [_community_vo(row, skill_map.get(row.id, [])) for row in rows],
        "pageNum": page_num,
        "pageSize": page_size,
        "total": total,
    }


async def list_emerging(
    session: AsyncSession, page_num: int, page_size: int, title: str | None, status: str | None
) -> dict:
    statement = select(EmergingJob)
    count_statement = select(func.count()).select_from(EmergingJob)
    if title:
        statement = statement.where(EmergingJob.title.like(f"%{title}%"))
        count_statement = count_statement.where(EmergingJob.title.like(f"%{title}%"))
    if status:
        statement = statement.where(EmergingJob.status == status)
        count_statement = count_statement.where(EmergingJob.status == status)

    total = await _count(session, count_statement)
    rows = (
        await session.execute(
            statement.order_by(EmergingJob.updated_at.desc())
            .offset((page_num - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {
        "list": [_emerging_vo(row) for row in rows],
        "pageNum": page_num,
        "pageSize": page_size,
        "total": total,
    }


async def get_emerging_detail(session: AsyncSession, job_id: str) -> dict | None:
    record = await session.get(EmergingJob, job_id)
    if record is None:
        return None
    evidence_rows = (
        await session.execute(
            select(Evidence)
            .where(Evidence.target_type == "emerging", Evidence.target_id == job_id)
            .order_by(Evidence.at.asc())
        )
    ).scalars().all()
    community = await session.get(SkillCommunity, record.community_id)
    payload = _emerging_vo(record)
    payload["evidence"] = [_evidence_vo(row) for row in evidence_rows]
    payload["evidenceIds"] = [row.id for row in evidence_rows]
    payload["community"] = _community_vo(community, []) if community else None
    return payload


# 社区证据详情 供人工复核时对照原始判断依据
async def get_community_detail(session: AsyncSession, community_id: str) -> dict | None:
    record = await session.get(SkillCommunity, community_id)
    if record is None:
        return None

    member_rows = (
        await session.execute(
            select(CommunitySkill.skill_name, CommunitySkill.weight, CommunitySkill.volume)
            .where(CommunitySkill.community_id == community_id)
            .order_by(CommunitySkill.weight.desc())
        )
    ).all()
    members = [
        {"name": str(row[0]), "weight": round(float(row[1] or 0.0), 4), "volume": int(row[2] or 0)}
        for row in member_rows
    ]

    evidence_rows = (
        await session.execute(
            select(Evidence)
            .where(Evidence.target_type == "community", Evidence.target_id == community_id)
            .order_by(Evidence.at.asc())
        )
    ).scalars().all()

    payload = _community_vo(record, [item["name"] for item in members])
    payload["members"] = members
    payload["evidence"] = [_evidence_vo(row) for row in evidence_rows]
    payload["evidenceIds"] = [row.id for row in evidence_rows]
    payload["linkedEmerging"] = [
        {"id": job.id, "title": job.title, "status": job.status, "confidence": round(job.confidence, 4)}
        for job in (
            await session.execute(select(EmergingJob).where(EmergingJob.community_id == community_id))
        ).scalars().all()
    ]
    return payload


async def get_algorithm(session: AsyncSession) -> dict:
    runs = (
        await session.execute(select(AlgorithmRun).order_by(AlgorithmRun.started_at.desc()).limit(120))
    ).scalars().all()
    total_runs = len(runs)
    success_runs = sum(1 for run in runs if run.status == "success")
    avg_duration = int(sum(run.duration_ms for run in runs) / total_runs) if total_runs else 0

    communities = (await session.execute(select(SkillCommunity))).scalars().all()
    emerging = (await session.execute(select(EmergingJob))).scalars().all()
    pending = await _count(
        session, select(func.count()).select_from(ReviewTask).where(ReviewTask.status == "pending")
    )

    hot: list[dict] = []
    for community in sorted(communities, key=lambda item: item.confidence, reverse=True)[:6]:
        skills = (
            await session.execute(
                select(CommunitySkill.skill_name)
                .where(CommunitySkill.community_id == community.id)
                .order_by(CommunitySkill.weight.desc())
                .limit(5)
            )
        ).scalars().all()
        hot.append(
            {
                "name": community.suggested_job or community.name,
                "score": min(int(round(community.confidence * 100 + community.modularity * 20)), 100),
                "growth": round(community.skill_growth, 4),
                "communities": 1,
                "jobs": sum(1 for job in emerging if job.community_id == community.id),
                "skills": [str(item) for item in skills],
            }
        )

    funnel = [
        {"name": "原始社区", "value": len(communities)},
        {"name": "噪声过滤", "value": sum(1 for item in communities if item.status != "filtered")},
        {
            "name": "规则命中",
            "value": sum(
                1 for item in communities if item.matched_rules and item.status != "filtered"
            ),
        },
        {"name": "Agent 研判", "value": len(emerging)},
        {"name": "待人工复核", "value": sum(1 for item in emerging if item.status == "needs_review")},
        {
            "name": "确认成岗",
            "value": sum(1 for item in emerging if item.status in ("confirmed", "published")),
        },
    ]

    return {
        "summary": {
            "totalRuns": total_runs,
            "successRate": round(success_runs / total_runs, 4) if total_runs else 0.0,
            "avgDurationMs": avg_duration,
            "communitiesFound": len([item for item in communities if item.status != "filtered"]),
            "jobsPromoted": sum(1 for item in emerging if item.status in ("confirmed", "published")),
            "reviewQueued": pending,
        },
        "hotDirections": hot,
        "funnel": funnel,
        "runs": [_run_vo(run) for run in runs[:10]],
    }


async def list_rules(
    session: AsyncSession,
    page_num: int = 1,
    page_size: int = 50,
    name: str | None = None,
    enabled: bool | None = None,
) -> dict:
    statement = select(Rule)
    count_statement = select(func.count()).select_from(Rule)
    if name:
        statement = statement.where(Rule.name.like(f"%{name}%"))
        count_statement = count_statement.where(Rule.name.like(f"%{name}%"))
    if enabled is not None:
        statement = statement.where(Rule.enabled.is_(enabled))
        count_statement = count_statement.where(Rule.enabled.is_(enabled))

    total = await _count(session, count_statement)
    rows = (
        await session.execute(
            statement.order_by(Rule.priority.asc())
            .offset((page_num - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {"list": [_rule_vo(row) for row in rows], "pageNum": page_num, "pageSize": page_size, "total": total}


async def list_reviews(
    session: AsyncSession,
    page_num: int,
    page_size: int,
    status: str | None,
    target_type: str | None = None,
    priority: str | None = None,
) -> dict:
    statement = select(ReviewTask)
    count_statement = select(func.count()).select_from(ReviewTask)
    if status:
        statement = statement.where(ReviewTask.status == status)
        count_statement = count_statement.where(ReviewTask.status == status)
    if target_type:
        statement = statement.where(ReviewTask.target_type == target_type)
        count_statement = count_statement.where(ReviewTask.target_type == target_type)
    if priority:
        statement = statement.where(ReviewTask.priority == priority)
        count_statement = count_statement.where(ReviewTask.priority == priority)

    total = await _count(session, count_statement)
    rows = (
        await session.execute(
            statement.order_by(ReviewTask.created_at.desc())
            .offset((page_num - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {
        "list": [_review_vo(row) for row in rows],
        "pageNum": page_num,
        "pageSize": page_size,
        "total": total,
    }
