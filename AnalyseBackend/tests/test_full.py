import asyncio
import hashlib
import json
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from neo4j import GraphDatabase
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import (
    MYSQL_URL,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USER,
    SESSION_TTL_SECONDS,
)
from app.core.redis_client import get_redis
from app.services.seed import ADMIN_PASSWORD, ADMIN_USERNAME

# 统一返回体字段顺序固定
ENVELOPE_KEYS = ["code", "data", "message", "description"]

COMMUNITY_KEYS = {
    "id",
    "name",
    "algorithm",
    "modularity",
    "cohesion",
    "size",
    "skills",
    "suggestedJob",
    "matchedRules",
    "status",
    "confidence",
    "evidenceCount",
    "sampleSize",
    "firstSeenAt",
    "lastRunAt",
    "description",
}

EMERGING_KEYS = {
    "id",
    "title",
    "alias",
    "communityId",
    "communityName",
    "confidence",
    "status",
    "skillCore",
    "demandIndex",
    "growthRate",
    "salaryHint",
    "ruleHits",
    "agentVerdict",
    "reviewer",
    "reviewNote",
    "createdAt",
    "updatedAt",
}

EVIDENCE_KEYS = {
    "id",
    "kind",
    "title",
    "summary",
    "source",
    "sourceUrl",
    "weight",
    "at",
    "meta",
}

REVIEW_KEYS = {
    "id",
    "targetType",
    "targetId",
    "title",
    "reason",
    "priority",
    "confidence",
    "evidencePreview",
    "suggestedLabel",
    "status",
    "decision",
    "note",
    "reviewer",
    "createdAt",
    "decidedAt",
}

RULE_KEYS = {
    "id",
    "name",
    "enabled",
    "priority",
    "description",
    "conditions",
    "action",
    "hitCount",
    "updatedAt",
}

RUN_KEYS = {
    "id",
    "name",
    "category",
    "status",
    "startedAt",
    "finishedAt",
    "durationMs",
    "inputNodes",
    "outputCount",
    "metrics",
    "traceId",
}

EVIDENCE_KINDS = {"crawl", "co_occurrence", "community", "rule", "mature", "agent", "trend", "human"}
COMMUNITY_STATUS = {"candidate", "needs_review", "promoted", "rejected", "filtered"}
EMERGING_STATUS = {"draft", "needs_review", "confirmed", "rejected", "published"}
NODE_TYPES = {"job", "skill", "community", "emerging"}
EDGE_TYPES = {"CO_OCCUR", "REQUIRES", "PROMOTED_AS", "BELONGS_TO"}

# 口令取自种子常量 避免多处硬编码不一致
ADMIN_PW = ADMIN_PASSWORD


# 直连数据库做造数与清理 与应用的连接池完全隔离
def sql_exec(statements: list[tuple[str, dict]]) -> None:
    async def _go() -> None:
        engine = create_async_engine(MYSQL_URL)
        try:
            async with engine.begin() as conn:
                for statement, params in statements:
                    await conn.execute(text(statement), params)
        finally:
            await engine.dispose()

    asyncio.run(_go())


def sql_fetch(statement: str, params: dict | None = None) -> list[dict]:
    async def _go() -> list[dict]:
        engine = create_async_engine(MYSQL_URL)
        try:
            async with engine.begin() as conn:
                rows = (await conn.execute(text(statement), params or {})).mappings().all()
                return [dict(row) for row in rows]
        finally:
            await engine.dispose()

    return asyncio.run(_go())


def sql_scalar(statement: str, params: dict | None = None) -> int:
    rows = sql_fetch(statement, params)
    if not rows:
        return 0
    return int(list(rows[0].values())[0] or 0)


# 图库直连 用于校验节点与边以及清理造数
def graph_fetch(cypher: str, **params) -> list[dict]:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        with driver.session() as session:
            return [dict(record) for record in session.run(cypher, **params)]
    finally:
        driver.close()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_envelope(payload: dict, code: int = 0) -> None:
    assert list(payload.keys()) == ENVELOPE_KEYS, f"返回体字段不一致 {list(payload.keys())}"
    assert payload["code"] == code, f"期望 code={code} 实际 {payload['code']} {payload['message']}"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 造一对联调对象 社区加新兴岗位 结束时连同证据与图节点一起清除
@pytest.fixture()
def qa_objects(client: TestClient, auth: dict[str, str]):
    suffix = uuid.uuid4().hex[:10]
    job_id = f"em_qa_{suffix}"
    community_id = f"com_qa_{suffix}"
    stamp = now_text()
    created_tasks: list[str] = []

    sql_exec(
        [
            (
                "INSERT INTO skill_community "
                "(id, name, algorithm, modularity, cohesion, size, suggested_job, status, "
                "confidence, evidence_count, sample_size, skill_growth, first_seen_at, last_run_at) "
                "VALUES (:id, :name, 'QA', 0.5, 0.5, 3, :job, 'candidate', 0.5, 0, 10, 0.0, :now, :now)",
                {
                    "id": community_id,
                    "name": f"QA 联调社区 {suffix}",
                    "job": f"QA 联调岗位 {suffix}",
                    "now": stamp,
                },
            ),
            (
                "INSERT INTO emerging_job "
                "(id, title, community_id, community_name, confidence, status, demand_index, "
                "growth_rate, salary_hint, agent_verdict, reviewer, review_note, created_at, updated_at) "
                "VALUES (:id, :title, :cid, :cname, 0.45, 'needs_review', 50, 0.0, '', 'QA', '', '', :now, :now)",
                {
                    "id": job_id,
                    "title": f"QA 联调岗位 {suffix}",
                    "cid": community_id,
                    "cname": f"QA 联调社区 {suffix}",
                    "now": stamp,
                },
            ),
        ]
    )

    def make_task(target_type: str) -> str:
        task_id = f"rv_qa_{uuid.uuid4().hex[:10]}"
        created_tasks.append(task_id)
        sql_exec(
            [
                (
                    "INSERT INTO review_task "
                    "(id, target_type, target_id, title, reason, priority, confidence, "
                    "suggested_label, status, decision, note, reviewer, created_at) "
                    "VALUES (:id, :tt, :tid, :title, 'QA 造数', 'medium', 0.45, '', 'pending', '', '', '', :now)",
                    {
                        "id": task_id,
                        "tt": target_type,
                        "tid": job_id if target_type == "emerging" else community_id,
                        "title": f"QA 联调岗位 {suffix}",
                        "now": stamp,
                    },
                )
            ]
        )
        return task_id

    yield {"job_id": job_id, "community_id": community_id, "make_task": make_task}

    for task_id in created_tasks:
        sql_exec([("DELETE FROM review_task WHERE id = :id", {"id": task_id})])
    sql_exec(
        [
            ("DELETE FROM evidence WHERE target_id = :id", {"id": job_id}),
            ("DELETE FROM emerging_job WHERE id = :id", {"id": job_id}),
            ("DELETE FROM community_skill WHERE community_id = :id", {"id": community_id}),
            ("DELETE FROM skill_community WHERE id = :id", {"id": community_id}),
        ]
    )
    graph_fetch("MATCH (e:EmergingJob {emerging_id: $id}) DETACH DELETE e", id=job_id)
    graph_fetch("MATCH (c:Community {community_id: $id}) DETACH DELETE c", id=community_id)


# 规则临时对象 用例结束后按 id 删除
def drop_rule(rule_id: str) -> None:
    sql_exec(
        [
            ("DELETE FROM rule_hit WHERE rule_id = :id", {"id": rule_id}),
            ("DELETE FROM rule WHERE id = :id", {"id": rule_id}),
        ]
    )


def rule_id_of(name: str) -> str:
    return f"rule_{hashlib.md5(name.encode('utf-8')).hexdigest()[:8]}"


# ---------------------------------------------------------------- 基础与服务探活


def test_index_envelope(client: TestClient) -> None:
    payload = client.get("/").json()
    assert_envelope(payload)
    assert payload["data"]["service"] == "PathPivot Analysis API"
    assert payload["data"]["prefix"] == "/api"


