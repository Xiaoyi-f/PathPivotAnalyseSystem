import redis

from app.core.config import REDIS_URL

_client: redis.Redis | None = None


# 全局单例 连接池复用 避免每次请求新建连接
def get_redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            REDIS_URL,
            decode_responses=True,
            max_connections=32,
            socket_timeout=5,
            socket_connect_timeout=3,
            health_check_interval=30,
        )
    return _client


def close_redis() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


# 分布式锁 用 set nx 实现 释放时校验持有者防止误删
def acquire_lock(key: str, token: str, ttl_seconds: int = 300) -> bool:
    return bool(get_redis().set(key, token, nx=True, ex=ttl_seconds))


def release_lock(key: str, token: str) -> None:
    client = get_redis()
    current = client.get(key)
    if current == token:
        client.delete(key)


def redis_health() -> bool:
    try:
        return bool(get_redis().ping())
    except Exception:
        return False
