# 景枢知途 PathPivot · Analysis 后端

岗位图谱分析中台，负责把爬虫侧落库的 JD 变成可证据回溯的新兴岗位。技术栈 FastAPI + SQLModel(async) + MySQL 8 + Redis 7 + Neo4j 5.26 GDS + LangChain/LangGraph，全部服务跑在本机 Docker Desktop。

## 1 能力边界

| 链路节点 | 实现 | 真实动作 |
| :--- | :--- | :--- |
| 岗位数据接入 | `app/services/ingest.py` | 跨库读取 `maindb.captured_jd`，技能归一后落 `jd_record` 与 `jd_skill` |
| Neo4j 构图 | `ingest.sync_graph` | 写 Job / Skill 节点与 REQUIRES 边，按支持度重建 CO_OCCUR 边 |
| 社区发现 | `app/services/community.py` | 优先 `gds.leiden.write`，GDS 不可用时回退内置 Louvain |
| 规则筛选 | `app/services/rule_engine.py` | 条件 DSL（field + operator + value），动作 promote / review / discard |
| Agent 研判 | `app/services/agent.py` | LangGraph 两节点（分析 + 校验），本地 Ollama qwen3:8b 结构化 JSON，失败走启发式兜底 |
| 证据链 | `app/services/pipeline.py` | 每次判断写 evidence 行，kind 覆盖 crawl / co_occurrence / community / rule / agent / trend / human |
| 人工复核 | `app/services/review.py` | 决策回写状态机，通过时在 Neo4j 补 PROMOTED_AS 边 |
| 趋势聚合 | `app/services/trend.py` | 近 8 周时间线、上升下降技能榜、领域动能、趋势信号 |

阈值口径与前端规则页一致：模块度 ≥ 0.32 才可晋升，内聚度 ≤ 0.35 直接丢弃，核心技能数 ≥ 3 且内聚度 ≥ 0.6 才 promote，样本量 ≤ 30 强制人工复核，核心技能近 30 日提及增长 ≥ 20% 转复核，置信门 0.80。

## 2 目录

```text
app/
├── api/          # auth.py analyse.py
├── core/         # config log exception security deps redis_client
├── db/           # session.py neo4j.py
├── models/       # 12 张表 SQLModel 定义
├── schemas/      # response auth analyse
├── services/     # ingest community rule_engine agent pipeline review rule_admin trend analyse seed
└── main.py
sql/              # 001_schema.sql 002_seed.sql
deploy/           # docker-compose.yml
docs/             # API.md
tests/            # conftest test_api run_pipeline
```

## 3 启动

### 3.1 中间件

```bash
docker network create pathpivot-net 2>/dev/null || true

docker run -d --name pathpivot-maindb --restart unless-stopped \
  -p 3306:3306 -e MYSQL_ROOT_PASSWORD=CHANGE_ME -e MYSQL_DATABASE=pathpivot_analysis \
  --network pathpivot-net mysql:8.4.13

docker run -d --name pathpivot-neo4j --restart unless-stopped \
  -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/CHANGE_ME \
  -e NEO4J_PLUGINS='["graph-data-science"]' \
  -e NEO4J_dbms_security_procedures_unrestricted=gds.* \
  -e NEO4J_dbms_security_procedures_allowlist=gds.* \
  --network pathpivot-net neo4j:5.26.32-ubi10

docker run -d --name pathpivot-redis --restart unless-stopped \
  -p 6380:6379 --network pathpivot-net \
  redis:7-alpine redis-server --requirepass CHANGE_ME --appendonly yes
```

爬虫侧数据表 `maindb.captured_jd` 必须已在同一 MySQL 实例里，否则 `JD_TABLE` 指向空表会直接报错。

### 3.2 应用

```bash
cd E:/PathPivot/PathPivotAnalyseSystem/AnalyseBackend
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

首次启动自动建表、写入 admin 与五条规则，检测到社区表为空时后台自动跑一次完整分析链路。

手动触发

```bash
curl -sS -X POST http://127.0.0.1:8000/api/analyse/pipeline/run \
  -H "Content-Type: application/json" -d '{"rebuild":true}'
```

### 3.3 容器编排

```bash
cd deploy
MYSQL_PASSWORD=CHANGE_ME REDIS_PASSWORD=CHANGE_ME NEO4J_PASSWORD=CHANGE_ME \
LLM_BASE_URL=http://host.docker.internal:11434/v1 LLM_MODEL=qwen3:8b LLM_API_KEY=ollama \
ALLOW_ORIGINS=http://localhost:5173 docker compose up -d
```

### 3.4 前端

```bash
cd E:/PathPivot/PathPivotAnalyseSystem
pnpm install
pnpm dev
```

打开 `http://127.0.0.1:8848`，账号 `admin / 123456`。前端 `src/api/modules/analyse.ts` 全部走真实 HTTP，`src/mock/analyseStore.ts` 已删除。

`.env.development` 的代理必须写成 `VITE_PROXY = [["/api","http://127.0.0.1:8000/api"]]`
模板 `createProxy` 会剥掉 `/api` 前缀，target 不补 `/api` 会全部 404。

### 3.5 前端卡死排障

三种"一直转圈没响应"的确定性成因，均已修复

