<template>
  <div class="emerging-page page-shell">
    <div class="hero-banner">
      <div>
        <h2>新兴岗位发现</h2>
        <p>每个判断均附带证据链：岗位样本 → 技能共现 → GDS 社区 → 规则命中 → langchain/langgraph → 人工复核</p>
      </div>
      <div class="hero-stats">
        <div class="stat"><em>全部</em><strong>{{ list.length }}</strong></div>
        <div class="stat"><em>待复核</em><strong>{{ pendingCount }}</strong></div>
        <div class="stat"><em>已确认</em><strong>{{ confirmedCount }}</strong></div>
      </div>
    </div>

    <div class="filter-bar">
      <el-input v-model="keyword" clearable placeholder="搜索岗位名称" style="width: 240px" @keyup.enter="load" />
      <el-select v-model="status" clearable placeholder="状态" style="width: 160px" @change="load">
        <el-option label="草稿" value="draft" />
        <el-option label="待复核" value="needs_review" />
        <el-option label="已确认" value="confirmed" />
        <el-option label="已驳回" value="rejected" />
        <el-option label="已发布" value="published" />
      </el-select>
      <el-button type="primary" @click="load">查询</el-button>
    </div>

    <div class="card-scroll scroll-hover" v-loading="loading">
      <div class="card-grid">
        <div v-for="item in list" :key="item.id" class="job-card" @click="goDetail(item.id)">
          <div class="card-top">
            <el-tag :type="statusTag[item.status]" effect="dark" size="small">{{ statusLabel[item.status] }}</el-tag>
            <span class="conf">置信度 {{ Math.round(item.confidence * 100) }}%</span>
          </div>
          <h3>{{ item.title }}</h3>
          <div class="community">来源社区 · {{ item.communityName }}</div>
          <div class="metrics">
            <div><em>需求指数</em><strong>{{ item.demandIndex }}</strong></div>
            <div><em>增速</em><strong>{{ fmtGrowth(item.growthRate) }}</strong></div>
            <div><em>薪资</em><strong>{{ item.salaryHint || "--" }}</strong></div>
          </div>
          <div class="skills">
            <span class="skills-label">核心技能</span>
            <div class="tag-cell">
              <el-tag v-for="sk in item.skillCore" :key="sk" size="small" effect="plain">{{ sk }}</el-tag>
            </div>
          </div>
          <div class="card-foot">
            <span>{{ item.updatedAt }}</span>
            <el-button type="primary" link @click.stop="goDetail(item.id)">查看证据链 →</el-button>
          </div>
        </div>
      </div>
      <el-empty v-if="!loading && !list.length" description="暂无新兴岗位" />
    </div>
  </div>
</template>

<script setup lang="ts" name="analyseEmerging">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { AnalyseEmerging } from "@/api/interface/analyse";
import { getEmergingListApi } from "@/api/modules/analyse";

const router = useRouter();
const route = useRoute();
const loading = ref(false);
const list = ref<AnalyseEmerging.Item[]>([]);
const keyword = ref(typeof route.query.title === "string" ? route.query.title : "");
const status = ref<AnalyseEmerging.Status | "">("");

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

const pendingCount = computed(() => list.value.filter(i => i.status === "needs_review").length);
const confirmedCount = computed(() => list.value.filter(i => i.status === "confirmed" || i.status === "published").length);

const load = async () => {
  loading.value = true;
  try {
    const { data } = await getEmergingListApi({
      pageNum: 1,
      pageSize: 50,
      title: keyword.value || undefined,
      status: status.value || ""
    });
    list.value = data.list;
  } finally {
    loading.value = false;
  }
};

const goDetail = (id: string) => router.push(`/analyse/emerging/detail/${id}`);

/** 增速格式化 正数带 + 负数带 - 零不显示符号 */
const fmtGrowth = (g: number) => {
  const v = Math.round((Number(g) || 0) * 100);
  return `${v > 0 ? "+" : ""}${v}%`;
};

onMounted(load);
</script>

<style scoped lang="scss">
.emerging-page {
  gap: 12px;
}

.hero-banner {
  display: flex;
  flex-shrink: 0;
  gap: 20px;
  align-items: center;
  justify-content: space-between;
  padding: 18px 22px;
  background:
    radial-gradient(circle at 12% 20%, rgba(0, 194, 184, 0.22), transparent 42%),
    radial-gradient(circle at 88% 30%, rgba(236, 72, 153, 0.16), transparent 40%),
    var(--el-bg-color);
  border: 1px solid rgba(0, 194, 184, 0.22);
  border-radius: 16px;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.08);

  h2 {
    margin: 0 0 8px;
    font-size: 22px;
    color: var(--el-text-color-primary);
  }

  p {
    margin: 0;
    max-width: 720px;
    font-size: 13px;
    line-height: 1.6;
    color: var(--el-text-color-secondary);
  }
}

.hero-stats {
  display: flex;
  gap: 12px;

  .stat {
    min-width: 88px;
    padding: 12px 16px;
    text-align: center;
    background: rgba(0, 194, 184, 0.08);
    border: 1px solid rgba(0, 194, 184, 0.2);
    border-radius: 12px;

    em {
      display: block;
      font-size: 12px;
      font-style: normal;
      color: var(--el-text-color-secondary);
    }

    strong {
      display: block;
      margin-top: 6px;
      font-size: 24px;
      color: var(--el-color-primary);
      font-variant-numeric: tabular-nums;
    }
  }
}

.filter-bar {
  display: flex;
  flex-shrink: 0;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.card-scroll {
  flex: 1;
  min-height: 0;
  padding-right: 2px;
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.job-card {
  padding: 18px 20px;
  cursor: pointer;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 16px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
  transition:
    transform 0.2s ease,
    border-color 0.2s ease,
    box-shadow 0.2s ease;

  &:hover {
    border-color: rgba(0, 194, 184, 0.45);
    box-shadow: 0 14px 32px rgba(0, 194, 184, 0.12);
    transform: translateY(-2px);
  }

  h3 {
    margin: 12px 0 6px;
    font-size: 20px;
    color: var(--el-text-color-primary);
  }

  .community {
    margin-bottom: 14px;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
}

.card-top {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;

  .conf {
    font-size: 12px;
    font-weight: 650;
    color: var(--el-color-primary);
  }
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-bottom: 14px;

  > div {
    padding: 10px 12px;
    background: var(--el-fill-color-light);
    border-radius: 10px;

    em {
      display: block;
      font-size: 12px;
      font-style: normal;
      color: var(--el-text-color-secondary);
    }

    strong {
      display: block;
      margin-top: 4px;
      font-size: 16px;
      color: var(--el-text-color-primary);
    }
  }
}

.skills {
  margin-bottom: 14px;

  .skills-label {
    display: block;
    margin-bottom: 8px;
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

.tag-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: flex-start;
  justify-content: flex-start;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
  border-top: 1px dashed var(--el-border-color-lighter);

  span {
    font-size: 12px;
    color: var(--el-text-color-placeholder);
  }
}

html.dark {
  .hero-banner,
  .job-card {
    background: rgba(10, 18, 30, 0.92);
  }

  .metrics > div {
    background: rgba(0, 194, 184, 0.08);
    border: 1px solid rgba(0, 194, 184, 0.16);
  }
}

@media (width <= 1100px) {
  .card-grid {
    grid-template-columns: 1fr;
  }

  .hero-banner {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
