from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exception import BusinessException
from app.core.log import get_logger
from app.db import neo4j as graph_db
from app.models.community import SkillCommunity
from app.models.emerging import EmergingJob, Evidence
from app.models.review import ReviewTask
from app.schemas.analyse import ReviewDecideRequest
from app.services.serializers import dt_str

logger = get_logger("review")

# 决策到状态的映射 与前端状态机一致
EMERGING_STATUS = {
    "approve": "confirmed",
    "reject": "rejected",
    "redefine": "needs_review",
    "defer": "draft",
}

COMMUNITY_STATUS = {
    "approve": "promoted",
    "reject": "rejected",
    "redefine": "needs_review",
    "defer": "candidate",
}

# 社区节点属性回写 保证图库与关系库同源
COMMUNITY_SYNC = (
    "MERGE (c:Community {community_id: $community_id}) "
    "SET c.name = $name, c.suggested_job = $suggested_job, c.status = $status, "
    "c.confidence = $confidence, c.modularity = $modularity, "
    "c.cohesion = $cohesion, c.size = $size"
)


# 新兴岗位节点属性回写 审批通过时补一条晋升边
async def sync_emerging_graph(
    job: EmergingJob, community: SkillCommunity | None, decision: str
) -> None:
    node_props = {
        "job_id": job.id,
        "title": job.title,
        "confidence": float(job.confidence),
        "status": job.status,
        "demand_index": int(job.demand_index),
    }
    if decision != "approve" or community is None:
        await graph_db.run_write_async(
            "MERGE (e:EmergingJob {emerging_id: $job_id}) "
            "SET e.title = $title, e.confidence = $confidence, "
            "e.status = $status, e.demand_index = $demand_index",
            **node_props,
        )
        return

    await graph_db.run_write_async(
        "MERGE (c:Community {community_id: $community_id}) "
        "SET c.name = $name, c.suggested_job = $suggested_job, "
        "c.status = $community_status, c.confidence = $community_confidence, "
        "c.modularity = $modularity, c.cohesion = $cohesion, c.size = $size "
        "MERGE (e:EmergingJob {emerging_id: $job_id}) "
        "SET e.title = $title, e.confidence = $confidence, "
        "e.status = $status, e.demand_index = $demand_index "
        "MERGE (c)-[r:PROMOTED_AS]->(e) SET r.weight = $confidence",
        community_id=community.id,
        name=community.name,
        suggested_job=community.suggested_job,
        community_status=community.status,
        community_confidence=float(community.confidence),
        modularity=float(community.modularity),
        cohesion=float(community.cohesion),
        size=int(community.size),
        **node_props,
    )


# 社区节点属性回写 复核结论同步到图库
async def sync_community_graph(community: SkillCommunity) -> None:
    await graph_db.run_write_async(
        COMMUNITY_SYNC,
        community_id=community.id,
        name=community.name,
        suggested_job=community.suggested_job,
        status=community.status,
        confidence=float(community.confidence),
        modularity=float(community.modularity),
        cohesion=float(community.cohesion),
        size=int(community.size),
    )


# 人工结论回写对象 并补一条人工证据
async def decide(
    session: AsyncSession, task_id: str, payload: ReviewDecideRequest, reviewer: str
) -> dict:
    task = await session.get(ReviewTask, task_id)
    if task is None:
        raise BusinessException(40400, "复核任务不存在")
    if task.status == "done":
        raise BusinessException(40001, "该复核任务已处理")

    now = datetime.now()

    if task.target_type == "emerging":
        job = await session.get(EmergingJob, task.target_id)
        if job is None:
            raise BusinessException(40400, "复核对象不存在")
        job.status = EMERGING_STATUS[payload.decision]
        job.reviewer = reviewer
        job.review_note = payload.note or job.review_note
        job.updated_at = now
        if payload.decision == "redefine" and payload.new_title:
            job.title = payload.new_title[:128]

        community: SkillCommunity | None = None
        if job.community_id:
            community = await session.get(SkillCommunity, job.community_id)
            if community is not None:
                if payload.decision == "approve" and community.status != "rejected":
                    community.status = "promoted"
                    community.suggested_job = job.title[:128]
                    community.last_run_at = now
                elif payload.decision == "redefine" and payload.new_title:
                    community.suggested_job = payload.new_title[:128]
                    community.last_run_at = now

        session.add(
            Evidence(
                id=f"ev_{job.id}_human_{int(now.timestamp())}",
                target_type="emerging",
                target_id=job.id,
                kind="human",
                title=f"人工复核 {payload.decision}",
                summary=payload.note or "分析员复核结论",
                source="review queue",
                source_url=f"mysql://review_task/{task.id}",
                weight=1.0,
                at=now,
                meta={"reviewer": reviewer, "decision": payload.decision},
            )
        )
        target_status = job.status
        await sync_emerging_graph(job, community, payload.decision)
    else:
        community = await session.get(SkillCommunity, task.target_id)
        if community is None:
            raise BusinessException(40400, "复核对象不存在")
        community.status = COMMUNITY_STATUS[payload.decision]
        if payload.decision == "redefine" and payload.new_title:
            community.suggested_job = payload.new_title[:128]
        community.last_run_at = now
        target_status = community.status
        await sync_community_graph(community)

    task.status = "done"
    task.decision = payload.decision
    task.note = payload.note
    task.reviewer = reviewer
    task.decided_at = now
    await session.commit()

    logger.info(f"复核完成 task={task.id} decision={payload.decision} reviewer={reviewer}")
    return {
        "id": task.id,
        "targetType": task.target_type,
        "targetId": task.target_id,
        "decision": payload.decision,
        "status": target_status,
        "reviewer": reviewer,
        "decidedAt": dt_str(now),
    }
