<template>
  <el-dropdown trigger="click" :teleported="false">
    <div class="more-button">
      <i :class="'iconfont icon-xiala'"></i>
    </div>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item @click="refresh">
          <el-icon><Refresh /></el-icon>{{ $t("tabs.refresh") }}
        </el-dropdown-item>
        <el-dropdown-item @click="maximize">
          <el-icon><FullScreen /></el-icon>{{ $t("tabs.maximize") }}
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup lang="ts">
import { inject, nextTick } from "vue";
import { useRoute } from "vue-router";

import { useGlobalStore } from "@/stores/modules/global";
import { useKeepAliveStore } from "@/stores/modules/keepAlive";

const route = useRoute();
const globalStore = useGlobalStore();
const keepAliveStore = useKeepAliveStore();

const refreshCurrentPage = inject<(val: boolean) => void>("refresh");

const refresh = () => {
  setTimeout(() => {
    if (route.meta.isKeepAlive) {
      keepAliveStore.removeKeepAliveName(route.fullPath as string);
    }

    if (refreshCurrentPage) {
      refreshCurrentPage(false);
      nextTick(() => {
        if (route.meta.isKeepAlive) {
          keepAliveStore.addKeepAliveName(route.fullPath as string);
        }
        refreshCurrentPage(true);
      });
    }
  }, 0);
};

const maximize = () => {
  globalStore.setGlobalState("maximize", true);
};
</script>

<style scoped lang="scss">
@use "../index";
</style>
