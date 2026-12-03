/**
 * Optional cursor accent: a small dot and a soft trailing ring.
 * Hover and press feedback use scale; native pointer interactions stay intact.
 */
<template>
  <div v-if="finePointer && ui.magnifierEnabled && visible" aria-hidden="true" class="hud">
    <div
      class="hud__core"
      :class="[{ 'is-active': pressed }, kindClass]"
      :style="{ transform: `translate(${x}px, ${y}px)` }"
    />
    <div
      class="hud__frame"
      :class="[{ 'is-active': pressed }, kindClass]"
      :style="{ transform: `translate(${frameX}px, ${frameY}px)` }"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { useMousePosition } from '@/composables/useMousePosition'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const { x, y, hoverKind, pressed, visible, finePointer } = useMousePosition()

const kindClass = computed(() => {
  switch (hoverKind.value) {
    case 'nav':
      return 'is-nav'
    case 'action':
      return 'is-action'
    case 'view':
      return 'is-view'
    default:
      return ''
  }
})

const frameX = ref(-100)
const frameY = ref(-100)
let raf = 0

function tick(): void {
  frameX.value += (x.value - frameX.value) * 0.28
  frameY.value += (y.value - frameY.value) * 0.28
  raf = requestAnimationFrame(tick)
}

watch([x, y], ([nx, ny]) => {
  if (frameX.value < -50) {
    frameX.value = nx
    frameY.value = ny
  }
})

onMounted(() => {
  if (!window.matchMedia?.('(pointer: fine)').matches) return
  raf = requestAnimationFrame(tick)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
})
</script>

<style scoped lang="scss">
.hud {
  position: fixed;
  inset: 0;
  z-index: 3000;
  pointer-events: none;
}

.hud__core,
.hud__frame {
  position: fixed;
  top: 0;
  left: 0;
  pointer-events: none;
  will-change: transform;
}

.hud__core {
  width: 4px;
  height: 4px;
  margin: -2px 0 0 -2px;
  border-radius: 50%;
  background: var(--ts-accent);
  opacity: 0.65;
}

/* The ring scales independently of its cursor-position transform. */
.hud__frame::before {
  content: '';
  display: block;
  width: 28px;
  height: 28px;
  margin: -14px 0 0 -14px;
  border: 1px solid rgb(29 78 216 / 28%);
  border-radius: 50%;
  background: rgb(29 78 216 / 3%);
  transition:
    transform 160ms var(--ts-ease-out),
    border-color 160ms ease,
    background-color 160ms ease;
}

.hud__frame.is-nav::before {
  transform: scale(0.85);
}

.hud__frame.is-action::before {
  transform: scale(1.2);
  border-color: rgb(29 78 216 / 45%);
  background: rgb(29 78 216 / 6%);
}

.hud__frame.is-view::before {
  transform: scale(1.1);
}

.hud__frame.is-active::before {
  transform: scale(0.65);
  border-color: var(--ts-accent);
}

@media (prefers-reduced-motion: reduce) {
  .hud {
    display: none;
  }
}
</style>
