import { ReqPage } from "./index";

/** 岗位 / 技能图谱分析（对接 FastAPI + Neo4j） */
export namespace AnalyseGraph {
  export type NodeType = "job" | "skill" | "community" | "emerging";
  export type EdgeType = "REQUIRES" | "CO_OCCUR" | "BELONGS_TO" | "EVOLVED_FROM" | "PROMOTED_AS";

  export interface Node {
    id: string;
    name: string;
    type: NodeType;
    category: number;
    value: number;
    symbolSize: number;
    communityId?: string;
    confidence?: number;
    status?: string;
  }

  export interface Edge {
    id: string;
    source: string;
    target: string;
    type: EdgeType;
    weight: number;
    evidenceIds?: string[];
  }

  export interface Snapshot {
    title: string;
    updatedAt: string;
    nodeCount: number;
    edgeCount: number;
    communityCount: number;
    emergingCount: number;
    categories: { name: string; color: string }[];
    nodes: Node[];
    edges: Edge[];
    hotSkills: { name: string; growth: number; mention: number }[];
    risingJobs: { name: string; score: number; community: string }[];
    algoRuns: { name: string; status: string; costMs: number; at: string }[];
  }
}

/** 社区发现 */
export namespace AnalyseCommunity {
  export type Status = "candidate" | "filtered" | "needs_review" | "promoted" | "rejected";

  export interface Item {
    id: string;
    name: string;
    algorithm: string;
    modularity: number;
    cohesion: number;
    size: number;
    skills: string[];
    suggestedJob?: string;
    matchedRules: string[];
    status: Status;
    confidence: number;
    evidenceCount: number;
    firstSeenAt: string;
    lastRunAt: string;
    description?: string;
  }

  export interface Member {
    name: string;
    weight: number;
    volume: number;
  }

  export interface LinkedEmerging {
    id: string;
    title: string;
    status: string;
    confidence: number;
  }

  /** 社区证据详情 人工复核时用于对照原始判断依据 */
  export interface Detail extends Item {
    members: Member[];
    evidence: AnalyseEmerging.Evidence[];
    evidenceIds: string[];
    linkedEmerging: LinkedEmerging[];
  }

  export interface ReqParams extends ReqPage {
    name?: string;
    status?: Status | "";
    algorithm?: string;
  }
}

/** 新兴岗位（含证据链） */
export namespace AnalyseEmerging {
  export type Status = "draft" | "needs_review" | "confirmed" | "rejected" | "published";
  export type EvidenceKind =
    | "crawl"
    | "co_occurrence"
    | "community"
    | "rule"
    | "mature"
    | "agent"
    | "human"
    | "trend";

  export interface Evidence {
    id: string;
    kind: EvidenceKind;
    title: string;
    summary: string;
    source?: string;
    sourceUrl?: string;
    weight: number;
    at: string;
    meta?: Record<string, string | number>;
  }

  export interface Item {
    id: string;
    title: string;
    alias: string[];
    communityId: string;
    communityName: string;
    confidence: number;
    status: Status;
    skillCore: string[];
    demandIndex: number;
    growthRate: number;
    salaryHint?: string;
    evidenceIds: string[];
    evidence: Evidence[];
    ruleHits: string[];
    agentVerdict?: string;
    reviewer?: string;
    reviewNote?: string;
    createdAt: string;
    updatedAt: string;
  }

  export interface ReqParams extends ReqPage {
    title?: string;
    status?: Status | "";
  }
}

/** 人工复核 */
export namespace AnalyseReview {
  export type TargetType = "community" | "emerging";
  export type Decision = "approve" | "reject" | "redefine" | "defer";
  export type Priority = "high" | "medium" | "low";

  export interface Item {
    id: string;
    targetType: TargetType;
    targetId: string;
    title: string;
    reason: string;
    priority: Priority;
    confidence: number;
    evidencePreview: string[];
    suggestedLabel?: string;
    status: "pending" | "done";
    createdAt: string;
    decidedAt?: string;
    decision?: Decision;
    note?: string;
    reviewer?: string;
  }

  export interface DecidePayload {
    id: string;
    decision: Decision;
    note?: string;
    redefinedTitle?: string;
  }

  export interface ReqParams extends ReqPage {
    status?: "pending" | "done" | "";
    targetType?: TargetType | "";
    priority?: Priority | "";
  }
}

/** 筛选规则（社区 → 新岗位） */
export namespace AnalyseRule {
  export type Operator = "gte" | "lte" | "eq" | "contains" | "in";

  export interface Condition {
    field: string;
    operator: Operator;
    value: string | number;
  }

