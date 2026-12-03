/**
 * Compact status capsule — Primer-style label with a left color bar.
 */

<template>
  <span class="ts-status-pill" :data-tone="tone" :title="title">
    <span class="ts-status-pill__bar" aria-hidden="true" />
    <span class="ts-status-pill__label">{{ label }}</span>
  </span>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string
    tone?: 'neutral' | 'info' | 'success' | 'warning' | 'danger'
    title?: string
  }>(),
  {
    tone: 'neutral',
    title: undefined,
  },
)
</script>

<style scoped lang="scss">
.ts-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  padding: 3px 10px 3px 8px;
  border: 1px solid var(--ts-border-color);
  border-radius: 999px;
  background: var(--ts-bg-raised);
  font-size: 12px;
  line-height: 1.4;
  color: var(--ts-text-regular);
  white-space: nowrap;

  &__bar {
    width: 2px;
    height: 12px;
    border-radius: 2px;
    background: var(--ts-text-muted);
    flex-shrink: 0;
  }

  &__label {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  &[data-tone='info'] {
    color: #1e40af;
    background: rgb(29 78 216 / 7%);
    border-color: rgb(29 78 216 / 18%);

    .ts-status-pill__bar {
      background: var(--ts-accent);
    }
  }

  &[data-tone='success'] {
    color: #166534;
    background: rgb(22 163 74 / 8%);
    border-color: rgb(22 163 74 / 20%);

    .ts-status-pill__bar {
      background: #16a34a;
    }
  }

  &[data-tone='warning'] {
    color: #92400e;
    background: rgb(217 119 6 / 9%);
    border-color: rgb(217 119 6 / 22%);

    .ts-status-pill__bar {
      background: #d97706;
    }
  }

  &[data-tone='danger'] {
    color: #991b1b;
    background: rgb(220 38 38 / 8%);
    border-color: rgb(220 38 38 / 20%);

    .ts-status-pill__bar {
      background: #dc2626;
    }
  }
}
</style>
