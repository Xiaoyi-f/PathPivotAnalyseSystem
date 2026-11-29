import hashlib
from collections import defaultdict
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.log import get_logger
from app.db import neo4j as graph_db

logger = get_logger("community")

# 组合规则优先 命中两个核心技能即可定性 避免单个通用技能带偏
COMPOUND_RULES: list[tuple[set[str], str]] = [
    ({"LangChain", "RAG"}, "大模型应用开发工程师"),
    ({"LangGraph", "RAG"}, "大模型应用开发工程师"),
    ({"知识图谱", "Neo4j"}, "知识图谱工程师"),
    ({"Java", "Spring"}, "Java 后端工程师"),
    ({"Vue", "React"}, "前端工程师"),
    ({"Vue", "TypeScript"}, "前端工程师"),
    ({"React", "TypeScript"}, "前端工程师"),
    ({"Spark", "Hive"}, "大数据开发工程师"),
    ({"PyTorch", "TensorFlow"}, "算法工程师"),
    ({"Kubernetes", "Docker"}, "云原生运维工程师"),
    ({"Go", "分布式系统"}, "Go 后端工程师"),
    ({"Python", "FastAPI"}, "Python 后端工程师"),
    ({"MySQL", "Redis"}, "后端开发工程师"),
]

# 建议岗位名 单技能兜底 按技能簇关键词映射 命中顺序从上到下
JOB_NAME_RULES: list[tuple[tuple[str, ...], str]] = [
    (("LangChain", "LangGraph", "RAG", "大模型", "Prompt Engineering"), "大模型应用开发工程师"),
    (("知识图谱", "Neo4j", "Cypher"), "知识图谱工程师"),
    (("Kubernetes", "Docker", "Linux", "Nginx"), "云原生运维工程师"),
    (("Spark", "Hadoop", "Hive", "Flink", "ETL"), "大数据开发工程师"),
    (("Vue", "React", "TypeScript", "JavaScript", "HTML", "CSS"), "前端工程师"),
    (("PyTorch", "TensorFlow", "机器学习", "深度学习", "Scikit-learn"), "算法工程师"),
    (("Python", "pandas", "NumPy", "数据分析", "数据挖掘"), "数据分析师"),
    (("Java", "SpringBoot", "SpringCloud", "MyBatis"), "Java 后端工程师"),
    (("Go", "分布式系统", "高并发", "Kafka", "RabbitMQ"), "分布式后端工程师"),
    (("MySQL", "Redis", "MongoDB", "PostgreSQL", "SQL"), "数据存储工程师"),
]


async def load_graph_data() -> tuple[list[dict], dict[str, dict]]:
    edges = await graph_db.run_read_async(
        "MATCH (a:Skill)-[r:CO_OCCUR]->(b:Skill) "
        "RETURN a.name AS source, b.name AS target, r.weight AS weight, r.support AS support"
    )
    nodes = await graph_db.run_read_async(
        "MATCH (s:Skill) RETURN s.name AS name, s.volume AS volume, s.growth AS growth"
    )
    stats = {
        str(row["name"]): {
            "volume": int(row.get("volume") or 0),
            "growth": float(row.get("growth") or 0.0),
        }
        for row in nodes
    }
    return edges, stats


# 邻接表 无向 权重累加
def build_adjacency(edges: list[dict]) -> dict[str, dict[str, float]]:
    adjacency: dict[str, dict[str, float]] = defaultdict(dict)
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        weight = float(edge.get("weight") or 1.0)
        adjacency[source][target] = adjacency[source].get(target, 0.0) + weight
        adjacency[target][source] = adjacency[target].get(source, 0.0) + weight
    for node in list(adjacency):
        adjacency[node].setdefault(node, 0.0)
    return dict(adjacency)


# 单层局部移动 只保留模块度增益为正的迁移
def _local_move(adjacency: dict[str, dict[str, float]]) -> dict[str, str]:
    nodes = list(adjacency)
    degree = {node: sum(weight for nb, weight in adjacency[node].items() if nb != node) for node in nodes}
    total_weight = sum(degree.values()) / 2
    if total_weight <= 0:
        return {node: node for node in nodes}

    community = {node: node for node in nodes}
    community_degree = dict(degree)
    improved = True
    rounds = 0

    while improved and rounds < 20:
        improved = False
        rounds += 1
        for node in nodes:
            current = community[node]
            weights: dict[str, float] = {}
            for neighbour, weight in adjacency[node].items():
                if neighbour == node:
                    continue
                target = community[neighbour]
                weights[target] = weights.get(target, 0.0) + weight

            community_degree[current] -= degree[node]
            best = current
            best_gain = weights.get(current, 0.0) - community_degree[current] * degree[node] / (2 * total_weight)

            for target, weight in weights.items():
                gain = weight - community_degree[target] * degree[node] / (2 * total_weight)
                if gain > best_gain + 1e-12:
                    best_gain = gain
                    best = target

            community_degree[best] += degree[node]
            if best != current:
                community[node] = best
                improved = True

    return community


