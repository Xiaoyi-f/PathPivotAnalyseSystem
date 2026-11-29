# PathPivot Analysis API 对接文档

## 1 统一约定

| 项 | 值 |
| :--- | :--- |
| 基础路径 | `http://127.0.0.1:8000/api` |
| 认证头 | `Authorization: <access_token>` 或 `Authorization: Bearer <access_token>` |
| 返回体 | `{ code, data, message, description }` |
| 成功码 | `0`（可通过 `API_SUCCESS_CODE` 改为 `200` 对接 Geeker 前端） |
| 分页体 | `{ list, pageNum, pageSize, total }` |
| 错误码 | `40000` 参数错误 `40001` 业务校验失败 `40100` 未登录 `40400` 数据不存在 `50000` 系统异常 |

前端 Axios 拦截器若要沿用 Geeker 模板，只改一行判断即可

```ts
const body = response.data as BaseResponse<unknown>
if (body.code === 0 || body.code === 200) {
  return body.data as never
}
```

## 2 认证

| 方法 | 路径 | 入参 | 返回 |
| :--- | :--- | :--- | :--- |
| POST | `/api/login` | `{ "username": "admin", "password": "123456" }` | `{ access_token, username, nickname, role }` |
| GET | `/api/user/info` | 请求头令牌 | `{ username, nickname, role, buttons }` |
| POST | `/api/login/outLogin` | 请求头令牌 | `{ logoutAt }` |

口令以 MD5 比对，连续 5 次失败锁定 10 分钟，令牌存 Redis 有效期 7 天

## 3 分析中台接口

| 方法 | 路径 | 说明 | 关键参数 |
| :--- | :--- | :--- | :--- |
| GET | `/api/analyse/overview` | 分析总览 KPI 链路 近期岗位 算法健康度 | 无 |
| GET | `/api/analyse/graph` | 图谱快照 节点与关系 | 无 |
| GET | `/api/analyse/communities` | 社区列表 | `pageNum` `pageSize` `community` `status` `algorithm` |
| GET | `/api/analyse/emerging` | 新兴岗位列表 | `pageNum` `pageSize` `title` `status` |
| GET | `/api/analyse/emerging/{id}` | 证据链详情 | 路径参数 |
| GET | `/api/analyse/reviews` | 人工复核队列 | `pageNum` `pageSize` `status=pending/done` `targetType` `priority` |
| POST | `/api/analyse/reviews/{id}/decide` | 提交复核结论 | `{ decision, note, new_title }` |
| GET | `/api/analyse/rules` | 规则列表 | `pageNum` `pageSize` `name` `enabled` |
| POST | `/api/analyse/rules` | 新建或更新规则 | `{ id?, name, enabled, priority, description, conditions[], action }` |
| DELETE | `/api/analyse/rules/{id}` | 删除规则 | 路径参数 |
| PATCH | `/api/analyse/rules/{id}/toggle` | 启停规则 | `enabled=true/false` |
| GET | `/api/analyse/algorithm` | 算法分析 汇总 漏斗 运行记录 | 无 |
| GET | `/api/analyse/trend` | 方向趋势 时间线 技能榜 领域动能 | 无 |
| POST | `/api/analyse/pipeline/run` | 触发全链路分析 | `{ "rebuild": false }` |
| GET | `/api/analyse/pipeline/last` | 最近三次算法运行 返回 `{ list, total }` | 无 |

`decision` 取值 `approve` 确认晋升 `reject` 驳回 `redefine` 重新定义 `defer` 暂缓

状态机

- 新兴岗位 `draft` → `needs_review` → `confirmed` / `rejected` → `published`
- 技能社区 `candidate` / `needs_review` / `promoted` / `rejected` / `filtered`

## 4 前端对接

前端 `src/api/modules/analyse.ts` 已全部改为真实 HTTP 调用，`src/mock/analyseStore.ts` 已删除，页面不再有任何内存造数

