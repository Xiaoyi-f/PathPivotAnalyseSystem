<template>
  <div class="login-container flx-center">
    <div class="bg-grid" />
    <div class="bg-glow glow-a" />
    <div class="bg-glow glow-b" />
    <div class="login-box">
      <SwitchDark class="dark" />
      <div class="login-left">
        <div class="brand-hero">
          <div class="brand-name">Analysis</div>
          <div class="brand-sub">Job Graph Analyse</div>
          <p class="brand-desc">社区发现 · 规则筛选 · 新兴岗位证据链 · Agent 研判 · 人工复核</p>
          <div class="hero-flow">
            <span>Graph</span>
            <i />
            <span>Community</span>
            <i />
            <span>Rules</span>
            <i />
            <span>Agent</span>
            <i />
            <span>Review</span>
          </div>
        </div>
      </div>
      <div class="login-form">
        <div class="login-logo">
          <img class="login-icon" src="@/assets/images/logo.png" alt="" />
          <h2 class="logo-text">Analysis</h2>
        </div>
        <LoginForm />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="login">
import SwitchDark from "@/components/SwitchDark/index.vue";

import LoginForm from "./components/LoginForm.vue";
</script>

<style scoped lang="scss">
@use "./index";
</style>
