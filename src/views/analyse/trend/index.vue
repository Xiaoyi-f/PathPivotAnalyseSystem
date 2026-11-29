<template>
  <div class="trend-page page-shell">
    <div class="section-title top">
      <span>方向趋势</span>
      <em>基于技能共现、GDS 社区演进与新兴岗位确认节奏</em>
    </div>
    <div v-if="overview?.window" class="window-tip">
      <span class="win-dot" />
      口径：{{ overview.window.hint }}
      <template v-if="overview.window.latestDay">
        · 最新抓取日 {{ overview.window.latestDay }}（{{ overview.window.latestSamples }} 条）对比历史
        {{ overview.window.baseDays?.length || 0 }} 个抓取日（{{ overview.window.baseSamples }} 条）
      </template>
    </div>

    <div class="chart-grid">
      <div class="card">
        <div class="section-title">
          <span>岗位发现节奏</span>
          <em>纵轴单位：个数 · 新兴候选 / 已确认岗位 / 有效技能社区</em>
        </div>
        <div class="chart-box">
          <ECharts :option="timelineOption" />
        </div>
      </div>
      <div class="card">
        <div class="section-title">
          <span>领域动能指数</span>
          <em>横轴 0–100 综合分（增速 + 社区强度 + 关联岗位数）</em>
        </div>
        <div class="chart-box">
          <ECharts :option="domainOption" />
        </div>
      </div>
    </div>

    <div class="skill-grid">
      <div class="card list-card">
        <div class="section-title"><span>上升技能</span><em>最新抓取日份额相对历史日均的变化率 %</em></div>
        <div class="list-scroll scroll-hover">
          <div v-for="(item, idx) in overview?.risingSkills || []" :key="item.name" class="skill-item up">
            <span class="rank">{{ idx + 1 }}</span>
            <div class="meta">
              <strong>{{ item.name }}</strong>
              <em>累计提及 {{ item.volume.toLocaleString() }} 次 · 最新日 {{ item.recent ?? 0 }} 次</em>
            </div>
            <span class="delta">+{{ Math.round(item.delta * 100) }}%</span>
          </div>
        </div>
      </div>
      <div class="card list-card">
        <div class="section-title"><span>衰退技能</span><em>最新抓取日份额相对历史日均的变化率 %</em></div>
        <div class="list-scroll scroll-hover">
          <div v-for="(item, idx) in overview?.fadingSkills || []" :key="item.name" class="skill-item down">
            <span class="rank">{{ idx + 1 }}</span>
            <div class="meta">
              <strong>{{ item.name }}</strong>
              <em>累计提及 {{ item.volume.toLocaleString() }} 次 · 较历史日均少 {{ item.lost ?? 0 }} 次</em>
            </div>
            <span class="delta">{{ Math.round(item.delta * 100) }}%</span>
          </div>
        </div>
      </div>
      <div class="card list-card">
        <div class="section-title"><span>趋势信号</span><em>热点 / 预警 / 观察</em></div>
        <div class="list-scroll scroll-hover">
          <div v-for="sig in overview?.signals || []" :key="sig.id" class="signal-item" :class="sig.level">
            <div class="sig-head">
              <el-tag size="small" :type="sig.level === 'hot' ? 'danger' : sig.level === 'warn' ? 'warning' : 'info'">
                {{ sig.level === "hot" ? "热点" : sig.level === "warn" ? "预警" : "观察" }}
              </el-tag>
              <strong>{{ sig.title }}</strong>
            </div>
            <p>{{ sig.detail }}</p>
            <div class="time">{{ sig.at }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="analyseTrend">
import { storeToRefs } from "pinia";
import { computed, onMounted, ref } from "vue";

import { AnalyseTrend } from "@/api/interface/analyse";
import { getTrendOverviewApi } from "@/api/modules/analyse";
import { ECOption } from "@/components/ECharts/config";
import ECharts from "@/components/ECharts/index.vue";
import { useGlobalStore } from "@/stores/modules/global";

const overview = ref<AnalyseTrend.Overview>();
const { isDark } = storeToRefs(useGlobalStore());

const axis = computed(() => (isDark.value ? "#94a3b8" : "#64748b"));
const split = computed(() => (isDark.value ? "rgba(148,163,184,0.15)" : "rgba(100,116,139,0.18)"));
const line = computed(() => (isDark.value ? "#334155" : "#cbd5e1"));

const timelineOption = computed<ECOption>(() => {
  const list = overview.value?.timeline || [];
  return {
    tooltip: {
      trigger: "axis",
      valueFormatter: (v: any) => `${v} 个`
    },
    legend: { data: ["新兴候选岗位", "已确认岗位", "有效技能社区"], textStyle: { color: axis.value } },
    grid: { left: 44, right: 20, top: 42, bottom: 28 },
    xAxis: {
      type: "category",
      data: list.map(i => i.month),
      axisLabel: { color: axis.value },
      axisLine: { lineStyle: { color: line.value } }
    },
    yAxis: {
      type: "value",
      name: "个数",
      nameTextStyle: { color: axis.value },
      axisLabel: { color: axis.value },
      splitLine: { lineStyle: { color: split.value } }
    },
    series: [
      {
        name: "新兴候选岗位",
        type: "line",
        smooth: true,
        data: list.map(i => i.emerging),
        itemStyle: { color: "#EC4899" },
        areaStyle: { opacity: 0.08 }
      },
      {
        name: "已确认岗位",
        type: "line",
        smooth: true,
        data: list.map(i => i.confirmed),
        itemStyle: { color: "#00C2B8" },
        areaStyle: { opacity: 0.1 }
      },
      {
        name: "有效技能社区",
        type: "line",
        smooth: true,
        data: list.map(i => i.communities),
        itemStyle: { color: "#F59E0B" },
        areaStyle: { opacity: 0.06 }
      }
    ]
  };
});

const domainOption = computed<ECOption>(() => {
  const list = overview.value?.domainMomentum || [];
  return {
    tooltip: {
      trigger: "axis",
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params;
        const item = list[p.dataIndex];
        if (!item) return "";
        return `${item.domain}<br/>动能指数：${item.score} / 100<br/>关联新兴岗位：${item.jobs} 个`;
      }
    },
    grid: { left: 90, right: 48, top: 16, bottom: 42 },
    xAxis: {
      type: "value",
      name: "动能指数",
      nameLocation: "middle",
      nameGap: 28,
      nameTextStyle: { color: axis.value, fontSize: 12 },
      min: 0,
      max: 100,
      axisLabel: { color: axis.value },
      splitLine: { lineStyle: { color: split.value } }
    },
    yAxis: {
      type: "category",
      data: list.map(i => i.domain),
      axisLabel: { color: axis.value }
    },
    series: [
      {
        type: "bar",
        data: list.map(i => i.score),
        barWidth: 14,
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

onMounted(async () => {
  const { data } = await getTrendOverviewApi();
  overview.value = data;
});
</script>

<style scoped lang="scss">
.trend-page {
  gap: 12px;
}

.section-title {
  display: flex;
  gap: 10px;
  align-items: baseline;
  margin-bottom: 14px;

  &.top {
    flex-shrink: 0;
    margin-bottom: 0;
  }

  span {
    font-size: 16px;
    font-weight: 650;
    color: var(--el-text-color-primary);
  }

  em {
    font-size: 12px;
    font-style: normal;
    color: var(--el-text-color-secondary);
  }
}

.card {
  padding: 18px 20px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 14px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
}

.chart-grid {
  display: grid;
  flex-shrink: 0;
  grid-template-columns: 1.3fr 1fr;
  gap: 16px;
}

.chart-box {
  height: 240px;
}

.skill-grid {
  display: grid;
  flex: 1;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  min-height: 0;
}

.list-card {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.list-scroll {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  padding-right: 2px;
}

.skill-item {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 12px 14px;
  background: var(--el-fill-color-light);
  border-radius: 10px;

  .rank {
    width: 22px;
    height: 22px;
    font-size: 12px;
    line-height: 22px;
    color: #fff;
    text-align: center;
    border-radius: 6px;
  }

  &.up .rank {
    background: linear-gradient(135deg, #00c2b8, #05e8fe);
  }

  &.down .rank {
    background: linear-gradient(135deg, #64748b, #94a3b8);
  }

  .meta {
    flex: 1;
    min-width: 0;

    strong {
      display: block;
      font-size: 14px;
      color: var(--el-text-color-primary);
    }

    em {
      font-size: 12px;
      font-style: normal;
      color: var(--el-text-color-placeholder);
    }
  }

  .delta {
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }

  &.up .delta {
    color: #00c2b8;
  }

  &.down .delta {
    color: #ef4444;
  }
}

.signal-item {
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;

  &.hot {
    border-color: rgba(239, 68, 68, 0.35);
    background: rgba(239, 68, 68, 0.06);
  }

  &.warn {
    border-color: rgba(245, 158, 11, 0.35);
    background: rgba(245, 158, 11, 0.06);
  }

  .sig-head {
    display: flex;
    gap: 8px;
    align-items: center;
    margin-bottom: 6px;

    strong {
      font-size: 14px;
      color: var(--el-text-color-primary);
    }
  }

  p {
    margin: 0;
    font-size: 13px;
    line-height: 1.5;
    color: var(--el-text-color-regular);
  }

  .time {
    margin-top: 8px;
    font-size: 12px;
    color: var(--el-text-color-placeholder);
  }
}

html.dark {
  .card {
    background: rgba(10, 18, 30, 0.92);
    border-color: rgba(0, 194, 184, 0.18);
  }

  .skill-item {
    background: rgba(0, 194, 184, 0.08);
    border: 1px solid rgba(0, 194, 184, 0.18);
  }
}

@media (width <= 1200px) {
  .chart-grid,
  .skill-grid {
    grid-template-columns: 1fr;
  }
}
</style>
