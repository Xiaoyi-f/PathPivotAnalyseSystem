import json
from typing import Any

from fastapi import Header

from app.core.exception import BusinessException
from app.core.security import load_session, touch_session


# 从请求头取会话令牌 校验后延长有效期
async def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    raw = (authorization or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw:
        raise BusinessException(40100, "未登录 请先登录")

    payload = load_session(raw)
    if not payload:
        raise BusinessException(40100, "登录已过期 请重新登录")

    touch_session(raw)
    data = json.loads(payload)
    data["token"] = raw
    return data
