from builtins import list as py_list
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


# 与前端 ProTable 分页器字段一致
class PageVO(BaseModel, Generic[T]):

    list: py_list[T]
    pageNum: int
    pageSize: int
    total: int


class PageQuery(BaseModel):

    pageNum: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=200)


class CommunityQuery(PageQuery):

    community: str | None = None
    status: str | None = None
    algorithm: str | None = None


class EmergingQuery(PageQuery):

    title: str | None = None
    status: str | None = None


class ReviewQuery(PageQuery):

    status: str | None = None
    targetType: str | None = None
    priority: str | None = None


class RuleQuery(PageQuery):

    name: str | None = None
    enabled: bool | None = None


class RuleCondition(BaseModel):

    field: str = Field(min_length=1, max_length=64)
    operator: str = Field(default="gte", max_length=16)
    value: float | str | int | None = None


class RuleSaveRequest(BaseModel):

    id: str | None = None
    name: str = Field(min_length=1, max_length=128)
    enabled: bool = True
    priority: int = Field(default=50, ge=1, le=100)
    description: str = ""
    conditions: py_list[RuleCondition] = Field(default_factory=list)
    action: str = Field(default="review", pattern="^(promote|review|discard)$")


class ReviewDecideRequest(BaseModel):

    decision: str = Field(pattern="^(approve|reject|redefine|defer)$")
    note: str = ""
    new_title: str | None = Field(default=None, max_length=128)


class PipelineRunRequest(BaseModel):

    # 传 true 时先清空图谱再重建 用于数据源切换后的全量重算
    rebuild: bool = False
