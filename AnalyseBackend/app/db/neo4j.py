import asyncio
from typing import Any

from neo4j import Driver, GraphDatabase

from app.core.config import NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER
from app.core.log import get_logger

logger = get_logger("neo4j")

_driver: Driver | None = None


def get_driver() -> Driver:
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD),
            max_connection_pool_size=32,
            connection_timeout=10,
        )
    return _driver


def close_driver() -> None:
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


# 只读查询 返回字典列表
def run_read(query: str, **params: Any) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run(query, **params)
        return [record.data() for record in result]


# 写查询 单事务提交 失败自动回滚
def run_write(query: str, **params: Any) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        tx = session.begin_transaction()
        try:
            result = tx.run(query, **params)
            rows = [record.data() for record in result]
            tx.commit()
            return rows
        except Exception:
            tx.rollback()
            raise


# 自动提交查询 建约束与调 GDS 过程必须走这条路
def run_autocommit(query: str, **params: Any) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run(query, **params)
        return [record.data() for record in result]


def ping() -> bool:
    try:
        run_read("RETURN 1 AS ok")
        return True
    except Exception as exc:
        logger.warning(f"Neo4j 连接失败 {exc}")
        return False


# 同步驱动线程安全 异步链路统一丢到线程池 避免阻塞事件循环
async def run_read_async(query: str, **params: Any) -> list[dict]:
    return await asyncio.to_thread(run_read, query, **params)


async def run_write_async(query: str, **params: Any) -> list[dict]:
    return await asyncio.to_thread(run_write, query, **params)


async def run_autocommit_async(query: str, **params: Any) -> list[dict]:
    return await asyncio.to_thread(run_autocommit, query, **params)


async def ping_async() -> bool:
    return await asyncio.to_thread(ping)


# 约束与索引 幂等创建 启动时跑一次
def init_graph_schema() -> None:
    statements = [
        "CREATE CONSTRAINT job_id_unique IF NOT EXISTS FOR (n:Job) REQUIRE n.job_id IS UNIQUE",
        "CREATE CONSTRAINT skill_name_unique IF NOT EXISTS FOR (n:Skill) REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT community_id_unique IF NOT EXISTS FOR (n:Community) REQUIRE n.community_id IS UNIQUE",
        "CREATE CONSTRAINT emerging_id_unique IF NOT EXISTS FOR (n:EmergingJob) REQUIRE n.emerging_id IS UNIQUE",
        "CREATE INDEX job_title_index IF NOT EXISTS FOR (n:Job) ON (n.title)",
        "CREATE INDEX skill_volume_index IF NOT EXISTS FOR (n:Skill) ON (n.volume)",
    ]
    for statement in statements:
        run_autocommit(statement)
    logger.info("图谱约束初始化完成")
