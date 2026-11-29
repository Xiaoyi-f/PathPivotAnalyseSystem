<template>
  <div class="message">
    <el-popover placement="bottom" :width="360" trigger="click">
      <template #reference>
        <el-badge :value="unreadCount || undefined" :hidden="unreadCount === 0" :max="99" class="message-badge">
          <i class="iconfont icon-xiaoxi toolBar-icon"></i>
        </el-badge>
      </template>

      <div class="message-panel">
        <div class="message-toolbar">
          <span class="toolbar-title">消息中心</span>
          <el-button type="primary" link :disabled="!unreadCount" @click="markAllRead">一键已读</el-button>
        </div>

        <el-tabs v-model="activeName">
          <el-tab-pane :label="`告警(${alarmList.length})`" name="alarm">
            <div v-if="alarmList.length" class="message-list">
              <div v-for="item in alarmList" :key="item.id" class="message-item" :class="{ unread: !item.read }">
                <span v-if="!item.read" class="unread-dot" />
                <img :src="item.icon" alt="" class="message-icon" />
                <div class="message-content">
                  <span class="message-title">{{ item.title }}</span>
                  <span class="message-date">{{ item.time }}</span>
                </div>
              </div>
            </div>
            <div v-else class="message-empty">
              <img src="@/assets/images/notData.png" alt="notData" />
              <div>暂无告警消息</div>
            </div>
          </el-tab-pane>

          <el-tab-pane :label="`批跑(${batchList.length})`" name="batch">
            <div v-if="batchList.length" class="message-list">
              <div v-for="item in batchList" :key="item.id" class="message-item" :class="{ unread: !item.read }">
                <span v-if="!item.read" class="unread-dot" />
                <img :src="item.icon" alt="" class="message-icon" />
                <div class="message-content">
                  <span class="message-title">{{ item.title }}</span>
                  <span class="message-date">{{ item.time }}</span>
                </div>
              </div>
            </div>
            <div v-else class="message-empty">
              <img src="@/assets/images/notData.png" alt="notData" />
              <div>暂无批跑消息</div>
            </div>
          </el-tab-pane>

          <el-tab-pane :label="`复核(${reviewList.length})`" name="review">
            <div v-if="reviewList.length" class="message-list">
              <div v-for="item in reviewList" :key="item.id" class="message-item" :class="{ unread: !item.read }">
                <span v-if="!item.read" class="unread-dot" />
                <img :src="item.icon" alt="" class="message-icon" />
                <div class="message-content">
                  <span class="message-title">{{ item.title }}</span>
                  <span class="message-date">{{ item.time }}</span>
                </div>
              </div>
            </div>
            <div v-else class="message-empty">
              <img src="@/assets/images/notData.png" alt="notData" />
              <div>暂无复核消息</div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-popover>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from "element-plus"
import { computed, onMounted, ref } from "vue"

import { getAlgorithmOverviewApi, getReviewListApi, getTrendOverviewApi } from "@/api/modules/analyse"
import msg01 from "@/assets/images/msg01.png"
import msg02 from "@/assets/images/msg02.png"
import msg03 from "@/assets/images/msg03.png"

interface MsgItem {
  id: string
  title: string
  time: string
  icon: string
  read: boolean
  type: "alarm" | "batch" | "review"
}

const activeName = ref("alarm")
const messages = ref<MsgItem[]>([])

const alarmList = computed(() => messages.value.filter(i => i.type === "alarm"))
const batchList = computed(() => messages.value.filter(i => i.type === "batch"))
const reviewList = computed(() => messages.value.filter(i => i.type === "review"))
const unreadCount = computed(() => messages.value.filter(i => !i.read).length)

const RUN_STATUS_LABEL: Record<string, string> = {
  success: "成功",
  partial: "部分待审",
  failed: "失败",
  running: "运行中"
}

const PRIORITY_LABEL: Record<string, string> = { high: "高", medium: "中", low: "低" }

/** 消息全部来自真实接口 待复核队列 / 批跑记录 / 趋势信号 */
const buildMessages = async () => {
  const items: MsgItem[] = []

  try {
    const { data: page } = await getReviewListApi({ pageNum: 1, pageSize: 10, status: "pending" })
    for (const row of page?.list ?? []) {
      items.push({
        id: `review-${row.id}`,
        type: "review",
        title: `待复核：${row.title}（${PRIORITY_LABEL[row.priority] ?? row.priority}优先级 · 置信度 ${Math.round(row.confidence * 100)}%）`,
        time: row.createdAt,
        icon: msg01,
        read: false
      })
    }
  } catch (error) {
    console.warn("待复核消息加载失败", error)
  }

  try {
    const { data: trend } = await getTrendOverviewApi()
    for (const signal of trend?.signals ?? []) {
      if (signal.level === "info") continue
      items.push({
        id: `alarm-${signal.id}`,
        type: "alarm",
        title: signal.title,
        time: signal.at,
        icon: msg02,
        read: false
      })
    }
  } catch (error) {
    console.warn("告警消息加载失败", error)
  }

  try {
    const { data: algo } = await getAlgorithmOverviewApi()
    for (const run of (algo?.recentRuns ?? []).slice(0, 6)) {
      items.push({
        id: `batch-${run.id}`,
        type: "batch",
        title: `${run.name}：${RUN_STATUS_LABEL[run.status] ?? run.status} · ${run.durationMs}ms`,
        time: run.startedAt,
        icon: msg03,
        read: false
      })
    }
  } catch (error) {
    console.warn("批跑消息加载失败", error)
  }

  messages.value = items
}

const markAllRead = () => {
  messages.value.forEach(item => {
    item.read = true
  })
  ElMessage.success("已全部标为已读")
}

onMounted(buildMessages)
</script>

<style scoped lang="scss">
.message {
  overflow: visible;
}

.message-badge {
  display: inline-flex;
  padding-right: 4px;
  overflow: visible;
  :deep(.el-badge__content) {
    top: 2px;
    right: 2px;
    z-index: 10;
    height: 16px;
    padding: 0 5px;
    font-size: 11px;
    line-height: 16px;
    background-color: #f56c6c;
    border: none;
  }
}

.message-panel {
  .message-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 4px;
    .toolbar-title {
      font-size: 14px;
      font-weight: 600;
      color: var(--el-text-color-primary);
    }
  }
}

.message-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 240px;
  line-height: 45px;
  color: var(--el-text-color-secondary);
}

.message-list {
  display: flex;
  flex-direction: column;
  max-height: 320px;
  overflow: auto;

  .message-item {
    position: relative;
    display: flex;
    align-items: center;
    padding: 14px 0 14px 8px;
    border-bottom: 1px solid var(--el-border-color-light);

    &:last-child {
      border: none;
    }

    &.unread .message-title {
      font-weight: 600;
      color: var(--el-text-color-primary);
    }

    .unread-dot {
      position: absolute;
      top: 28px;
      left: 0;
      width: 6px;
      height: 6px;
      background: #f56c6c;
      border-radius: 50%;
    }

    .message-icon {
      width: 40px;
      height: 40px;
      margin: 0 14px 0 8px;
    }

    .message-content {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-width: 0;

      .message-title {
        margin-bottom: 5px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }

      .message-date {
        font-size: 12px;
        color: var(--el-text-color-secondary);
      }
    }
  }
}
</style>
