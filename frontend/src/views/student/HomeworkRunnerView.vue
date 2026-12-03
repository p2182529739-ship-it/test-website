/**
 * Student homework runner: sticky status + Run/Submit action bar + submission timeline.
 */

<template>
  <div v-loading="loading" class="ts-page homework-runner">
    <header class="homework-runner__header">
      <div class="homework-runner__title">
        <h2>{{ detail?.title || '作业作答' }}</h2>
        <TsStatusPill
          v-if="detail"
          :label="`第 ${(currentIndex || 0) + 1}/${detail.questions.length} 题`"
          tone="info"
        />
        <TsStatusPill
          v-if="detail?.due_at"
          :label="`截止 ${formatDateTime(detail.due_at)}`"
          :tone="dueTone"
        />
        <TsStatusPill
          v-if="detail?.max_submissions"
          :label="`每题最多 ${detail.max_submissions} 次`"
          tone="neutral"
        />
      </div>
      <el-button @click="router.push(RoutePaths.homeworks)">返回作业列表</el-button>
    </header>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-else-if="detail">
      <div class="homework-runner__layout">
        <aside class="homework-runner__nav">
          <button
            v-for="(q, index) in detail.questions"
            :key="q.id"
            type="button"
            class="homework-runner__nav-btn"
            :data-active="index === currentIndex"
            @click="currentIndex = index"
          >
            <span class="homework-runner__nav-index">{{ index + 1 }}</span>
            <span class="homework-runner__nav-label">{{ q.title || `第 ${index + 1} 题` }}</span>
          </button>
        </aside>

        <main v-if="current" class="homework-runner__main">
          <el-card shadow="never">
            <div class="homework-runner__meta">
              <TsStatusPill :label="questionTypeLabel(current.type as any)" tone="info" />
              <span>{{ current.score }} 分</span>
            </div>
            <h3>{{ current.title }}</h3>
            <QuestionContent
              :content="current.content || ''"
              :type="(current.type as any) || 'SINGLE_CHOICE'"
              :options="current.options || []"
              :model-value="draft"
              @update:model-value="draft = $event"
            />

            <template v-if="current.type === 'PROGRAMMING' && current.programming">
              <el-divider />
              <AnswerProgramming
                :model-value="draft"
                :allowed-languages="current.programming.allowed_languages"
                :time-limit-ms="current.programming.time_limit_ms"
                :memory-limit-kb="current.programming.memory_limit_kb"
                @update:model-value="draft = $event"
              />
            </template>

            <JudgeDetailPanel v-if="judgeDetail" :detail="judgeDetail" />

            <div class="homework-runner__action-bar">
              <el-button
                v-if="current.type === 'PROGRAMMING'"
                :loading="running"
                @click="handleRun"
              >
                运行样例
              </el-button>
              <el-button type="primary" :loading="submitting" @click="handleSubmit">
                {{ current.type === 'PROGRAMMING' ? '正式提交' : '提交本题' }}
              </el-button>
            </div>

            <el-divider />
            <h4 class="homework-runner__timeline-title">提交记录</h4>
            <TsTimeline :items="submissionTimeline" empty-text="暂无运行或提交记录" />
          </el-card>
        </main>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  getStudentHomework,
  listHomeworkQuestionSubmissions,
  runHomeworkQuestion,
  submitHomeworkQuestion,
} from '@/api/homeworks'
import type {
  AnswerValue,
  HomeworkDetail,
  HomeworkQuestionItem,
  HomeworkSubmissionRecord,
  JudgeDetail,
} from '@/api/types'
import AnswerProgramming from '@/components/attempt/AnswerProgramming.vue'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import QuestionContent from '@/components/question/QuestionContent.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import TsTimeline, { type TimelineItem } from '@/components/ui/TsTimeline.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const homeworkId = computed(() => Number(route.params.id))

const loading = ref(true)
const error = ref('')
const detail = ref<HomeworkDetail | null>(null)
const currentIndex = ref(0)
const draft = ref<AnswerValue>(null)
const running = ref(false)
const submitting = ref(false)
const judgeDetail = ref<JudgeDetail | null>(null)
const submissions = ref<HomeworkSubmissionRecord[]>([])

const current = computed<HomeworkQuestionItem | null>(
  () => detail.value?.questions[currentIndex.value] ?? null,
)

const dueTone = computed(() => {
  const due = detail.value?.due_at
  if (!due) return 'neutral' as const
  const ms = new Date(due).getTime() - Date.now()
  if (ms < 0) return 'danger' as const
  if (ms < 24 * 60 * 60 * 1000) return 'warning' as const
  return 'neutral' as const
})

