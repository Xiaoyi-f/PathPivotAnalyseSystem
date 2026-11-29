from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# 人工复核队列 算法与 Agent 无法高置信判定的对象进这里
class ReviewTask(SQLModel, table=True):

    __tablename__ = "review_task"

    id: str = Field(primary_key=True, max_length=64)
    target_type: str = Field(default="emerging", max_length=32, index=True)
    target_id: str = Field(max_length=64, index=True)
    title: str = Field(max_length=160)
    reason: str = Field(default="", sa_column=Column(Text))
    priority: str = Field(default="medium", max_length=16)
    confidence: float = Field(default=0.0)
    evidence_preview: list = Field(default_factory=list, sa_column=Column(JSON))
    suggested_label: str = Field(default="", max_length=128)
    status: str = Field(default="pending", max_length=16, index=True)
    decision: str = Field(default="", max_length=32)
    note: str = Field(default="", sa_column=Column(Text))
    reviewer: str = Field(default="", max_length=64)
    created_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )
    decided_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime, nullable=True)
    )