def test_health_full(client: TestClient) -> None:
    payload = client.get("/health").json()
    assert_envelope(payload)
    assert set(payload["data"].keys()) == {"mysql", "redis", "neo4j"}
    assert payload["data"] == {"mysql": True, "redis": True, "neo4j": True}


# ---------------------------------------------------------------- 认证与会话


def test_login_success_detail(client: TestClient) -> None:
    response = client.post("/api/login", json={"username": "admin", "password": ADMIN_PW})
    assert response.status_code == 200
    payload = response.json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"access_token", "username", "nickname", "role"}
    assert data["username"] == "admin"
    assert data["role"] == "admin"
    assert data["nickname"]
    assert len(data["access_token"]) == 48
    assert all(char in "0123456789abcdef" for char in data["access_token"])


def test_login_accepts_md5_digest(client: TestClient) -> None:
    # 前端登录页先做一次 md5 再提交 后端要同时兼容明文与摘要两种形态
    digest = hashlib.md5(ADMIN_PW.encode("utf-8")).hexdigest()
    payload = client.post("/api/login", json={"username": "admin", "password": digest}).json()
    assert_envelope(payload)
    assert len(payload["data"]["access_token"]) == 48
    plain = client.post("/api/login", json={"username": "admin", "password": ADMIN_PW}).json()
    assert plain["code"] == 0
    wrong = hashlib.md5(b"not-the-password").hexdigest()
    assert client.post("/api/login", json={"username": "admin", "password": wrong}).json()["code"] == 40001
    # 清掉失败计数 避免影响后续登录用例
    get_redis().delete(f"login:fail:{ADMIN_USERNAME}")


def test_login_writes_session_key(client: TestClient) -> None:
    token = client.post("/api/login", json={"username": "admin", "password": ADMIN_PW}).json()[
        "data"
    ]["access_token"]
    client_redis = get_redis()
    raw = client_redis.get(f"session:token:{token}")
    assert raw is not None
    session = json.loads(raw)
    assert session["username"] == "admin"
    ttl = client_redis.ttl(f"session:token:{token}")
    assert 0 < ttl <= SESSION_TTL_SECONDS


def test_login_missing_password(client: TestClient) -> None:
    response = client.post("/api/login", json={"username": "admin"})
    assert response.status_code == 200
    payload = response.json()
    assert_envelope(payload, 40000)
    assert "参数校验失败" in payload["message"]
    assert "password" in payload["message"]
    assert payload["description"]


def test_login_empty_username(client: TestClient) -> None:
    payload = client.post("/api/login", json={"username": "", "password": "x"}).json()
    assert_envelope(payload, 40000)


def test_login_username_too_long(client: TestClient) -> None:
    payload = client.post("/api/login", json={"username": "a" * 51, "password": "x"}).json()
    assert_envelope(payload, 40000)


def test_login_wrong_password(client: TestClient) -> None:
    payload = client.post("/api/login", json={"username": "admin", "password": "wrong-pass"}).json()
    assert_envelope(payload, 40001)
    assert payload["message"] == "用户名或密码错误"
    assert payload["data"] is None
    # 失败计数会挡住后续登录 立刻用正确口令清掉
    client.post("/api/login", json={"username": "admin", "password": ADMIN_PW})


def test_login_unknown_user(client: TestClient) -> None:
    probe = f"nobody_{uuid.uuid4().hex[:8]}"
    payload = client.post("/api/login", json={"username": probe, "password": ADMIN_PW}).json()
    assert_envelope(payload, 40001)
    assert payload["message"] == "用户名或密码错误"
    get_redis().delete(f"login:fail:{probe}")


def test_login_lockout_after_five_failures(client: TestClient) -> None:
    probe = f"lock_{uuid.uuid4().hex[:8]}"
    try:
        for _ in range(5):
            payload = client.post("/api/login", json={"username": probe, "password": "bad"}).json()
            assert_envelope(payload, 40001)
            assert payload["message"] == "用户名或密码错误"
        blocked = client.post("/api/login", json={"username": probe, "password": "bad"}).json()
        assert_envelope(blocked, 40001)
        assert "连续登录失败" in blocked["message"]
        assert get_redis().ttl(f"login:fail:{probe}") > 0
        assert get_redis().ttl(f"login:fail:{probe}") <= 600
    finally:
        get_redis().delete(f"login:fail:{probe}")


def test_overview_without_token(client: TestClient) -> None:
    response = client.get("/api/analyse/overview")
    assert response.status_code == 200
    payload = response.json()
    assert_envelope(payload, 40100)
    assert "未登录" in payload["message"]


def test_overview_with_garbage_token(client: TestClient) -> None:
    payload = client.get("/api/analyse/overview", headers={"Authorization": "deadbeef"}).json()
    assert_envelope(payload, 40100)
    assert "过期" in payload["message"]


def test_token_bearer_variants(client: TestClient, token: str) -> None:
    variants = [
        {"Authorization": token},
        {"Authorization": f"Bearer {token}"},
        {"Authorization": f"bearer {token}"},
        {"Authorization": f"BEARER {token}"},
        {"Authorization": f"  Bearer   {token}  "},
    ]
    for headers in variants:
        payload = client.get("/api/user/info", headers=headers).json()
        assert_envelope(payload), f"变体失败 {headers}"


def test_token_ttl_extended(client: TestClient, token: str) -> None:
    client.get("/api/user/info", headers=bearer(token))
    ttl = get_redis().ttl(f"session:token:{token}")
    assert SESSION_TTL_SECONDS - 30 <= ttl <= SESSION_TTL_SECONDS


def test_user_info_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/user/info", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"username", "nickname", "role", "buttons"}
    assert data["buttons"] == {
        "analyseRules": ["add", "edit", "delete"],
        "analyseReview": ["decide"],
    }


def test_logout_invalidates_token(client: TestClient) -> None:
    token = client.post("/api/login", json={"username": "admin", "password": ADMIN_PW}).json()[
        "data"
    ]["access_token"]
    assert client.get("/api/user/info", headers=bearer(token)).json()["code"] == 0
    logout = client.post("/api/login/outLogin", headers=bearer(token)).json()
    assert_envelope(logout)
    assert "logoutAt" in logout["data"]
    expired = client.get("/api/user/info", headers=bearer(token)).json()
    assert_envelope(expired, 40100)
    assert get_redis().get(f"session:token:{token}") is None


def test_logout_without_token(client: TestClient) -> None:
    payload = client.post("/api/login/outLogin").json()
    assert_envelope(payload)
    assert set(payload["data"].keys()) == {"logoutAt"}


# ---------------------------------------------------------------- 统一返回体


def test_envelope_key_order(client: TestClient) -> None:
    raw = client.get("/health").text
    payload = json.loads(raw)
    assert list(payload.keys()) == ENVELOPE_KEYS
    assert payload["message"] == "ok"
    assert payload["description"] == ""


def test_business_error_uses_http_200(client: TestClient) -> None:
    response = client.get("/api/analyse/emerging/not-exist-id", headers={"Authorization": "x"})
    assert response.status_code == 200
    assert response.json()["code"] == 40100


# ---------------------------------------------------------------- 总览


