<template>
  <div class="evidence-page page-shell" v-loading="loading">
    <div class="head-card">
      <div class="left">
        <el-button link type="primary" @click="router.back()">← 返回列表</el-button>
        <h2>{{ detail?.title || "证据链详情" }}</h2>
        <div class="tags">
          <el-tag v-if="detail" :type="statusTag[detail.status]">{{ statusLabel[detail.status] }}</el-tag>
          <el-tag effect="plain">社区：{{ detail?.communityName }}</el-tag>
          <el-tag effect="plain" type="success">置信度 {{ detail ? Math.round(detail.confidence * 100) : "--" }}%</el-tag>
          <el-tag v-for="a in detail?.alias || []" :key="a" type="info" effect="plain">{{ a }}</el-tag>
        </div>
      </div>
      <div class="right">
        <div class="metric"><span>需求指数</span><strong>{{ detail?.demandIndex ?? "--" }}</strong></div>
        <div class="metric"><span>增速</span><strong>{{ detail ? fmtGrowth(detail.growthRate) : "--" }}</strong></div>
        <div class="metric"><span>薪资</span><strong>{{ detail?.salaryHint || "--" }}</strong></div>
      </div>
    </div>

    <div class="grid">
      <div class="card timeline-card">
        <div class="section-title">
          <span>证据链时间线</span>
          <em>每一步判断均可回溯至源数据 / 算法 / 规则 / Agent / 人工</em>
        </div>
        <div class="timeline-scroll scroll-hover">
          <el-timeline>
            <el-timeline-item
              v-for="ev in detail?.evidence || []"
              :key="ev.id"
              :timestamp="ev.at"
              placement="top"
              :color="kindColor[ev.kind]"
            >
              <div class="ev-card">
                <div class="ev-head">
                  <el-tag size="small" :color="kindColor[ev.kind]" effect="dark" style="border: none">
                    {{ kindLabel[ev.kind] }}
                  </el-tag>
                  <strong>{{ ev.title }}</strong>
                  <em>权重 {{ ev.weight }}</em>
                </div>
                <p>{{ ev.summary }}</p>
                <div class="ev-meta">
                  <span v-if="ev.source">来源：{{ ev.source }}</span>
                  <span v-if="ev.sourceUrl">追溯 ID：{{ ev.sourceUrl }}</span>
                  <span>证据 ID：{{ ev.id }}</span>
                </div>
              </div>
            </el-timeline-item>
          </el-timeline>
        </div>
      </div>

      <div class="side scroll-hover">
        <div class="card">
          <div class="section-title"><span>核心技能</span></div>
          <div class="tag-cell">
            <el-tag v-for="sk in detail?.skillCore || []" :key="sk">{{ sk }}</el-tag>
          </div>
        </div>
        <div class="card">
          <div class="section-title"><span>规则命中</span></div>
          <div class="tag-cell">
            <el-tag v-for="r in detail?.ruleHits || []" :key="r" type="warning">{{ r }}</el-tag>
          </div>
        </div>
        <div class="card">
          <div class="section-title"><span>Agent / 人工结论</span></div>
          <div class="verdict">
            <div class="row"><span>langchain/langgraph</span><p>{{ detail?.agentVerdict || "—" }}</p></div>
            <div class="row"><span>复核人</span><p>{{ detail?.reviewer || "—" }}</p></div>
            <div class="row"><span>复核意见</span><p>{{ detail?.reviewNote || "—" }}</p></div>
            <div class="row"><span>更新时间</span><p>{{ detail?.updatedAt || "—" }}</p></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="analyseEmergingDetail">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { AnalyseEmerging } from "@/api/interface/analyse";
import { getEmergingDetailApi } from "@/api/modules/analyse";

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const detail = ref<AnalyseEmerging.Item>();

