from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Text
from sqlmodel import Field, SQLModel


# JD 入库副本 与爬虫库解耦 分析侧只读这张表
class JDRecord(SQLModel, table=True):

    __tablename__ = "jd_record"

    id: int = Field(primary_key=True)
    source: str = Field(default="", max_length=32, index=True)
    source_name: str = Field(default="", max_length=64)
    company_name: str = Field(default="", max_length=256)
    title: str = Field(default="", max_length=256, index=True)
    salary: str = Field(default="", max_length=128)
    city: str = Field(default="", max_length=64, index=True)
    experience: str = Field(default="", max_length=64)
    education: str = Field(default="", max_length=64)
    skills: list = Field(default_factory=list, sa_column=Column(JSON))
    job_desc: str = Field(default="", sa_column=Column(Text))
    published_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime, nullable=True)
    )
    crawled_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False, index=True)
    )
    synced_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False)
    )


# JD 与技能展开表 趋势统计直接 GROUP BY
class JDSkill(SQLModel, table=True):

    __tablename__ = "jd_skill"

    id: int | None = Field(default=None, primary_key=True)
    jd_id: int = Field(index=True)
    skill: str = Field(max_length=64, index=True)
    # 来源标记 source 表示招聘方标注 tag 表示岗位标签命中 text 表示正文抽取
    origin: str = Field(default="source", max_length=16, index=True)
    crawled_at: datetime = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, nullable=False, index=True)
    )
