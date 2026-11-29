from datetime import datetime

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel


# 分析中台账号 与求职者端账号隔离
class AnalysisUser(SQLModel, table=True):

    __tablename__ = "analysis_user"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=50, index=True, unique=True)
    password_md5: str = Field(max_length=64)
    nickname: str = Field(default="分析员", max_length=50)
    role: str = Field(default="analyst", max_length=32)
    deleted: int = Field(default=0)
    created_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )
