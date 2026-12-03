/**
 * Question navigator (answer sheet): shows every question, its answer state
 * and lets the user jump between questions.
 */

<template>
  <div class="question-navigator">
    <div class="question-navigator__header">
      <span class="question-navigator__title">答题卡</span>
      <span class="question-navigator__summary">
        已答 {{ answeredCount }} / {{ total }}
      </span>
    </div>

    <div class="question-navigator__grid">
      <button
        v-for="(item, index) in questions"
        :key="item.id"
        type="button"
        class="question-navigator__item"
        :class="itemClass(item, index)"
        :title="`第 ${index + 1} 题 · ${item.title}`"
        @click="emit('select', index)"
      >
        {{ index + 1 }}
      </button>
    </div>

    <div class="question-navigator__legend">
      <span><i class="question-navigator__dot question-navigator__dot--current" />当前</span>
      <span><i class="question-navigator__dot question-navigator__dot--answered" />已答</span>
      <span><i class="question-navigator__dot question-navigator__dot--unsaved" />未保存</span>
      <span><i class="question-navigator__dot" />未答</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { ExamQuestionItem } from '@/api/types'

const props = defineProps<{
  questions: ExamQuestionItem[]
  currentIndex: number
  answeredIds: Set<number>
  unsavedIds: Set<number>
}>()

const emit = defineEmits<{
  (event: 'select', index: number): void
}>()

// Computed so the counters react to answer changes.
const answeredCount = computed(() => props.answeredIds.size)
const total = computed(() => props.questions.length)

function itemClass(item: ExamQuestionItem, index: number): Record<string, boolean> {
  const isCurrent = index === props.currentIndex
  const isAnswered = props.answeredIds.has(item.id)
  const isUnsaved = props.unsavedIds.has(item.id)

  return {
    'question-navigator__item--current': isCurrent,
    'question-navigator__item--answered': isAnswered && !isCurrent,
    'question-navigator__item--unsaved': isUnsaved,
  }
}
</script>

<style scoped lang="scss">
.question-navigator {
  &__header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: var(--ts-space-md);
  }

  &__title {
    font-size: 14px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  &__summary {
    font-size: 12px;
    color: var(--ts-text-secondary);
  }

  &__grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(36px, 1fr));
    gap: var(--ts-space-sm);
  }

  &__item {
    width: 100%;
    aspect-ratio: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    font-family: var(--ts-font-mono);
    font-size: 13px;
    border: 1px solid var(--ts-border-color);
    border-radius: 8px;
    background: #fff;
    color: var(--ts-text-regular);
    cursor: pointer;
    transition:
      transform var(--ts-duration-fast) var(--ts-ease-out),
      background-color var(--ts-duration-fast) ease,
      border-color var(--ts-duration-fast) ease;

    &:hover {
      border-color: var(--ts-accent);
      color: var(--ts-accent);
    }

    &:active {
      transform: scale(0.94);
    }

    &--current {
      background: var(--ts-accent);
      border-color: var(--ts-accent);
      color: #fff;
    }

    &--answered {
      background: var(--ts-bg-raised);
      border-color: rgb(26 158 84 / 30%);
      color: #15803d;
    }

    &--unsaved {
      border-color: rgb(215 0 21 / 45%);
      color: #d70015;
      animation: ts-timer-pulse 1.4s ease-in-out infinite;
    }
  }

  &__legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--ts-space-md);
    margin-top: var(--ts-space-lg);
    padding-top: var(--ts-space-md);
    border-top: 1px solid var(--ts-border-color);
    font-size: 12px;
    color: var(--ts-text-secondary);

    span {
      display: flex;
      align-items: center;
      gap: var(--ts-space-xs);
    }
  }

  &__dot {
    display: inline-block;
    width: 10px;
    height: 10px;
    border: 1px solid var(--ts-border-color);
    border-radius: 2px;

    &--current {
      background-color: var(--ts-color-primary);
      border-color: var(--ts-color-primary);
    }

    &--answered {
      background-color: var(--el-color-success-light-9);
      border-color: var(--el-color-success-light-7);
    }

    &--unsaved {
      border-color: var(--ts-color-danger);
    }
  }
}
</style>
