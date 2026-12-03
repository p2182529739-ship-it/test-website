/**
 * Tracks the mouse position with rAF-throttled updates.
 *
 * Exposes viewport coordinates, the hover kind under the cursor and the
 * pressed state. The HUD cursor uses these to morph between idle / hover /
 * active states. Disabled entirely on touch devices or reduced-motion.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

export type HoverKind = 'nav' | 'action' | 'view' | null

const NAV_SELECTOR = 'a, .el-menu-item'
const ACTION_SELECTOR =
  'button, .el-button, .el-switch, .el-pagination .el-pager li, input, select, textarea, [role="button"]'
const VIEW_SELECTOR =
  '.el-card, .el-table__row, [data-magnify], .ts-glass, .ts-pressable'

function kindOf(target: HTMLElement | null): HoverKind {
  if (!target?.closest) return null
  if (target.closest(NAV_SELECTOR)) return 'nav'
  if (target.closest(ACTION_SELECTOR)) return 'action'
  if (target.closest(VIEW_SELECTOR)) return 'view'
  return null
}

export function useMousePosition() {
  const x = ref(-100)
  const y = ref(-100)
  /** Coarse hover flag kept for backwards-compat with existing callers. */
  const hovering = ref(false)
  const hoverKind = ref<HoverKind>(null)
  const pressed = ref(false)
  const visible = ref(false)
  const finePointer = ref(false)

  let raf = 0
  let pendingX = -100
  let pendingY = -100
  let scheduled = false

  function applyPending(): void {
    scheduled = false
    x.value = pendingX
    y.value = pendingY
  }

  function queueApply(): void {
    if (!scheduled) {
      scheduled = true
      raf = requestAnimationFrame(applyPending)
    }
  }

  function onMove(event: MouseEvent): void {
    pendingX = event.clientX
    pendingY = event.clientY
    visible.value = true

    const kind = kindOf(event.target as HTMLElement | null)
    hoverKind.value = kind
    hovering.value = kind !== null
    queueApply()
  }

  function onDown(): void {
    pressed.value = true
  }

  function onUp(): void {
    pressed.value = false
  }

  function onLeave(): void {
    visible.value = false
    hovering.value = false
    hoverKind.value = null
    pressed.value = false
  }

  onMounted(() => {
    finePointer.value =
      window.matchMedia?.('(pointer: fine)').matches &&
      !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (!finePointer.value) return
    window.addEventListener('mousemove', onMove, { passive: true })
    window.addEventListener('mousedown', onDown, { passive: true })
    window.addEventListener('mouseup', onUp, { passive: true })
    document.documentElement.addEventListener('mouseleave', onLeave)
  })

  onBeforeUnmount(() => {
    cancelAnimationFrame(raf)
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mousedown', onDown)
    window.removeEventListener('mouseup', onUp)
    document.documentElement.removeEventListener('mouseleave', onLeave)
  })

  return { x, y, hovering, hoverKind, pressed, visible, finePointer }
}
