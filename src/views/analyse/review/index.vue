<template>
  <div class="review-page page-shell">
    <div class="hint-card">
      <div>
        <h3>人工复核工作台</h3>
        <p>算法与 Agent 无法高置信判定的社区 / 新兴岗位进入此队列，由分析员筛选、定义或驳回，结论回写证据链。</p>
      </div>
      <el-radio-group v-model="statusFilter" @change="reload">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="pending">待处理</el-radio-button>
        <el-radio-button value="done">已处理</el-radio-button>
      </el-radio-group>
    </div>

    <div class="table-box">
      <ProTable ref="proTable" :columns="columns" :request-api="fetchList">
        <template #priority="scope">
          <el-tag :type="priorityTag[scope.row.priority]" effect="dark">{{ priorityLabel[scope.row.priority] }}</el-tag>
        </template>
        <template #targetType="scope">
          <el-tag effect="plain">{{ scope.row.targetType === "community" ? "技能社区" : "新兴岗位" }}</el-tag>
        </template>
        <template #confidence="scope">
          <el-progress
            :percentage="Math.round(scope.row.confidence * 100)"
            :stroke-width="10"
            :color="scope.row.confidence >= 0.8 ? '#00C2B8' : scope.row.confidence >= 0.6 ? '#F59E0B' : '#EF4444'"
          />
        </template>
        <template #evidencePreview="scope">
          <div class="evidence-tags">
            <el-tag v-for="e in scope.row.evidencePreview" :key="e" size="small" type="info" effect="plain">{{ e }}</el-tag>
          </div>
        </template>
        <template #status="scope">
          <el-tag :type="scope.row.status === 'pending' ? 'warning' : 'success'">
            {{ scope.row.status === "pending" ? "待处理" : "已处理" }}
          </el-tag>
        </template>
        <template #operation="scope">
          <el-button v-if="scope.row.status === 'pending'" type="primary" link @click="openDecide(scope.row)">复核</el-button>
          <el-button v-else type="primary" link @click="openDecide(scope.row, true)">查看</el-button>
          <el-button type="primary" link @click="openEvidence(scope.row)">证据</el-button>
        </template>
      </ProTable>
    </div>

    <el-drawer v-model="visible" :title="readonly ? '复核记录' : '人工复核'" size="520px">
      <template v-if="current">
        <div class="evidence-entry">
          <el-button type="primary" @click="openEvidence(current)">查看完整证据链</el-button>
          <span class="evidence-count">{{ evidenceCountText }}</span>
        </div>

        <el-descriptions :column="1" border>
          <el-descriptions-item label="对象">{{ current.title }}</el-descriptions-item>
          <el-descriptions-item label="类型">
            {{ current.targetType === "community" ? "技能社区" : "新兴岗位" }}
          </el-descriptions-item>
          <el-descriptions-item label="原因">{{ current.reason }}</el-descriptions-item>
          <el-descriptions-item label="建议命名">{{ current.suggestedLabel || "—" }}</el-descriptions-item>
          <el-descriptions-item label="置信度">{{ Math.round(current.confidence * 100) }}%</el-descriptions-item>
        </el-descriptions>

        <div class="block">
          <div class="label">证据预览</div>
          <el-space wrap>
            <el-tag v-for="e in current.evidencePreview" :key="e">{{ e }}</el-tag>
          </el-space>
        </div>

        <el-form v-if="!readonly" label-width="96px" class="decide-form">
          <el-form-item label="决策">
            <el-radio-group v-model="form.decision">
              <el-radio value="approve">确认晋升</el-radio>
              <el-radio value="reject">驳回</el-radio>
              <el-radio value="redefine">重新定义</el-radio>
              <el-radio value="defer">暂缓</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item v-if="form.decision === 'redefine'" label="新定义名">
            <el-input v-model="form.redefinedTitle" placeholder="重新定义岗位 / 社区名称" />
          </el-form-item>
          <el-form-item label="复核意见">
            <el-input v-model="form.note" type="textarea" :rows="4" placeholder="说明判定依据，将写入证据链" />
          </el-form-item>
        </el-form>

        <el-descriptions v-else :column="1" border class="done-desc">
          <el-descriptions-item label="决策">{{ decisionLabel[current.decision || ""] || "—" }}</el-descriptions-item>
          <el-descriptions-item label="复核人">{{ current.reviewer || "—" }}</el-descriptions-item>
          <el-descriptions-item label="意见">{{ current.note || "—" }}</el-descriptions-item>
          <el-descriptions-item label="时间">{{ current.decidedAt || "—" }}</el-descriptions-item>
        </el-descriptions>
      </template>
      <template v-if="!readonly" #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">提交复核</el-button>
      </template>
    </el-drawer>

    <el-drawer v-model="communityVisible" title="社区证据链" size="760px">
      <div v-loading="communityLoading" class="community-evidence">
        <template v-if="communityDetail">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="社区">{{ communityDetail.name }}</el-descriptions-item>
            <el-descriptions-item label="算法">{{ communityDetail.algorithm }}</el-descriptions-item>
            <el-descriptions-item label="模块度">{{ communityDetail.modularity }}</el-descriptions-item>
            <el-descriptions-item label="内聚度">{{ communityDetail.cohesion }}</el-descriptions-item>
            <el-descriptions-item label="规模">{{ communityDetail.size }}</el-descriptions-item>
            <el-descriptions-item label="置信度">{{ Math.round(communityDetail.confidence * 100) }}%</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="communityStatusTag[communityDetail.status]">{{
                communityStatusLabel[communityDetail.status]
              }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="建议岗位">{{ communityDetail.suggestedJob || "—" }}</el-descriptions-item>
          </el-descriptions>

          <div class="block">
            <div class="label">技能成员 / 提及量与权重</div>
            <el-table :data="communityDetail.members" size="small" border max-height="240">
              <el-table-column prop="name" label="技能名" min-width="150" />
              <el-table-column prop="volume" label="提及量" width="90" align="right" />
              <el-table-column label="权重" min-width="180">
                <template #default="scope">
                  <el-progress :percentage="weightPercent(scope.row.weight)" :stroke-width="10" color="#00C2B8" />
                </template>
              </el-table-column>
            </el-table>
          </div>

          <div class="block">
            <div class="label">证据时间线</div>
            <el-timeline v-if="sortedEvidence.length">
              <el-timeline-item
                v-for="ev in sortedEvidence"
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
                    <el-tag v-if="isFallbackEvidence(ev)" size="small" type="danger" effect="dark">模型不可用 启发式兜底</el-tag>
                  </div>
                  <p>{{ ev.summary }}</p>
                  <div class="ev-meta">
                    <span v-if="ev.source">来源：{{ ev.source }}</span>
                    <span v-if="ev.sourceUrl" class="copy-text" title="点击复制追溯标识" @click="copyEvidenceRef(ev.sourceUrl)">
                      追溯标识：{{ ev.sourceUrl }}
                    </span>
                    <span>证据 ID：{{ ev.id }}</span>
                  </div>
                </div>
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="该社区本轮没有写入证据，可能未通过规则筛选" :image-size="80" />
          </div>

          <div v-if="communityDetail.linkedEmerging.length" class="block">
            <div class="label">关联新兴岗位</div>
            <div class="linked-list">
              <div
                v-for="item in communityDetail.linkedEmerging"
                :key="item.id"
                class="linked-item"
                @click="gotoEmerging(item.id)"
              >
                <span class="name">{{ item.title }}</span>
                <el-tag size="small" effect="plain">{{ item.status }}</el-tag>
                <em>置信度 {{ Math.round(item.confidence * 100) }}%</em>
              </div>
            </div>
          </div>
        </template>
        <el-empty v-else-if="!communityLoading" description="证据链读取失败 该社区可能已不存在" :image-size="80" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="tsx" name="analyseReview">
import { ElMessage } from "element-plus";
import { computed, reactive, ref } from "vue";
import { useRouter } from "vue-router";

import { AnalyseCommunity, AnalyseEmerging, AnalyseReview } from "@/api/interface/analyse";
import { decideReviewApi, getCommunityDetailApi, getReviewListApi } from "@/api/modules/analyse";
import ProTable from "@/components/ProTable/index.vue";
import { ColumnProps, ProTableInstance } from "@/components/ProTable/interface";

const router = useRouter();
const proTable = ref<ProTableInstance>();
const visible = ref(false);
const readonly = ref(false);
const submitting = ref(false);
const current = ref<AnalyseReview.Item>();
const statusFilter = ref<"" | "pending" | "done">("pending");

/** 社区证据抽屉 与复核抽屉并列 独立加载 */
const communityVisible = ref(false);
const communityLoading = ref(false);
const communityDetail = ref<AnalyseCommunity.Detail>();
/** 复核抽屉里展示证据条数 社区需先取详情才能拿到 evidenceIds */
const communityEvidenceCount = ref<number>();
const communityCountLoading = ref(false);
/** 同一社区的详情只取一次 复核抽屉与证据抽屉共用 */
const communityCache = new Map<string, AnalyseCommunity.Detail>();

const form = reactive({
  decision: "approve" as AnalyseReview.Decision,
  note: "",
  redefinedTitle: ""
});

const priorityLabel: Record<string, string> = { high: "高", medium: "中", low: "低" };
const priorityTag: Record<string, any> = { high: "danger", medium: "warning", low: "info" };
const decisionLabel: Record<string, string> = {
  approve: "确认晋升",
  reject: "驳回",
  redefine: "重新定义",
  defer: "暂缓"
};

/** 证据类型中文标签 与新兴岗位证据链页保持一致 */
const kindLabel: Record<string, string> = {
  crawl: "岗位样本",
  co_occurrence: "技能共现",
  community: "社区发现",
  rule: "规则筛选",
  agent: "Agent 研判",
  human: "人工复核",
  trend: "趋势信号"
};

const kindColor: Record<string, string> = {
  crawl: "#3B82F6",
  co_occurrence: "#06B6D4",
  community: "#F59E0B",
  rule: "#8B5CF6",
  agent: "#EC4899",
  human: "#00C2B8",
  trend: "#10B981"
};

const communityStatusLabel: Record<string, string> = {
  candidate: "候选",
  filtered: "已过滤",
  needs_review: "待复核",
  promoted: "已晋升",
  rejected: "已驳回"
};

const communityStatusTag: Record<string, any> = {
  candidate: "info",
  filtered: "info",
  needs_review: "warning",
  promoted: "success",
  rejected: "danger"
};

const columns = reactive<ColumnProps<AnalyseReview.Item>[]>([
  { type: "index", label: "#", width: 55 },
  { prop: "title", label: "复核对象", minWidth: 160 },
  {
    prop: "targetType",
    label: "类型",
    width: 110,
    enum: [
      { label: "技能社区", value: "community" },
      { label: "新兴岗位", value: "emerging" }
    ],
    search: { el: "select", props: { filterable: true } }
  },
  {
    prop: "priority",
    label: "优先级",
    width: 90,
    enum: [
      { label: "高", value: "high" },
      { label: "中", value: "medium" },
      { label: "低", value: "low" }
    ],
    search: { el: "select", props: { filterable: true } }
  },
  { prop: "reason", label: "进入原因", minWidth: 220, showOverflowTooltip: true },
  { prop: "evidencePreview", label: "证据预览", minWidth: 200 },
  { prop: "confidence", label: "置信度", width: 130 },
  { prop: "status", label: "状态", width: 100 },
  { prop: "createdAt", label: "创建时间", width: 170 },
  { prop: "operation", label: "操作", width: 130, fixed: "right" }
]);

const fetchList = (params: AnalyseReview.ReqParams) =>
  getReviewListApi({
    ...params,
    status: statusFilter.value || params.status || ""
  });

const reload = () => proTable.value?.getTableList();

/** 后端可能省略空集合字段 这里补齐成空数组避免表格与列表渲染异常 */
const normalizeDetail = (data?: AnalyseCommunity.Detail): AnalyseCommunity.Detail | undefined => {
  if (!data) return undefined;
  return {
    ...data,
    members: data.members ?? [],
    evidence: data.evidence ?? [],
    evidenceIds: data.evidenceIds ?? [],
    linkedEmerging: data.linkedEmerging ?? []
  };
};

/** 社区详情优先取缓存 复核抽屉里已经取过就不再重复请求 */
const loadCommunity = async (targetId: string) => {
  const cached = communityCache.get(targetId);
  if (cached) {
    communityDetail.value = cached;
    return;
  }
  communityLoading.value = true;
  try {
    const { data } = await getCommunityDetailApi(targetId);
    const detail = normalizeDetail(data);
    if (detail) communityCache.set(targetId, detail);
    communityDetail.value = detail;
  } catch {
    // 读取失败时保持空详情 由抽屉内的空态提示复核员
    communityDetail.value = undefined;
  } finally {
    communityLoading.value = false;
  }
};

/** 复核抽屉顶部的证据条数 社区取 evidenceIds 长度 新兴岗位只能给预览条数 */
const prefetchEvidenceCount = async (targetId: string) => {
  const cached = communityCache.get(targetId);
  if (cached) {
    communityEvidenceCount.value = cached.evidenceIds.length;
    return;
  }
  communityCountLoading.value = true;
  try {
    const { data } = await getCommunityDetailApi(targetId);
    const detail = normalizeDetail(data);
    if (detail) communityCache.set(targetId, detail);
    communityEvidenceCount.value = detail?.evidenceIds.length ?? 0;
  } catch {
    // 读取失败时保持 undefined 文案会提示条数读取失败
  } finally {
    communityCountLoading.value = false;
  }
};

/** 入口统一收口 新兴岗位跳已有证据链页面 社区打开证据抽屉 */
const openEvidence = (row: AnalyseReview.Item) => {
  if (row.targetType === "emerging") {
    router.push(`/analyse/emerging/detail/${row.targetId}`);
    return;
  }
  communityDetail.value = undefined;
  communityVisible.value = true;
  void loadCommunity(row.targetId);
};

const gotoEmerging = (id: string) => {
  communityVisible.value = false;
  router.push(`/analyse/emerging/detail/${id}`);
};

/** 时间线按 at 升序 兼容 2024-05-01 10:00 与 ISO 两种写法 */
const timeValue = (at: string) => {
  const parsed = new Date(String(at ?? "").replace(/-/g, "/")).getTime();
  return Number.isNaN(parsed) ? 0 : parsed;
};

const sortedEvidence = computed<AnalyseEmerging.Evidence[]>(() =>
  [...(communityDetail.value?.evidence ?? [])].sort((a, b) => timeValue(a.at) - timeValue(b.at))
);

const weightPercent = (weight: number) => Math.min(100, Math.max(0, Math.round(Number(weight ?? 0) * 100)));

/** Agent 证据里标记 fallback 说明该条结论由启发式规则兜底而非模型给出 */
const isFallbackEvidence = (ev: AnalyseEmerging.Evidence) => {
  const flag = ev.meta?.fallback as unknown;
  return flag === true || flag === 1 || flag === "true" || flag === "1";
};

const evidenceCountText = computed(() => {
  if (!current.value) return "";
  if (current.value.targetType === "emerging") {
    return `列表仅含预览 ${current.value.evidencePreview?.length ?? 0} 条 完整证据见详情页`;
  }
  if (communityCountLoading.value) return "正在读取完整证据条数";
  if (communityEvidenceCount.value === undefined) return "完整证据条数读取失败";
  return `完整证据 ${communityEvidenceCount.value} 条`;
});

/** 追溯标识只做可复制文本 不渲染成可点击外链 */
const copyEvidenceRef = async (text?: string) => {
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    ElMessage.success("追溯标识已复制");
  } catch {
    ElMessage.warning("当前环境不支持自动复制 请手动选中复制");
  }
};

