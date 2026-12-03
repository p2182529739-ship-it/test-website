/**
 * Root component: renders the active route and the global loading mask.
 */

<template>
  <el-config-provider :locale="zhCn">
    <router-view />
    <CursorMagnifier />

    <div v-if="bootstrapping" class="app-loading">
      <el-icon class="app-loading__icon" :size="32"><Loading /></el-icon>
      <span>正在加载…</span>
    </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { Loading } from '@element-plus/icons-vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { onMounted, onUnmounted, ref, watch } from 'vue'

import { postHeartbeat } from '@/api/auth'
import CursorMagnifier from '@/components/CursorMagnifier.vue'
import { useEscBack } from '@/composables/useEscBack'
import { useAuthStore } from '@/stores/auth'

const HEARTBEAT_MS = 60_000

const auth = useAuthStore()
useEscBack()

/**
 * Shows a full-screen mask until the session has been restored, so protected
 * content never flashes for an unauthenticated visitor.
 */
const bootstrapping = ref(!auth.initialized)

let heartbeatTimer: ReturnType<typeof setInterval> | null = null

async function beat(): Promise<void> {
  if (!auth.isAuthenticated || !auth.isStudent) return
  try {
    await postHeartbeat()
  } catch {
    // Presence is best-effort; auth expiry is handled by the HTTP layer.
  }
}

function stopHeartbeat(): void {
  if (heartbeatTimer) {
    clearInterval(heartbeatTimer)
    heartbeatTimer = null
  }
}

function startHeartbeat(): void {
  stopHeartbeat()
  if (!auth.isStudent || !auth.isAuthenticated) return
  void beat()
  heartbeatTimer = setInterval(() => {
    void beat()
  }, HEARTBEAT_MS)
}

watch(
  () => [auth.isAuthenticated, auth.isStudent] as const,
  () => {
    startHeartbeat()
  },
)

onMounted(async () => {
  await auth.restoreSession()
  bootstrapping.value = false
  startHeartbeat()
})

onUnmounted(() => {
  stopHeartbeat()
})
</script>

<style scoped lang="scss">
.app-loading {
  position: fixed;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--ts-space-md);
  background-color: var(--ts-bg-page);
  color: var(--ts-text-secondary);
  z-index: 2000;
}

.app-loading__icon {
  color: var(--ts-color-primary);
  animation: app-loading-spin 1s linear infinite;
}

@keyframes app-loading-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
