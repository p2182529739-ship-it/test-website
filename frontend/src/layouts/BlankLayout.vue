/**
 * Layout for pages that do not need the application chrome (login, register,
 * error pages).
 */

<template>
  <div class="blank-layout">
    <slot />
    <el-tooltip
      :content="ui.magnifierEnabled ? '关闭鼠标悬浮放大' : '开启鼠标悬浮放大'"
      placement="left"
    >
      <el-switch
        v-model="ui.magnifierEnabled"
        class="blank-layout__magnifier"
        active-text="悬浮放大"
      />
    </el-tooltip>
  </div>
</template>

<script setup lang="ts">
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
</script>

<style scoped lang="scss">
.blank-layout {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: var(--ts-space-xl);
}

.blank-layout__magnifier {
  position: fixed;
  right: var(--ts-space-xl);
  bottom: var(--ts-space-xl);
  z-index: 100;
}
</style>