const openDecide = (row: AnalyseReview.Item, viewOnly = false) => {
  current.value = row;
  readonly.value = viewOnly || row.status === "done";
  form.decision = "approve";
  form.note = row.note || "";
  form.redefinedTitle = row.suggestedLabel || "";
  communityEvidenceCount.value = undefined;
  if (row.targetType === "community") void prefetchEvidenceCount(row.targetId);
  visible.value = true;
};

const submit = async () => {
  if (!current.value) return;
  if (form.decision === "redefine" && !form.redefinedTitle.trim()) {
    ElMessage.warning("请填写重新定义名称");
    return;
  }
  submitting.value = true;
  try {
    await decideReviewApi({
      id: current.value.id,
      decision: form.decision,
      note: form.note,
      redefinedTitle: form.redefinedTitle
    });
    ElMessage.success("复核结果已写入证据链");
    /** 复核结论会追加人工证据 缓存失效 */
    communityCache.delete(current.value.targetId);
    visible.value = false;
    reload();
  } finally {
    submitting.value = false;
  }
};
</script>

<style scoped lang="scss">
.review-page {
  gap: 12px;
}

.evidence-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 6px 8px;
  width: 100%;

  :deep(.el-tag) {
    flex-shrink: 0;
  }
}

.hint-card {
  display: flex;
  flex-shrink: 0;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 14px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);

  h3 {
    margin: 0 0 6px;
    font-size: 16px;
    color: var(--el-text-color-primary);
  }

  p {
    margin: 0;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
}

