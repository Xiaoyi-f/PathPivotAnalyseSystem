<template>
  <div class="algo-page page-shell" v-loading="loading">
    <div class="kpi-row">
      <div v-for="item in kpiCards" :key="item.key" class="kpi-card" :style="{ '--accent': item.color }">
        <div class="kpi-label">{{ item.label }}</div>
        <div class="kpi-value">{{ item.display }}</div>
        <div class="kpi-hint">{{ item.hint }}</div>
      </div>
    </div>

    <div class="body-grid">
      <div class="left-col">
        <div class="card chart-card">
          <div class="section-title">
            <span>突出岗位方向</span>
            <em>Neo4j GDS · 动能分 0–100</em>
          </div>
          <div class="chart-box">
            <ECharts :option="directionOption" />
          </div>
        </div>
        <div class="card chart-card">
          <div class="section-title">
            <span>规则筛选漏斗</span>
            <em>社区 → 成岗（个）</em>
          </div>
          <div class="chart-box funnel">
            <ECharts :option="funnelOption" />
          </div>
        </div>
      </div>

      <div class="card runs-card">
        <div class="section-title">
          <span>近期算法运行</span>
          <em>FastAPI / Neo4j GDS / langchain/langgraph</em>
        </div>
        <div class="run-schedule">
          <div class="sched-line">
            <span class="dot" :class="{ ok: schedule?.enabled, running: busy }" />
            <strong>执行时机</strong>
            <em>{{ schedule?.hint || "读取中" }}</em>
          </div>
          <div class="sched-meta">
            <span>上次 {{ schedule?.lastRunAt || "尚未执行" }}</span>
            <span v-if="schedule?.enabled">下次 {{ schedule?.nextRunAt || "计算中" }}</span>
            <span>批次 {{ schedule?.runs ?? 0 }}</span>
          </div>
          <div v-if="busy" class="sched-progress">
            <el-progress
              :percentage="schedule?.progress ?? 0"
              :stroke-width="8"
              :status="(schedule?.progress ?? 0) >= 100 ? 'success' : undefined"
            />
            <div class="progress-label">
              <span class="progress-text">{{ schedule?.currentStep || "运行中" }}</span>
            </div>
          </div>
          <div class="sched-actions">
            <el-button
              size="small"
              type="primary"
              :loading="busy && kind === 'pipeline'"
              :disabled="busy && kind !== 'pipeline'"
              @click="triggerRun(false)"
            >
              立即跑一次
            </el-button>
            <el-button
              size="small"
              :loading="busy && kind === 'rebuild'"
              :disabled="busy && kind !== 'rebuild'"
              @click="triggerRun(true)"
            >
              重建后再跑
            </el-button>
            <el-button
              size="small"
              :loading="busy && kind === 'probe'"
              :disabled="busy && kind !== 'probe'"
              @click="probeAgent"
            >
              大模型探活
            </el-button>
          </div>
        </div>
        <div class="runs-scroll scroll-hover">
          <div v-for="row in overview?.recentRuns || []" :key="row.id" class="run-item">
            <div class="run-main">
              <div class="run-title">
                <strong>{{ row.name }}</strong>
                <el-tag size="small" effect="plain">{{ categoryLabel[row.category] }}</el-tag>
                <el-tag size="small" :type="statusTag[row.status]">{{ statusLabel[row.status] }}</el-tag>
              </div>
              <div class="run-meta">
                <span>耗时 <b>{{ row.durationMs }}</b> ms</span>
                <span>输入 <b>{{ row.inputNodes }}</b></span>
                <span>输出 <b>{{ row.outputCount }}</b></span>
              </div>
            </div>
          </div>
          <el-empty v-if="!(overview?.recentRuns || []).length" description="暂无运行记录" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="analyseAlgorithm">
import { storeToRefs } from "pinia";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";

