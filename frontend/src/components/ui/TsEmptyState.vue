/**
 * Empty state with optional primary CTA (GitHub-style next action).
 */

<template>
  <div class="ts-empty-state">
    <p class="ts-empty-state__title">{{ title }}</p>
    <p v-if="description" class="ts-empty-state__desc">{{ description }}</p>
    <div v-if="$slots.action || actionLabel" class="ts-empty-state__action">
      <slot name="action">
        <el-button type="primary" @click="emit('action')">{{ actionLabel }}</el-button>
      </slot>
    </div>
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string
    description?: string
    actionLabel?: string
  }>(),
  {
    description: undefined,
    actionLabel: undefined,
  },
)

const emit = defineEmits<{
  (event: 'action'): void
}>()
</script>

<style scoped lang="scss">
.ts-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 48px 16px;
  text-align: center;

  &__title {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
    color: var(--ts-text-primary);
  }

  &__desc {
    margin: 0;
    max-width: 360px;
    font-size: 13px;
    line-height: 1.6;
    color: var(--ts-text-secondary);
  }

  &__action {
    margin-top: 12px;
  }
}
</style>
