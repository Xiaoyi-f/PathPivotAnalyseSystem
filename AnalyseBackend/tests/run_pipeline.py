import asyncio
import sys

from app.db import neo4j as graph_db
from app.db.session import engine, init_db, new_session
from app.services.pipeline import run_pipeline
from app.services.seed import seed_all


async def main() -> None:
    await init_db()
    async with new_session() as session:
        await seed_all(session)
    graph_db.init_graph_schema()
    async with new_session() as session:
        result = await run_pipeline(session, trigger="cli", rebuild="--rebuild" in sys.argv)
        print(result)


# 连接池与驱动必须在事件循环关闭前释放 否则析构时会报 loop 已关闭
async def shutdown() -> None:
    graph_db.close_driver()
    await engine.dispose()


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(main())
    finally:
        loop.run_until_complete(shutdown())
        loop.close()
