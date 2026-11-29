# PathPivot Analysis

PathPivot 大项目中的 **分析系统与数据大屏** 前端。面向岗位图谱、技能社区发现、新兴岗位识别与证据链追溯，提供分析总览、图谱可视化大屏、算法批跑观察与人工复核工作台。

当前前端基于 **Vue 3 + TypeScript + Vite 6 + Pinia + Element Plus + ECharts**。开发阶段使用本地 Mock，可独立调试 UI；后续分析能力由 **FastAPI + Neo4j + 爬虫数据接入 + langchain/langgraph（Agent）** 等后端承接。

## 在大项目中的位置

```text
爬虫 / 岗位数据接入  →  清洗与技能抽取  →  Neo4j 构图
                                              ↓
                         PathPivot Analysis（本仓库）
                         · 社区发现（Neo4j GDS）
                         · 规则筛选 / Agent 研判
                         · 新兴岗位 + 证据链
                         · 人工复核 / 方向趋势
                         · 岗位图谱可视化大屏
```

本仓库负责 **分析结果呈现、图谱大屏与人机协同复核**，不包含爬虫任务调度与原始库运维控制台。

## 功能模块

| 模块 | 说明 |
| --- | --- |
| 分析总览 | KPI、分析链路健康度、近期新兴岗位与算法状态 |
| 岗位图谱大屏 | 全屏力导向图谱：岗位 / 技能 / 社区 / 新兴岗位关系可视化 |
| 社区发现 | 基于 Neo4j GDS 发现尚未成型的技能社区，展示规则命中与状态 |
| 算法分析 | 突出岗位方向、规则筛选漏斗、近期批跑记录 |
| 新兴岗位 | 卡片化展示候选岗位；详情页提供可追溯证据链时间线 |
| 人工复核 | 对不确定社区 / 岗位进行确认、驳回、重定义或暂缓 |
| 方向趋势 | 岗位发现节奏、领域动能、上升 / 衰退技能与趋势信号 |
| 筛选规则 | 自定义「社区 → 新岗位」筛选规则（条件、动作、启停） |

## 技术栈

- Vue 3（`<script setup>`）+ TypeScript
- Vite 6（多环境构建）
- Pinia
- Element Plus + ProTable 等业务组件
- ECharts（含 Graph 力导向图谱、漏斗、趋势图）
- 动态路由与菜单权限（本地 Mock 菜单）
- ESLint / Prettier / Stylelint + Husky / lint-staged / commitlint

## 快速开始

**环境要求：** Node.js 18+，推荐 [pnpm](https://pnpm.io/)。

```bash
# 安装依赖
pnpm install

# 本地开发（默认 http://localhost:8848）
pnpm dev

# 类型检查
pnpm type:check

# 构建
pnpm build:dev    # 开发环境
pnpm build:test   # 测试环境
pnpm build:pro    # 生产环境

# 代码规范
pnpm lint:eslint
pnpm lint:prettier
pnpm lint:stylelint
```

应用标题与端口见根目录 `.env`（`VITE_GLOB_APP_TITLE = Analysis`，`VITE_PORT = 8848`）。

默认登录账号与本地 Mock 菜单见 `src/assets/json/` 与登录页提示。分析接口当前走 `src/mock/analyseStore.ts`，后续可在 `src/api/modules/analyse.ts` 切换为真实 FastAPI。

## 目录结构

```text
PathPivotAnalyseSystem
├─ build                   # Vite 构建相关配置
├─ public                  # 静态资源
├─ src
│  ├─ api                  # 接口类型与 analyse 模块封装
│  ├─ assets               # 静态资源、菜单 Mock 等
│  ├─ components           # 通用组件（ProTable、ECharts 等）
│  ├─ config               # 全局配置
│  ├─ layouts              # 布局与顶栏 / 菜单
│  ├─ mock                 # 分析域本地 Mock（analyseStore）
│  ├─ routers              # 路由
│  ├─ stores               # Pinia
│  ├─ styles               # 全局样式与主题
│  └─ views
│     ├─ home              # 分析总览
│     ├─ analyse
│     │  ├─ graphScreen    # 岗位图谱大屏
│     │  ├─ community      # 社区发现
│     │  ├─ algorithm      # 算法分析
│     │  ├─ emerging       # 新兴岗位 / 证据链
│     │  ├─ review         # 人工复核
│     │  ├─ trend          # 方向趋势
│     │  └─ rules          # 筛选规则
│     └─ login             # 登录
├─ .env*                   # 多环境变量
├─ package.json
├─ tsconfig.json
└─ vite.config.ts
```

## 浏览器支持

本地开发推荐使用最新版 Chrome。生产环境支持现代浏览器（ES Module），不支持 IE。

## License

MIT
