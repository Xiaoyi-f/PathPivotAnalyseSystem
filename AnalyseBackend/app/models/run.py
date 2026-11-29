from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# 算法运行记录 每次批跑一条 带 traceId 便于回溯
class AlgorithmRun(SQLModel, table=True):

    __tablename__ = "algorithm_run"

    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(max_length=128)
    category: str = Field(default="community", max_length=32, index=True)
    status: str = Field(default="success", max_length=16)
    started_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )
    finished_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime, nullable=True)
    )
    duration_ms: int = Field(default=0)
    input_nodes: int = Field(default=0)
    output_count: int = Field(default=0)
    metrics: dict = Field(default_factory=dict, sa_column=Column(JSON))
    trace_id: str = Field(default="", max_length=200)


# 趋势信号 热点 预警 观察三档
class TrendSignal(SQLModel, table=True):

    __tablename__ = "trend_signal"

    id: str = Field(primary_key=True, max_length=64)
    title: str = Field(max_length=200)
    level: str = Field(default="info", max_length=16)
    detail: str = Field(default="", sa_column=Column(Text))
    at: datetime = Field(default_factory=datetime.now, sa_column=Column(DateTime, nullable=False))