import { AnalyseAlgorithm, AnalyseSchedule } from "@/api/interface/analyse";
import {
  getAlgorithmOverviewApi,
  getScheduleApi,
  probeAgentApi,
  runPipelineApi
} from "@/api/modules/analyse";
import { ECOption } from "@/components/ECharts/config";
import ECharts from "@/components/ECharts/index.vue";
import { useGlobalStore } from "@/stores/modules/global";

const loading = ref(false);
const overview = ref<AnalyseAlgorithm.Overview>();
const { isDark } = storeToRefs(useGlobalStore());

const categoryLabel: Record<string, string> = {
  community: "社区发现",
  graph: "图谱构建",
  rule: "规则引擎",
  mature: "存量岗位比对",
  agent: "Agent",
  trend: "趋势"
};
const statusLabel: Record<string, string> = {
  success: "成功",
  partial: "部分待审",
  failed: "失败",
  running: "运行中"
};
const statusTag: Record<string, "success" | "warning" | "danger" | "info"> = {
  success: "success",
  partial: "warning",
  failed: "danger",
  running: "info"
};

/** 增速格式化 正数带 + 负数带 - 避免出现 +-100% */
const fmtGrowth = (g: number) => {
  const v = Math.round((Number(g) || 0) * 100);
  return `${v > 0 ? "+" : ""}${v}%`;
};

const axis = computed(() => (isDark.value ? "#94a3b8" : "#64748b"));
const split = computed(() => (isDark.value ? "rgba(148,163,184,0.15)" : "rgba(100,116,139,0.18)"));

const kpiCards = computed(() => {
  const s = overview.value?.summary;
  return [
    { key: "runs", label: "累计批跑", display: s ? String(s.totalRuns) : "--", hint: "算法任务", color: "#00C2B8" },
    {
      key: "ok",
      label: "成功率",
      display: s ? `${Math.round(s.successRate * 100)}%` : "--",
      hint: "近窗统计",
      color: "#10B981"
    },
    { key: "avg", label: "平均耗时", display: s ? `${s.avgDurationMs}` : "--", hint: "毫秒", color: "#3B82F6" },
    { key: "com", label: "发现社区", display: s ? String(s.communitiesFound) : "--", hint: "GDS 有效社区", color: "#F59E0B" },
    { key: "job", label: "晋升岗位", display: s ? String(s.jobsPromoted) : "--", hint: "规则 + Agent", color: "#EC4899" },
    { key: "rv", label: "转入复核", display: s ? String(s.reviewQueued) : "--", hint: "不确定项", color: "#06B6D4" }
  ];
});

const directionOption = computed<ECOption>(() => {
  const list = [...(overview.value?.hotDirections || [])].sort((a, b) => a.score - b.score);
  return {
    tooltip: {
      trigger: "axis",
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params;
        const item = list[p.dataIndex];
        if (!item) return "";
        return `${item.name}<br/>方向动能：${item.score}（0–100）<br/>增速：${fmtGrowth(item.growth)}<br/>关联岗位：${item.jobs} 个`;
      }
    },
    grid: { left: 110, right: 36, top: 8, bottom: 20 },
    xAxis: {
      type: "value",
      name: "动能分",
      nameTextStyle: { color: axis.value, fontSize: 11 },
      min: 0,
      max: 100,
      axisLabel: { color: axis.value },
      splitLine: { lineStyle: { color: split.value } }
    },
    yAxis: {
      type: "category",
      data: list.map(i => i.name),
      axisLabel: { color: axis.value, width: 96, overflow: "truncate", fontSize: 11 }
    },
    series: [
      {
        type: "bar",
        data: list.map(i => i.score),
        barWidth: 12,
        itemStyle: {
          borderRadius: [0, 8, 8, 0],
          color: {
            type: "linear",
            x: 0,
            y: 0,
            x2: 1,
            y2: 0,
            colorStops: [
              { offset: 0, color: "rgba(0,194,184,0.25)" },
              { offset: 1, color: "#00C2B8" }
            ]
          }
        },
        label: { show: true, position: "right", color: axis.value, formatter: "{c}" }
      }
    ]
  };
});