def _aggregate(
    adjacency: dict[str, dict[str, float]], community: dict[str, str]
) -> dict[str, dict[str, float]]:
    aggregated: dict[str, dict[str, float]] = defaultdict(dict)
    for node, neighbours in adjacency.items():
        source = community[node]
        aggregated.setdefault(source, {})
        for neighbour, weight in neighbours.items():
            target = community[neighbour]
            if target == source:
                continue
            aggregated[source][target] = aggregated[source].get(target, 0.0) + weight
            aggregated.setdefault(target, {})
    return dict(aggregated)


# Louvain 多轮聚合 直到社区数量不再下降
def louvain(adjacency: dict[str, dict[str, float]]) -> dict[str, str]:
    if not adjacency:
        return {}

    community = {node: node for node in adjacency}
    current = adjacency
    for _ in range(4):
        local = _local_move(current)
        # 本层没有任何合并 直接收敛 避免无意义聚合
        if len(set(local.values())) == len(current):
            break
        community = {node: local[community[node]] for node in community}
        current = _aggregate(current, local)
        if len(current) <= 1:
            break
    return community


# 全局模块度 标准公式 内部权重按双向计
def modularity_of(partition: dict[str, str], edges: list[dict]) -> float:
    if not edges:
        return 0.0
    degree: dict[str, float] = defaultdict(float)
    internal: dict[str, float] = defaultdict(float)
    total = 0.0
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        weight = float(edge.get("weight") or 1.0)
        total += weight
        degree[source] += weight
        degree[target] += weight
        if partition.get(source) == partition.get(target):
            internal[partition[source]] += weight * 2
    if total <= 0:
        return 0.0
    two_m = 2 * total
    score = 0.0
    for item in set(partition.values()):
        community_degree = sum(degree[node] for node in partition if partition[node] == item)
        score += internal[item] / two_m - (community_degree / two_m) ** 2
    return round(score, 4)


# 单社区模块度 用局部模块度 内部权重占内外权重之和 与页面阈值口径一致
def local_modularity(members: list[str], edge_index: dict[tuple[str, str], float]) -> float:
    if len(members) < 2:
        return 0.0
    member_set = set(members)
    internal = 0.0
    cut = 0.0
    for (source, target), weight in edge_index.items():
        inside_source = source in member_set
        inside_target = target in member_set
        if inside_source and inside_target:
            internal += weight
        elif inside_source or inside_target:
            cut += weight
    total = internal + cut
    if total <= 0:
        return 0.0
    return round(internal / total, 4)


# 内聚度 社区内部实际连边数占完全图边数比例 权重只用于排序
def cohesion_of(members: list[str], edges: list[dict]) -> float:
    if len(members) < 2:
        return 0.0
    member_set = set(members)
    internal_edges = 0
    for edge in edges:
        if str(edge["source"]) in member_set and str(edge["target"]) in member_set:
            internal_edges += 1
    pairs = len(members) * (len(members) - 1) / 2
    return round(min(internal_edges / pairs, 1.0), 4)


def suggest_job_name(skills: list[str]) -> str:
    top = set(skills[:6])
    for required, name in COMPOUND_RULES:
        if required <= top:
            return name

    joined = " ".join(skills[:6])
    for keywords, name in JOB_NAME_RULES:
        if any(keyword in joined for keyword in keywords):
            return name
    top_two = " ".join(skills[:2]) if skills else "综合"
    return f"{top_two} 技能簇"


def community_key(members: list[str]) -> str:
    digest = hashlib.md5("|".join(sorted(members)).encode("utf-8")).hexdigest()
    return f"com_{digest[:10]}"


