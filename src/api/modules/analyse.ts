import http from "@/api"
import { ResPage, ResultData } from "@/api/interface"
import {
  AnalyseAlgorithm,
  AnalyseCommunity,
  AnalyseDashboard,
  AnalyseEmerging,
  AnalyseGraph,
  AnalyseReview,
  AnalyseRule,
  AnalyseSchedule,
  AnalyseTrend
} from "@/api/interface/analyse"

/**
 * 全部接口直连 FastAPI 分析后端
 * 后端返回体为 code data message description 且部分字段命名与前端类型不一致
 * 这里统一做一层适配 视图层不改字段
 */

/** 与后端节点 category 0-3 一一对应 */
const NODE_CATEGORIES = [
  { name: "岗位", color: "#3B82F6" },
  { name: "技能", color: "#00C2B8" },
  { name: "技能社区", color: "#F59E0B" },
  { name: "新兴岗位", color: "#EC4899" }
]

/** 包装后端原始返回 保留 code / msg 让模板拦截器逻辑不受影响 */
const ok = <T>(raw: any, data: T): ResultData<T> => ({ code: raw?.code, msg: raw?.message ?? "ok", ...raw, data })

interface GraphRaw {
  nodes: (AnalyseGraph.Node & { growth?: number })[]
  edges: AnalyseGraph.Edge[]
  kpi: { nodes: number; edges: number; communities: number; emerging: number }
  window: { skills: number; jobs: number; hint: string }
}

interface OverviewRaw {
  kpi: Record<string, number>
  chain: { name: string; desc: string; status: string }[]
  emergingRecent: any[]
  health: { name: string; category: string; durationMs: number; lastRunAt: string; status: string }[]
  evidence?: AnalyseDashboard.Overview["evidence"]
  schedule?: AnalyseSchedule.Info
  pipeline: { subtitle: string }
}

interface AlgorithmRaw {
  summary: AnalyseAlgorithm.Overview["summary"]
  hotDirections: AnalyseAlgorithm.HotDirection[]
  funnel: { name: string; value: number }[]
  runs: AnalyseAlgorithm.RunItem[]
}

interface TrendRaw {
  horizon: string
  window?: AnalyseTrend.Window
  timeline: AnalyseTrend.Overview["timeline"]
  domains: { domain: string; score: number; jobs: number }[]
  risingSkills: AnalyseTrend.Overview["risingSkills"]
  fadingSkills: AnalyseTrend.Overview["fadingSkills"]
  signals: AnalyseTrend.Overview["signals"]
}

/** 列表返回不带证据明细 这里补齐成前端类型 */
const normalizeEmerging = (raw: any): AnalyseEmerging.Item => ({
  id: String(raw?.id ?? ""),
  title: String(raw?.title ?? ""),
  alias: raw?.alias ?? [],
  communityId: String(raw?.communityId ?? ""),
  communityName: String(raw?.communityName ?? ""),
  confidence: Number(raw?.confidence ?? 0),
  status: raw?.status ?? "draft",
  skillCore: raw?.skillCore ?? [],
  demandIndex: Number(raw?.demandIndex ?? 0),
  growthRate: Number(raw?.growthRate ?? 0),
  salaryHint: raw?.salaryHint ?? undefined,
  evidenceIds: raw?.evidenceIds ?? [],
  evidence: raw?.evidence ?? [],
  ruleHits: raw?.ruleHits ?? [],
  agentVerdict: raw?.agentVerdict ?? undefined,
  reviewer: raw?.reviewer ?? undefined,
  reviewNote: raw?.reviewNote ?? undefined,
  createdAt: String(raw?.createdAt ?? ""),
  updatedAt: String(raw?.updatedAt ?? "")
})

