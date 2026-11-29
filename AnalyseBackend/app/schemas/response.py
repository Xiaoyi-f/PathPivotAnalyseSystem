from typing import Generic, TypeVar

from pydantic import BaseModel

from app.core.config import API_SUCCESS_CODE

T = TypeVar("T")


# 统一返回体 字段顺序固定 code data message description
class ApiResponse(BaseModel, Generic[T]):

    code: int = API_SUCCESS_CODE
    data: T | None = None
    message: str = "ok"
    description: str = ""
