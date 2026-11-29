import hashlib
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exception import BusinessException
from app.core.log import get_logger
from app.models.rule import Rule, RuleHit
from app.schemas.analyse import RuleSaveRequest

logger = get_logger("rule")


def _rule_id(name: str, provided: str | None) -> str:
    if provided:
        return provided
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    return f"rule_{digest[:8]}"


# 新建或更新规则 条件阈值统一转数字
async def save_rule(session: AsyncSession, payload: RuleSaveRequest) -> Rule:
    rule_id = _rule_id(payload.name, payload.id)
    conditions = []
    for condition in payload.conditions:
        value = condition.value
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                value = value
        conditions.append(
            {"field": condition.field, "operator": condition.operator, "value": value}
        )

    existing = await session.get(Rule, rule_id)
    if existing is None:
        record = Rule(
            id=rule_id,
            name=payload.name,
            enabled=payload.enabled,
            priority=payload.priority,
            description=payload.description,
            conditions=conditions,
            action=payload.action,
            hit_count=0,
            updated_at=datetime.now(),
        )
        session.add(record)
    else:
        record = existing
        record.name = payload.name
        record.enabled = payload.enabled
        record.priority = payload.priority
        record.description = payload.description
        record.conditions = conditions
        record.action = payload.action
        record.updated_at = datetime.now()

    await session.commit()
    await session.refresh(record)
    logger.info(f"规则保存 id={record.id} name={record.name} action={record.action}")
    return record


async def delete_rule(session: AsyncSession, rule_id: str) -> None:
    record = await session.get(Rule, rule_id)
    if record is None:
        raise BusinessException(40400, "规则不存在")
    await session.execute(delete(RuleHit).where(RuleHit.rule_id == rule_id))
    await session.delete(record)
    await session.commit()
    logger.info(f"规则删除 id={rule_id}")


async def toggle_rule(session: AsyncSession, rule_id: str, enabled: bool | None) -> Rule:
    record = await session.get(Rule, rule_id)
    if record is None:
        raise BusinessException(40400, "规则不存在")
    record.enabled = (not record.enabled) if enabled is None else enabled
    record.updated_at = datetime.now()
    await session.commit()
    await session.refresh(record)
    return record
