import json
import re
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import JD_TABLE
from app.core.log import get_logger
from app.db import neo4j as graph_db
from app.models.jd import JDRecord, JDSkill

logger = get_logger("ingest")

# 技能别名归一 大小写与写法差异统一到标准名
SKILL_ALIAS = {
    "java": "Java",
    "javase": "Java",
    "jdk": "Java",
    "spring": "Spring",
    "springboot": "SpringBoot",
    "spring boot": "SpringBoot",
    "springcloud": "SpringCloud",
    "spring cloud": "SpringCloud",
    "mybatis": "MyBatis",
    "mybatis-plus": "MyBatis",
    "mysql": "MySQL",
    "redis": "Redis",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "sql": "SQL",
    "python": "Python",
    "go": "Go",
    "golang": "Go",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "vue": "Vue",
    "vue3": "Vue",
    "vue2": "Vue",
    "react": "React",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "html": "HTML",
    "css": "CSS",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "linux": "Linux",
    "kafka": "Kafka",
    "rabbitmq": "RabbitMQ",
    "rocketmq": "RocketMQ",
    "elasticsearch": "Elasticsearch",
    "elastic search": "Elasticsearch",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "sklearn": "Scikit-learn",
    "scikit-learn": "Scikit-learn",
    "pandas": "pandas",
    "numpy": "NumPy",
    "spark": "Spark",
    "hadoop": "Hadoop",
    "hive": "Hive",
    "flink": "Flink",
    "neo4j": "Neo4j",
    "cypher": "Cypher",
    "langchain": "LangChain",
    "langgraph": "LangGraph",
    "rag": "RAG",
    "llm": "LLM",
    "大模型": "大模型",
    "prompt": "Prompt Engineering",
    "微服务": "微服务",
    "分布式": "分布式系统",
    "高并发": "高并发",
    "知识图谱": "知识图谱",
    "向量数据库": "向量数据库",
    "机器学习": "机器学习",
    "深度学习": "深度学习",
    "自然语言处理": "自然语言处理",
    "nlp": "自然语言处理",
    "爬虫": "爬虫",
    "数据分析": "数据分析",
    "数据挖掘": "数据挖掘",
    "etl": "ETL",
    "git": "Git",
    "nginx": "Nginx",
}

# 文本抽取词表 技能列表缺失时按关键词从正文补齐
SKILL_KEYWORDS = [
    "Java",
    "Spring",
    "SpringBoot",
    "SpringCloud",
    "MyBatis",
    "MySQL",
    "Redis",
    "MongoDB",
    "PostgreSQL",
    "SQL",
    "Python",
    "Go",
    "C++",
    "C#",
    "Vue",
    "React",
    "TypeScript",
    "JavaScript",
    "HTML",
    "CSS",
    "Node.js",
    "Docker",
    "Kubernetes",
    "Linux",
    "Kafka",
    "RabbitMQ",
    "RocketMQ",
    "Elasticsearch",
    "FastAPI",
    "Django",
    "Flask",
    "PyTorch",
    "TensorFlow",
    "Scikit-learn",
    "pandas",
    "NumPy",
    "Spark",
    "Hadoop",
    "Hive",
    "Flink",
    "Neo4j",
    "Cypher",
    "LangChain",
    "LangGraph",
    "RAG",
    "LLM",
    "大模型",
    "Prompt Engineering",
    "知识图谱",
    "向量数据库",
    "机器学习",
    "深度学习",
    "自然语言处理",
    "微服务",
    "分布式系统",
    "高并发",
    "数据分析",
    "数据挖掘",
    "ETL",
    "Git",
    "Nginx",
    "爬虫",
]

# 通用软技能 不入图谱 避免污染社区
SOFT_SKILLS = {
    "沟通能力",
    "团队协作",
    "学习能力",
    "抗压能力",
    "责任心",
    "执行力",
    "沟通",
    "协作",
}

_TABLE_PATTERN = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")


def _table_name() -> str:
    if not _TABLE_PATTERN.match(JD_TABLE):
        raise ValueError("JD_TABLE 配置非法 需要 库名.表名")
    return JD_TABLE


# 源表时间字段为字符串 多种格式都要能解析
def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return None


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except json.JSONDecodeError:
            return [part.strip() for part in re.split(r"[,，/|、]", value) if part.strip()]
    return []


def normalize_skill(raw: str) -> str | None:
    name = raw.strip().strip('"').strip("'")
    if not name or len(name) > 32:
        return None
    if name in SOFT_SKILLS:
        return None
    key = name.lower()
    if key in SKILL_ALIAS:
        return SKILL_ALIAS[key]
    return name