/** 分析总览 链路 / 近期新兴岗位 / 算法健康度 */
export const getAnalyseOverviewApi = async () => {
  const res = await http.get<OverviewRaw>("/analyse/overview", undefined, { cancel: false, loading: false })
  const raw = res.data
  const kpi = raw.kpi ?? {}
  const overview: AnalyseDashboard.Overview = {
    kpi: {
      graphNodes: Number(kpi.graphNodes ?? 0),
      relationships: Number(kpi.relationships ?? 0),
      jds: Number(kpi.jds ?? 0),
      skills: Number(kpi.skills ?? 0),
      communities: Number(kpi.communities ?? 0),
      emergingJobs: Number(kpi.emergingJobs ?? 0),
      pendingReviews: Number(kpi.pendingReviews ?? 0),
      ruleHitsToday: Number(kpi.ruleHitsToday ?? 0),
      evidenceCoverage: Number(kpi.evidenceCoverage ?? 0),
      evidenceComplete: Number(kpi.evidenceComplete ?? 0),
      agentFallback: Number(kpi.agentFallback ?? 0),
      agentSuccessRate: Number(kpi.agentSuccessRate ?? 0)
    },
    pipeline: (raw.chain ?? []).map((node, index) => ({
      key: `${index}-${node.name}`,
      label: String(node.name ?? ""),
      value: String(node.desc ?? ""),
      status: (node.status === "error" ? "error" : node.status === "warn" ? "warn" : "ok") as "ok" | "warn" | "error"
    })),
    recentEmerging: (raw.emergingRecent ?? []).map((item: any) => ({
      id: String(item.id ?? ""),
      title: String(item.title ?? ""),
      confidence: Number(item.confidence ?? 0),
      status: String(item.status ?? ""),
      at: String(item.updatedAt ?? item.createdAt ?? "")
    })),
    algoHealth: (raw.health ?? []).map(item => ({
      name: String(item.name ?? ""),
      lastRun: String(item.lastRunAt ?? ""),
      durationMs: Number(item.durationMs ?? 0),
      ok: item.status === "success"
    })),
    evidence: {
      coverage: Number(raw.evidence?.coverage ?? kpi.evidenceCoverage ?? 0),
      complete: Number(raw.evidence?.complete ?? kpi.evidenceComplete ?? 0),
      total: Number(raw.evidence?.total ?? kpi.emergingJobs ?? 0),
      required: raw.evidence?.required ?? [],
      missing: raw.evidence?.missing ?? {},
      fallbackIds: raw.evidence?.fallbackIds ?? [],
      hint: String(raw.evidence?.hint ?? "")
    },
    schedule: {
      enabled: Boolean(raw.schedule?.enabled),
      intervalMinutes: Number(raw.schedule?.intervalMinutes ?? 0),
      running: Boolean(raw.schedule?.running),
      kind: String(raw.schedule?.kind ?? ""),
      currentStep: String(raw.schedule?.currentStep ?? ""),
      progress: Number(raw.schedule?.progress ?? 0),
      runs: Number(raw.schedule?.runs ?? 0),
      lastRunAt: String(raw.schedule?.lastRunAt ?? ""),
      lastTrigger: String(raw.schedule?.lastTrigger ?? ""),
      lastElapsedMs: Number(raw.schedule?.lastElapsedMs ?? 0),
      lastError: String(raw.schedule?.lastError ?? ""),
      lastResult: raw.schedule?.lastResult ?? null,
      nextRunAt: String(raw.schedule?.nextRunAt ?? ""),
      hint: String(raw.schedule?.hint ?? "")
    }
  }
  return ok(res, overview)
}

