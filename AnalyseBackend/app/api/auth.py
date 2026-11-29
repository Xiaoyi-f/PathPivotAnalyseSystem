import json
from datetime import datetime

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import current_user
from app.core.exception import BusinessException
from app.core.log import get_logger
from app.core.security import (
    clear_login_fail,
    drop_session,
    login_fail_count,
    mark_login_fail,
    new_token,
    save_session,
    verify_password,
)
from app.db.session import get_session
from app.models.user import AnalysisUser
from app.schemas.auth import LoginRequest, LoginVO, UserInfoVO
from app.schemas.response import ApiResponse

logger = get_logger("auth")

router = APIRouter(tags=["auth"])

# 按钮级权限 与前端 mock 保持一致
BUTTONS = {"analyseRules": ["add", "edit", "delete"], "analyseReview": ["decide"]}


@router.post("/login", response_model=ApiResponse[LoginVO])
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> ApiResponse[LoginVO]:
    if login_fail_count(payload.username) >= 5:
        raise BusinessException(40001, "连续登录失败 请 10 分钟后再试")

    user = (
        await session.execute(select(AnalysisUser).where(AnalysisUser.username == payload.username))
    ).scalars().first()

    if user is None or user.deleted == 1 or not verify_password(user.password_md5, payload.password):
        count = mark_login_fail(payload.username)
        logger.warning(f"登录失败 username={payload.username} count={count}")
        raise BusinessException(40001, "用户名或密码错误")

    clear_login_fail(payload.username)
    token = new_token()
    save_session(
        token,
        json.dumps(
            {"username": user.username, "nickname": user.nickname, "role": user.role},
            ensure_ascii=False,
        ),
    )
    logger.info(f"登录成功 username={user.username}")
    return ApiResponse[LoginVO](
        data=LoginVO(
            access_token=token,
            username=user.username,
            nickname=user.nickname,
            role=user.role,
        )
    )


@router.get("/user/info", response_model=ApiResponse[UserInfoVO])
async def user_info(user: dict = Depends(current_user)) -> ApiResponse[UserInfoVO]:
    return ApiResponse[UserInfoVO](
        data=UserInfoVO(
            username=str(user.get("username") or ""),
            nickname=str(user.get("nickname") or ""),
            role=str(user.get("role") or ""),
            buttons=BUTTONS,
        )
    )


@router.post("/login/outLogin", response_model=ApiResponse[dict])
async def logout(authorization: str | None = Header(default=None)) -> ApiResponse[dict]:
    raw = (authorization or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if raw:
        drop_session(raw)
    return ApiResponse[dict](data={"logoutAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
