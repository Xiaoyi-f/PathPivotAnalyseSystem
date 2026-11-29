<template>
  <div class="table-box">
    <ProTable ref="proTable" :columns="columns" :request-api="getCommunityListApi">
      <template #tableHeader>
        <el-alert
          title="社区发现：基于 Neo4j GDS 从技能共现图中挖掘尚未成型的技能社区，经自定义规则筛选后晋升为新兴岗位候选。"
          type="info"
          :closable="false"
          show-icon
        />
      </template>
      <template #skills="scope">
        <div class="tag-cell">
          <el-tag v-for="sk in scope.row.skills.slice(0, 4)" :key="sk" size="small" effect="plain">{{ sk }}</el-tag>
          <el-tag v-if="scope.row.skills.length > 4" size="small" type="info">+{{ scope.row.skills.length - 4 }}</el-tag>
        </div>
      </template>
      <template #matchedRules="scope">
        <div class="tag-cell">
          <el-tag v-for="r in scope.row.matchedRules" :key="r" size="small" type="warning" effect="plain">{{ r }}</el-tag>
        </div>
      </template>
      <template #status="scope">
        <el-tag :type="statusTag[scope.row.status]">{{ statusLabel[scope.row.status] }}</el-tag>
      </template>
      <template #confidence="scope">
        <el-progress
          :percentage="Math.round(scope.row.confidence * 100)"
          :stroke-width="10"
          :color="scope.row.confidence >= 0.8 ? '#00C2B8' : scope.row.confidence >= 0.6 ? '#F59E0B' : '#EF4444'"
        />
      </template>
      <template #operation="scope">
        <el-button type="primary" link @click="openDetail(scope.row)">详情</el-button>
        <el-button
          v-if="scope.row.suggestedJob"
          type="primary"
          link
          @click="router.push(`/analyse/emerging?title=${encodeURIComponent(scope.row.suggestedJob)}`)"
        >
          关联岗位
        </el-button>
      </template>
    </ProTable>

    <el-drawer v-model="visible" title="社区详情" size="520px">
      <template v-if="current">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="社区">{{ current.name }}</el-descriptions-item>
          <el-descriptions-item label="算法">{{ current.algorithm }}</el-descriptions-item>
          <el-descriptions-item label="模块度">{{ current.modularity }}</el-descriptions-item>
          <el-descriptions-item label="内聚度">{{ current.cohesion }}</el-descriptions-item>
          <el-descriptions-item label="规模">{{ current.size }}</el-descriptions-item>
          <el-descriptions-item label="建议岗位">{{ current.suggestedJob || "—" }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ statusLabel[current.status] }}</el-descriptions-item>
          <el-descriptions-item label="证据数">{{ current.evidenceCount }}</el-descriptions-item>
          <el-descriptions-item label="说明">{{ current.description }}</el-descriptions-item>
        </el-descriptions>
        <div class="skill-block">
          <div class="label">技能成员</div>
          <div class="tag-cell">
            <el-tag v-for="sk in current.skills" :key="sk">{{ sk }}</el-tag>
          </div>
        </div>
        <div class="skill-block">
          <div class="label">命中规则</div>
          <div class="tag-cell">
            <el-tag v-for="r in current.matchedRules" :key="r" type="warning">{{ r }}</el-tag>
          </div>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="tsx" name="analyseCommunity">
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";

import { AnalyseCommunity } from "@/api/interface/analyse";
import { getCommunityListApi } from "@/api/modules/analyse";
import ProTable from "@/components/ProTable/index.vue";
import { ColumnProps, ProTableInstance } from "@/components/ProTable/interface";

const router = useRouter();
const proTable = ref<ProTableInstance>();
const visible = ref(false);
const current = ref<AnalyseCommunity.Item>();

const statusLabel: Record<string, string> = {
  candidate: "候选",
  filtered: "已过滤",
  needs_review: "待复核",
  promoted: "已晋升",
  rejected: "已驳回"
};
const statusTag: Record<string, any> = {
  candidate: "info",
  filtered: "info",
  needs_review: "warning",
  promoted: "success",
  rejected: "danger"
};

const columns = reactive<ColumnProps<AnalyseCommunity.Item>[]>([
  { type: "index", label: "#", width: 55 },
  { prop: "name", label: "社区", search: { el: "input" }, minWidth: 150 },
  {
    prop: "algorithm",
    label: "算法",
    width: 120,
    search: { el: "input" }
  },
  { prop: "modularity", label: "模块度", width: 90 },
  { prop: "cohesion", label: "内聚度", width: 90 },
  { prop: "size", label: "规模", width: 70 },
  { prop: "skills", label: "技能", minWidth: 240 },
  { prop: "suggestedJob", label: "建议岗位", minWidth: 140 },
  { prop: "matchedRules", label: "命中规则", minWidth: 200 },
  {
    prop: "status",
    label: "状态",
    width: 100,
    enum: [
      { label: "候选", value: "candidate" },
      { label: "已过滤", value: "filtered" },
      { label: "待复核", value: "needs_review" },
      { label: "已晋升", value: "promoted" },
      { label: "已驳回", value: "rejected" }
    ],
    search: { el: "select", props: { filterable: true } }
  },
  { prop: "confidence", label: "置信度", width: 130 },
  { prop: "lastRunAt", label: "最近发现", width: 170 },
  { prop: "operation", label: "操作", width: 150, fixed: "right" }
]);

const openDetail = (row: AnalyseCommunity.Item) => {
  current.value = row;
  visible.value = true;
};
</script>

<style scoped lang="scss">
.tag-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  justify-content: flex-start;
  width: 100%;
  text-align: left;
}

.skill-block {
  margin-top: 18px;

  .label {
    margin-bottom: 10px;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
}

:deep(.el-alert) {
  margin-bottom: 4px;
}

:deep(.el-table .cell) {
  text-align: left;
}
</style>