| 现象 | 成因 | 修复点 |
| :--- | :--- | :--- |
| 全屏遮罩永不消失 | show 在请求拦截器、hide 在响应拦截器，请求被取消器 abort 或拦截器抛错时 hide 丢失，引用计数永久大于 0 | `src/api/index.ts` 改为 `dispatch` 统一派发，`try/finally` 释放；`fullScreen.ts` 实例销毁防御 + `resetFullScreenLoading` 兜底 |
| 路由不跳转 NProgress 长转 | `initDynamicRouter` 失败 `Promise.reject`，`beforeEach` 里 `await` 未捕获，`next()` 永不执行 | `src/routers/index.ts` 包 try/catch，失败清令牌回登录页；`afterEach` 清残留 loading；按钮权限失败只降级不阻断 |
| 趋势页 算法页 空白 | header 消息中心与页面请求同一 URL，`AxiosCanceler` 按 `method+url+params` 去重会把其中一个 abort | analyse 全部只读接口 `{ cancel: false, loading: false }` |

端口漂移也会表现为打不开，启动务必带 `--strictPort`

```bash
npx vite --mode development --port 8848 --strictPort
```

自检命令，应输出 0 个可见遮罩

```bash
curl -s http://127.0.0.1:8848/api/analyse/overview
```


## 4 账号与接口

账号 `admin / 123456`，令牌存 Redis，有效期 7 天，连续 5 次失败锁定 10 分钟。

接口清单与前端函数映射见 `docs/API.md`。成功码默认 `0`，前端拦截器同时放行 `0` 与 `200`，无需改后端即可被 Geeker 模板消费。

## 5 实测结果

单次全链路（596 条 JD，8 个数据源，取自上游爬虫库 `maindb.captured_jd`）

| 指标 | 值 |
| :--- | :--- |
| JD 入库 | 596 条，技能展开 2219 行 |
| 技能来源构成 | 源站标注 1921 行 / 岗位标签命中 33 行 / 正文抽取 265 行 |
| 无技能信号 JD | 86 条，按 0 技能入库不做任何补造 |
| 技能节点 | 53 个 |
| 图谱规模 | 649 节点 / 2579 关系 |
| 共现边 | 360 条，最小支持度 3 |
| 社区 | 6 个，GDS Leiden，全局模块度 0.088 |
| 规则动作 | promote 5 / discard 1 |
| Agent 研判 | 5 个候选，单次约 120 到 150 秒（qwen3:8b 本机） |
| 证据链 | 每个岗位 6 到 7 类证据，页面时间线可直接回溯 |
| 全链路耗时 | 136.3 秒（接入 7.9s 社区 1.6s 规则 0.1s Agent 121.1s 同步 1.0s 趋势 0.1s） |
| 复核任务 | 2 条，approve 后写入 human 证据与 PROMOTED_AS 边 |

### 5.1 数据保真原则

上游 `captured_jd` 有 267 条 JD 的 `skills` 列为空，233 条正文为空，333 条任职要求为空。技能抽取严格按下列口径执行，不做任何补造：

1. 源站 `skills` 非空时完全采信源站口径，不再从正文补挖，`jd_skill.origin` 记为 `source`
2. 源站为空时先匹配岗位标签，命中记 `tag`
3. 标签也无命中时才扫正文，命中记 `text`
4. 三者皆无则按 0 技能入库，宁可缺失也不虚构

社区成员表的 `volume` 与 `weight` 均为真实统计：`volume` 等于该技能在 `jd_skill` 中的 JD 提及数，`weight` 等于它在社区内的提及量占比。

`tests/test_full.py` 对此有六条硬断言：源站已标注技能的 JD 不允许出现非 `source` 行、技能数不得超过源站标注数、`jd_record.skills` 必须与 `jd_skill` 展开一致、镜像表不得存在上游已删除的 JD、社区成员提及量不得为 0 且必须与 `jd_skill` 统计一致、社区规模必须等于成员记录数。

### 5.2 上游各源数据质量

按新口径统计的抽取来源分布，`无技能` 表示源站未标注且标签正文都无命中

| 数据源 | JD | 源站标注 | 标签命中 | 正文抽取 | 无技能 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| liepin | 236 | 73 | 0 | 131 | 32 |
| zhilian | 111 | 106 | 5 | 0 | 0 |
| guopin | 82 | 62 | 1 | 6 | 13 |
| public_job | 65 | 57 | 0 | 7 | 1 |
| job51 | 48 | 0 | 0 | 12 | 36 |
| nowcoder | 37 | 31 | 3 | 2 | 1 |
| jobui | 14 | 0 | 0 | 11 | 3 |
| boss | 3 | 0 | 2 | 1 | 0 |

`job51` 的 48 条 JD 在源站 `skills`、`job_tags`、`job_desc` 三个字段全为空，仅标题可用，属于上游采集缺口；`liepin` 有 162 条未标注技能，依赖正文抽取。这两处是本项目技能覆盖率的主要短板，需要上游补齐而非分析侧补造。

## 6 自检

```bash
cd E:/PathPivot/PathPivotAnalyseSystem/AnalyseBackend
python -m compileall app
PYTHONPATH=. python -m pytest -q
PYTHONPATH=. python tests/run_pipeline.py --rebuild
```

接口冒烟

```bash
curl -sS http://127.0.0.1:8000/health
```

真实 HTTP 契约校验，逐项打印通过明细

```bash
PYTHONPATH=. python tests/e2e_contract.py
```

前端类型检查，改完 api 层必须跑

```bash
cd E:/PathPivot/PathPivotAnalyseSystem
npx vue-tsc --noEmit --skipLibCheck
```

当前基线 109 条 pytest 全通过、33 项 HTTP 契约全通过、前端类型检查 0 错误

## 7 实现约束

- 前端 js/ts 不写分号，后端 Python 4 空格、全类型注解、注释不出现句号
- 返回体固定 `code / data / message / description`
- Redis key 统一 `业务:子类型:主键`，缓存 60 秒，锁 900 秒
- 依赖全部来自 SKILL 白名单，未引入 pydantic-settings、redis.asyncio、tenacity 等禁用项
