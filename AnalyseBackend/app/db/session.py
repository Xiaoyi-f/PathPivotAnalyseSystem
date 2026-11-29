from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.core.config import MYSQL_URL

# 引入模型包 让 SQLModel 元数据在 create_all 前完成注册
import app.models  # noqa: F401

# 连接池参数按并发量调 回收与探活必须有
engine = create_async_engine(
    MYSQL_URL,
    pool_size=10,
    max_overflow=20,
    pool_recycle=1800,
    pool_pre_ping=True,
    echo=False,
)

SessionFactory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionFactory() as session:
        yield session


# 后台任务不能复用请求作用域的 session 需要独立会话
def new_session() -> AsyncSession:
    return SessionFactory()
