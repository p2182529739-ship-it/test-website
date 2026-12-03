/**
 * Global Escape → navigate back one page.
 *
 * Skips when the user is typing, an Element Plus overlay is open, or the
 * current route opts out via `meta.escBack === false`.
 */

import { onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { RoutePaths } from '@/router/routes'

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  if (target.isContentEditable) return true
  return Boolean(target.closest('input, textarea, select, [contenteditable="true"]'))
}

function isVisible(el: Element): boolean {
  if (!(el instanceof HTMLElement)) return false
  const style = window.getComputedStyle(el)
  return style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0'
}

function hasBlockingOverlay(): boolean {
  // Dialog / drawer / message-box / image viewer / full-screen loading.
  for (const el of document.querySelectorAll('.el-overlay, .el-image-viewer__wrapper, .el-loading-mask')) {
    if (isVisible(el)) return true
  }
  // Open select / date-picker / dropdown / popconfirm — Esc should close them first.
  for (const el of document.querySelectorAll(
    '.el-select__popper, .el-picker__popper, .el-dropdown__popper, .el-popover, .el-popconfirm',
  )) {
    if (el.getAttribute('aria-hidden') === 'true') continue
    if (isVisible(el)) return true
  }
  return false
}

function canGoBackInApp(): boolean {
  const state = window.history.state as { back?: unknown } | null
  return state?.back != null
}

/**
 * Installs a document-level Escape listener for the lifetime of the
 * calling component (typically the root App).
 */
export function useEscBack(): void {
  const router = useRouter()
  const route = useRoute()

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' && event.code !== 'Escape') return
    if (event.defaultPrevented || event.isComposing) return
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
    if (route.meta.escBack === false) return
    if (isTypingTarget(event.target)) return
    if (hasBlockingOverlay()) return

    event.preventDefault()

    if (canGoBackInApp()) {
      router.back()
      return
    }

    // First page in history: fall back to home (or stay on auth screens).
    if (route.meta.blank || route.path === RoutePaths.home) return
    void router.push(RoutePaths.home)
  }

  onMounted(() => {
    window.addEventListener('keydown', onKeydown)
  })

  onUnmounted(() => {
    window.removeEventListener('keydown', onKeydown)
  })
}
