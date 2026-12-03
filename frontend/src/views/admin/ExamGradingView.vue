/**
 * Admin manual grading queue for SHORT_ANSWER / PROGRAMMING items.
 * SHORT_ANSWER shows keyword/similarity suggested score; Tab adopts it.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">人工阅卷</h2>
        <p class="ts-page-subtitle">
          考试 #{{ examId }} · 待阅 {{ items.length }} 题
          <span v-if="hasSuggestions" class="grading-hint">问答题可按 Tab 采用建议分</span>
        </p>
      </div>
      <div>
        <el-button @click="goAttempts">作答列表</el-button>
        <el-button type="primary" :loading="exporting" @click="handleExport">导出成绩</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never">
      <el-empty v-if="!loading && items.length === 0" description="暂无待阅卷题目" />
      <div v-else class="grading-list">
        <article
          v-for="item in items"
          :key="`${item.attempt_id}-${item.exam_question_id}`"
          class="grading-item"
        >
          <header>
            <strong>{{ item.username || item.user_id }}</strong>
            <span class="ts-mono">作答 #{{ item.attempt_id }} · 第 {{ item.position }} 题</span>
            <el-tag size="small" effect="plain">{{ questionTypeLabel(item.type) }}</el-tag>
            <span>满分 {{ item.score }}</span>
          </header>
          <h3>{{ item.title }}</h3>
          <p><strong>学生答案：</strong>{{ formatAnswer(item.type, item.student_answer) }}</p>
          <p><strong>参考答案：</strong>{{ formatAnswer(item.type, item.reference_answer) }}</p>
          <ul v-if="item.qa_rubrics?.length" class="grading-rubrics">
            <li v-for="(rubric, index) in item.qa_rubrics" :key="index">
              {{ rubric.title }}（{{ rubric.points }} 分）
              <span v-if="rubric.description"> — {{ rubric.description }}</span>
              <span
                v-if="rubricAward(item, index) != null"
                class="grading-rubric-hit"
              >
                · 建议给 {{ rubricAward(item, index) }} 分
              </span>
            </li>
          </ul>

          <div
            v-if="item.score_suggestion"
            class="grading-suggest"
            :class="{ 'is-applied': isSuggestionApplied(item) }"
          >
            <span class="grading-suggest__score">建议 {{ item.score_suggestion.suggested_score }} 分</span>
            <span class="grading-suggest__summary">{{ item.score_suggestion.summary }}</span>
            <el-button
              link
              type="primary"
              :disabled="isSuggestionApplied(item)"
              @click="applySuggestion(item)"
            >
              {{ isSuggestionApplied(item) ? '已采用' : '采用' }}
            </el-button>
            <kbd v-if="!isSuggestionApplied(item)">Tab</kbd>
          </div>

          <div class="grading-form" @keydown.tab="onScoreTab($event, item)">
            <el-input-number
              v-model="scores[keyOf(item)]"
              :min="0"
              :max="item.score"
              controls-position="right"
            />
            <el-input
              :ref="(el) => setCommentInputRef(keyOf(item), el)"
              v-model="comments[keyOf(item)]"
              placeholder="评语（可选）"
              style="max-width: 360px"
            />
            <el-button type="primary" :loading="savingKey === keyOf(item)" @click="grade(item)">
              提交评分
            </el-button>
          </div>
        </article>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  createScoreExport,
  downloadScoreExport,
  listPendingGrading,
  submitManualGrade,
} from '@/api/exams'
import type { PendingGradeItem } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatAnswer } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const examId = Number(route.params.id)

const items = ref<PendingGradeItem[]>([])
const loading = ref(false)
const exporting = ref(false)
const savingKey = ref('')
const error = ref('')
const scores = reactive<Record<string, number>>({})
const comments = reactive<Record<string, string>>({})
const commentInputRefs = new Map<string, unknown>()

const hasSuggestions = computed(() =>
  items.value.some((item) => item.type === 'SHORT_ANSWER' && item.score_suggestion),
)

function keyOf(item: PendingGradeItem): string {
  return `${item.attempt_id}:${item.exam_question_id}`
}

function setCommentInputRef(key: string, el: unknown): void {
  if (el) commentInputRefs.set(key, el)
  else commentInputRefs.delete(key)
}

function suggestionOf(item: PendingGradeItem): number | null {
  if (item.type !== 'SHORT_ANSWER' || !item.score_suggestion) return null
  return item.score_suggestion.suggested_score
}

function isSuggestionApplied(item: PendingGradeItem): boolean {
  const suggested = suggestionOf(item)
  if (suggested == null) return false
  return scores[keyOf(item)] === suggested
}

function rubricAward(item: PendingGradeItem, index: number): number | null {
  const hit = item.score_suggestion?.rubric_hits?.[index]
  return hit ? hit.awarded : null
}

function applySuggestion(item: PendingGradeItem): void {
  const suggested = suggestionOf(item)
  if (suggested == null) return
  scores[keyOf(item)] = suggested
  ElMessage.success(`已填入建议分 ${suggested}`)
}

function focusComment(key: string): void {
  const raw = commentInputRefs.get(key) as { focus?: () => void; $el?: HTMLElement } | undefined
  if (!raw) return
  if (typeof raw.focus === 'function') {
    raw.focus()
    return
  }
  const input = raw.$el?.querySelector?.('input, textarea') as HTMLElement | null | undefined
  input?.focus()
}

function onScoreTab(event: KeyboardEvent, item: PendingGradeItem): void {
  const suggested = suggestionOf(item)
  if (suggested == null) return
  const key = keyOf(item)
  // Only intercept Tab when focus is on the score control and suggestion not yet applied.
  const target = event.target as HTMLElement | null
  const onScore =
    target?.closest?.('.el-input-number') != null ||
    target?.classList?.contains('el-input__inner') === true
  if (!onScore) return
  if (scores[key] === suggested) return
  event.preventDefault()
  scores[key] = suggested
  ElMessage.success(`已采用建议分 ${suggested}`)
  // Move to comment after adopting.
  requestAnimationFrame(() => focusComment(key))
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listPendingGrading(examId)
    items.value = data.items
    for (const item of data.items) {
      const key = keyOf(item)
      // Do not auto-fill suggestion — admin adopts via Tab / 「采用」.
      scores[key] = item.earned_score ?? 0
      comments[key] = item.grader_comment ?? ''
    }
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function grade(item: PendingGradeItem): Promise<void> {
  const key = keyOf(item)
  savingKey.value = key
  try {
    await submitManualGrade({
      attempt_id: item.attempt_id,
      exam_question_id: item.exam_question_id,
      earned_score: scores[key] ?? 0,
      grader_comment: comments[key] || null,
    })
    ElMessage.success('已评分')
    await load()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    savingKey.value = ''
  }
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    const job = await createScoreExport(examId, { format: 'xlsx' })
    const blob = await downloadScoreExport(job.id)
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = job.file_name
    anchor.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    exporting.value = false
  }
}

function goAttempts(): void {
  void router.push(RoutePaths.adminExamAttempts(examId))
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.grading-hint {
  margin-left: 10px;
  color: var(--ts-text-secondary);
  font-size: 13px;
}

.grading-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.grading-item {
  padding-bottom: 16px;
  border-bottom: 1px solid var(--ts-border-color);

  header {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    margin-bottom: 8px;
  }

  h3 {
    margin: 0 0 8px;
  }

  p {
    margin: 0 0 6px;
    line-height: 1.6;
  }
}

.grading-rubrics {
  margin: 0 0 10px;
  padding-left: 18px;
  color: var(--ts-text-secondary);
}

.grading-rubric-hit {
  color: var(--el-color-primary);
}

.grading-suggest {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 0 0 10px;
  padding: 8px 12px;
  border: 1px dashed var(--el-color-primary-light-5);
  border-radius: 8px;
  background: color-mix(in srgb, var(--el-color-primary) 6%, transparent);

  &.is-applied {
    border-style: solid;
    opacity: 0.92;
  }

  &__score {
    font-weight: 600;
    color: var(--el-color-primary);
  }

  &__summary {
    color: var(--ts-text-secondary);
    font-size: 13px;
  }

  kbd {
    padding: 1px 6px;
    border: 1px solid var(--ts-border-color);
    border-radius: 4px;
    background: var(--ts-bg-elevated, #fff);
    font-size: 12px;
    font-family: ui-monospace, monospace;
  }
}

.grading-form {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
</style>
