<template>
  <div class="graph-screen-container">
    <div ref="screenRef" class="graph-screen-content">
      <div class="graph-header">
        <div class="header-lf">
          <button class="exit-chip" type="button" @click="router.push(HOME_URL)">
            <i class="exit-arrow" />
            <span>返回分析总览</span>
          </button>
        </div>
        <div class="header-ct">
          <div class="header-ct-title">
            <span>{{ snapshot?.title || "PathPivot 岗位图谱作战大屏" }}</span>
          </div>
        </div>
        <div class="header-ri">
          <span class="header-time">当前时间：{{ time }}</span>
        </div>
      </div>

      <div class="graph-main">
        <div class="side-col">
          <div class="panel-box">
            <div class="panel-title"><i /><span>热门上升技能</span></div>
            <div class="list-box hot-list">
              <div v-for="(item, idx) in snapshot?.hotSkills || []" :key="item.name" class="hot-item">
                <div class="rank">{{ idx + 1 }}</div>
                <div class="meta">
                  <div class="name">{{ item.name }}</div>
                  <div class="sub">提及 {{ item.mention.toLocaleString() }}</div>
                </div>
                <div class="num">{{ fmtGrowth(item.growth) }}</div>
              </div>
            </div>
          </div>
          <div class="panel-box">
            <div class="panel-title"><i /><span>算法批跑</span></div>
            <div class="list-box algo-list">
              <div v-for="item in snapshot?.algoRuns || []" :key="item.name + item.at" class="algo-item">
                <div class="meta">
                  <div class="name">{{ item.name }}</div>
                  <div class="sub">{{ item.at }} · {{ item.costMs }}ms</div>
                </div>
                <div class="num">{{ item.status }}</div>
              </div>
            </div>
          </div>
        </div>

        <div class="center-col">
          <div class="metric-row">
            <div class="metric-card">
              <div class="label">图谱节点</div>
              <div class="value">{{ snapshot?.nodeCount ?? "--" }}</div>
            </div>
            <div class="metric-card">
              <div class="label">关系边</div>
              <div class="value">{{ snapshot?.edgeCount ?? "--" }}</div>
            </div>
            <div class="metric-card">
              <div class="label">技能社区</div>
              <div class="value">{{ snapshot?.communityCount ?? "--" }}</div>
            </div>
            <div class="metric-card">
              <div class="label">新兴岗位</div>
              <div class="value">{{ snapshot?.emergingCount ?? "--" }}</div>
            </div>
          </div>
          <div class="panel-box graph-panel">
            <div class="panel-title"><i /><span>岗位 · 技能 · 社区关系图谱</span></div>
            <div class="graph-box">
              <ECharts :option="graphOption" :on-click="onChartClick" />
            </div>
          </div>
        </div>

        <div class="side-col">
          <div class="panel-box">
            <div class="panel-title"><i /><span>上升新兴岗位</span></div>
            <div class="list-box job-list">
              <div v-for="(item, idx) in snapshot?.risingJobs || []" :key="item.name" class="job-item">
                <div class="rank">{{ idx + 1 }}</div>
                <div class="meta">
                  <div class="name">{{ item.name }}</div>
                  <div class="sub">{{ item.community }}</div>
                </div>
                <div class="num">{{ item.score }}</div>
              </div>
            </div>
          </div>
          <div class="panel-box">
            <div class="panel-title"><i /><span>节点追溯</span></div>
            <div class="node-detail">
              <template v-if="activeNode">
                <div class="row"><span>名称</span><em>{{ activeNode.name }}</em></div>
                <div class="row"><span>类型</span><em>{{ typeLabel[activeNode.type] }}</em></div>
                <div class="row"><span>权重</span><em>{{ activeNode.value }}</em></div>
                <div v-if="activeNode.communityId" class="row"><span>所属社区</span><em>{{ activeNode.communityId }}</em></div>
                <div v-if="activeNode.confidence != null" class="row">
                  <span>置信度</span><em>{{ Math.round(activeNode.confidence * 100) }}%</em>
                </div>
                <div v-if="activeNode.status" class="row"><span>状态</span><em>{{ activeNode.status }}</em></div>
                <div class="hint">点击图谱节点可定位；新兴岗位证据链可在「新兴岗位」模块完整追溯。</div>
              </template>
              <div v-else class="empty">点击图谱中的节点查看详情</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="analyseGraphScreen">