| 前端函数 | 真实接口 | 适配说明 |
| :--- | :--- | :--- |
| `getAnalyseOverviewApi` | `GET /analyse/overview` | `chain` → `pipeline`；`emergingRecent.updatedAt` → `at`；`health.lastRunAt` → `lastRun` |
| `getGraphSnapshotApi` | `GET /analyse/graph` + `/analyse/overview` + `/analyse/algorithm` | 节点与边取快照；总量取总览 KPI；`hotSkills` 由技能节点 `growth/volume` 派生；`risingJobs` 由新兴岗位节点派生；`algoRuns` 取算法运行记录 |
| `getCommunityListApi` | `GET /analyse/communities` | 前端参数 `name` → 后端 `community`，其余同名 |
| `getEmergingListApi` | `GET /analyse/emerging` | 补齐 `evidence` `evidenceIds` 空数组占位 |
| `getEmergingDetailApi` | `GET /analyse/emerging/{id}` | 原样透出 `evidence[]` |
| `getReviewListApi` | `GET /analyse/reviews` | `targetType` `priority` 同名直传 |
| `decideReviewApi` | `POST /analyse/reviews/{id}/decide` | 前端 `redefinedTitle` → 后端 `new_title` |
| `getRuleListApi` | `GET /analyse/rules` | 分页与 `name` `enabled` 服务端过滤 |
| `saveRuleApi` | `POST /analyse/rules` | 带 `id` 为更新 不带为新增 |
| `toggleRuleApi` | `PATCH /analyse/rules/{id}/toggle` | `enabled` 走 query |
| `deleteRuleApi` | `DELETE /analyse/rules/{id}` | 已删除再删返回 40400 |
| `getAlgorithmOverviewApi` | `GET /analyse/algorithm` | `funnel` → `ruleFunnel`；`runs` → `recentRuns` |
| `getTrendOverviewApi` | `GET /analyse/trend` | `domains` → `domainMomentum` |
| `loginApi` | `POST /login` | 登录页提交的是 md5 口令 后端同时兼容明文与摘要 |
| `getAuthButtonListApi` | `GET /user/info` | 取 `buttons` 作为按钮权限 |
| `getAuthMenuListApi` | 前端静态菜单 | 路由配置不落库 |

三项环境约定

1. `VITE_API_URL = /api`，开发环境由 `VITE_PROXY` 代理到 `http://127.0.0.1:8000/api`
   模板 `createProxy` 会剥掉 `/api` 前缀，所以 target 必须补回 `/api`
2. 模板 axios 认为成功码是 200，后端是 0，拦截器同时放行 `0` 与 `200`
   错误文案统一读 `msg` / `message` / `description`；登录失效率同时识别 `401` 与 `40100`
3. 令牌同时写入 `x-access-token` 与 `Authorization: Bearer`

## 5 字段说明

`overview.kpi`

| 字段 | 含义 | 来源 |
| :--- | :--- | :--- |
| graphNodes | 图谱节点总数 | Neo4j count |
| relationships | 关系总数 | Neo4j count |
| jds | 入库 JD 条数 | jd_record |
| skills | 技能节点数 | jd_skill distinct |
| communities | 有效社区数（排除 filtered） | skill_community |
| emergingJobs | 新兴岗位数 | emerging_job |
| pendingReviews | 待复核数 | review_task |
| ruleHitsToday | 今日规则命中数 | rule_hit |
| evidenceCoverage | 证据覆盖率 0 到 1 | evidence 覆盖岗位占比 |

`communities.list[]`

| 字段 | 说明 |
| :--- | :--- |
| modularity | 局部模块度 内部权重占内外权重之和 |
| cohesion | 内聚度 社区内部连边数占完全图比例 |
| size | 成员技能数 |
| sampleSize | 覆盖 JD 样本数 |
| matchedRules | 命中规则名数组 |
| status | candidate / needs_review / promoted / rejected / filtered |

`emerging.detail.evidence[]`

| kind | 中文 | 来源 |
| :--- | :--- | :--- |
| crawl | 岗位样本 | maindb.captured_jd → jd_record |
| co_occurrence | 技能共现 | Neo4j CO_OCCUR |
| community | 社区发现 | Neo4j GDS leiden |
| rule | 规则筛选 | rule engine |
| agent | Agent 研判 | langchain/langgraph |
| trend | 趋势信号 | jd_skill 窗口统计 |
| human | 人工复核 | review_task |

技能来源口径，`jd_skill.origin` 三态可查

| origin | 含义 | 触发条件 |
| :--- | :--- | :--- |
| source | 招聘方在源站标注的技能 | `captured_jd.skills` 非空，完全采信不再补挖 |
| tag | 岗位标签命中标准技能词 | 源站 skills 为空但 job_tags 命中 |
| text | 正文抽取 | 源站 skills 与标签都无命中，兜底扫描标题与正文 |

三者皆无命中时该 JD 按 0 技能入库，不做任何补造。因此 `skills` 指标反映的是真实标注与可回溯抽取的并集，不含虚构项。

## 6 curl 示例

```bash
TOKEN=$(curl -sS -X POST http://127.0.0.1:8000/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"123456"}' | python -c "import sys,json;print(json.load(sys.stdin)['data']['access_token'])")

curl -sS http://127.0.0.1:8000/api/analyse/overview -H "Authorization: $TOKEN"

curl -sS "http://127.0.0.1:8000/api/analyse/emerging?pageNum=1&pageSize=10" -H "Authorization: $TOKEN"

curl -sS -X POST http://127.0.0.1:8000/api/analyse/reviews/rv_xxx/decide \
  -H "Authorization: $TOKEN" -H "Content-Type: application/json" \
  -d '{"decision":"approve","note":"证据链完整 确认发布"}'

curl -sS -X POST http://127.0.0.1:8000/api/analyse/pipeline/run \
  -H "Authorization: $TOKEN" -H "Content-Type: application/json" \
  -d '{"rebuild":false}'
```
