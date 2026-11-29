<template>
  <div ref="chartRef" class="echarts-box" :style="echartsStyle" />
</template>

<script setup lang="ts" name="ECharts">
import { useDebounceFn } from "@vueuse/core";
import { ECElementEvent, EChartsType } from "echarts/core";
import { storeToRefs } from "pinia";
import { computed, markRaw, nextTick, onActivated, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { useGlobalStore } from "@/stores/modules/global";

import echarts, { ECOption } from "./config";

interface Props {
  option: ECOption;
  renderer?: "canvas" | "svg";
  resize?: boolean;
  theme?: object | string;
  width?: number | string;
  height?: number | string;
  onClick?: (event: ECElementEvent) => any;
}

const props = withDefaults(defineProps<Props>(), {
  renderer: "canvas",
  resize: true
});

const echartsStyle = computed(() => {
  return props.width || props.height
    ? { height: props.height + "px", width: props.width + "px" }
    : { height: "100%", width: "100%" };
});

const chartRef = ref<HTMLDivElement | HTMLCanvasElement>();
const chartInstance = ref<EChartsType>();

const draw = () => {
  if (chartInstance.value) {
    chartInstance.value.setOption(props.option, { notMerge: true });
  }
};

watch(props, () => {
  draw();
});

const handleClick = (event: ECElementEvent) => {
  try {
    props.onClick?.(event);
  } catch (e) {
    if (import.meta.env.DEV) console.warn("[echarts click]", e);
  }
};

const init = () => {
  if (!chartRef.value) return;
  const el = chartRef.value;
  if (!el.clientWidth || !el.clientHeight) return;
  chartInstance.value = echarts.getInstanceByDom(el);

  if (!chartInstance.value) {
    chartInstance.value = markRaw(
      echarts.init(el, props.theme, {
        renderer: props.renderer
      })
    );
    if (props.onClick) chartInstance.value.on("click", handleClick);
    draw();
  }
};

const resize = () => {
  if (!chartInstance.value || !props.resize) return;
  const el = chartRef.value;
  if (!el?.clientWidth || !el?.clientHeight) return;
  try {
    chartInstance.value.resize({ animation: { duration: 300 } });
  } catch (e) {
    if (import.meta.env.DEV) console.warn("[echarts resize]", e);
  }
};

const debouncedResize = useDebounceFn(resize, 300, { maxWait: 800 });

const globalStore = useGlobalStore();
const { maximize, isCollapse, tabs, footer } = storeToRefs(globalStore);

watch(
  () => [maximize, isCollapse, tabs, footer],
  () => {
    debouncedResize();
  },
  { deep: true }
);

onMounted(() => {
  nextTick(() => init());
  window.addEventListener("resize", debouncedResize);
});

onActivated(() => {
  if (chartInstance.value) {
    chartInstance.value.resize();
  }
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", debouncedResize);
  try {
    chartInstance.value?.off("click", handleClick);
    chartInstance.value?.dispose();
  } catch (e) {
    if (import.meta.env.DEV) console.warn("[echarts dispose]", e);
  }
  chartInstance.value = undefined;
});

defineExpose({
  getInstance: () => chartInstance.value,
  resize,
  draw
});
</script>
