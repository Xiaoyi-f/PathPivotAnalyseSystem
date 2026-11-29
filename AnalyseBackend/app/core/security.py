import hashlib
import secrets

from app.core.config import SESSION_TTL_SECONDS
from app.core.redis_client import get_redis

SESSION_PREFIX = "session:token:"
LOGIN_FAIL_PREFIX = "login:fail:"

# 登录失败锁定阈值与窗口
LOGIN_FAIL_LIMIT = 5
LOGIN_FAIL_TTL = 600


# 密码摘要 与前端登录页保持同一算法
def md5_password(raw: str) -> str:
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


# 校验口令 前端登录页会先做一次 md5 再提交 这里同时兼容明文与已摘要两种形态
def verify_password(stored: str, submitted: str) -> bool:
    if not stored or not submitted:
        return False
    digest = str(stored).strip().lower()
    if md5_password(submitted) == digest:
        return True
    return submitted.strip().lower() == digest


# 会话令牌 32 字节随机串
def new_token() -> str:
    return secrets.token_hex(24)


def save_session(token: str, payload: str) -> None:
    get_redis().setex(f"{SESSION_PREFIX}{token}", SESSION_TTL_SECONDS, payload)


def load_session(token: str) -> str | None:
    return get_redis().get(f"{SESSION_PREFIX}{token}")


def drop_session(token: str) -> None:
    get_redis().delete(f"{SESSION_PREFIX}{token}")


def touch_session(token: str) -> None:
    get_redis().expire(f"{SESSION_PREFIX}{token}", SESSION_TTL_SECONDS)


# 登录失败计数 超过阈值短期锁定 防口令爆破
def mark_login_fail(username: str) -> int:
    client = get_redis()
    key = f"{LOGIN_FAIL_PREFIX}{username}"
    count = client.incr(key)
    if count == 1:
        client.expire(key, LOGIN_FAIL_TTL)
    return int(count)


def login_fail_count(username: str) -> int:
    value = get_redis().get(f"{LOGIN_FAIL_PREFIX}{username}")
    return int(value) if value else 0


def clear_login_fail(username: str) -> None:
    get_redis().delete(f"{LOGIN_FAIL_PREFIX}{username}")