  /** 字段字典 由后端下发 前端条件编辑器据此渲染 */
  export interface FieldMeta {
    field: string;
    label: string;
    type: "number" | "text" | "list";
    operators: string[];
    range: string;
    example: string | number;
    unit: string;
    description: string;
  }

  export interface OperatorMeta {
    operator: string;
    label: string;
    description: string;
  }

  export interface ActionMeta {
    action: string;
    label: string;
    description: string;
  }

  export interface FieldCatalog {
    fields: FieldMeta[];
    operators: OperatorMeta[];
    actions: ActionMeta[];
    gateHints: Record<string, string>;
  }

  export interface Item {
    id: string;
    name: string;
    enabled: boolean;
    priority: number;
    description: string;
    conditions: Condition[];
    action: "promote" | "review" | "discard";
    hitCount: number;
    updatedAt: string;
  }

  export interface ReqParams extends ReqPage {
    name?: string;
    enabled?: boolean | "";
  }
}

/** 方向 / 趋势 */
export namespace AnalyseTrend {
  /** 抓取日份额漂移口径 前端据此说明升降是按什么算的 */
  export interface Window {
    mode: string;
    latestDay: string;
    baseDays: string[];
    latestSamples: number;
    baseSamples: number;
    risingGate: number;
    hint: string;
  }

  export interface SkillDrift {
    name: string;
    delta: number;
    volume: number;
    /** 最新抓取日提及次数 */
    recent?: number;
    /** 历史各日累计提及次数 */
    base?: number;
    /** 相对历史日均少掉的提及量 */
    lost?: number;
  }

  export interface Overview {
    horizon: string;
    window?: Window;
    risingSkills: SkillDrift[];
    fadingSkills: SkillDrift[];
    domainMomentum: { domain: string; score: number; jobs: number }[];
    timeline: { month: string; emerging: number; confirmed: number; communities: number }[];
    signals: { id: string; title: string; level: "info" | "warn" | "hot"; at: string; detail: string }[];
  }
}

/** 算法执行时机 */
export namespace AnalyseSchedule {
  export interface Info {
    enabled: boolean;
    intervalMinutes: number;
    running: boolean;
    /** 当前任务类型 pipeline / rebuild / probe / scheduler */
    kind: string;
    /** 当前步骤文案 */
    currentStep: string;
    /** 0–100 进度 */
    progress: number;
    runs: number;
    lastRunAt: string;
    lastTrigger: string;
    lastElapsedMs: number;
    lastError: string;
    /** 最近一次任务结果 前端据此提示 */
    lastResult?: Record<string, any> | null;
    nextRunAt: string;
    hint: string;
  }
}

/** 分析总览 */
export namespace AnalyseDashboard {
  export interface Overview {
    kpi: {
      graphNodes: number;
      relationships: number;
      jds: number;
      skills: number;
      communities: number;
      emergingJobs: number;
      pendingReviews: number;
      ruleHitsToday: number;
      /** 六类证据齐全且 Agent 非兜底的岗位占比 */
      evidenceCoverage: number;
      evidenceComplete: number;
      agentFallback: number;
      agentSuccessRate: number;
    };
    pipeline: { key: string; label: string; value: string; status: "ok" | "warn" | "error" }[];
    recentEmerging: { id: string; title: string; confidence: number; status: string; at: string }[];
    algoHealth: { name: string; lastRun: string; durationMs: number; ok: boolean }[];
    evidence: {
      coverage: number;
      complete: number;
      total: number;
      required: string[];
      missing: Record<string, number>;
      fallbackIds: string[];
      hint: string;
    };
    schedule: AnalyseSchedule.Info;
  }
}

/** 算法分析 */
export namespace AnalyseAlgorithm {
  export interface RunItem {
    id: string;
    name: string;
    category: "community" | "graph" | "rule" | "mature" | "agent" | "trend";
    status: "success" | "partial" | "failed" | "running";
    startedAt: string;
    finishedAt?: string;
    durationMs: number;
    inputNodes: number;
    outputCount: number;
    metrics: { label: string; value: string }[];
    traceId: string;
  }

  export interface HotDirection {
    name: string;
    score: number;
    growth: number;
    communities: number;
    jobs: number;
    skills: string[];
  }

  export interface Overview {
    summary: {
      totalRuns: number;
      successRate: number;
      avgDurationMs: number;
      communitiesFound: number;
      jobsPromoted: number;
      reviewQueued: number;
    };
    /** Neo4j GDS 社区发现后突出的岗位方向 */
    hotDirections: HotDirection[];
    ruleFunnel: { stage: string; count: number }[];
    recentRuns: RunItem[];
  }
}
