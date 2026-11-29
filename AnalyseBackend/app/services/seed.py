import os

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.log import get_logger
from app.core.security import md5_password
from app.models.rule import Rule
from app.models.user import AnalysisUser

logger = get_logger("seed")

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123456")

# 五条内置规则 阈值与前端规则页保持一致
DEFAULT_RULES = [
    {
        "id": "rule_discard_soft",
        "name": "软技能噪声过滤",
        "enabled": True,
        "priority": 5,
        "description": "内聚度过低的社区直接丢弃 避免通用词聚团",
        "conditions": [{"field": "cohesion", "operator": "lte", "value": 0.35}],
        "action": "discard",
    },
    {
        "id": "rule_modularity",
        "name": "模块度阈值",
        "enabled": True,
        "priority": 10,
        "description": "模块度达到门槛的社区晋升为新兴岗位候选",
        "conditions": [{"field": "modularity", "operator": "gte", "value": 0.32}],
        "action": "promote",
    },
    {
        "id": "rule_skill_core",
        "name": "核心技能完备",
        "enabled": True,
        "priority": 15,
        "description": "核心技能数量与内聚度同时达标才允许晋升",
        "conditions": [
            {"field": "core_skill_count", "operator": "gte", "value": 3},
            {"field": "cohesion", "operator": "gte", "value": 0.6},
        ],
        "action": "promote",
    },
    {
        "id": "rule_growth",
        "name": "技能增长阈值",
        "enabled": True,
        "priority": 20,
        "description": "核心技能近 30 日提及增长超过 20% 转入人工复核",
        "conditions": [{"field": "skill_growth", "operator": "gte", "value": 0.2}],
        "action": "review",
    },
    {
        "id": "rule_niche",
        "name": "小众岗位保护",
        "enabled": True,
        "priority": 30,
        "description": "样本量不足 30 条的社区强制人工判断",
        "conditions": [{"field": "sample_size", "operator": "lte", "value": 30}],
        "action": "review",
    },
]


async def seed_all(session: AsyncSession) -> None:
    user = (
        await session.execute(select(AnalysisUser).where(AnalysisUser.username == ADMIN_USERNAME))
    ).scalars().first()
    if user is None:
        session.add(
            AnalysisUser(
                username=ADMIN_USERNAME,
                password_md5=md5_password(ADMIN_PASSWORD),
                nickname="分析员·林舟",
                role="admin",
            )
        )
        logger.info("初始化分析员账号 admin")

    rule_total = int((await session.scalar(select(func.count()).select_from(Rule))) or 0)
    if rule_total == 0:
        for item in DEFAULT_RULES:
            session.add(Rule(**item))
        logger.info(f"初始化内置规则 {len(DEFAULT_RULES)} 条")

    await session.commit()
