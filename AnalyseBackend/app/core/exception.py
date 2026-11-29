from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.log import get_logger

logger = get_logger("api")


# 业务异常 携带错误码与可读描述
class BusinessException(Exception):

    def __init__(self, code: int, message: str, description: str = "") -> None:
        self.code = code
        self.message = message
        self.description = description


def register_exception_handler(app: FastAPI) -> None:
    # 业务异常 统一转成 ApiResponse 结构 业务错误不占 HTTP 5xx
    @app.exception_handler(BusinessException)
    async def business_handler(request: Request, exc: BusinessException) -> JSONResponse:
        logger.warning(f"业务异常 path={request.url.path} code={exc.code} message={exc.message}")
        return JSONResponse(
            status_code=200,
            content={
                "code": exc.code,
                "data": None,
                "message": exc.message,
                "description": exc.description,
            },
        )

    # 入参校验失败 只回第一个字段错误 避免暴露内部结构
    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(item) for item in first.get("loc", []))
        logger.warning(f"参数校验失败 path={request.url.path} field={field}")
        return JSONResponse(
            status_code=200,
            content={
                "code": 40000,
                "data": None,
                "message": f"参数校验失败 {field}",
                "description": str(first.get("msg", "")),
            },
        )

    # 兜底异常 不把内部堆栈回传前端
    @app.exception_handler(Exception)
    async def system_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(f"系统异常 path={request.url.path}")
        return JSONResponse(
            status_code=500,
            content={
                "code": 50000,
                "data": None,
                "message": "系统内部异常",
                "description": "",
            },
        )