/** 图谱大屏快照 节点与边取窗口数据 总量与算法批跑取总览与算法接口 */
export const getGraphSnapshotApi = async () => {
  const [graphRes, overviewRes, algorithmRes] = await Promise.all([
    http.get<GraphRaw>("/analyse/graph", undefined, { cancel: false, loading: false }),
    http.get<OverviewRaw>("/analyse/overview", undefined, { cancel: false, loading: false }),
    http.get<AlgorithmRaw>("/analyse/algorithm", undefined, { cancel: false, loading: false })
  ])
  const raw = graphRes.data
  const kpi = overviewRes.data?.kpi ?? {}
  const runs = algorithmRes.data?.runs ?? []

  const communityName = new Map<string, string>()
  for (const node of raw.nodes ?? []) {
    if (node.type === "community") communityName.set(node.id, node.name)
  }

  const skillNodes = (raw.nodes ?? []).filter(node => node.type === "skill") as (AnalyseGraph.Node & { growth?: number })[]
  const hotSkills = [...skillNodes]
    .sort((a, b) => Number(b.growth ?? 0) - Number(a.growth ?? 0) || Number(b.value ?? 0) - Number(a.value ?? 0))
    .slice(0, 8)
    .map(node => ({
      name: node.name,
      growth: Number(node.growth ?? 0),
      mention: Number(node.value ?? 0)
    }))

  const risingJobs = (raw.nodes ?? [])
    .filter(node => node.type === "emerging")
    .sort((a, b) => Number(b.value ?? 0) - Number(a.value ?? 0))
    .slice(0, 8)
    .map(node => ({
      name: node.name,
      score: Number(node.value ?? 0),
      community: communityName.get(String(node.communityId ?? "")) ?? "未归属社区"
    }))

  const snapshot: AnalyseGraph.Snapshot = {
    title: "PathPivot 岗位图谱作战大屏",
    updatedAt: String(runs[0]?.startedAt ?? ""),
    nodeCount: Number(kpi.graphNodes ?? raw.kpi?.nodes ?? 0),
    edgeCount: Number(kpi.relationships ?? raw.kpi?.edges ?? 0),
    communityCount: Number(kpi.communities ?? raw.kpi?.communities ?? 0),
    emergingCount: Number(kpi.emergingJobs ?? raw.kpi?.emerging ?? 0),
    categories: NODE_CATEGORIES,
    nodes: raw.nodes ?? [],
    edges: raw.edges ?? [],
    hotSkills,
    risingJobs,
    algoRuns: runs.slice(0, 6).map(run => ({
      name: run.name,
      status: run.status,
      costMs: Number(run.durationMs ?? 0),
      at: String(run.startedAt ?? "")
    }))
  }
  return ok(graphRes, snapshot)
}

/** 社区发现列表 前端筛选项 name 需要映射到后端 community */
export const getCommunityListApi = (params: AnalyseCommunity.ReqParams) =>
  http.get<ResPage<AnalyseCommunity.Item>>(
    "/analyse/communities",
    {
      pageNum: params.pageNum ?? 1,
      pageSize: params.pageSize ?? 20,
      community: params.name || undefined,
      status: params.status || undefined,
      algorithm: params.algorithm || undefined
    },
    { cancel: false, loading: false }
  )

/** 社区证据详情 复核时对照原始判断依据 */
export const getCommunityDetailApi = (id: string) =>
  http.get<AnalyseCommunity.Detail>(`/analyse/communities/${encodeURIComponent(id)}`, undefined, {
    cancel: false,
    loading: false
  })

/** 新兴岗位列表 */
export const getEmergingListApi = async (params: AnalyseEmerging.ReqParams) => {  const res = await http.get<ResPage<AnalyseEmerging.Item>>(
    "/analyse/emerging",
    {
      pageNum: params.pageNum ?? 1,
      pageSize: params.pageSize ?? 20,
      title: params.title || undefined,
      status: params.status || undefined
    },
    { cancel: false, loading: false }
  )
  const page = res.data
  return ok(res, { ...page, list: (page?.list ?? []).map(normalizeEmerging) })
}

/** 新兴岗位详情 含完整证据链 */
export const getEmergingDetailApi = async (id: string) => {
  const res = await http.get<AnalyseEmerging.Item>(`/analyse/emerging/${encodeURIComponent(id)}`, undefined, {
    cancel: false,
    loading: false
  })
  return ok(res, normalizeEmerging(res.data))
}

/** 人工复核队列 */
export const getReviewListApi = (params: AnalyseReview.ReqParams) =>
  http.get<ResPage<AnalyseReview.Item>>(
    "/analyse/reviews",
    {
      pageNum: params.pageNum ?? 1,
      pageSize: params.pageSize ?? 20,
      status: params.status || undefined,
      targetType: params.targetType || undefined,
      priority: params.priority || undefined
    },
    { cancel: false, loading: false }
  )

/** 提交复核结论 redefinedTitle 对应后端 new_title */
export const decideReviewApi = (payload: AnalyseReview.DecidePayload) =>
  http.post<Record<string, any>>(
    `/analyse/reviews/${encodeURIComponent(payload.id)}/decide`,
    {
      decision: payload.decision,
      note: payload.note ?? "",
      new_title: payload.redefinedTitle ? payload.redefinedTitle : null
    },
    { cancel: false }
  )

/** 规则字段字典 前端条件编辑器按此渲染字段与运算符 */
export const getRuleFieldCatalogApi = () =>
  http.get<AnalyseRule.FieldCatalog>("/analyse/rules/fields", undefined, { cancel: false, loading: false })

