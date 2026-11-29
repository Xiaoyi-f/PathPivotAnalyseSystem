from typing import Any

# 规则字段字典 前端条件编辑器与后端校验共用一份定义
FIELDS: list[dict[str, Any]] = [
    {
        "field": "modularity",
        "label": "模块度",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "0 ~ 1",
        "example": 0.32,
        "unit": "",
        "description": "社区内部连接紧密度 越高说明技能越抱团 0.32 是本项目晋升门槛",
    },
    {
        "field": "cohesion",
        "label": "内聚度",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "0 ~ 1",
        "example": 0.6,
        "unit": "",
        "description": "成员技能在 JD 中的共现强度 低于 0.35 视为噪声聚团",
    },
    {
        "field": "size",
        "label": "社区规模",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "2 ~ 50",
        "example": 5,
        "unit": "个技能",
        "description": "该社区包含的技能节点个数",
    },
    {
        "field": "sample_size",
        "label": "样本量",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "0 ~ 596",
        "example": 30,
        "unit": "条 JD",
        "description": "社区成员技能一共覆盖多少条岗位样本 样本太小结论不稳",
    },
    {
        "field": "core_skill_count",
        "label": "核心技能数",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "0 ~ 20",
        "example": 3,
        "unit": "个",
        "description": "提及量达到 5 次以上的技能个数 少于 3 个难以支撑独立岗位",
    },
    {
        "field": "skill_growth",
        "label": "技能增速",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "-1 ~ 5",
        "example": 0.2,
        "unit": "倍",
        "description": "社区技能近窗提及量相对上一窗口的变化率 1 表示全部为新增无历史基期",
    },
    {
        "field": "demand_index",
        "label": "需求指数",
        "type": "number",
        "operators": ["gte", "lte", "eq"],
        "range": "0 ~ 100",
        "example": 30,
        "unit": "",
        "description": "岗位需求量与增速的合成指数 越高说明市场越缺这个人",
    },
    {
        "field": "suggested_job",
        "label": "建议岗位名",
        "type": "text",
        "operators": ["contains", "in"],
        "range": "文本",
        "example": "工程师",
        "unit": "",
        "description": "算法根据核心技能给出的岗位命名 用 contains 可只放行某类岗位",
    },
    {
        "field": "name",
        "label": "社区名称",
        "type": "text",
        "operators": ["contains", "in"],
        "range": "文本",
        "example": "技能簇",
        "unit": "",
        "description": "社区展示名 通常由前三个技能拼成",
    },
    {
        "field": "skills",
        "label": "技能成员",
        "type": "list",
        "operators": ["contains", "in"],
        "range": "技能名数组",
        "example": "Python",
        "unit": "",
        "description": "社区包含的技能集合 contains 表示包含某个技能 in 表示命中逗号分隔的任一技能",
    },
]

OPERATORS: list[dict[str, str]] = [
    {"operator": "gte", "label": "≥ 大于等于", "description": "实际值大于或等于填写值 适合门槛类判断"},
    {"operator": "lte", "label": "≤ 小于等于", "description": "实际值小于或等于填写值 适合上限与噪声过滤"},
    {"operator": "eq", "label": "= 等于", "description": "数值相等 浮点比较带 1e-9 容差"},
    {"operator": "contains", "label": "包含", "description": "文本或数组包含填写值 适合按岗位名与技能过滤"},
    {"operator": "in", "label": "命中任一项", "description": "填写值用逗号分隔 命中其中任意一项即通过"},
]

ACTIONS: list[dict[str, str]] = [
    {"action": "promote", "label": "晋升候选", "description": "社区进入候选队列 继续交给 Agent 研判"},
    {"action": "review", "label": "进入复核", "description": "结论不确定 直接进入人工复核队列"},
    {"action": "discard", "label": "丢弃", "description": "判定为噪声 社区状态置 filtered 不参与后续"},
]

FIELD_MAP: dict[str, dict[str, Any]] = {item["field"]: item for item in FIELDS}
OPERATOR_SET: set[str] = {item["operator"] for item in OPERATORS}
NUMERIC_FIELDS: set[str] = {item["field"] for item in FIELDS if item["type"] == "number"}


# 字段元数据 前端条件编辑器直接渲染
def field_catalog() -> dict[str, Any]:
    return {
        "fields": FIELDS,
        "operators": OPERATORS,
        "actions": ACTIONS,
        "gateHints": {
            "modularity": "项目晋升门槛 0.32",
            "cohesion": "低于 0.35 直接丢弃 高于 0.6 可晋升",
            "coreSkillCount": "少于 3 个核心技能不建议晋升",
        },
    }


# 条件校验 返回可读错误列表 空列表表示通过
def validate_conditions(conditions: list[Any]) -> list[str]:
    errors: list[str] = []
    for index, raw in enumerate(conditions, start=1):
        condition = raw if isinstance(raw, dict) else raw.model_dump()
        field = str(condition.get("field") or "")
        operator = str(condition.get("operator") or "")
        value = condition.get("value")

        meta = FIELD_MAP.get(field)
        if meta is None:
            errors.append(f"第 {index} 个条件字段 {field} 不在字典内")
            continue
        if operator not in meta["operators"]:
            errors.append(f"第 {index} 个条件 {meta['label']} 不支持运算符 {operator}")
            continue
        if operator in ("gte", "lte", "eq"):
            try:
                float(value)
            except (TypeError, ValueError):
                errors.append(f"第 {index} 个条件 {meta['label']} 需要填写数字")
        else:
            if value is None or str(value).strip() == "":
                errors.append(f"第 {index} 个条件 {meta['label']} 需要填写文本")
    return errors