# 技能来源标记 源站标注与文本抽取必须可区分 避免把推断当成招聘方声明
ORIGIN_SOURCE = "source"
ORIGIN_TAG = "tag"
ORIGIN_TEXT = "text"


def _mine_keywords(blob: str, seen: set[str]) -> list[str]:
    lowered = blob.lower()
    found: list[str] = []
    for keyword in SKILL_KEYWORDS:
        if keyword in seen:
            continue
        if keyword.lower() in lowered:
            seen.add(keyword)
            found.append(keyword)
    return found


def extract_skills(
    raw_skills: Any, tag_blob: str, text_blob: str
) -> list[tuple[str, str]]:
    seen: set[str] = set()
    declared: list[tuple[str, str]] = []

    # 源站标注的技能是权威来源 有则完全采信 不再从正文补挖 否则会虚增技能
    for item in _as_list(raw_skills):
        name = normalize_skill(item)
        if name and name not in seen:
            seen.add(name)
            declared.append((name, ORIGIN_SOURCE))
    if declared:
        return declared[:24]

    # 源站未标注时才退化为抽取 先标签后正文 每条都带来源标记便于回溯
    mined: list[tuple[str, str]] = [
        (name, ORIGIN_TAG) for name in _mine_keywords(tag_blob, seen)
    ]
    mined.extend((name, ORIGIN_TEXT) for name in _mine_keywords(text_blob, seen))
    return mined[:24]


async def fetch_source_rows(session: AsyncSession) -> list[dict]:
    sql = text(
        f"SELECT id, source, source_name, company_name, job_title, salary, city, "
        f"experience, education, job_tags, job_desc, job_requirements, skills, "
        f"published_at, crawled_at FROM {_table_name()} ORDER BY id"
    )
    rows = (await session.execute(sql)).mappings().all()
    return [dict(row) for row in rows]


# 源表数据落到分析库 分析链路只读本地表
async def persist_jd(session: AsyncSession, rows: list[dict]) -> int:
    await session.execute(delete(JDSkill))
    await session.execute(delete(JDRecord))

    records: list[JDRecord] = []
    skill_rows: list[JDSkill] = []
    now = datetime.now()

    for row in rows:
        job_id = int(row["id"])
        crawled_at = _parse_dt(row.get("crawled_at")) or now
        tag_blob = str(row.get("job_tags") or "")
        text_blob = " ".join(
            str(row.get(key) or "")
            for key in ("job_title", "job_desc", "job_requirements")
        )
        pairs = extract_skills(row.get("skills"), tag_blob, text_blob)
        skills = [name for name, _ in pairs]

        records.append(
            JDRecord(
                id=job_id,
                source=str(row.get("source") or ""),
                source_name=str(row.get("source_name") or ""),
                company_name=str(row.get("company_name") or "")[:256],
                title=str(row.get("job_title") or "")[:256],
                salary=str(row.get("salary") or "")[:128],
                city=str(row.get("city") or "")[:64],
                experience=str(row.get("experience") or "")[:64],
                education=str(row.get("education") or "")[:64],
                skills=skills,
                job_desc=str(row.get("job_desc") or ""),
                published_at=_parse_dt(row.get("published_at")),
                crawled_at=crawled_at,
                synced_at=now,
            )
        )
        for name, origin in pairs:
            skill_rows.append(
                JDSkill(jd_id=job_id, skill=name, origin=origin, crawled_at=crawled_at)
            )

    session.add_all(records)
    session.add_all(skill_rows)
    await session.commit()
    logger.info(f"JD 落库完成 records={len(records)} skill_rows={len(skill_rows)}")
    return len(records)


# 技能量统计 绝对提及量 + 抓取日份额漂移
# 只用整体提及量算增速会把批次大小差异当成增长 526 条批次之后必然全为 100%
# 改为最新抓取日份额对比历史各日均份额 批次大小不影响结果
def build_skill_stats(rows: list[dict]) -> dict[str, dict]:
    now = datetime.now()
    per_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for row in rows:
        tag_blob = str(row.get("job_tags") or "")
        text_blob = " ".join(
            str(row.get(key) or "")
            for key in ("job_title", "job_desc", "job_requirements")
        )
        pairs = extract_skills(row.get("skills"), tag_blob, text_blob)
        crawled_at = _parse_dt(row.get("crawled_at")) or now
        day = crawled_at.strftime("%Y-%m-%d")
        for skill, _ in pairs:
            per_day[day][skill] += 1

    days = sorted(per_day)
    totals = {day: max(sum(per_day[day].values()), 1) for day in days}
    latest_day = days[-1] if days else ""
    base_days = days[:-1]

    stats: dict[str, dict] = {}
    for day in days:
        for skill, hits in per_day[day].items():
            item = stats.setdefault(
                skill, {"name": skill, "volume": 0, "recent": 0, "previous": 0, "growth": 0.0}
            )
            item["volume"] += int(hits)

    for item in stats.values():
        skill = item["name"]
        recent = per_day.get(latest_day, {}).get(skill, 0) if latest_day else 0
        base_hits = sum(per_day.get(day, {}).get(skill, 0) for day in base_days)
        item["recent"] = int(recent)
        item["previous"] = int(base_hits)
        if not base_days:
            item["growth"] = 0.0
            continue
        recent_share = recent / totals[latest_day]
        base_share = sum(per_day.get(day, {}).get(skill, 0) / totals[day] for day in base_days) / len(
            base_days
        )
        if base_share > 0:
            item["growth"] = round(min((recent_share - base_share) / base_share, 2.0), 4)
        else:
            item["growth"] = 1.0 if recent_share > 0 else 0.0

    return stats