import dayjs from "dayjs";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { AnalyseGraph } from "@/api/interface/analyse";
import { getGraphSnapshotApi } from "@/api/modules/analyse";
import { ECOption } from "@/components/ECharts/config";
import ECharts from "@/components/ECharts/index.vue";
import { HOME_URL } from "@/config";

const router = useRouter();
const screenRef = ref<HTMLElement | null>(null);
const snapshot = ref<AnalyseGraph.Snapshot>();
const activeNode = ref<AnalyseGraph.Node | null>(null);
const time = ref(dayjs().format("YYYY年MM月DD日 HH:mm:ss"));
let timer: number | undefined;

const typeLabel: Record<string, string> = {
  job: "岗位",
  skill: "技能",
  community: "技能社区",
  emerging: "新兴岗位"
};

/** 增速格式化 正数带 + 负数带 - 零不显示符号 */
const fmtGrowth = (g: number) => {
  const v = Math.round((Number(g) || 0) * 100);
  return `${v > 0 ? "+" : ""}${v}%`;
};

const getScale = (width = 1920, height = 1080) => {
  const ww = window.innerWidth / width;
  const wh = window.innerHeight / height;
  return ww < wh ? ww : wh;
};

const resizeScreen = () => {
  if (!screenRef.value) return;
  screenRef.value.style.width = "1920px";
  screenRef.value.style.height = "1080px";
  screenRef.value.style.transform = `scale(${getScale()}) translate(-50%, -50%)`;
};

const graphOption = computed<ECOption>(() => {
  const cats = snapshot.value?.categories || [];
  const nodes = (snapshot.value?.nodes || []).map(n => ({
    ...n,
    label: {
      show: n.symbolSize >= 34,
      color: "#dff7ff",
      fontSize: n.type === "community" || n.type === "emerging" ? 13 : 11
    },
    itemStyle: {
      color: cats[n.category]?.color || "#00C2B8",
      shadowBlur: n.type === "emerging" ? 18 : 8,
      shadowColor: cats[n.category]?.color || "#00C2B8"
    }
  }));
  const links = (snapshot.value?.edges || []).map(e => ({
    ...e,
    lineStyle: {
      width: Math.max(1, e.weight * 2.2),
      color:
        e.type === "PROMOTED_AS"
          ? "rgba(236,72,153,0.65)"
          : e.type === "BELONGS_TO"
            ? "rgba(245,158,11,0.45)"
            : e.type === "CO_OCCUR"
              ? "rgba(59,130,246,0.45)"
              : "rgba(0,194,184,0.35)",
      curveness: e.type === "CO_OCCUR" ? 0.2 : 0.08
    }
  }));

  return {
    tooltip: {
      formatter: (p: any) => {
        if (p.dataType === "edge") {
          return `${p.data.source} → ${p.data.target}<br/>关系：${p.data.type}<br/>权重：${p.data.weight}`;
        }
        const d = p.data || {};
        return `${d.name}<br/>类型：${typeLabel[d.type] || d.type}<br/>权重：${d.value}`;
      }
    },
    legend: [
      {
        data: cats.map(c => c.name),
        bottom: 8,
        textStyle: { color: "#9ad7ff" }
      }
    ],
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories: cats.map(c => ({ name: c.name })),
        data: nodes,
        links,
        label: { position: "right" },
        force: {
          repulsion: 180,
          edgeLength: [40, 140],
          gravity: 0.08
        },
        emphasis: {
          focus: "adjacency",
          lineStyle: { width: 4 }
        },
        lineStyle: { opacity: 0.75 }
      }
    ]
  };
});

const onChartClick = (params: any) => {
  if (params?.dataType === "node" && params.data) {
    activeNode.value = params.data as AnalyseGraph.Node;
  }
};

onMounted(async () => {
  resizeScreen();
  window.addEventListener("resize", resizeScreen);
  timer = window.setInterval(() => {
    time.value = dayjs().format("YYYY年MM月DD日 HH:mm:ss");
  }, 1000);
  const { data } = await getGraphSnapshotApi();
  snapshot.value = data;
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resizeScreen);
  if (timer) window.clearInterval(timer);
});
</script>

<style scoped lang="scss">
@use "./index";
</style>
