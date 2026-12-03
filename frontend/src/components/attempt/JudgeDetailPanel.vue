/**
 * Judge0 result summary with public-case output vs expected diff.
 */

<template>
  <div v-if="detail" class="judge-detail">
    <div class="judge-detail__summary">
      <TsStatusPill :label="summaryLabel" :tone="summaryTone" />
      <span v-if="detail.language" class="judge-detail__lang">{{ detail.language }}</span>
    </div>
    <p v-if="detail.message" class="judge-detail__message">{{ detail.message }}</p>

    <ul v-if="detail.cases?.length" class="judge-detail__cases">
      <li v-for="item in detail.cases" :key="item.index" class="judge-detail__case">
        <div class="judge-detail__case-head">
          <TsStatusPill
            :label="caseLabel(item)"
            :tone="item.passed ? 'success' : 'danger'"
          />
          <span class="judge-detail__status">{{ item.status || (item.passed ? '通过' : '未通过') }}</span>
          <span v-if="item.time != null" class="judge-detail__meta">{{ item.time }}s</span>
        </div>

        <div
          v-if="item.is_public && (hasDiff(item) || item.stdout_preview != null)"
          class="judge-detail__diff"
        >
          <div class="judge-detail__diff-col" data-side="expected">
            <div class="judge-detail__diff-label">期望</div>
            <pre class="judge-detail__diff-pre">{{ displayExpected(item) }}</pre>
          </div>
          <div class="judge-detail__diff-col" data-side="actual" :data-pass="item.passed">
            <div class="judge-detail__diff-label">实际输出</div>
            <pre class="judge-detail__diff-pre">{{ displayStdout(item) }}</pre>
          </div>
        </div>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { JudgeCaseResult, JudgeDetail } from '@/api/types'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'

const props = defineProps<{
  detail: JudgeDetail | null | undefined
}>()

const summaryTone = computed(() => {
  const status = props.detail?.status
  if (status === 'DONE' && props.detail?.passed === props.detail?.total && (props.detail?.total ?? 0) > 0) {
    return 'success' as const
  }
  if (status === 'DONE') return 'warning' as const
  if (status === 'ERROR') return 'danger' as const
  return 'info' as const
})

const summaryLabel = computed(() => {
  const detail = props.detail
  if (!detail) return ''
  if (detail.status === 'DONE') {
    return `评测完成 ${detail.passed ?? 0}/${detail.total ?? 0}`
  }
  if (detail.status === 'ERROR') return '评测失败'
  if (detail.status === 'SKIPPED') return '未自动评测'
  return '评测结果'
})

function caseLabel(item: JudgeCaseResult): string {
  const base = `用例 ${item.index}`
  return item.is_public ? base : `${base}（隐藏）`
}

function hasDiff(item: JudgeCaseResult): boolean {
  return item.expected_output != null || item.stdout_preview != null
}

function displayExpected(item: JudgeCaseResult): string {
  if (item.expected_output == null || item.expected_output === '') {
    return '（未提供期望输出预览）'
  }
  return item.expected_output
}

function displayStdout(item: JudgeCaseResult): string {
  if (item.stdout_preview == null || item.stdout_preview === '') {
    return '（无输出）'
  }
  return item.stdout_preview
}
</script>

<style scoped lang="scss">
.judge-detail {
  margin-top: var(--ts-space-md);
  display: flex;
  flex-direction: column;
  gap: var(--ts-space-sm);

  &__summary {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;
  }

  &__lang {
    font-family: var(--ts-font-mono);
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__message {
    margin: 0;
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__cases {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: var(--ts-space-sm);
  }

  &__case {
    border: 1px solid var(--ts-border-color);
    border-radius: 10px;
    padding: 10px 12px;
    background: var(--ts-bg-card);
  }

  &__case-head {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;
  }

  &__status {
    font-size: 13px;
    color: var(--ts-text-regular);
  }

  &__meta {
    color: var(--ts-text-secondary);
    font-family: var(--ts-font-mono);
    font-size: 12px;
  }

  &__diff {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-top: 10px;
  }

  &__diff-col {
    min-width: 0;
    border-radius: 8px;
    border: 1px solid var(--ts-border-color);
    overflow: hidden;

    &[data-side='expected'] {
      background: rgb(22 163 74 / 5%);
      border-color: rgb(22 163 74 / 18%);
    }

    &[data-side='actual'][data-pass='true'] {
      background: rgb(22 163 74 / 5%);
      border-color: rgb(22 163 74 / 18%);
    }

    &[data-side='actual'][data-pass='false'] {
      background: rgb(220 38 38 / 5%);
      border-color: rgb(220 38 38 / 18%);
    }
  }

  &__diff-label {
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 600;
    color: var(--ts-text-secondary);
    border-bottom: 1px solid var(--ts-border-color);
    background: rgb(17 24 39 / 2%);
  }

  &__diff-pre {
    margin: 0;
    padding: 8px;
    max-height: 160px;
    overflow: auto;
    font-family: var(--ts-font-mono);
    font-size: 12px;
    line-height: 1.5;
    white-space: pre-wrap;
    word-break: break-word;
    color: var(--ts-text-primary);
  }
}

@media (max-width: 720px) {
  .judge-detail__diff {
    grid-template-columns: 1fr;
  }
}
</style>
