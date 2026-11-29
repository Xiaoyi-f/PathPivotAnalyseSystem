from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# 新兴岗位 由社区经规则与 Agent 研判晋升而来
class EmergingJob(SQLModel, table=True):

    __tablename__ = "emerging_job"

    id: str = Field(primary_key=True, max_length=64)
    title: str = Field(max_length=128, index=True)
    alias: list = Field(default_factory=list, sa_column=Column(JSON))
    community_id: str = Field(default="", max_length=64, index=True)
    community_name: str = Field(default="", max_length=128)
    confidence: float = Field(default=0.0)
    status: str = Field(default="draft", max_length=32, index=True)
    skill_core: list = Field(default_factory=list, sa_column=Column(JSON))
    demand_index: int = Field(default=0)
    growth_rate: float = Field(default=0.0)
    salary_hint: str = Field(default="", max_length=64)
    agent_verdict: str = Field(default="", sa_column=Column(Text))
    reviewer: str = Field(default="", max_length=64)
    review_note: str = Field(default="", sa_column=Column(Text))
    rule_hits: list = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )
    updated_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )


# 证据链 每一步判断写一条 可回溯到源数据与算法
class Evidence(SQLModel, table=True):

    __tablename__ = "evidence"

    id: str = Field(primary_key=True, max_length=64)
    target_type: str = Field(default="emerging", max_length=32, index=True)
    target_id: str = Field(max_length=64, index=True)
    kind: str = Field(max_length=32, index=True)
    title: str = Field(max_length=200)
    summary: str = Field(default="", sa_column=Column(Text))
    source: str = Field(default="", max_length=200)
    source_url: str = Field(default="", max_length=300)
    weight: float = Field(default=0.0)
    at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime, nullable=False))
    meta: dict = Field(default_factory=dict, sa_column=Column(JSON))