.block {
  margin-top: 18px;

  .label {
    margin-bottom: 10px;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
}

.decide-form {
  margin-top: 20px;
}

.done-desc {
  margin-top: 18px;
}

.evidence-entry {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  padding-bottom: 14px;
  margin-bottom: 14px;
  border-bottom: 1px dashed var(--el-border-color-light);

  .evidence-count {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

.community-evidence {
  min-height: 200px;
}

.ev-card {
  .ev-head {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 6px;

    strong {
      flex: 1;
      min-width: 120px;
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

  .copy-text {
    cursor: copy;
    word-break: break-all;
    user-select: all;

    &:hover {
      color: var(--el-color-primary);
    }
  }
}

.linked-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.linked-item {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  padding: 10px 12px;
  cursor: pointer;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  transition: all 0.2s;

  .name {
    flex: 1;
    min-width: 120px;
    font-size: 14px;
    color: var(--el-text-color-primary);
  }

  em {
    font-size: 12px;
    font-style: normal;
    color: var(--el-text-color-secondary);
  }

  &:hover {
    background: var(--el-color-primary-light-9);
    border-color: var(--el-color-primary-light-7);
  }
}

.table-box {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

html.dark {
  .hint-card {
    background: rgba(10, 18, 30, 0.92);
    border-color: rgba(0, 194, 184, 0.18);
  }
}
</style>
