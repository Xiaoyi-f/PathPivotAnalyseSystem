<template>
  <div class="tool-bar-ri">
    <div class="header-icon">
      <Message id="message" />
      <ThemeSetting id="themeSetting" />
    </div>
    <Avatar />
  </div>
</template>

<script setup lang="ts">
import Avatar from "./components/Avatar.vue";
import Message from "./components/Message.vue";
import ThemeSetting from "./components/ThemeSetting.vue";
</script>

<style scoped lang="scss">
.tool-bar-ri {
  display: flex;
  align-items: center;
  justify-content: center;
  padding-right: 25px;
  .header-icon {
    display: flex;
    align-items: center;
    margin-right: 16px;
    overflow: visible;
    & > * {
      margin-left: 21px;
      overflow: visible;
      color: var(--el-header-text-color);
    }
  }
}
</style>
