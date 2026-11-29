from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# 筛选规则 条件为字段 运算符 阈值三元组数组
class Rule(SQLModel, table=True):

    __tablename__ = "rule"

    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(max_length=128)
    enabled: bool = Field(default=True)
    priority: int = Field(default=50)
    description: str = Field(default="", sa_column=Column(Text))
    conditions: list = Field(default_factory=list, sa_column=Column(JSON))
    action: str = Field(default="review", max_length=32)
    hit_count: int = Field(default=0)
    updated_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )


# 规则命中记录 支撑今日命中数与证据回溯
class RuleHit(SQLModel, table=True):

    __tablename__ = "rule_hit"

    id: int | None = Field(default=None, primary_key=True)
    rule_id: str = Field(max_length=64, index=True)
    rule_name: str = Field(default="", max_length=128)
    target_type: str = Field(default="community", max_length=32)
    target_id: str = Field(default="", max_length=64, index=True)
    hit_at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime, nullable=False))