JOB_UPSERT = """
UNWIND $jobs AS row
MERGE (j:Job {job_id: row.job_id})
SET j.title = row.title, j.company = row.company, j.city = row.city,
    j.salary = row.salary, j.source = row.source, j.crawled_at = row.crawled_at
WITH j, row
UNWIND row.skills AS skill_name
MERGE (s:Skill {name: skill_name})
MERGE (j)-[r:REQUIRES]->(s)
SET r.weight = 1.0
"""

SKILL_UPSERT = """
UNWIND $skills AS row
MERGE (s:Skill {name: row.name})
SET s.volume = row.volume, s.growth = row.growth
"""

COOCCUR_BUILD = """
MATCH (j:Job)-[:REQUIRES]->(a:Skill), (j)-[:REQUIRES]->(b:Skill)
WHERE a.name < b.name
WITH a, b, count(DISTINCT j) AS support
WHERE support >= $support
MERGE (a)-[r:CO_OCCUR]->(b)
SET r.support = support
RETURN count(r) AS edges
"""

COOCCUR_NORMALIZE = """
MATCH ()-[r:CO_OCCUR]->()
WITH max(r.support) AS max_support
MATCH ()-[r2:CO_OCCUR]->()
SET r2.weight = toFloat(r2.support) / toFloat(max_support)
RETURN max_support AS max_support
"""


async def sync_graph(rows: list[dict], stats: dict[str, dict], support: int) -> dict:
    jobs = []
    for row in rows:
        tag_blob = str(row.get("job_tags") or "")
        text_blob = " ".join(
            str(row.get(key) or "")
            for key in ("job_title", "job_desc", "job_requirements")
        )
        pairs = extract_skills(row.get("skills"), tag_blob, text_blob)
        jobs.append(
            {
                "job_id": str(row["id"]),
                "title": str(row.get("job_title") or ""),
                "company": str(row.get("company_name") or ""),
                "city": str(row.get("city") or ""),
                "salary": str(row.get("salary") or ""),
                "source": str(row.get("source") or ""),
                "crawled_at": (_parse_dt(row.get("crawled_at")) or datetime.now()).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "skills": [name for name, _ in pairs],
            }
        )

    await graph_db.run_write_async(JOB_UPSERT, jobs=jobs)
    await graph_db.run_write_async(SKILL_UPSERT, skills=list(stats.values()))

    # 共现边按批重建 保证阈值调整后立即生效
    await graph_db.run_write_async("MATCH ()-[r:CO_OCCUR]->() DELETE r")
    edge_rows = await graph_db.run_write_async(COOCCUR_BUILD, support=support)
    edges = int(edge_rows[0]["edges"]) if edge_rows else 0
    if edges > 0:
        await graph_db.run_write_async(COOCCUR_NORMALIZE)

    counts = await graph_db.run_read_async(
        "MATCH (n) WITH count(n) AS nodes "
        "CALL { MATCH ()-[r]->() RETURN count(r) AS rels } "
        "RETURN nodes, rels"
    )
    node_total = int(counts[0]["nodes"]) if counts else 0
    rel_total = int(counts[0]["rels"]) if counts else 0

    logger.info(
        f"图谱同步完成 jobs={len(jobs)} skills={len(stats)} cooccur={edges} "
        f"nodes={node_total} rels={rel_total}"
    )
    return {
        "jobs": len(jobs),
        "skills": len(stats),
        "cooccur": edges,
        "nodes": node_total,
        "relationships": rel_total,
    }


async def run_ingest(session: AsyncSession, support: int) -> dict:
    rows = await fetch_source_rows(session)
    if not rows:
        raise ValueError("源表为空 没有可分析的 JD")
    persisted = await persist_jd(session, rows)
    stats = build_skill_stats(rows)
    graph_counts = await sync_graph(rows, stats, support)
    graph_counts["persisted"] = persisted
    return graph_counts
