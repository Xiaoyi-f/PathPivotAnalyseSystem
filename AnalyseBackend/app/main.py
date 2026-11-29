import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.api.analyse import router as analyse_router
from app.api.auth import router as auth_router
from app.core.config import ALLOW_ORIGINS, API_PREFIX
from app.core.exception import register_exception_handler
from app.core.log import get_logger
from app.core.redis_client import close_redis, redis_health
from app.core import scheduler
from app.db import neo4j as graph_db
from app.db.session import engine, init_db, new_session
from app.models.community import SkillCommunity
from app.services import pipeline as pipeline_service
from app.services.seed import seed_all

logger = get_logger("main")


async def _bootstrap() -> None:
    # 首次启动且图谱为空时自动跑一遍分析链路 保证前端一进来就有数据
    await asyncio.sleep(2)
    async with new_session() as session:
        try:
            total = int((await session.scalar(select(func.count()).select_from(SkillCommunity))) or 0)
            if total > 0:
                logger.info(f"已有社区 {total} 个 跳过自动分析")
                return
            logger.info("图谱为空 开始自动分析链路")
            result = await pipeline_service.run_pipeline(session, trigger="startup")
            logger.info(f"自动分析完成 {result}")
        except Exception as exc:
            logger.warning(f"自动分析失败 可手动调用 /api/analyse/pipeline/run 重试 {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    await init_db()
    async with new_session() as session:
        await seed_all(session)

    try:
        await asyncio.to_thread(graph_db.init_graph_schema)
    except Exception as exc:
        logger.warning(f"图谱约束初始化失败 检查 Neo4j 是否就绪 {exc}")

    task = asyncio.create_task(_bootstrap())
    scheduler.start()
    logger.info("景枢知途 Analysis 服务启动完成")

    yield

    task.cancel()
    scheduler.stop()
    close_redis()
    graph_db.close_driver()
    await engine.dispose()
    logger.info("服务已关闭")


app = FastAPI(
    title="PathPivot Analysis API",
    description="景枢知途 岗位图谱分析中台 社区发现 规则筛选 Agent 研判 人工复核",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=3600,
)

register_exception_handler(app)
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(analyse_router, prefix=API_PREFIX)


@app.get("/health")
async def health() -> dict:
    from app.db.session import SessionFactory

    mysql_ok = True
    try:
        async with SessionFactory() as session:
            await session.execute(select(1))
    except Exception as exc:
        mysql_ok = False
        logger.warning(f"存活探测 mysql 不可用 {exc}")

    return {
        "code": 0,
        "data": {
            "mysql": mysql_ok,
            "redis": redis_health(),
            "neo4j": await graph_db.ping_async(),
        },
        "message": "ok",
        "description": "",
    }


@app.get("/")
async def index() -> dict:
    return {
        "code": 0,
        "data": {
            "service": "PathPivot Analysis API",
            "docs": "/docs",
            "prefix": API_PREFIX,
        },
        "message": "ok",
        "description": "",
    }


if __name__ == "__main__":
    import uvicorn

    # 开发启动 python -m app.main
    uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=True)