const funnelOption = computed<ECOption>(() => {
  const list = overview.value?.ruleFunnel || [];
  return {
    tooltip: { trigger: "item", formatter: "{b}: {c} 个" },
    series: [
      {
        type: "funnel",
        left: "10%",
        width: "72%",
        top: 8,
        bottom: 8,
        minSize: "18%",
        maxSize: "100%",
        sort: "descending",
        label: { color: axis.value, formatter: "{b} {c}" },
        itemStyle: { borderColor: "transparent" },
        data: list.map((i, idx) => ({
          name: i.stage,
          value: i.count,
          itemStyle: {
            color: ["#00C2B8", "#06B6D4", "#3B82F6", "#8B5CF6", "#F59E0B", "#EC4899"][idx % 6]
          }
        }))
      }
    ]
  };
});

const schedule = ref<AnalyseSchedule.Info>();

const busy = computed(() => !!schedule.value?.running);
const kind = computed(() => schedule.value?.kind ?? "");

let pollTimer: ReturnType<typeof setInterval> | null = null;

const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
};

/** 刷新算法总览 运行结束后同步最新指标 */
const refreshOverview = async () => {
  try {
    const res = await getAlgorithmOverviewApi();
    overview.value = res.data;
  } catch {
    // 刷新失败不打断流程
  }
};

/** 任务结束后统一提示 依据最近一次结果 */
const finishJob = async () => {
  await refreshOverview();
  const s = schedule.value;
  if (s?.lastError) {
    ElMessage.error(`执行失败 ${s.lastError}`);
    return;
  }
  if (s?.kind === "probe") {
    const r = (s.lastResult ?? {}) as { ok?: boolean; model?: string; latencyMs?: number; error?: string };
    if (r.ok) ElMessage.success(`${r.model} 可用 延迟 ${r.latencyMs}ms`);
    else ElMessage.error(`${r.model} 不可用 ${r.error || ""}`);
    return;
  }
  const r = (s?.lastResult ?? {}) as Record<string, any>;
  ElMessage.success(
    `分析完成 社区 ${r.communities ?? 0} 岗位 ${r.emerging ?? 0} 复盘 ${r.reviews ?? 0} 存量否决 ${r.matureSkipped ?? 0}`
  );
};

/** 轮询执行状态 任务结束或失败时停下 刷新页面也不影响后台任务 */
const pollUntilDone = () => {
  stopPolling();
  pollTimer = setInterval(async () => {
    try {
      const res = await getScheduleApi();
      schedule.value = res.data;
      if (!res.data.running) {
        stopPolling();
        await finishJob();
      }
    } catch {
      // 轮询偶发失败不中断 下一轮继续
    }
  }, 2000);
};

/** 手动触发一次链路 后台异步执行 重建需二次确认 */
const triggerRun = async (rebuild: boolean) => {
  if (busy.value) return;
  if (rebuild) {
    try {
      await ElMessageBox.confirm("重建会清空 Neo4j 图谱与全部派生数据，人工决策一并失效，确认继续？", "重建分析", {
        type: "warning"
      });
    } catch {
      return;
    }
  }
  try {
    const res = await runPipelineApi(rebuild);
    schedule.value = res.data;
    pollUntilDone();
  } catch (e: any) {
    ElMessage.error(e?.message || "触发失败");
  }
};

/** 大模型探活 后台执行 完成后提示链路是否可用 */
const probeAgent = async () => {
  if (busy.value) return;
  try {
    const res = await probeAgentApi();
    schedule.value = res.data;
    pollUntilDone();
  } catch (e: any) {
    ElMessage.error(e?.message || "探活触发失败");
  }
};

