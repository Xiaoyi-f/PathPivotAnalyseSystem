<template>
  <div class="analyse-overview page-shell">
    <div class="kpi-row">
      <div v-for="item in kpiCards" :key="item.key" class="kpi-card" :style="{ '--accent': item.color }">
        <div class="kpi-label">{{ item.label }}</div>
        <div class="kpi-value">{{ item.display }}</div>
        <div class="kpi-hint">{{ item.hint }}</div>
      </div>
    </div>

    <div class="pipeline-card">
      <div class="section-title">
        <span>分析链路</span>
        <em>岗位数据 → Neo4j 构图 → GDS 社区发现 → 规则筛选 → langchain/langgraph → 人工复核</em>
      </div>
      <div class="pipeline">
        <div v-for="(node, idx) in overview?.pipeline || []" :key="node.key" class="pipe-wrap">
          <div class="pipe-node" :class="node.status">
            <div class="pulse" />
            <div class="pipe-label">{{ node.label }}</div>
            <div class="pipe-value">{{ node.value }}</div>
          </div>
          <div v-if="idx < (overview?.pipeline.length || 0) - 1" class="pipe-arrow"><span /></div>
        </div>
      </div>
    </div>

    <div class="bottom-grid">
      <div class="panel-card emerging-panel">
        <div class="section-title">
          <span>近期新兴岗位</span>
          <em>含置信度与状态，可追溯证据链</em>
        </div>
        <div class="panel-scroll scroll-hover">
          <el-table :data="overview?.recentEmerging || []" empty-text="暂无数据">
            <el-table-column prop="title" label="岗位" min-width="140" />
            <el-table-column label="置信度" width="120">
              <template #default="{ row }">
                <el-progress
                  :percentage="Math.round(row.confidence * 100)"
                  :stroke-width="10"
                  :color="row.confidence >= 0.8 ? '#00C2B8' : row.confidence >= 0.6 ? '#F59E0B' : '#EF4444'"
                />
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="statusTag[row.status] || 'info'" effect="plain">{{ statusLabel[row.status] || row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="at" label="更新时间" width="170" />
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" link @click="goEvidence(row.id)">证据链</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>

      <div class="panel-card">
        <div class="section-title">
          <span>算法健康度</span>
          <em>FastAPI / Neo4j GDS / langchain/langgraph</em>
        </div>
        <div class="algo-list">
          <div v-for="item in overview?.algoHealth || []" :key="item.name" class="algo-item">
            <div class="algo-head">
              <span class="dot" :class="{ ok: item.ok }" />
              <strong>{{ item.name }}</strong>
              <em>{{ item.durationMs }} ms</em>
            </div>
            <div class="algo-time">最近运行 {{ item.lastRun }}</div>
          </div>
        </div>
        <div class="quick-actions">
          <el-button type="primary" @click="router.push('/dataScreen')">打开岗位图谱大屏</el-button>
          <el-button @click="router.push('/analyse/algorithm')">算法分析</el-button>
          <el-button @click="router.push('/analyse/review')">处理待复核</el-button>
          <el-button @click="router.push('/analyse/trend')">方向趋势</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="home">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { AnalyseDashboard } from "@/api/interface/analyse";
import { getAnalyseOverviewApi } from "@/api/modules/analyse";

const router = useRouter();
const overview = ref<AnalyseDashboard.Overview>();

const statusLabel: Record<string, string> = {
  draft: "草稿",
  needs_review: "待复核",
  confirmed: "已确认",
  rejected: "已驳回",
  published: "已发布"
};
const statusTag: Record<string, "info" | "warning" | "success" | "danger" | "primary"> = {
  draft: "info",
  needs_review: "warning",
  confirmed: "success",
  rejected: "danger",
  published: "primary"
};

const kpiCards = computed(() => {
  const k = overview.value?.kpi;
  return [
    { key: "nodes", label: "图谱节点", display: k ? String(k.graphNodes) : "--", hint: "岗位 / 技能 / 社区", color: "#00C2B8" },
    { key: "com", label: "有效社区", display: k ? String(k.communities) : "--", hint: "过滤噪声后", color: "#3B82F6" },
    { key: "em", label: "新兴岗位", display: k ? String(k.emergingJobs) : "--", hint: "候选 + 已确认", color: "#EC4899" },
    { key: "rv", label: "待人工复核", display: k ? String(k.pendingReviews) : "--", hint: "不确定项", color: "#F59E0B" },
    { key: "hit", label: "今日规则命中", display: k ? String(k.ruleHitsToday) : "--", hint: "筛选引擎", color: "#06B6D4" },
    {
      key: "ev",
      label: "证据覆盖率",
      display: k ? `${Math.round(k.evidenceCoverage * 100)}%` : "--",
      hint: "可追溯判断",
      color: "#10B981"
    }
  ];
});

const goEvidence = (id: string) => router.push(`/analyse/emerging/detail/${id}`);

onMounted(async () => {
  const { data } = await getAnalyseOverviewApi();
  overview.value = data;
});
</script>

<style scoped lang="scss">
@use "./index";
</style>