/** 规则列表 */
export const getRuleListApi = (params: AnalyseRule.ReqParams) =>
  http.get<ResPage<AnalyseRule.Item>>(
    "/analyse/rules",
    {
      pageNum: params.pageNum ?? 1,
      pageSize: params.pageSize ?? 100,
      name: params.name || undefined,
      enabled: typeof params.enabled === "boolean" ? params.enabled : undefined
    },
    { cancel: false, loading: false }
  )

/** 规则新增或更新 带 id 走同接口覆盖 */
export const saveRuleApi = (params: Partial<AnalyseRule.Item> & { name: string }) =>
  http.post<AnalyseRule.Item>(
    "/analyse/rules",
    {
      id: params.id ?? null,
      name: params.name,
      enabled: params.enabled ?? true,
      priority: params.priority ?? 50,
      description: params.description ?? "",
      action: params.action ?? "review",
      conditions: params.conditions ?? []
    },
    { cancel: false }
  )

/** 规则启停 */
export const toggleRuleApi = (id: string, enabled: boolean) =>
  http.patch<{ id: string; enabled: boolean }>(`/analyse/rules/${encodeURIComponent(id)}/toggle`, undefined, {
    params: { enabled },
    cancel: false
  })

/** 规则删除 */
export const deleteRuleApi = (id: string) =>
  http.delete<{ id: string }>(`/analyse/rules/${encodeURIComponent(id)}`, undefined, { cancel: false })

/** 方向趋势 domains 映射为 domainMomentum */
export const getTrendOverviewApi = async () => {
  const res = await http.get<TrendRaw>("/analyse/trend", undefined, { cancel: false, loading: false })
  const raw = res.data
  const overview: AnalyseTrend.Overview = {
    horizon: String(raw?.horizon ?? ""),
    window: raw?.window,
    risingSkills: raw?.risingSkills ?? [],
    fadingSkills: raw?.fadingSkills ?? [],
    domainMomentum: (raw?.domains ?? []).map(item => ({
      domain: String(item.domain ?? ""),
      score: Number(item.score ?? 0),
      jobs: Number(item.jobs ?? 0)
    })),
    timeline: raw?.timeline ?? [],
    signals: raw?.signals ?? []
  }
  return ok(res, overview)
}

/** 算法总览 funnel 映射为 ruleFunnel runs 映射为 recentRuns */
export const getAlgorithmOverviewApi = async () => {
  const res = await http.get<AlgorithmRaw>("/analyse/algorithm", undefined, { cancel: false, loading: false })
  const raw = res.data
  const overview: AnalyseAlgorithm.Overview = {
    summary: raw?.summary ?? {
      totalRuns: 0,
      successRate: 0,
      avgDurationMs: 0,
      communitiesFound: 0,
      jobsPromoted: 0,
      reviewQueued: 0
    },
    hotDirections: raw?.hotDirections ?? [],
    ruleFunnel: (raw?.funnel ?? []).map(item => ({ stage: String(item.name ?? ""), count: Number(item.value ?? 0) })),
    recentRuns: raw?.runs ?? []
  }
  return ok(res, overview)
}

/** 算法执行时机 定时是否开启 下次执行时间 */
export const getScheduleApi = () =>
  http.get<AnalyseSchedule.Info>("/analyse/schedule", undefined, { cancel: false, loading: false })

/** 大模型连通性探活 排查 Agent 时先用它（同步直连 立即返回） */
export const getAgentHealthApi = () =>
  http.get<{ ok: boolean; model: string; baseUrl: string; latencyMs: number; sample?: string; error?: string }>(
    "/analyse/agent/health",
    undefined,
    { cancel: false, loading: false }
  )

/** 大模型探活后台任务 返回任务快照 之后轮询 /analyse/schedule 读结果 */
export const probeAgentApi = () =>
  http.post<AnalyseSchedule.Info>("/analyse/agent/probe", undefined, { cancel: false, loading: false })

/** 手动触发一次完整分析链路 后台异步执行 返回任务快照 */
export const runPipelineApi = (rebuild = false) =>
  http.post<AnalyseSchedule.Info>("/analyse/pipeline/run", { rebuild }, { cancel: false, loading: false })

/** 存量岗位族基线 展示哪些岗位族会否决新兴岗位晋升 */
export const getMatureFamiliesApi = () =>
  http.get<Record<string, any>>("/analyse/mature/families", undefined, { cancel: false, loading: false })
