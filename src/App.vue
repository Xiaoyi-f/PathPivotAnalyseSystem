<template>
  <el-config-provider :locale="locale" :size="assemblySize" :button="buttonConfig">
    <router-view></router-view>
  </el-config-provider>
</template>

<script setup lang="ts">
import { ElConfigProvider } from "element-plus";
import en from "element-plus/es/locale/lang/en";
import zhCn from "element-plus/es/locale/lang/zh-cn";
import { computed, onMounted, reactive } from "vue";
import { useI18n } from "vue-i18n";

import { useTheme } from "@/hooks/useTheme";
import { useGlobalStore } from "@/stores/modules/global";
import { getBrowserLang } from "@/utils";

import { LanguageType } from "./stores/interface";

const globalStore = useGlobalStore();

// init theme（允许用户切换亮/暗，默认暗色由 store 控制）
const { initTheme } = useTheme();
globalStore.setGlobalState("assemblySize", "small");
globalStore.setGlobalState("language", "zh");
initTheme();

// init language：固定中文
const i18n = useI18n();
onMounted(() => {
  i18n.locale.value = "zh";
  globalStore.setGlobalState("language", "zh" as LanguageType);
});

// element language
const locale = computed(() => {
  if (globalStore.language == "zh") return zhCn;
  if (globalStore.language == "en") return en;
  return getBrowserLang() == "zh" ? zhCn : en;
});

// element assemblySize
const assemblySize = computed(() => globalStore.assemblySize);

// element button config
const buttonConfig = reactive({ autoInsertSpace: false });
</script>