onMounted(async () => {
  loading.value = true;
  try {
    const [algo, sched] = await Promise.all([getAlgorithmOverviewApi(), getScheduleApi()]);
    overview.value = algo.data;
    schedule.value = sched.data;
    // 页面刷新时后台任务仍在跑 恢复轮询继续展示进度
    if (sched.data.running) pollUntilDone();
  } finally {
    loading.value = false;
  }
});

onUnmounted(stopPolling);
</script>

<style scoped lang="scss">
.algo-page {
  gap: 12px;
}

.kpi-row {
  display: grid;
  flex-shrink: 0;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
}

.runs-card {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.run-schedule {
  flex-shrink: 0;
  padding: 10px 12px;
  margin-bottom: 10px;
  background: var(--el-fill-color-light);
  border-radius: 10px;

  .sched-line {
    display: flex;
    gap: 8px;
    align-items: center;

    .dot {
      width: 8px;
      height: 8px;
      background: #ef4444;
      border-radius: 50%;
      transition: background 0.3s ease;

      &.ok {
        background: #00c2b8;
      }

      &.running {
        background: #22c55e;
        animation: pulse 1.2s ease-in-out infinite;
      }
    }

    strong {
      font-size: 13px;
      color: var(--el-text-color-primary);
    }

    em {
      font-size: 12px;
      font-style: normal;
      color: var(--el-text-color-secondary);
    }
  }

  .sched-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 6px;
    font-size: 12px;
    color: var(--el-text-color-placeholder);
  }

  .sched-actions {
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }

  .sched-progress {
    margin-top: 10px;

    .progress-label {
      margin-top: 4px;
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
}

.kpi-card,
.card {
  padding: 14px 16px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 14px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
}

.kpi-card {
  position: relative;
  overflow: hidden;

  &::after {
    position: absolute;
    right: 0;
    bottom: 0;
    left: 0;
    height: 3px;
    content: "";
    background: var(--accent);
  }

  .kpi-label {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }

  .kpi-value {
    margin: 6px 0 2px;
    font-size: 24px;
    font-weight: 700;
    color: var(--el-text-color-primary);
    font-variant-numeric: tabular-nums;
  }

  .kpi-hint {
    font-size: 11px;
    color: var(--el-text-color-placeholder);
  }
}

.section-title {
  display: flex;
  flex-shrink: 0;
  gap: 10px;
  align-items: baseline;
  margin-bottom: 10px;

  span {
    font-size: 15px;
    font-weight: 650;
    color: var(--el-text-color-primary);
  }

  em {
    font-size: 12px;
    font-style: normal;
    color: var(--el-text-color-secondary);
  }
}

.body-grid {
  display: grid;
  flex: 1;
  grid-template-columns: 1fr 1.15fr;
  gap: 12px;
  min-height: 0;
}

.left-col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.chart-card {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.chart-box {
  flex: 1;
  min-height: 160px;
}

.runs-card {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.runs-scroll {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  padding-right: 2px;
}

.run-item {
  padding: 16px 18px;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  transition: border-color 0.2s ease;

  &:hover {
    border-color: rgba(0, 194, 184, 0.35);
  }
}

.run-title {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;

  strong {
    margin-right: 4px;
    font-size: 15px;
    color: var(--el-text-color-primary);
  }
}

.run-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  font-size: 13px;
  color: var(--el-text-color-secondary);

  b {
    color: var(--el-color-primary);
    font-variant-numeric: tabular-nums;
  }
}

@keyframes pulse {
  0%,
  100% {
    box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.55);
  }

  50% {
    box-shadow: 0 0 0 5px rgba(34, 197, 94, 0);
  }
}

html.dark {
  .kpi-card,
  .card {
    background: rgba(10, 18, 30, 0.92);
    border-color: rgba(0, 194, 184, 0.18);
  }

  .run-item {
    background: rgba(0, 194, 184, 0.06);
    border-color: rgba(0, 194, 184, 0.18);
  }
}

@media (width <= 1200px) {
  .kpi-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .body-grid {
    grid-template-columns: 1fr;
  }
}
</style>
