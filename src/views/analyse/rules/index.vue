<template>
  <div class="table-box">
    <ProTable ref="proTable" :columns="columns" :request-api="getRuleListApi">
      <template #tableHeader>
        <el-button type="primary" :icon="CirclePlus" @click="openDrawer('新增')">新建规则</el-button>
      </template>
      <template #enabled="scope">
        <el-switch
          :model-value="scope.row.enabled"
          @change="(val: string | number | boolean) => toggle(scope.row, Boolean(val))"
        />
      </template>
      <template #action="scope">
        <el-tag :type="actionTag[scope.row.action]" effect="plain">{{ actionLabel[scope.row.action] }}</el-tag>
      </template>
      <template #conditions="scope">
        <div class="cond-cell">
          <div v-for="(c, idx) in scope.row.conditions" :key="idx" class="cond-pill">
            <span class="field">{{ c.field }}</span>
            <span class="op">{{ operatorLabel[c.operator] }}</span>
            <span class="val">{{ c.value }}</span>
          </div>
        </div>
      </template>
      <template #operation="scope">
        <el-button type="primary" link :icon="EditPen" @click="openDrawer('编辑', scope.row)">编辑</el-button>
        <el-button type="danger" link :icon="Delete" @click="remove(scope.row)">删除</el-button>
      </template>
    </ProTable>

    <el-drawer v-model="visible" :title="`${drawerTitle}筛选规则`" size="560px">
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="100px">
        <el-form-item label="规则名称" prop="name">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="优先级" prop="priority">
          <el-input-number v-model="form.priority" :min="1" :max="100" />
        </el-form-item>
        <el-form-item label="动作" prop="action">
          <el-radio-group v-model="form.action">
            <el-radio value="promote">晋升候选</el-radio>
            <el-radio value="review">进入复核</el-radio>
            <el-radio value="discard">丢弃</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="条件">
          <div class="cond-editor">
            <div class="cond-head">
              <span>字段</span>
              <span>运算符</span>
              <span>阈值</span>
              <span />
            </div>
            <div v-for="(c, idx) in form.conditions" :key="idx" class="cond-row">
              <el-input v-model="c.field" placeholder="如 modularity" />
              <el-select v-model="c.operator">
                <el-option label=">=" value="gte" />
                <el-option label="<=" value="lte" />
                <el-option label="=" value="eq" />
                <el-option label="包含" value="contains" />
                <el-option label="属于" value="in" />
              </el-select>
              <el-input v-model="c.value" placeholder="阈值" />
              <el-button type="danger" link @click="form.conditions.splice(idx, 1)">删除</el-button>
            </div>
            <el-button type="primary" link @click="addCondition">+ 添加条件</el-button>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="tsx" name="analyseRules">
import { CirclePlus, Delete, EditPen } from "@element-plus/icons-vue";
import { ElMessage, FormInstance, FormRules } from "element-plus";
import { reactive, ref } from "vue";

import { AnalyseRule } from "@/api/interface/analyse";
import { deleteRuleApi, getRuleListApi, saveRuleApi, toggleRuleApi } from "@/api/modules/analyse";
import ProTable from "@/components/ProTable/index.vue";
import { ColumnProps, ProTableInstance } from "@/components/ProTable/interface";
import { useHandleData } from "@/hooks/useHandleData";

const proTable = ref<ProTableInstance>();
const visible = ref(false);
const drawerTitle = ref("新增");
const formRef = ref<FormInstance>();

const actionLabel: Record<string, string> = {
  promote: "晋升候选",
  review: "进入复核",
  discard: "丢弃"
};
const actionTag: Record<string, any> = {
  promote: "success",
  review: "warning",
  discard: "info"
};
const operatorLabel: Record<string, string> = {
  gte: "≥",
  lte: "≤",
  eq: "=",
  contains: "包含",
  in: "∈"
};

const form = reactive<Partial<AnalyseRule.Item> & { name: string; conditions: AnalyseRule.Condition[] }>({
  name: "",
  enabled: true,
  priority: 50,
  description: "",
  action: "review",
  conditions: []
});

const formRules: FormRules = {
  name: [{ required: true, message: "请输入规则名称", trigger: "blur" }],
  action: [{ required: true, message: "请选择动作", trigger: "change" }]
};

const columns = reactive<ColumnProps<AnalyseRule.Item>[]>([
  { type: "index", label: "#", width: 55 },
  { prop: "name", label: "规则", search: { el: "input" }, minWidth: 140 },
  { prop: "priority", label: "优先级", width: 90 },
  { prop: "conditions", label: "条件", minWidth: 280 },
  { prop: "action", label: "动作", width: 110 },
  {
    prop: "enabled",
    label: "启用",
    width: 90,
    enum: [
      { label: "启用", value: true },
      { label: "停用", value: false }
    ],
    search: { el: "select", props: { filterable: true } }
  },
  { prop: "hitCount", label: "命中次数", width: 100 },
  { prop: "description", label: "说明", minWidth: 200, showOverflowTooltip: true },
  { prop: "updatedAt", label: "更新时间", width: 170 },
  { prop: "operation", label: "操作", width: 140, fixed: "right" }
]);

const addCondition = () => {
  form.conditions.push({ field: "modularity", operator: "gte", value: 0.3 });
};

const openDrawer = (title: string, row?: AnalyseRule.Item) => {
  drawerTitle.value = title;
  Object.assign(form, {
    id: row?.id,
    name: row?.name || "",
    enabled: row?.enabled ?? true,
    priority: row?.priority ?? 50,
    description: row?.description || "",
    action: row?.action || "review",
    conditions: row?.conditions ? row.conditions.map(c => ({ ...c })) : [{ field: "modularity", operator: "gte", value: 0.3 }]
  });
  visible.value = true;
};

const submit = async () => {
  await formRef.value?.validate();
  const normalized = form.conditions.map(c => ({
    ...c,
    value: Number.isNaN(Number(c.value)) ? c.value : Number(c.value)
  }));
  await saveRuleApi({
    id: form.id,
    name: form.name,
    enabled: form.enabled,
    priority: form.priority,
    description: form.description,
    action: form.action,
    conditions: normalized
  });
  ElMessage.success("规则已保存");
  visible.value = false;
  proTable.value?.getTableList();
};

const toggle = async (row: AnalyseRule.Item, enabled: boolean) => {
  await toggleRuleApi(row.id, enabled);
  ElMessage.success(enabled ? "已启用" : "已停用");
  proTable.value?.getTableList();
};

const remove = async (row: AnalyseRule.Item) => {
  await useHandleData(deleteRuleApi, row.id, `删除规则【${row.name}】`);
  proTable.value?.getTableList();
};
</script>

<style scoped lang="scss">
.cond-cell {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-start;
  width: 100%;
}

.cond-pill {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  max-width: 100%;
  padding: 4px 10px;
  font-size: 12px;
  line-height: 1.4;
  background: rgba(0, 194, 184, 0.08);
  border: 1px solid rgba(0, 194, 184, 0.2);
  border-radius: 999px;

  .field {
    color: var(--el-text-color-primary);
    font-weight: 600;
  }

  .op {
    color: var(--el-color-primary);
    font-weight: 700;
  }

  .val {
    color: var(--el-text-color-secondary);
  }
}

.cond-editor {
  width: 100%;

  .cond-head,
  .cond-row {
    display: grid;
    grid-template-columns: 1.2fr 0.9fr 1fr 48px;
    gap: 8px;
    align-items: center;
    margin-bottom: 10px;
  }

  .cond-head {
    margin-bottom: 8px;
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

:deep(.el-table .cell) {
  text-align: left;
}
</style>
