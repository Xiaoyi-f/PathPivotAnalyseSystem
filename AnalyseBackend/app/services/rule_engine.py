from typing import Any

from app.core.config import (
    COHESION_PROMOTE_GATE,
    CORE_SKILL_GATE,
    MODULARITY_GATE,
)
from app.core.log import get_logger
from app.models.rule import Rule

logger = get_logger("rule")

NUMERIC_FIELDS = {
    "modularity",
    "cohesion",
    "size",
    "sample_size",
    "core_skill_count",
    "skill_growth",
    "demand_index",
}


def _to_number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


# 单条件判定 运算符与前端条件编辑器一致
def match_condition(condition: dict, facts: dict) -> bool:
    field = str(condition.get("field") or "")
    operator = str(condition.get("operator") or "gte")
    expected = condition.get("value")
    actual = facts.get(field)

    if actual is None:
        return False

    if operator in ("gte", "lte", "eq"):
        left = _to_number(actual)
        right = _to_number(expected)
        if left is None or right is None:
            return False
        if operator == "gte":
            return left >= right
        if operator == "lte":
            return left <= right
        return abs(left - right) < 1e-9

    if operator == "contains":
        if isinstance(actual, (list, tuple, set)):
            return str(expected) in [str(item) for item in actual]
        return str(expected) in str(actual)

    if operator == "in":
        if isinstance(expected, (list, tuple, set)):
            return str(actual) in [str(item) for item in expected]
        return str(actual) in str(expected).split(",")

    logger.warning(f"未知运算符 {operator} 规则条件按不匹配处理")
    return False


def match_rule(rule: Rule, facts: dict) -> bool:
    conditions = rule.conditions or []
    if not conditions:
        return False
    return all(match_condition(condition, facts) for condition in conditions)


# 按优先级升序取第一条命中 优先级数字越小越先执行
def match_rules(rules: list[Rule], facts: dict) -> list[Rule]:
    ordered = sorted(rules, key=lambda item: item.priority)
    return [rule for rule in ordered if rule.enabled and match_rule(rule, facts)]


# 置信度 由模块度 内聚度 规模增速加权 再受规则动作微调
def confidence_of(facts: dict) -> float:
    modularity = float(facts.get("modularity") or 0.0)
    cohesion = float(facts.get("cohesion") or 0.0)
    size = int(facts.get("size") or 0)
    growth = float(facts.get("skill_growth") or 0.0)

    size_score = min(size / 8, 1.0)
    growth_score = min(max(growth, 0.0), 1.0)
    raw = modularity * 0.45 + cohesion * 0.3 + size_score * 0.15 + growth_score * 0.1
    return round(min(max(raw, 0.3), 0.97), 4)


# 规则未命中时的兜底动作 模块度达标走候选 否则转复核
def fallback_action(facts: dict) -> str:
    if float(facts.get("modularity") or 0.0) >= MODULARITY_GATE:
        if float(facts.get("cohesion") or 0.0) >= COHESION_PROMOTE_GATE:
            if int(facts.get("core_skill_count") or 0) >= CORE_SKILL_GATE:
                return "promote"
        return "review"
    return "review"
