/**
 * UI preference store: magnifier HUD and sidebar collapse.
 */
import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

const MAGNIFIER_KEY = 'ts_magnifier_enabled'
const SIDEBAR_KEY = 'ts_sidebar_collapsed'

function readBool(key: string, defaultValue: boolean): boolean {
  try {
    const raw = localStorage.getItem(key)
    if (raw === null) return defaultValue
    return raw !== 'false'
  } catch {
    return defaultValue
  }
}

function writeBool(key: string, value: boolean): void {
  try {
    localStorage.setItem(key, String(value))
  } catch {
    /* ignore */
  }
}

function applyMagnifierClass(enabled: boolean): void {
  document.documentElement.classList.toggle('magnifier-off', !enabled)
}

export const useUiStore = defineStore('ui', () => {
  const magnifierEnabled = ref(readBool(MAGNIFIER_KEY, false))
  const sidebarCollapsed = ref(readBool(SIDEBAR_KEY, false))

  applyMagnifierClass(magnifierEnabled.value)

  watch(magnifierEnabled, (enabled) => {
    writeBool(MAGNIFIER_KEY, enabled)
    applyMagnifierClass(enabled)
  })

  watch(sidebarCollapsed, (collapsed) => {
    writeBool(SIDEBAR_KEY, collapsed)
  })

  function toggleMagnifier(): void {
    magnifierEnabled.value = !magnifierEnabled.value
  }

  function toggleSidebar(): void {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  return {
    magnifierEnabled,
    sidebarCollapsed,
    toggleMagnifier,
    toggleSidebar,
  }
})