const submissionTimeline = computed<TimelineItem[]>(() =>
  [...submissions.value]
    .sort((a, b) => b.id - a.id)
    .map((row) => {
      const kind = row.kind === 'RUN' ? '运行样例' : '正式提交'
      let detailText = '—'
      if (row.earned_score != null) detailText = `得分 ${row.earned_score}`
      else if (row.is_correct === true) detailText = '通过'
      else if (row.is_correct === false) detailText = '未通过'
      return {
        id: row.id,
        title: `${kind} · #${row.attempt_no}`,
        detail: detailText,
        time: formatDateTime(row.created_at),
        tone:
          row.is_correct === true
            ? ('success' as const)
            : row.is_correct === false
              ? ('danger' as const)
              : row.kind === 'RUN'
                ? ('info' as const)
                : ('neutral' as const),
      }
    }),
)

async function loadSubmissions(): Promise<void> {
  if (!detail.value || !current.value) {
    submissions.value = []
    return
  }
  submissions.value = await listHomeworkQuestionSubmissions(detail.value.id, current.value.id)
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getStudentHomework(homeworkId.value)
    currentIndex.value = 0
  } catch (err) {
    error.value = toErrorMessage(err)
    detail.value = null
  } finally {
    loading.value = false
  }
}

watch(
  current,
  async (q) => {
    draft.value = null
    judgeDetail.value = null
    if (q) await loadSubmissions()
  },
  { immediate: true },
)

async function handleRun(): Promise<void> {
  if (!detail.value || !current.value) return
  running.value = true
  try {
    const result = await runHomeworkQuestion(detail.value.id, current.value.id, draft.value)
    judgeDetail.value = result.judge_detail ?? null
    if (result.judge_detail?.message) ElMessage.warning(result.judge_detail.message)
    await loadSubmissions()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    running.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (!detail.value || !current.value) return
  submitting.value = true
  try {
    const result = await submitHomeworkQuestion(detail.value.id, current.value.id, draft.value)
    judgeDetail.value = result.judge_detail ?? null
    if (result.judge_detail?.message) {
      ElMessage.warning(result.judge_detail.message)
    } else if (result.is_correct) {
      ElMessage.success(`提交成功，得分 ${result.earned_score ?? 0}`)
    } else {
      ElMessage.info(`已提交，得分 ${result.earned_score ?? '—'}`)
    }
    await loadSubmissions()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.homework-runner {
  &__header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--ts-space-lg);
    flex-wrap: wrap;
    padding-bottom: var(--ts-space-md);
    border-bottom: 1px solid var(--ts-border-color);
  }

  &__title {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;

    h2 {
      margin: 0;
      font-size: 22px;
      font-weight: 600;
      letter-spacing: -0.02em;
    }
  }

  &__layout {
    display: flex;
    gap: var(--ts-space-lg);
    align-items: flex-start;
  }

  &__nav {
    width: 220px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  &__nav-btn {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    padding: 10px 12px;
    border: 1px solid transparent;
    border-radius: 10px;
    background: transparent;
    text-align: left;
    cursor: pointer;
    color: var(--ts-text-regular);
    transition:
      background-color var(--ts-duration-fast) ease,
      border-color var(--ts-duration-fast) ease;

    &:hover {
      background: var(--ts-bg-hover);
      border-color: var(--ts-hover-border);
    }

    &[data-active='true'] {
      background: var(--ts-accent-soft);
      border-color: rgb(29 78 216 / 22%);
      color: var(--ts-accent);
    }
  }

  &__nav-index {
    font-family: var(--ts-font-mono);
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__nav-label {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
  }

  &__main {
    flex: 1;
    min-width: 0;
  }

  &__meta {
    display: flex;
    gap: var(--ts-space-md);
    align-items: center;
    margin-bottom: var(--ts-space-md);
    color: var(--ts-text-secondary);
    font-size: 13px;
  }

  &__action-bar {
    display: flex;
    justify-content: flex-end;
    gap: var(--ts-space-md);
    margin-top: var(--ts-space-xl);
    padding-top: var(--ts-space-lg);
    border-top: 1px solid var(--ts-border-color);
    flex-wrap: wrap;
  }

  &__timeline-title {
    margin: 0 0 12px;
    font-size: 14px;
    font-weight: 600;
  }
}

@media (max-width: 860px) {
  .homework-runner__layout {
    flex-direction: column;
  }

  .homework-runner__nav {
    width: 100%;
  }
}
</style>
