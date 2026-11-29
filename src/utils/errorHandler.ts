/**
 * @description 全局代码错误捕捉（静默记录，避免大屏点击/图表 resize 弹出干扰通知）
 * */
const errorHandler = (error: any) => {
  // 过滤 HTTP 请求错误
  if (error?.status || error?.status == 0) return false;
  // 过滤常见无害运行时噪音（ECharts dispose / resize / 点击冒泡）
  const msg = String(error?.message || error || "");
  if (
    msg.includes("dispose") ||
    msg.includes("Can't get DOM width") ||
    msg.includes("undefined") ||
    msg.includes("null")
  ) {
    if (import.meta.env.DEV) console.warn("[silent]", error);
    return false;
  }
  if (import.meta.env.DEV) console.error(error);
  return false;
};

export default errorHandler;