# GDS 优先 未安装时返回 None 由内置算法接管
async def detect_with_gds() -> dict[str, str] | None:
    try:
        await graph_db.run_read_async("RETURN gds.version() AS version")
    except Exception:
        return None

    try:
        try:
            await graph_db.run_autocommit_async("CALL gds.graph.drop('skill_cooccur', false)")
        except Exception:
            pass
        await graph_db.run_autocommit_async(
            "CALL gds.graph.project('skill_cooccur', 'Skill', "
            "{CO_OCCUR: {orientation: 'UNDIRECTED', properties: 'weight'}})"
        )
        await graph_db.run_autocommit_async(
            "CALL gds.leiden.write('skill_cooccur', "
            "{writeProperty: 'communityId', relationshipWeightProperty: 'weight'})"
        )
        rows = await graph_db.run_read_async(
            "MATCH (s:Skill) RETURN s.name AS name, s.communityId AS cid"
        )
        await graph_db.run_autocommit_async("CALL gds.graph.drop('skill_cooccur')")
    except Exception as exc:
        logger.warning(f"GDS 社区发现失败 回退内置算法 {exc}")
        return None

    partition = {str(row["name"]): str(row["cid"]) for row in rows if row.get("cid") is not None}
    return partition or None


async def _sample_sizes(session: AsyncSession, skills: list[str]) -> dict[str, int]:
    if not skills:
        return {}
    placeholders = ", ".join(f":s{index}" for index in range(len(skills)))
    params = {f"s{index}": skill for index, skill in enumerate(skills)}
    sql = text(
        f"SELECT skill, COUNT(DISTINCT jd_id) AS sample_size FROM jd_skill "
        f"WHERE skill IN ({placeholders}) GROUP BY skill"
    )
    rows = (await session.execute(sql, params)).mappings().all()
    return {str(row["skill"]): int(row["sample_size"]) for row in rows}


async def detect_communities(session: AsyncSession) -> tuple[list[dict[str, Any]], str, float]:
    edges, stats = await load_graph_data()
    if not edges:
        logger.warning("共现图为空 跳过社区发现")
        return [], "内置 Louvain", 0.0

    algorithm = "Neo4j GDS"
    partition = await detect_with_gds()
    if partition is None:
        algorithm = "内置 Louvain"
        partition = louvain(build_adjacency(edges))

    grouped: dict[str, list[str]] = defaultdict(list)
    for node, community in partition.items():
        grouped[community].append(node)

    all_skills = [skill for members in grouped.values() for skill in members]
    samples = await _sample_sizes(session, all_skills)

    # 共现边索引 单社区模块度与内聚度复用同一份数据
    edge_index: dict[tuple[str, str], float] = {}
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        weight = float(edge.get("weight") or 1.0)
        edge_index[(source, target)] = weight

    # 先算体量 需求指数按最大社区归一 避免超过 100
    prepared: list[dict[str, Any]] = []
    for members in grouped.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda name: stats.get(name, {}).get("volume", 0), reverse=True)
        size = len(members)
        prepared.append(
            {
                "members": members,
                "size": size,
                "sample_size": max((samples.get(skill, 0) for skill in members), default=0),
                "volume": sum(stats.get(skill, {}).get("volume", 0) for skill in members),
                "growth": sum(stats.get(skill, {}).get("growth", 0.0) for skill in members[:3])
                / min(size, 3),
            }
        )

    max_community_volume = max((item["volume"] for item in prepared), default=1) or 1

    results: list[dict[str, Any]] = []
    for item in prepared:
        members = item["members"]
        size = item["size"]
        results.append(
            {
                "id": community_key(members),
                "name": " · ".join(members[:3]) + (" 技能簇" if size > 3 else ""),
                "algorithm": algorithm,
                "skills": members,
                "size": size,
                "sample_size": item["sample_size"],
                "modularity": local_modularity(members, edge_index),
                "cohesion": cohesion_of(members, edges),
                # 需求指数按最大社区归一 真实有成员的社区不低于 1 避免前端显示为无需求
                "demand_index": max(1, int(round(item["volume"] / max_community_volume * 100))),
                "skill_growth": round(item["growth"], 4),
                "suggested_job": suggest_job_name(members),
            }
        )

    results.sort(key=lambda item: (item["modularity"], item["size"]), reverse=True)

    # 同批次不同社区可能落到同一个岗位名 用核心技能后缀区分 避免前端看成重复数据
    used_names: set[str] = set()
    for item in results:
        name = item["suggested_job"]
        if name in used_names:
            suffix = " / ".join(item["skills"][:2])
            name = f"{name} {suffix}"
            index = 2
            while name in used_names:
                name = f"{item['suggested_job']} {suffix} #{index}"
                index += 1
        item["suggested_job"] = name
        used_names.add(name)

    global_q = modularity_of(partition, edges)
    logger.info(
        f"社区发现完成 algorithm={algorithm} communities={len(results)} globalModularity={global_q}"
    )
    return results, algorithm, global_q