def test_overview_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/overview", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"kpi", "chain", "emergingRecent", "health", "evidence", "schedule", "pipeline"}

    kpi = data["kpi"]
    assert set(kpi.keys()) == {
        "graphNodes",
        "relationships",
        "jds",
        "skills",
        "communities",
        "emergingJobs",
        "pendingReviews",
        "ruleHitsToday",
        "evidenceCoverage",
        "evidenceComplete",
        "evidenceMissing",
        "agentFallback",
        "agentSuccessRate",
    }
    for key in (
        "graphNodes",
        "relationships",
        "jds",
        "skills",
        "communities",
        "emergingJobs",
        "pendingReviews",
        "ruleHitsToday",
        "evidenceComplete",
        "agentFallback",
    ):
        assert isinstance(kpi[key], int), f"{key} 应为整数"
        assert kpi[key] >= 0
    assert isinstance(kpi["evidenceCoverage"], float)
    assert 0.0 <= kpi["evidenceCoverage"] <= 1.0
    assert isinstance(kpi["agentSuccessRate"], float)
    assert 0.0 <= kpi["agentSuccessRate"] <= 1.0
    assert isinstance(kpi["evidenceMissing"], dict)

    names = [item["name"] for item in data["chain"]]
    assert names == [
        "岗位数据接入",
        "技能抽取",
        "Neo4j 构图",
        "社区发现",
        "规则筛选",
        "Agent 研判",
        "证据链",
        "人工复核",
    ]
    for item in data["chain"]:
        assert set(item.keys()) == {"name", "desc", "status"}
        assert item["status"] in {"ok", "warn"}
        assert item["desc"]

    # 证据完整度与调度信息随总览下发
    assert set(data["evidence"].keys()) == {
        "coverage",
        "complete",
        "total",
        "required",
        "missing",
        "fallbackIds",
        "hint",
    }
    assert set(data["schedule"].keys()) == {
        "enabled",
        "intervalMinutes",
        "running",
        "kind",
        "currentStep",
        "progress",
        "runs",
        "lastRunAt",
        "lastTrigger",
        "lastElapsedMs",
        "lastError",
        "lastResult",
        "nextRunAt",
        "hint",
    }

    for item in data["emergingRecent"]:
        assert set(item.keys()) == EMERGING_KEYS
    assert len(data["emergingRecent"]) <= 5

    for item in data["health"]:
        assert set(item.keys()) == {"name", "category", "durationMs", "lastRunAt", "status"}
        assert isinstance(item["durationMs"], int)
        assert item["status"] in {"success", "partial", "failed"}

    categories = [item["category"] for item in data["health"]]
    assert len(categories) == len(set(categories))
    assert data["pipeline"]["subtitle"]


def test_overview_cache_populated(client: TestClient, auth: dict[str, str]) -> None:
    get_redis().delete("cache:analyse:overview")
    first = client.get("/api/analyse/overview", headers=auth).json()["data"]
    second = client.get("/api/analyse/overview", headers=auth).json()["data"]
    assert first == second
    ttl = get_redis().ttl("cache:analyse:overview")
    assert 0 < ttl <= 60


# ---------------------------------------------------------------- 图谱


def test_graph_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/graph", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"nodes", "edges", "kpi", "window"}

    nodes = data["nodes"]
    edges = data["edges"]
    assert nodes
    ids = [node["id"] for node in nodes]
    assert len(ids) == len(set(ids)), "节点 id 重复"

    category_of = {"job": 0, "skill": 1, "community": 2, "emerging": 3}
    counts: dict[str, int] = {}
    for node in nodes:
        assert node["type"] in NODE_TYPES
        assert node["category"] == category_of[node["type"]]
        assert node["name"]
        assert isinstance(node["value"], int)
        assert node["value"] >= 0
        assert 20 <= node["symbolSize"] <= 64
        counts[node["type"]] = counts.get(node["type"], 0) + 1
        if node["type"] in {"community", "emerging"}:
            assert 0.0 <= node["confidence"] <= 1.0
            assert node["status"] in (COMMUNITY_STATUS | EMERGING_STATUS)

    assert counts.get("skill", 0) <= 24
    assert counts.get("job", 0) <= 10
    assert counts.get("community", 0) <= 12
    assert counts.get("emerging", 0) <= 12

    id_set = set(ids)
    for edge in edges:
        assert set(edge.keys()) == {"id", "source", "target", "type", "weight"}
        assert edge["type"] in EDGE_TYPES
        assert edge["source"] in id_set, f"悬空边 source={edge['source']}"
        assert edge["target"] in id_set, f"悬空边 target={edge['target']}"
        assert 0.0 <= edge["weight"] <= 1.0

    assert data["kpi"]["nodes"] == len(nodes)
    assert data["kpi"]["edges"] == len(edges)
    assert data["kpi"]["communities"] == counts.get("community", 0)
    assert data["kpi"]["emerging"] == counts.get("emerging", 0)

    window = data["window"]
    assert window["skills"] == 24
    assert window["jobs"] == 10
    assert window["hint"]


def test_graph_edge_types_present(client: TestClient, auth: dict[str, str]) -> None:
    data = client.get("/api/analyse/graph", headers=auth).json()["data"]
    types = {edge["type"] for edge in data["edges"]}
    assert "CO_OCCUR" in types
    assert "REQUIRES" in types


# ---------------------------------------------------------------- 社区


def test_communities_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/communities?pageNum=1&pageSize=50", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"list", "pageNum", "pageSize", "total"}
    assert data["pageNum"] == 1
    assert data["pageSize"] == 50
    assert data["total"] >= len(data["list"])
    assert data["list"]

    for item in data["list"]:
        assert set(item.keys()) == COMMUNITY_KEYS
        assert 0.0 <= item["modularity"] <= 1.0
        assert 0.0 <= item["cohesion"] <= 1.0
        assert 0.0 <= item["confidence"] <= 1.0
        assert item["status"] in COMMUNITY_STATUS
        assert isinstance(item["skills"], list)
        assert len(item["skills"]) == item["size"], "社区规模与成员数不一致"
        assert isinstance(item["matchedRules"], list)
        assert item["size"] >= 0
        assert item["evidenceCount"] >= 0


def test_communities_sorted_by_modularity(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/communities?pageNum=1&pageSize=50", headers=auth).json()["data"][
        "list"
    ]
    values = [item["modularity"] for item in rows]
    assert values == sorted(values, reverse=True)


def test_communities_pagination(client: TestClient, auth: dict[str, str]) -> None:
    full = client.get("/api/analyse/communities?pageNum=1&pageSize=200", headers=auth).json()["data"]
    if full["total"] < 3:
        pytest.skip("社区数不足 3 个 跳过分页比对")
    page1 = client.get("/api/analyse/communities?pageNum=1&pageSize=2", headers=auth).json()["data"]
    page2 = client.get("/api/analyse/communities?pageNum=2&pageSize=2", headers=auth).json()["data"]
    assert page1["total"] == full["total"] == page2["total"]
    assert len(page1["list"]) == 2
    ids1 = {item["id"] for item in page1["list"]}
    ids2 = {item["id"] for item in page2["list"]}
    assert not (ids1 & ids2), "分页结果重叠"


def test_communities_keyword_filter(client: TestClient, auth: dict[str, str]) -> None:
    full = client.get("/api/analyse/communities?pageNum=1&pageSize=200", headers=auth).json()["data"]
    if not full["list"]:
        pytest.skip("无社区数据")
    keyword = full["list"][0]["name"][:2]
    filtered = client.get(
        f"/api/analyse/communities?pageNum=1&pageSize=200&community={keyword}", headers=auth
    ).json()["data"]
    assert filtered["total"] <= full["total"]
    for item in filtered["list"]:
        assert keyword in item["name"]


def test_communities_status_filter(client: TestClient, auth: dict[str, str]) -> None:
    for status in ("promoted", "candidate", "filtered"):
        data = client.get(
            f"/api/analyse/communities?pageNum=1&pageSize=200&status={status}", headers=auth
        ).json()["data"]
        for item in data["list"]:
            assert item["status"] == status


def test_community_suggested_job_unique(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/communities?pageNum=1&pageSize=200", headers=auth).json()[
        "data"
    ]["list"]
    names = [item["suggestedJob"] for item in rows if item["suggestedJob"]]
    assert len(names) == len(set(names)), f"社区岗位名重复 {names}"


