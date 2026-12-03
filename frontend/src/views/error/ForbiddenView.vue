<template>
  <div class="error-wrap">
    <el-card class="error-view">
      <el-result icon="warning" title="403" sub-title="没有权限访问该页面">
        <template #extra>
          <el-button type="primary" @click="goHome">返回首页</el-button>
        </template>
      </el-result>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

import { RoutePaths } from '@/router/routes'

const router = useRouter()

function goHome(): void {
  void router.replace(RoutePaths.home)
}
</script>

<style scoped lang="scss">
.error-wrap {
  width: 100%;
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(16px, 3vw, 40px);
}

.error-view {
  width: 100%;
  max-width: min(520px, 100%);
  border-radius: 22px;
}
</style>
