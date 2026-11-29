import json
import sys

import httpx

from app.services.seed import ADMIN_PASSWORD, ADMIN_USERNAME

BASE = "http://127.0.0.1:8001"
TIMEOUT = 30.0

ENVELOPE_KEYS = ["code", "data", "message", "description"]

results: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    results.append((name, bool(condition), detail))


def envelope_ok(payload: dict, code: int = 0) -> bool:
    return list(payload.keys()) == ENVELOPE_KEYS and payload.get("code") == code


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=TIMEOUT)

    # 基础探活
    health = client.get("/health").json()
    check("health 返回体", envelope_ok(health))
    check("health 三依赖可用", health["data"] == {"mysql": True, "redis": True, "neo4j": True})

    index = client.get("/").json()
    check("根路径返回体", envelope_ok(index) and index["data"]["prefix"] == "/api")

    # 认证
    bad = client.post("/api/login", json={"username": ADMIN_USERNAME, "password": "wrong"}).json()
    check("错误口令 40001", envelope_ok(bad, 40001), bad.get("message", ""))

    missing = client.post("/api/login", json={"username": ADMIN_USERNAME}).json()
    check("缺失字段 40000", envelope_ok(missing, 40000), missing.get("message", ""))

    login = client.post(
        "/api/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
    ).json()
    check("登录成功", envelope_ok(login))
    token = login["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    unauth = client.get("/api/analyse/overview").json()
    check("未带令牌 40100", envelope_ok(unauth, 40100))

    info = client.get("/api/user/info", headers=headers).json()
    check(
        "用户信息字段",
        envelope_ok(info)
        and set(info["data"].keys()) == {"username", "nickname", "role", "buttons"}
        and info["data"]["buttons"]["analyseReview"] == ["decide"],
    )

    # 只读端点逐一校验
    overview = client.get("/api/analyse/overview", headers=headers).json()
    check(
        "overview 结构",
        envelope_ok(overview)
        and set(overview["data"].keys())
        == {"kpi", "chain", "emergingRecent", "health", "evidence", "schedule", "pipeline"}
        and len(overview["data"]["chain"]) == 8,
    )
    kpi = overview["data"]["kpi"]
    check(
        "KPI 数值合法",
        all(
            isinstance(kpi[key], int) and kpi[key] >= 0
            for key in (
                "graphNodes",
                "relationships",
                "jds",
                "skills",
                "communities",
                "emergingJobs",
                "pendingReviews",
                "ruleHitsToday",
            )
        )
        and 0.0 <= kpi["evidenceCoverage"] <= 1.0,
    )

    graph = client.get("/api/analyse/graph", headers=headers).json()
    node_ids = {node["id"] for node in graph["data"]["nodes"]}
    dangling = [
        edge
        for edge in graph["data"]["edges"]
        if edge["source"] not in node_ids or edge["target"] not in node_ids
    ]
    edge_types = {edge["type"] for edge in graph["data"]["edges"]}
    check("graph 无悬空边", not dangling, f"{len(dangling)} 条")
    check("graph 含 CO_OCCUR 与 REQUIRES", {"CO_OCCUR", "REQUIRES"} <= edge_types, str(sorted(edge_types)))

    communities = client.get(
        "/api/analyse/communities?pageNum=1&pageSize=5", headers=headers
    ).json()
    check(
        "communities 分页结构",
        envelope_ok(communities)
        and set(communities["data"].keys()) == {"list", "pageNum", "pageSize", "total"},
    )
    check(
        "communities 规模与成员一致",
        all(len(item["skills"]) == item["size"] for item in communities["data"]["list"]),
    )

    emerging = client.get("/api/analyse/emerging?pageNum=1&pageSize=5", headers=headers).json()
    check("emerging 列表", envelope_ok(emerging) and "list" in emerging["data"])
    if emerging["data"]["list"]:
        job_id = emerging["data"]["list"][0]["id"]
        detail = client.get(f"/api/analyse/emerging/{job_id}", headers=headers).json()
        kinds = {item["kind"] for item in detail["data"]["evidence"]}
        check(
            "证据链详情",
            envelope_ok(detail) and detail["data"]["evidenceIds"] == [
                item["id"] for item in detail["data"]["evidence"]
            ],
            f"证据类型 {sorted(kinds)}",
        )

    not_found = client.get("/api/analyse/emerging/em_missing", headers=headers).json()
    check("不存在岗位 40400", envelope_ok(not_found, 40400))

    reviews = client.get("/api/analyse/reviews?pageNum=1&pageSize=5", headers=headers).json()
    check("reviews 列表", envelope_ok(reviews) and "list" in reviews["data"])

    algorithm = client.get("/api/analyse/algorithm", headers=headers).json()
    check(
        "algorithm 漏斗六段",
        envelope_ok(algorithm) and len(algorithm["data"]["funnel"]) == 6,
    )
    check(
        "algorithm 运行记录",
        all(set(item.keys()) == {
            "id", "name", "category", "status", "startedAt", "finishedAt",
            "durationMs", "inputNodes", "outputCount", "metrics", "traceId",
        } for item in algorithm["data"]["runs"]),
    )

    trend = client.get("/api/analyse/trend", headers=headers).json()
    check(
        "trend 八周时间线",
        envelope_ok(trend) and [item["month"] for item in trend["data"]["timeline"]][-1] == "本周",
    )
    check(
        "trend 领域排序",
        [item["score"] for item in trend["data"]["domains"]]
        == sorted([item["score"] for item in trend["data"]["domains"]], reverse=True),
    )

    last = client.get("/api/analyse/pipeline/last", headers=headers).json()
    check(
        "pipeline/last 分页信封",
        envelope_ok(last)
        and set(last["data"].keys()) == {"list", "total"}
        and last["data"]["total"] == len(last["data"]["list"]),
    )

    # 参数越界
    for query, label in (
        ("pageNum=0", "pageNum 下界"),
        ("pageSize=0", "pageSize 下界"),
        ("pageSize=201", "pageSize 上界"),
    ):
        payload = client.get(f"/api/analyse/communities?{query}", headers=headers).json()
        check(f"{label} 40000", envelope_ok(payload, 40000))

    # 规则增删改查闭环 结束时自清理
    rule_name = "契约校验临时规则"
    created = client.post(
        "/api/analyse/rules",
        json={
            "name": rule_name,
            "enabled": False,
            "priority": 95,
            "description": "契约脚本创建 结束即删",
            "conditions": [{"field": "modularity", "operator": "gte", "value": "0.35"}],
            "action": "review",
        },
        headers=headers,
    ).json()
    check("规则创建", envelope_ok(created) and created["data"]["conditions"][0]["value"] == 0.35)
    rule_id = created["data"]["id"] if created.get("data") else ""

    toggled = client.patch(
        f"/api/analyse/rules/{rule_id}/toggle?enabled=true", headers=headers
    ).json()
    check("规则启停", envelope_ok(toggled) and toggled["data"]["enabled"] is True)

    invalid = client.post(
        "/api/analyse/rules", json={"name": "非法", "action": "boom"}, headers=headers
    ).json()
    check("规则动作非法 40000", envelope_ok(invalid, 40000))

    removed = client.delete(f"/api/analyse/rules/{rule_id}", headers=headers).json()
    check("规则删除", envelope_ok(removed))
    again = client.delete(f"/api/analyse/rules/{rule_id}", headers=headers).json()
    check("重复删除 40400", envelope_ok(again, 40400))

    logout = client.post("/api/login/outLogin", headers=headers).json()
    check("登出", envelope_ok(logout))
    after = client.get("/api/user/info", headers=headers).json()
    check("登出后令牌失效 40100", envelope_ok(after, 40100))

    client.close()

    passed = sum(1 for _, ok, _ in results if ok)
    failed = [(name, detail) for name, ok, detail in results if not ok]
    for name, ok, detail in results:
        print(f"{'通过' if ok else '失败'}  {name}" + (f"  [{detail}]" if detail else ""))
    print(f"\n合计 {len(results)} 项  通过 {passed}  失败 {len(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
