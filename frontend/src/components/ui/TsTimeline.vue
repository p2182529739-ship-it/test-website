/**
 * Vertical activity timeline for submissions / behavior events.
 */

<template>
  <div class="ts-timeline">
    <p v-if="!items.length" class="ts-timeline__empty">{{ emptyText }}</p>
    <ol v-else class="ts-timeline__list">
      <li v-for="item in items" :key="item.id" class="ts-timeline__item" :data-tone="item.tone || 'neutral'">
        <span class="ts-timeline__dot" aria-hidden="true" />
        <div class="ts-timeline__body">
          <div class="ts-timeline__row">
            <span class="ts-timeline__title">{{ item.title }}</span>
            <time v-if="item.time" class="ts-timeline__time">{{ item.time }}</time>
          </div>
          <p v-if="item.detail" class="ts-timeline__detail">{{ item.detail }}</p>
          <div v-if="$slots.default" class="ts-timeline__extra">
            <slot :item="item" />
          </div>
        </div>
      </li>
    </ol>
  </div>
</template>

<script setup lang="ts">
export interface TimelineItem {
  id: string | number
  title: string
  detail?: string
  time?: string
  tone?: 'neutral' | 'info' | 'success' | 'warning' | 'danger'
}

withDefaults(
  defineProps<{
    items: TimelineItem[]
    emptyText?: string
  }>(),
  {
    emptyText: '暂无记录',
  },
)
</script>

<style scoped lang="scss">
.ts-timeline {
  &__empty {
    margin: 0;
    padding: 12px 0;
    font-size: 13px;
    color: var(--ts-text-muted);
  }

  &__list {
    margin: 0;
    padding: 0;
    list-style: none;
  }

  &__item {
    position: relative;
    display: grid;
    grid-template-columns: 16px 1fr;
    gap: 10px;
    padding: 0 0 16px;

    &:last-child {
      padding-bottom: 0;
    }

    &:not(:last-child)::before {
      content: '';
      position: absolute;
      left: 7px;
      top: 14px;
      bottom: 0;
      width: 1px;
      background: var(--ts-border-color);
    }
  }

  &__dot {
    width: 10px;
    height: 10px;
    margin-top: 4px;
    margin-left: 3px;
    border-radius: 50%;
    background: var(--ts-text-muted);
    box-shadow: 0 0 0 3px var(--ts-bg-card);
  }

  &__item[data-tone='info'] .ts-timeline__dot {
    background: var(--ts-accent);
  }

  &__item[data-tone='success'] .ts-timeline__dot {
    background: #16a34a;
  }

  &__item[data-tone='warning'] .ts-timeline__dot {
    background: #d97706;
  }

  &__item[data-tone='danger'] .ts-timeline__dot {
    background: #dc2626;
  }

  &__body {
    min-width: 0;
  }

  &__row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
  }

  &__title {
    font-size: 13px;
    font-weight: 600;
    color: var(--ts-text-primary);
  }

  &__time {
    flex-shrink: 0;
    font-family: var(--ts-font-mono);
    font-size: 11px;
    color: var(--ts-text-muted);
  }

  &__detail {
    margin: 4px 0 0;
    font-size: 12px;
    line-height: 1.5;
    color: var(--ts-text-secondary);
  }

  &__extra {
    margin-top: 8px;
  }
}
</style>