def test_communities_page_num_zero(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/communities?pageNum=0", headers=auth).json()
    assert_envelope(payload, 40000)


def test_communities_page_size_overflow(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/communities?pageSize=201", headers=auth).json()
    assert_envelope(payload, 40000)


def test_communities_page_size_zero(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/communities?pageSize=0", headers=auth).json()
    assert_envelope(payload, 40000)


# ---------------------------------------------------------------- 新兴岗位


def test_emerging_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/emerging?pageNum=1&pageSize=50", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"list", "pageNum", "pageSize", "total"}
    assert data["list"]

    for item in data["list"]:
        assert set(item.keys()) == EMERGING_KEYS
        assert 0.0 <= item["confidence"] <= 1.0
        assert 0 <= item["demandIndex"] <= 100
        assert item["status"] in EMERGING_STATUS
        assert isinstance(item["alias"], list)
        assert isinstance(item["skillCore"], list)
        assert isinstance(item["ruleHits"], list)
        assert len(item["title"]) <= 128


def test_emerging_filters(client: TestClient, auth: dict[str, str]) -> None:
    full = client.get("/api/analyse/emerging?pageNum=1&pageSize=200", headers=auth).json()["data"]
    keyword = full["list"][0]["title"][:2]
    by_title = client.get(
        f"/api/analyse/emerging?pageNum=1&pageSize=200&title={keyword}", headers=auth
    ).json()["data"]
    for item in by_title["list"]:
        assert keyword in item["title"]

    for status in ("confirmed", "needs_review", "rejected", "draft"):
        data = client.get(
            f"/api/analyse/emerging?pageNum=1&pageSize=200&status={status}", headers=auth
        ).json()["data"]
        for item in data["list"]:
            assert item["status"] == status


def test_emerging_detail_schema(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/emerging?pageNum=1&pageSize=1", headers=auth).json()["data"][
        "list"
    ]
    job_id = rows[0]["id"]
    payload = client.get(f"/api/analyse/emerging/{job_id}", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == EMERGING_KEYS | {"evidence", "evidenceIds", "community"}
    assert data["id"] == job_id

    evidence = data["evidence"]
    assert evidence, "证据链为空"
    for item in evidence:
        assert set(item.keys()) == EVIDENCE_KEYS
        assert item["kind"] in EVIDENCE_KINDS
        assert item["title"]
        assert 0.0 <= item["weight"] <= 1.0
        assert isinstance(item["meta"], dict)

    times = [item["at"] for item in evidence]
    assert times == sorted(times), "证据未按时间升序"
    assert data["evidenceIds"] == [item["id"] for item in evidence]

    assert set(data["community"].keys()) == COMMUNITY_KEYS
    assert data["community"]["skills"] == []


def test_emerging_detail_not_found(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/emerging/em_does_not_exist", headers=auth).json()
    assert_envelope(payload, 40400)
    assert payload["message"] == "新兴岗位不存在"


def test_emerging_evidence_kinds_coverage(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/emerging?pageNum=1&pageSize=50", headers=auth).json()["data"][
        "list"
    ]
    target = next((item for item in rows if item["status"] in ("confirmed", "published")), rows[0])
    detail = client.get(f"/api/analyse/emerging/{target['id']}", headers=auth).json()["data"]
    kinds = {item["kind"] for item in detail["evidence"]}
    for expected in ("crawl", "co_occurrence", "community", "rule", "agent"):
        assert expected in kinds, f"证据链缺少 {expected} 类型"


# ---------------------------------------------------------------- 人工复核


def test_reviews_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/reviews?pageNum=1&pageSize=50", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"list", "pageNum", "pageSize", "total"}
    for item in data["list"]:
        assert set(item.keys()) == REVIEW_KEYS
        assert item["targetType"] in {"emerging", "community"}
        assert item["status"] in {"pending", "done"}
        assert isinstance(item["evidencePreview"], list)
        assert 0.0 <= item["confidence"] <= 1.0


def test_reviews_status_filter(client: TestClient, auth: dict[str, str]) -> None:
    for status in ("pending", "done"):
        data = client.get(
            f"/api/analyse/reviews?pageNum=1&pageSize=200&status={status}", headers=auth
        ).json()["data"]
        for item in data["list"]:
            assert item["status"] == status


def test_reviews_sorted_by_created_desc(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/reviews?pageNum=1&pageSize=50", headers=auth).json()["data"][
        "list"
    ]
    stamps = [item["createdAt"] for item in rows]
    assert stamps == sorted(stamps, reverse=True)


def test_decide_task_not_found(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.post(
        "/api/analyse/reviews/rv_not_exist/decide", json={"decision": "defer"}, headers=auth
    ).json()
    assert_envelope(payload, 40400)
    assert payload["message"] == "复核任务不存在"


def test_decide_invalid_decision(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.post(
        "/api/analyse/reviews/whatever/decide", json={"decision": "approve_all"}, headers=auth
    ).json()
    assert_envelope(payload, 40000)
    assert "decision" in payload["message"]


def test_decide_approve_full_chain(
    client: TestClient, auth: dict[str, str], qa_objects: dict
) -> None:
    task_id = qa_objects["make_task"]("emerging")
    job_id = qa_objects["job_id"]
    payload = client.post(
        f"/api/analyse/reviews/{task_id}/decide",
        json={"decision": "approve", "note": "联调确认成岗"},
        headers=auth,
    ).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {
        "id",
        "targetType",
        "targetId",
        "decision",
        "status",
        "reviewer",
        "decidedAt",
    }
    assert data["status"] == "confirmed"
    assert data["decision"] == "approve"
    assert data["reviewer"]

    detail = client.get(f"/api/analyse/emerging/{job_id}", headers=auth).json()["data"]
    assert detail["status"] == "confirmed"
    assert detail["reviewNote"] == "联调确认成岗"
    human = [item for item in detail["evidence"] if item["kind"] == "human"]
    assert len(human) == 1
    assert human[0]["meta"]["decision"] == "approve"
    assert human[0]["meta"]["reviewer"] == data["reviewer"]

    edge = graph_fetch(
        "MATCH (c:Community)-[r:PROMOTED_AS]->(e:EmergingJob {emerging_id: $id}) "
        "RETURN c.community_id AS community_id, r.weight AS weight",
        id=job_id,
    )
    assert edge, "审批通过后未写入 PROMOTED_AS 边"
    assert edge[0]["community_id"] == qa_objects["community_id"]


def test_decide_reject(client: TestClient, auth: dict[str, str], qa_objects: dict) -> None:
    task_id = qa_objects["make_task"]("emerging")
    job_id = qa_objects["job_id"]
    payload = client.post(
        f"/api/analyse/reviews/{task_id}/decide",
        json={"decision": "reject", "note": "证据不足"},
        headers=auth,
    ).json()
    assert_envelope(payload)
    assert payload["data"]["status"] == "rejected"
    detail = client.get(f"/api/analyse/emerging/{job_id}", headers=auth).json()["data"]
    assert detail["status"] == "rejected"
    node = graph_fetch(
        "MATCH (e:EmergingJob {emerging_id: $id}) RETURN e.status AS status", id=job_id
    )
    assert node and node[0]["status"] == "rejected", "驳回结论未同步到图库"
    assert not graph_fetch(
        "MATCH (c:Community {community_id: $id})-[r:PROMOTED_AS]->() RETURN r",
        id=qa_objects["community_id"],
    ), "驳回不应产生晋升边"


def test_decide_redefine_renames(client: TestClient, auth: dict[str, str], qa_objects: dict) -> None:
    task_id = qa_objects["make_task"]("emerging")
    job_id = qa_objects["job_id"]
    new_title = f"联调重定义岗位 {uuid.uuid4().hex[:6]}"
    payload = client.post(
        f"/api/analyse/reviews/{task_id}/decide",
        json={"decision": "redefine", "note": "名称需要调整", "new_title": new_title},
        headers=auth,
    ).json()
    assert_envelope(payload)
    assert payload["data"]["status"] == "needs_review"
    detail = client.get(f"/api/analyse/emerging/{job_id}", headers=auth).json()["data"]
    assert detail["title"] == new_title


def test_decide_defer(client: TestClient, auth: dict[str, str], qa_objects: dict) -> None:
    task_id = qa_objects["make_task"]("emerging")
    job_id = qa_objects["job_id"]
    payload = client.post(
        f"/api/analyse/reviews/{task_id}/decide",
        json={"decision": "defer"},
        headers=auth,
    ).json()
    assert_envelope(payload)
    assert payload["data"]["status"] == "draft"
    detail = client.get(f"/api/analyse/emerging/{job_id}", headers=auth).json()["data"]
    assert detail["status"] == "draft"


def test_decide_twice_rejected(client: TestClient, auth: dict[str, str], qa_objects: dict) -> None:
    task_id = qa_objects["make_task"]("emerging")
    first = client.post(
        f"/api/analyse/reviews/{task_id}/decide", json={"decision": "defer"}, headers=auth
    ).json()
    assert_envelope(first)
    second = client.post(
        f"/api/analyse/reviews/{task_id}/decide", json={"decision": "approve"}, headers=auth
    ).json()
    assert_envelope(second, 40001)
    assert second["message"] == "该复核任务已处理"


def test_decide_community_target(client: TestClient, auth: dict[str, str], qa_objects: dict) -> None:
    task_id = qa_objects["make_task"]("community")
    community_id = qa_objects["community_id"]
    payload = client.post(
        f"/api/analyse/reviews/{task_id}/decide",
        json={"decision": "approve", "note": "社区可晋升"},
        headers=auth,
    ).json()
    assert_envelope(payload)
    assert payload["data"]["targetType"] == "community"
    assert payload["data"]["status"] == "promoted"

    rows = client.get(
        f"/api/analyse/communities?pageNum=1&pageSize=200&community=QA", headers=auth
    ).json()["data"]["list"]
    target = next((item for item in rows if item["id"] == community_id), None)
    assert target is not None
    assert target["status"] == "promoted"


def test_decide_clears_cache(
    client: TestClient, auth: dict[str, str], qa_objects: dict
) -> None:
    client.get("/api/analyse/overview", headers=auth)
    client.get("/api/analyse/trend", headers=auth)
    assert get_redis().exists("cache:analyse:overview")
    assert get_redis().exists("cache:analyse:trend")

    task_id = qa_objects["make_task"]("emerging")
    client.post(
        f"/api/analyse/reviews/{task_id}/decide", json={"decision": "defer"}, headers=auth
    )
    assert not get_redis().exists("cache:analyse:overview")
    assert not get_redis().exists("cache:analyse:trend")


# ---------------------------------------------------------------- 规则


def test_rules_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/rules", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"list", "pageNum", "pageSize", "total"}
    assert data["total"] == len(data["list"])
    assert data["total"] >= 5
    priorities = []
    for item in data["list"]:
        assert set(item.keys()) == RULE_KEYS
        assert item["action"] in {"promote", "review", "discard"}
        assert 1 <= item["priority"] <= 100
        assert isinstance(item["conditions"], list)
        assert item["hitCount"] >= 0
        priorities.append(item["priority"])
    assert priorities == sorted(priorities)


def test_rules_query_filters(client: TestClient, auth: dict[str, str]) -> None:
    full = client.get("/api/analyse/rules?pageNum=1&pageSize=200", headers=auth).json()["data"]
    assert full["total"] == len(full["list"])
    keyword = full["list"][0]["name"][:2]
    hit = client.get(f"/api/analyse/rules?pageNum=1&pageSize=200&name={keyword}", headers=auth).json()["data"]
    assert hit["total"] >= 1
    assert all(keyword in item["name"] for item in hit["list"])

    enabled = client.get("/api/analyse/rules?pageNum=1&pageSize=200&enabled=true", headers=auth).json()["data"]
    assert all(item["enabled"] is True for item in enabled["list"])
    assert enabled["total"] <= full["total"]

    page = client.get("/api/analyse/rules?pageNum=1&pageSize=2", headers=auth).json()["data"]
    assert len(page["list"]) <= 2
    assert page["pageNum"] == 1 and page["pageSize"] == 2


def test_communities_algorithm_filter(client: TestClient, auth: dict[str, str]) -> None:
    full = client.get("/api/analyse/communities?pageNum=1&pageSize=200", headers=auth).json()["data"]
    algorithms = {item["algorithm"] for item in full["list"]}
    assert algorithms
    target = sorted(algorithms)[0]
    hit = client.get(
        f"/api/analyse/communities?pageNum=1&pageSize=200&algorithm={target}", headers=auth
    ).json()["data"]
    assert hit["total"] >= 1
    assert all(item["algorithm"] == target for item in hit["list"])


def test_reviews_target_and_priority_filter(client: TestClient, auth: dict[str, str]) -> None:
    # 造一条独立复核任务 避免依赖 pipeline 状态（正常链路可能已把复核清空）
    rid = f"rv_filter_{uuid.uuid4().hex[:10]}"
    target, priority = "community", "high"
    try:
        sql_exec(
            [
                (
                    "INSERT INTO review_task (id, target_type, target_id, title, reason, priority, "
                    "confidence, evidence_preview, suggested_label, status, decision, note, reviewer, "
                    "created_at) VALUES (:id, :tt, :tid, :title, :reason, :priority, 0.4, '[]', :sl, "
                    "'pending', '', '', '', NOW())",
                    {
                        "id": rid,
                        "tt": target,
                        "tid": f"cm_{uuid.uuid4().hex[:10]}",
                        "title": "过滤用例复核",
                        "reason": "联调造数 断言后删除",
                        "priority": priority,
                        "sl": "过滤用例",
                    },
                )
            ]
        )
        full = client.get("/api/analyse/reviews?pageNum=1&pageSize=200", headers=auth).json()["data"]
        assert full["total"] >= 1
        hit = client.get(
            f"/api/analyse/reviews?pageNum=1&pageSize=200&targetType={target}&priority={priority}",
            headers=auth,
        ).json()["data"]
        assert hit["total"] >= 1
        assert all(item["targetType"] == target and item["priority"] == priority for item in hit["list"])
    finally:
        sql_exec([("DELETE FROM review_task WHERE id = :id", {"id": rid})])


def test_rules_seed_content(client: TestClient, auth: dict[str, str]) -> None:
    data = client.get("/api/analyse/rules", headers=auth).json()["data"]
    names = {item["name"] for item in data["list"]}
    assert len(names) >= 5
    for item in data["list"]:
        for condition in item["conditions"]:
            assert set(condition.keys()) == {"field", "operator", "value"}
            assert condition["field"]
            assert condition["operator"]


def test_rule_create_and_coerce(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调数值化规则 {uuid.uuid4().hex[:6]}"
    expected_id = rule_id_of(name)
    try:
        payload = client.post(
            "/api/analyse/rules",
            json={
                "name": name,
                "enabled": True,
                "priority": 77,
                "description": "联调用例 断言后删除",
                "conditions": [
                    {"field": "modularity", "operator": "gte", "value": "0.55"},
                    {"field": "core_skill_count", "operator": "gte", "value": 3},
                    {"field": "suggested_job", "operator": "contains", "value": "后端"},
                ],
                "action": "promote",
            },
            headers=auth,
        ).json()
        assert_envelope(payload)
        data = payload["data"]
        assert data["id"] == expected_id
        assert data["name"] == name
        assert data["priority"] == 77
        assert data["action"] == "promote"
        values = [item["value"] for item in data["conditions"]]
        assert values[0] == 0.55
        assert isinstance(values[0], float)
        assert values[1] == 3
        assert values[2] == "后端"
    finally:
        drop_rule(expected_id)


def test_rule_non_numeric_value_kept(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调字符串规则 {uuid.uuid4().hex[:6]}"
    expected_id = rule_id_of(name)
    try:
        data = client.post(
            "/api/analyse/rules",
            json={
                "name": name,
                "conditions": [{"field": "suggested_job", "operator": "contains", "value": "数据分析师"}],
                "action": "review",
            },
            headers=auth,
        ).json()["data"]
        assert data["conditions"][0]["value"] == "数据分析师"
    finally:
        drop_rule(expected_id)


def test_rule_update_same_name_keeps_id(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调更新规则 {uuid.uuid4().hex[:6]}"
    expected_id = rule_id_of(name)
    try:
        first = client.post(
            "/api/analyse/rules",
            json={"name": name, "priority": 60, "action": "review"},
            headers=auth,
        ).json()["data"]
        before = client.get("/api/analyse/rules", headers=auth).json()["data"]["total"]
        second = client.post(
            "/api/analyse/rules",
            json={"name": name, "priority": 61, "action": "discard"},
            headers=auth,
        ).json()["data"]
        after = client.get("/api/analyse/rules", headers=auth).json()["data"]["total"]
        assert first["id"] == second["id"] == expected_id
        assert second["priority"] == 61
        assert second["action"] == "discard"
        assert before == after, "同名保存不应新增记录"
    finally:
        drop_rule(expected_id)


def test_rule_update_by_explicit_id(client: TestClient, auth: dict[str, str]) -> None:
    custom_id = f"rule_qa_{uuid.uuid4().hex[:8]}"
    try:
        created = client.post(
            "/api/analyse/rules",
            json={"id": custom_id, "name": "联调自定义编号规则", "action": "review"},
            headers=auth,
        ).json()["data"]
        assert created["id"] == custom_id
        updated = client.post(
            "/api/analyse/rules",
            json={"id": custom_id, "name": "联调自定义编号规则", "action": "promote"},
            headers=auth,
        ).json()["data"]
        assert updated["action"] == "promote"
    finally:
        drop_rule(custom_id)


def test_rule_invalid_action(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.post(
        "/api/analyse/rules",
        json={"name": "非法动作规则", "action": "delete_all"},
        headers=auth,
    ).json()
    assert_envelope(payload, 40000)
    assert "action" in payload["message"]


def test_rule_name_required(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.post("/api/analyse/rules", json={"name": ""}, headers=auth).json()
    assert_envelope(payload, 40000)


def test_rule_priority_bounds(client: TestClient, auth: dict[str, str]) -> None:
    low = client.post(
        "/api/analyse/rules", json={"name": "越界规则", "priority": 0}, headers=auth
    ).json()
    assert_envelope(low, 40000)
    high = client.post(
        "/api/analyse/rules", json={"name": "越界规则", "priority": 101}, headers=auth
    ).json()
    assert_envelope(high, 40000)


def test_rule_toggle_and_delete(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调启停规则 {uuid.uuid4().hex[:6]}"
    rule_id = rule_id_of(name)
    try:
        client.post(
            "/api/analyse/rules",
            json={"name": name, "enabled": True, "action": "review"},
            headers=auth,
        )
        flipped = client.patch(f"/api/analyse/rules/{rule_id}/toggle", headers=auth).json()
        assert_envelope(flipped)
        assert flipped["data"]["enabled"] is False

        explicit = client.patch(
            f"/api/analyse/rules/{rule_id}/toggle?enabled=true", headers=auth
        ).json()
        assert explicit["data"]["enabled"] is True

        removed = client.delete(f"/api/analyse/rules/{rule_id}", headers=auth).json()
        assert_envelope(removed)
        assert removed["data"]["id"] == rule_id

        missing = client.delete(f"/api/analyse/rules/{rule_id}", headers=auth).json()
        assert_envelope(missing, 40400)
        assert missing["message"] == "规则不存在"
    finally:
        drop_rule(rule_id)


def test_rule_toggle_not_found(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.patch("/api/analyse/rules/rule_missing/toggle", headers=auth).json()
    assert_envelope(payload, 40400)


def test_rule_delete_cascades_hits(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调命中级联规则 {uuid.uuid4().hex[:6]}"
    rule_id = rule_id_of(name)
    try:
        client.post(
            "/api/analyse/rules",
            json={"name": name, "enabled": False, "action": "review"},
            headers=auth,
        )
        sql_exec(
            [
                (
                    "INSERT INTO rule_hit (rule_id, rule_name, target_type, target_id, hit_at) "
                    "VALUES (:rid, :rname, 'community', 'com_qa', :now)",
                    {"rid": rule_id, "rname": name, "now": now_text()},
                )
            ]
        )
        assert sql_scalar("SELECT COUNT(*) FROM rule_hit WHERE rule_id = :rid", {"rid": rule_id}) == 1
        client.delete(f"/api/analyse/rules/{rule_id}", headers=auth)
        assert sql_scalar("SELECT COUNT(*) FROM rule_hit WHERE rule_id = :rid", {"rid": rule_id}) == 0
    finally:
        drop_rule(rule_id)


def test_rule_save_is_persisted(client: TestClient, auth: dict[str, str]) -> None:
    name = f"联调持久化规则 {uuid.uuid4().hex[:6]}"
    rule_id = rule_id_of(name)
    try:
        client.post(
            "/api/analyse/rules",
            json={"name": name, "priority": 88, "action": "discard", "description": "落库校验"},
            headers=auth,
        )
        rows = sql_fetch(
            "SELECT name, priority, action, description, hit_count FROM rule WHERE id = :id",
            {"id": rule_id},
        )
        assert len(rows) == 1
        assert rows[0]["name"] == name
        assert rows[0]["priority"] == 88
        assert rows[0]["action"] == "discard"
        assert rows[0]["description"] == "落库校验"
        assert rows[0]["hit_count"] == 0
    finally:
        drop_rule(rule_id)


# ---------------------------------------------------------------- 算法分析


def test_algorithm_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/algorithm", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"summary", "hotDirections", "funnel", "runs"}

    summary = data["summary"]
    assert set(summary.keys()) == {
        "totalRuns",
        "successRate",
        "avgDurationMs",
        "communitiesFound",
        "jobsPromoted",
        "reviewQueued",
    }
    assert summary["totalRuns"] >= 1
    assert 0.0 <= summary["successRate"] <= 1.0
    assert summary["avgDurationMs"] >= 0
    assert summary["communitiesFound"] >= 0
    assert summary["jobsPromoted"] >= 0
    assert summary["reviewQueued"] >= 0

    for item in data["hotDirections"]:
        assert set(item.keys()) == {"name", "score", "growth", "communities", "jobs", "skills"}
        assert 0 <= item["score"] <= 100
        assert isinstance(item["skills"], list)
        assert item["communities"] == 1
    assert len(data["hotDirections"]) <= 6

    funnel = data["funnel"]
    assert [item["name"] for item in funnel] == [
        "原始社区",
        "噪声过滤",
        "规则命中",
        "Agent 研判",
        "待人工复核",
        "确认成岗",
    ]
    for item in funnel:
        assert set(item.keys()) == {"name", "value"}
        assert isinstance(item["value"], int)
        assert item["value"] >= 0

    values = [item["value"] for item in funnel]
    assert values[0] >= values[1] >= values[2], "漏斗前三段应单调不增"

    assert len(data["runs"]) <= 10
    for run in data["runs"]:
        assert set(run.keys()) == RUN_KEYS
        assert run["category"] in {"graph", "community", "rule", "mature", "agent", "evidence", "trend"}
        assert run["status"] in {"success", "partial", "failed"}
        assert run["durationMs"] >= 0
        assert run["traceId"]


def test_algorithm_runs_sorted_desc(client: TestClient, auth: dict[str, str]) -> None:
    runs = client.get("/api/analyse/algorithm", headers=auth).json()["data"]["runs"]
    stamps = [item["startedAt"] for item in runs]
    assert stamps == sorted(stamps, reverse=True)


# ---------------------------------------------------------------- 趋势


def test_trend_schema_detail(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/trend", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {
        "horizon",
        "window",
        "timeline",
        "domains",
        "risingSkills",
        "fadingSkills",
        "signals",
    }
    assert data["horizon"] == "近 8 周"

    window = data["window"]
    assert set(window.keys()) == {
        "mode",
        "latestDay",
        "baseDays",
        "latestSamples",
        "baseSamples",
        "risingGate",
        "hint",
    }
    assert window["mode"] == "day"

    timeline = data["timeline"]
    assert len(timeline) == 8
    labels = [item["month"] for item in timeline]
    assert labels == ["W-7", "W-6", "W-5", "W-4", "W-3", "W-2", "W-1", "本周"]
    for item in timeline:
        assert set(item.keys()) == {"month", "emerging", "confirmed", "communities"}
        for key in ("emerging", "confirmed", "communities"):
            assert isinstance(item[key], int)
            assert item[key] >= 0

    domains = data["domains"]
    assert len(domains) == 8
    for item in domains:
        assert set(item.keys()) == {"domain", "score", "jobs"}
        assert 0 <= item["score"] <= 100
        assert item["jobs"] >= 0
    scores = [item["score"] for item in domains]
    assert scores == sorted(scores, reverse=True)

    assert len(data["risingSkills"]) <= 8
    for item in data["risingSkills"]:
        assert set(item.keys()) == {"name", "delta", "volume", "recent", "base", "lost"}
        assert item["delta"] > 0
        assert item["volume"] >= 2

    assert len(data["fadingSkills"]) <= 6
    for item in data["fadingSkills"]:
        assert set(item.keys()) == {"name", "delta", "volume", "recent", "base", "lost"}
        assert item["delta"] < 0

    for item in data["signals"]:
        assert set(item.keys()) == {"id", "title", "level", "at", "detail"}
        assert item["level"] in {"hot", "info", "warn"}
        assert item["id"].startswith("sig_")


def test_trend_cache(client: TestClient, auth: dict[str, str]) -> None:
    get_redis().delete("cache:analyse:trend")
    first = client.get("/api/analyse/trend", headers=auth).json()["data"]
    second = client.get("/api/analyse/trend", headers=auth).json()["data"]
    assert first == second
    assert 0 < get_redis().ttl("cache:analyse:trend") <= 60


def test_trend_signals_persisted(client: TestClient, auth: dict[str, str]) -> None:
    # 先用当前数据刷新一次信号落库 保证 live 信号与 trend_signal 表一致
    # 线上由分析链路每轮结束时调用 refresh_signals 完成 这里测的是落库结果一致性
    # 独立引擎跑 避免与应用事件循环争抢连接
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
    from app.services import trend as trend_service

    async def _refresh() -> None:
        engine = create_async_engine(MYSQL_URL)
        try:
            factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
            async with factory() as session:
                data = await trend_service.build_trend(session)
                await trend_service.refresh_signals(session, data["signals"])
        finally:
            await engine.dispose()

    asyncio.run(_refresh())

    signals = client.get("/api/analyse/trend", headers=auth).json()["data"]["signals"]
    rows = sql_fetch("SELECT id, title, level FROM trend_signal ORDER BY id")
    stored = {row["id"] for row in rows}
    assert len(stored) == len(rows), "趋势信号存在重复主键"
    for item in signals:
        assert item["id"] in stored, f"信号 {item['id']} 未落库"


# ---------------------------------------------------------------- 分析链路


def test_pipeline_last_schema(client: TestClient, auth: dict[str, str]) -> None:
    payload = client.get("/api/analyse/pipeline/last", headers=auth).json()
    assert_envelope(payload)
    data = payload["data"]
    assert set(data.keys()) == {"list", "total"}
    assert data["total"] == len(data["list"])
    assert 0 <= data["total"] <= 3
    for item in data["list"]:
        assert set(item.keys()) == RUN_KEYS
        assert item["metrics"] is not None
    stamps = [item["startedAt"] for item in data["list"]]
    assert stamps == sorted(stamps, reverse=True)


def test_pipeline_last_matches_algorithm(client: TestClient, auth: dict[str, str]) -> None:
    last = client.get("/api/analyse/pipeline/last", headers=auth).json()["data"]["list"]
    runs = client.get("/api/analyse/algorithm", headers=auth).json()["data"]["runs"]
    assert [item["id"] for item in last] == [item["id"] for item in runs[:3]]


def test_pipeline_run_requires_login(client: TestClient) -> None:
    payload = client.post("/api/analyse/pipeline/run", json={"rebuild": False}).json()
    assert_envelope(payload, 40100)


def test_pipeline_lock_blocks_concurrent_run(client: TestClient, auth: dict[str, str]) -> None:
    client_redis = get_redis()
    lock_key = "lock:pipeline:analyse"
    if client_redis.exists(lock_key):
        pytest.skip("已有分析任务在跑 跳过锁校验")
    client_redis.set(lock_key, "qa-holder", ex=60)
    try:
        payload = client.post(
            "/api/analyse/pipeline/run", json={"rebuild": False}, headers=auth
        ).json()
        assert_envelope(payload, 40009)
        assert "正在执行" in payload["message"]
    finally:
        client_redis.delete(lock_key)


# ---------------------------------------------------------------- 数据落库一致性


def test_jd_skill_rows_match_source(client: TestClient, auth: dict[str, str]) -> None:
    source = sql_scalar("SELECT COUNT(*) FROM maindb.captured_jd")
    mirror = sql_scalar("SELECT COUNT(*) FROM jd_record")
    assert source > 0
    assert mirror == source, f"源库 {source} 条 镜像 {mirror} 条 不一致"
    skill_rows = sql_scalar("SELECT COUNT(*) FROM jd_skill")
    assert skill_rows >= mirror


def test_overview_kpi_matches_database(client: TestClient, auth: dict[str, str]) -> None:
    get_redis().delete("cache:analyse:overview")
    kpi = client.get("/api/analyse/overview", headers=auth).json()["data"]["kpi"]

    assert kpi["jds"] == sql_scalar("SELECT COUNT(*) FROM jd_record")
    assert kpi["skills"] == sql_scalar("SELECT COUNT(DISTINCT skill) FROM jd_skill")
    assert kpi["communities"] == sql_scalar(
        "SELECT COUNT(*) FROM skill_community WHERE status <> 'filtered'"
    )
    assert kpi["emergingJobs"] == sql_scalar(
        "SELECT COUNT(*) FROM emerging_job WHERE status <> 'rejected'"
    )
    assert kpi["pendingReviews"] == sql_scalar(
        "SELECT COUNT(*) FROM review_task WHERE status = 'pending'"
    )


def test_no_orphan_evidence(client: TestClient, auth: dict[str, str]) -> None:
    orphans = sql_scalar(
        "SELECT COUNT(*) FROM evidence e LEFT JOIN emerging_job j ON e.target_id = j.id "
        "WHERE e.target_type = 'emerging' AND j.id IS NULL"
    )
    assert orphans == 0, f"存在 {orphans} 条孤儿证据"


def test_no_dangling_community_reference(client: TestClient, auth: dict[str, str]) -> None:
    dangling = sql_scalar(
        "SELECT COUNT(*) FROM emerging_job e LEFT JOIN skill_community c "
        "ON e.community_id = c.id WHERE c.id IS NULL AND e.community_id <> ''"
    )
    assert dangling == 0, f"存在 {dangling} 个悬挂社区引用"
    members = sql_scalar(
        "SELECT COUNT(*) FROM community_skill s LEFT JOIN skill_community c "
        "ON s.community_id = c.id WHERE c.id IS NULL"
    )
    assert members == 0


def test_status_machine_values(client: TestClient, auth: dict[str, str]) -> None:
    emerging = {row["status"] for row in sql_fetch("SELECT DISTINCT status FROM emerging_job")}
    assert emerging <= EMERGING_STATUS
    community = {row["status"] for row in sql_fetch("SELECT DISTINCT status FROM skill_community")}
    assert community <= COMMUNITY_STATUS
    review = {row["status"] for row in sql_fetch("SELECT DISTINCT status FROM review_task")}
    assert review <= {"pending", "done"}


def test_score_ranges_in_database(client: TestClient, auth: dict[str, str]) -> None:
    for table, column in (
        ("emerging_job", "confidence"),
        ("skill_community", "confidence"),
        ("skill_community", "modularity"),
        ("skill_community", "cohesion"),
    ):
        bad = sql_scalar(
            f"SELECT COUNT(*) FROM {table} WHERE {column} < 0 OR {column} > 1"
        )
        assert bad == 0, f"{table}.{column} 有 {bad} 条越界"


def test_graph_counts_match_api(client: TestClient, auth: dict[str, str]) -> None:
    get_redis().delete("cache:analyse:overview")
    kpi = client.get("/api/analyse/overview", headers=auth).json()["data"]["kpi"]
    rows = graph_fetch(
        "MATCH (n) WITH count(n) AS nodes CALL { MATCH ()-[r]->() RETURN count(r) AS rels } "
        "RETURN nodes, rels"
    )
    assert kpi["graphNodes"] == int(rows[0]["nodes"])
    assert kpi["relationships"] == int(rows[0]["rels"])


def test_graph_labels_match_tables(client: TestClient, auth: dict[str, str]) -> None:
    labels = {
        row["label"]: int(row["c"])
        for row in graph_fetch(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS c"
        )
    }
    assert labels.get("Skill", 0) == sql_scalar("SELECT COUNT(DISTINCT skill) FROM jd_skill")
    assert labels.get("Job", 0) == sql_scalar("SELECT COUNT(*) FROM jd_record")
    assert labels.get("Community", 0) == sql_scalar("SELECT COUNT(*) FROM skill_community")
    assert labels.get("EmergingJob", 0) == sql_scalar("SELECT COUNT(*) FROM emerging_job")


def test_graph_requires_weight_normalized(client: TestClient, auth: dict[str, str]) -> None:
    bad = graph_fetch(
        "MATCH ()-[r:REQUIRES]->() WHERE r.weight < 0 OR r.weight > 1 RETURN count(r) AS c"
    )
    assert int(bad[0]["c"]) == 0
    bad_co = graph_fetch(
        "MATCH ()-[r:CO_OCCUR]->() WHERE r.weight < 0 OR r.weight > 1 RETURN count(r) AS c"
    )
    assert int(bad_co[0]["c"]) == 0


def test_evidence_coverage_consistent(client: TestClient, auth: dict[str, str]) -> None:
    get_redis().delete("cache:analyse:overview")
    kpi = client.get("/api/analyse/overview", headers=auth).json()["data"]["kpi"]
    covered = sql_scalar(
        "SELECT COUNT(DISTINCT target_id) FROM evidence WHERE target_type = 'emerging'"
    )
    total = sql_scalar("SELECT COUNT(*) FROM emerging_job")
    expected = round(covered / total, 4) if total else 0.0
    assert kpi["evidenceCoverage"] == expected


# ---------------------------------------------------------------- 上游数据保真


def test_mirror_has_no_extra_rows(client: TestClient, auth: dict[str, str]) -> None:
    extra = sql_scalar(
        "SELECT COUNT(*) FROM jd_record r LEFT JOIN maindb.captured_jd u ON u.id = r.id "
        "WHERE u.id IS NULL"
    )
    assert extra == 0, f"镜像表有 {extra} 条上游不存在的 JD"
    missing = sql_scalar(
        "SELECT COUNT(*) FROM maindb.captured_jd u LEFT JOIN jd_record r ON r.id = u.id "
        "WHERE r.id IS NULL"
    )
    assert missing == 0, f"上游有 {missing} 条 JD 未同步"


def test_skills_never_fabricated(client: TestClient, auth: dict[str, str]) -> None:
    # 源站已标注技能的 JD 只能采信源站口径 不允许再从正文补挖
    mixed = sql_scalar(
        "SELECT COUNT(*) FROM jd_skill s JOIN maindb.captured_jd u ON u.id = s.jd_id "
        "WHERE JSON_LENGTH(u.skills) > 0 AND s.origin <> 'source'"
    )
    assert mixed == 0, f"{mixed} 条源站已标注技能的 JD 混入了抽取技能"


def test_skill_origin_matches_source(client: TestClient, auth: dict[str, str]) -> None:
    wrong = sql_scalar(
        "SELECT COUNT(*) FROM jd_skill s JOIN maindb.captured_jd u ON u.id = s.jd_id "
        "WHERE JSON_LENGTH(u.skills) = 0 AND s.origin = 'source'"
    )
    assert wrong == 0, f"{wrong} 条源站无技能的 JD 被错误标记为源站技能"


def test_skill_count_never_exceeds_source(client: TestClient, auth: dict[str, str]) -> None:
    exceeded = sql_scalar(
        "SELECT COUNT(*) FROM ("
        " SELECT u.id, JSON_LENGTH(u.skills) AS up, COUNT(*) AS mine"
        " FROM maindb.captured_jd u JOIN jd_skill s ON s.jd_id = u.id"
        " WHERE JSON_LENGTH(u.skills) > 0"
        " GROUP BY u.id, up HAVING mine > up"
        ") t"
    )
    assert exceeded == 0, f"{exceeded} 条 JD 的技能数超过源站标注"


def test_skill_origin_domain(client: TestClient, auth: dict[str, str]) -> None:
    rows = sql_fetch("SELECT origin, COUNT(*) AS c FROM jd_skill GROUP BY origin")
    origins = {str(row["origin"]): int(row["c"]) for row in rows}
    assert set(origins) <= {"source", "tag", "text"}
    assert origins, "技能表为空"
    orphan = sql_scalar(
        "SELECT COUNT(*) FROM jd_skill s LEFT JOIN maindb.captured_jd u ON u.id = s.jd_id "
        "WHERE u.id IS NULL"
    )
    assert orphan == 0, "存在上游已删除的 JD 技能行"


def test_jd_record_skills_match_expansion(client: TestClient, auth: dict[str, str]) -> None:
    mismatch = sql_scalar(
        "SELECT COUNT(*) FROM jd_record r "
        "JOIN (SELECT jd_id, COUNT(*) AS c FROM jd_skill GROUP BY jd_id) s ON s.jd_id = r.id "
        "WHERE JSON_LENGTH(r.skills) <> s.c"
    )
    assert mismatch == 0, f"{mismatch} 条 JD 的技能副本与展开行不一致"


def test_community_size_matches_members(client: TestClient, auth: dict[str, str]) -> None:
    bad = sql_scalar(
        "SELECT COUNT(*) FROM skill_community c "
        "LEFT JOIN (SELECT community_id, COUNT(*) AS n FROM community_skill GROUP BY community_id) m "
        "ON m.community_id = c.id WHERE c.size <> COALESCE(m.n, 0)"
    )
    assert bad == 0, f"{bad} 个社区规模与成员记录不一致"


def test_community_member_volume_real(client: TestClient, auth: dict[str, str]) -> None:
    # 成员技能的提及量必须来自真实统计 不允许留空占位
    zero = sql_scalar("SELECT COUNT(*) FROM community_skill WHERE volume <= 0")
    assert zero == 0, f"{zero} 条社区成员记录提及量为 0"
    bad_weight = sql_scalar("SELECT COUNT(*) FROM community_skill WHERE weight <= 0 OR weight > 1")
    assert bad_weight == 0, f"{bad_weight} 条成员权重越界"
    mismatch = sql_scalar(
        "SELECT COUNT(*) FROM community_skill s "
        "JOIN (SELECT skill, COUNT(*) AS c FROM jd_skill GROUP BY skill) d ON d.skill = s.skill_name "
        "WHERE s.volume <> d.c"
    )
    assert mismatch == 0, f"{mismatch} 条成员提及量与 jd_skill 统计不一致"


def test_emerging_demand_index_positive(client: TestClient, auth: dict[str, str]) -> None:
    rows = client.get("/api/analyse/emerging?pageNum=1&pageSize=200", headers=auth).json()["data"][
        "list"
    ]
    assert rows
    for item in rows:
        assert 1 <= item["demandIndex"] <= 100, f"{item['title']} 需求指数 {item['demandIndex']}"


def test_rule_hit_count_matches_details(client: TestClient, auth: dict[str, str]) -> None:
    rows = sql_fetch(
        "SELECT r.id, r.hit_count, COALESCE(h.c, 0) AS actual FROM rule r "
        "LEFT JOIN (SELECT rule_id, COUNT(*) AS c FROM rule_hit GROUP BY rule_id) h "
        "ON h.rule_id = r.id"
    )
    for row in rows:
        assert int(row["hit_count"]) == int(row["actual"]), (
            f"规则 {row['id']} 计数 {row['hit_count']} 与明细 {row['actual']} 不一致"
        )


def test_community_graph_nodes_match_status(client: TestClient, auth: dict[str, str]) -> None:
    rows = graph_fetch("MATCH (c:Community) RETURN c.community_id AS id, c.status AS status")
    graph_status = {str(row["id"]): str(row["status"]) for row in rows}
    db_rows = sql_fetch("SELECT id, status FROM skill_community")
    assert len(graph_status) == len(db_rows), "图库社区节点数与关系库不一致"
    for row in db_rows:
        assert graph_status.get(str(row["id"])) == str(row["status"]), (
            f"社区 {row['id']} 状态图库与库内不一致"
        )
