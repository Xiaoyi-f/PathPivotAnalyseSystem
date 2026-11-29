from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["code"] == 0
    assert body["data"]["mysql"] is True
    assert body["data"]["redis"] is True
    assert body["data"]["neo4j"] is True


def test_login_wrong_password(client: TestClient) -> None:
    body = client.post("/api/login", json={"username": "admin", "password": "bad"}).json()
    assert body["code"] == 40001


def test_overview_requires_login(client: TestClient) -> None:
    body = client.get("/api/analyse/overview").json()
    assert body["code"] == 40100


def test_overview(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/overview", headers=auth).json()
    assert body["code"] == 0
    kpi = body["data"]["kpi"]
    assert kpi["graphNodes"] > 0
    assert kpi["jds"] > 0
    assert 0 <= kpi["evidenceCoverage"] <= 1
    assert len(body["data"]["chain"]) == 8


def test_graph_snapshot(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/graph", headers=auth).json()
    assert body["code"] == 0
    assert len(body["data"]["nodes"]) > 0
    types = {node["type"] for node in body["data"]["nodes"]}
    assert "skill" in types


def test_communities(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/communities?pageNum=1&pageSize=10", headers=auth).json()
    assert body["code"] == 0
    data = body["data"]
    assert data["pageNum"] == 1
    assert data["total"] == len(data["list"])


def test_emerging_and_detail(client: TestClient, auth: dict[str, str]) -> None:
    listing = client.get("/api/analyse/emerging?pageNum=1&pageSize=10", headers=auth).json()
    assert listing["code"] == 0
    rows = listing["data"]["list"]
    if not rows:
        return
    detail = client.get(f"/api/analyse/emerging/{rows[0]['id']}", headers=auth).json()
    assert detail["code"] == 0
    assert len(detail["data"]["evidence"]) >= 2


def test_rules_and_temp_rule(client: TestClient, auth: dict[str, str]) -> None:
    listing = client.get("/api/analyse/rules", headers=auth).json()
    assert listing["code"] == 0
    assert listing["data"]["total"] >= 5

    payload = {
        "name": "临时联调规则",
        "enabled": False,
        "priority": 99,
        "description": "联调用例 断言后删除",
        "conditions": [{"field": "modularity", "operator": "gte", "value": 0.9}],
        "action": "review",
    }
    created = client.post("/api/analyse/rules", json=payload, headers=auth).json()
    assert created["code"] == 0
    rule_id = created["data"]["id"]

    toggled = client.patch(f"/api/analyse/rules/{rule_id}/toggle?enabled=true", headers=auth).json()
    assert toggled["data"]["enabled"] is True

    removed = client.delete(f"/api/analyse/rules/{rule_id}", headers=auth).json()
    assert removed["code"] == 0


def test_algorithm(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/algorithm", headers=auth).json()
    assert body["code"] == 0
    assert len(body["data"]["funnel"]) == 6
    assert body["data"]["summary"]["totalRuns"] >= 1


def test_trend(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/trend", headers=auth).json()
    assert body["code"] == 0
    assert len(body["data"]["timeline"]) == 8
    assert len(body["data"]["domains"]) > 0


def test_reviews(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/reviews?pageNum=1&pageSize=10", headers=auth).json()
    assert body["code"] == 0
    assert "list" in body["data"]


# 全量 GET 巡检 防止响应模型与实际返回结构不一致
def test_all_get_endpoints(client: TestClient, auth: dict[str, str]) -> None:
    paths = [
        "/api/analyse/overview",
        "/api/analyse/graph",
        "/api/analyse/communities?pageNum=1&pageSize=5",
        "/api/analyse/emerging?pageNum=1&pageSize=5",
        "/api/analyse/reviews?pageNum=1&pageSize=5",
        "/api/analyse/rules?pageNum=1&pageSize=5",
        "/api/analyse/algorithm",
        "/api/analyse/trend",
        "/api/analyse/pipeline/last",
        "/api/user/info",
    ]
    for path in paths:
        body = client.get(path, headers=auth).json()
        assert body["code"] == 0, f"{path} 返回 {body['code']} {body['message']}"
        assert body["data"] is not None, f"{path} data 为空"


def test_pipeline_last_is_paged(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/analyse/pipeline/last", headers=auth).json()
    assert body["code"] == 0
    data = body["data"]
    assert isinstance(data["list"], list)
    assert data["total"] == len(data["list"])
    for batch in data["list"]:
        assert "id" in batch and "status" in batch
