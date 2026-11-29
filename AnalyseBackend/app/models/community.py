from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# 技能社区 由图算法在共现图上产出
class SkillCommunity(SQLModel, table=True):

    __tablename__ = "skill_community"

    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(max_length=128)
    algorithm: str = Field(default="Neo4j GDS", max_length=64)
    modularity: float = Field(default=0.0)
    cohesion: float = Field(default=0.0)
    size: int = Field(default=0)
    suggested_job: str = Field(default="", max_length=128)
    status: str = Field(default="candidate", max_length=32)
    confidence: float = Field(default=0.0)
    evidence_count: int = Field(default=0)
    sample_size: int = Field(default=0)
    skill_growth: float = Field(default=0.0)
    matched_rules: list = Field(default_factory=list, sa_column=Column(JSON))
    description: str = Field(default="", sa_column=Column(Text))
    first_seen_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )
    last_run_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )


# 社区成员技能 保留权重便于详情展示
class CommunitySkill(SQLModel, table=True):

    __tablename__ = "community_skill"

    id: int | None = Field(default=None, primary_key=True)
    community_id: str = Field(max_length=64, index=True)
    skill_name: str = Field(max_length=64, index=True)
    weight: float = Field(default=0.0)
    volume: int = Field(default=0)
