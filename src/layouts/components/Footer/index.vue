<template>
  <div class="footer flx-center">
    <a href="javascript:void(0)"> {{ year }} © Analysis </a>
  </div>
</template>

<script setup lang="ts">
const year = new Date().getFullYear();
</script>

<style scoped lang="scss">
@use "./index";
</style>