const statusLabel: Record<string, string> = {
  draft: "草稿",
  needs_review: "待复核",
  confirmed: "已确认",
  rejected: "已驳回",
  published: "已发布"
};
const statusTag: Record<string, any> = {
  draft: "info",
  needs_review: "warning",
  confirmed: "success",
  rejected: "danger",
  published: "primary"
};

const kindLabel: Record<string, string> = {
  crawl: "岗位样本",
  co_occurrence: "技能共现",
  community: "社区发现",
  rule: "规则筛选",
  mature: "存量岗位比对",
  agent: "Agent 研判",
  human: "人工复核",
  trend: "趋势信号"
};

const kindColor: Record<string, string> = {
  crawl: "#3B82F6",
  co_occurrence: "#06B6D4",
  community: "#F59E0B",
  rule: "#8B5CF6",
  mature: "#64748B",
  agent: "#EC4899",
  human: "#00C2B8",
  trend: "#10B981"
};

/** 增速格式化 正数带 + 负数带 - 零不显示符号 */
const fmtGrowth = (g: number) => {
  const v = Math.round((Number(g) || 0) * 100);
  return `${v > 0 ? "+" : ""}${v}%`;
};

onMounted(async () => {
  loading.value = true;
  try {
    const id = String(route.params.id || "");
    const { data } = await getEmergingDetailApi(id);
    detail.value = data;
  } finally {
    loading.value = false;
  }
});
</script>

<style scoped lang="scss">
.evidence-page {
  gap: 12px;
}

.head-card,
.card {
  padding: 18px 20px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 14px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
}

.head-card {
  display: flex;
  flex-shrink: 0;
  gap: 20px;
  justify-content: space-between;

  h2 {
    margin: 8px 0 12px;
    font-size: 24px;
    color: var(--el-text-color-primary);
  }

  .tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .right {
    display: flex;
    gap: 16px;
    align-items: stretch;
  }

  .metric {
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-width: 100px;
    padding: 12px 16px;
    text-align: center;
    background: var(--el-fill-color-light);
    border-radius: 12px;

    span {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }

    strong {
      margin-top: 6px;
      font-size: 20px;
      color: var(--el-color-primary);
    }
  }
}

.grid {
  display: grid;
  flex: 1;
  grid-template-columns: 1.5fr 1fr;
  gap: 16px;
  min-height: 0;
}

.side {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.timeline-card {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.timeline-scroll {
  flex: 1;
  min-height: 0;
  padding-right: 2px;
}

.section-title {
  display: flex;
  flex-shrink: 0;
  gap: 10px;
  align-items: baseline;
  margin-bottom: 14px;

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

.tag-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: flex-start;
  justify-content: flex-start;
}

.ev-card {
  .ev-head {
    display: flex;
    gap: 8px;
    align-items: center;
    margin-bottom: 6px;

    strong {
      flex: 1;
      color: var(--el-text-color-primary);
    }

    em {
      font-size: 12px;
      font-style: normal;
      color: var(--el-text-color-secondary);
    }
  }

  p {
    margin: 0;
    font-size: 13px;
    line-height: 1.6;
    color: var(--el-text-color-regular);
  }

  .ev-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 8px;
    font-size: 12px;
    color: var(--el-text-color-placeholder);
  }
}

.verdict {
  display: flex;
  flex-direction: column;
  gap: 12px;

  .row {
    span {
      display: block;
      margin-bottom: 4px;
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }

    p {
      margin: 0;
      font-size: 14px;
      line-height: 1.5;
      color: var(--el-text-color-primary);
    }
  }
}

html.dark {
  .head-card,
  .card {
    background: rgba(10, 18, 30, 0.92);
    border-color: rgba(0, 194, 184, 0.18);
  }

  .metric {
    background: rgba(0, 194, 184, 0.08);
    border: 1px solid rgba(0, 194, 184, 0.2);
  }
}

@media (width <= 1100px) {
  .grid {
    grid-template-columns: 1fr;
  }

  .head-card {
    flex-direction: column;
  }
}
</style>
