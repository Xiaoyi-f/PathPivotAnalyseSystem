import { ElLoading } from "element-plus"
import { storeToRefs } from "pinia"

import { useGlobalStore } from "@/stores/modules/global"

/* 全局请求 loading */
let loadingInstance: ReturnType<typeof ElLoading.service> | undefined

/**
 * @description 开启 Loading
 * */
const startLoading = () => {
  const globalStore = useGlobalStore()
  const { isDark } = storeToRefs(globalStore)

  loadingInstance = ElLoading.service({
    fullscreen: true,
    lock: true,
    text: "Loading",
    background: isDark.value ? "rgba(0, 0, 0, 0.4)" : "rgba(255, 255, 255, 0.4)"
  })
}

/**
 * @description 结束 Loading
 * 实例可能已被销毁 必须防御 否则异常会打断调用方的 finally 让遮罩永久残留
 * */
const endLoading = () => {
  try {
    loadingInstance?.close()
  } catch {
    // 实例已销毁 忽略
  }
  loadingInstance = undefined
}

/**
 * @description 显示全屏加载
 * */
let needLoadingRequestCount = 0
export const showFullScreenLoading = () => {
  if (needLoadingRequestCount === 0) {
    try {
      startLoading()
    } catch {
      // 创建失败不计数 避免出现只加不减
      loadingInstance = undefined
      return
    }
  }
  needLoadingRequestCount++
}

/**
 * @description 隐藏全屏加载
 * */
export const tryHideFullScreenLoading = () => {
  if (needLoadingRequestCount <= 0) {
    needLoadingRequestCount = 0
    if (loadingInstance) endLoading()
    return
  }
  needLoadingRequestCount--
  if (needLoadingRequestCount === 0) {
    endLoading()
  }
}

/**
 * @description 强制清空 路由切换或异常兜底时使用
 * */
export const resetFullScreenLoading = () => {
  needLoadingRequestCount = 0
  if (loadingInstance) endLoading()
}
