/**
 * The attempt runner — the core exam-taking screen.
 *
 * Sticky status bar (timer / focus / save / submit) + programming action strip
 * + session activity timeline for focus leaves and broadcasts.
 */

<template>
  <div v-loading="loading" class="attempt-runner">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-else-if="store.attempt">
      <header class="attempt-runner__header">
        <div class="attempt-runner__title">
          <h2>{{ exam?.title ?? '考试作答' }}</h2>
          <TsStatusPill
            :label="`第 ${store.currentIndex + 1}/${store.totalQuestions} 题`"
            tone="info"
          />
        </div>

        <div class="attempt-runner__toolbar">
          <div class="attempt-runner__timer" :class="{ 'is-urgent': countdown.isUrgent.value }">
            <el-icon><Clock /></el-icon>
            <span>{{ countdown.display.value }}</span>
          </div>

          <TsStatusPill
            v-if="focusLeaveCount > 0 || focusLeaveLimit != null"
            :label="focusLeaveLabel"
            :tone="focusLeaveTone"
            title="离开考试页面次数"
          />

          <TsStatusPill :label="saveStatusLabel" :tone="saveStatusTone" />

          <el-button size="small" @click="openSettings">{{ summary }}</el-button>

          <el-button
            v-if="store.hasUnsaved"
            type="danger"
            plain
            size="small"
            :loading="retrying"
            @click="handleRetry"
          >
            重试保存 ({{ store.unsavedIds.size }})
          </el-button>

          <el-button type="danger" :loading="store.submitting" @click="handleSubmit">
            交卷
          </el-button>
        </div>
      </header>

      <div v-if="latestBroadcast" class="attempt-runner__broadcast">
        <TsStatusPill label="广播" tone="warning" />
        <span class="attempt-runner__broadcast-body">{{ latestBroadcast.body }}</span>
        <el-button link size="small" @click="latestBroadcast = null">关闭</el-button>
      </div>

      <div class="attempt-runner__body">
        <aside class="attempt-runner__sidebar">
          <QuestionNavigator
            :questions="store.questions"
            :current-index="store.currentIndex"
            :answered-ids="store.answeredQuestionIds"
            :unsaved-ids="store.unsavedIds"
            @select="handleSelect"
          />

          <section class="attempt-runner__activity">
            <h4 class="attempt-runner__activity-title">本场动态</h4>
            <TsTimeline :items="sessionTimeline" empty-text="暂无切屏或通知" />
          </section>
        </aside>

        <main class="attempt-runner__content" :class="{ 'is-programming': isProgramming }">
          <template v-if="currentQuestion">
            <div
              v-if="isProgramming && currentQuestion.programming"
              class="attempt-runner__split"
            >
              <el-card shadow="never" class="attempt-runner__stem">
                <div class="attempt-runner__question-header">
                  <div>
                    <span class="attempt-runner__question-index">
                      第 {{ store.currentIndex + 1 }} 题
                    </span>
                    <TsStatusPill
                      class="attempt-runner__question-type"
                      :label="questionTypeLabel(currentQuestion.type)"
                      :tone="questionTone(currentQuestion.type)"
                    />
                  </div>
                  <span class="attempt-runner__score">{{ currentQuestion.score }} 分</span>
                </div>
                <h3 class="attempt-runner__question-title">{{ currentQuestion.title }}</h3>
                <QuestionContent
                  :content="currentQuestion.content"
                  :type="currentQuestion.type"
                  :options="currentQuestion.options"
                  :model-value="currentAnswer"
                />
              </el-card>

              <el-card shadow="never" class="attempt-runner__panel">
                <AnswerProgramming
                  :model-value="currentAnswer"
                  :allowed-languages="currentQuestion.programming.allowed_languages"
                  :time-limit-ms="currentQuestion.programming.time_limit_ms"
                  :memory-limit-kb="currentQuestion.programming.memory_limit_kb"
                  editor-height="300px"
                  @update:model-value="handleAnswer"
                />
                <JudgeDetailPanel v-if="currentProgDetail" :detail="currentProgDetail" />
                <div class="attempt-runner__action-bar attempt-runner__action-bar--panel">
                  <div class="attempt-runner__action-left">
                    <el-button :disabled="store.currentIndex === 0" @click="handlePrevious">
                      <el-icon><ArrowLeft /></el-icon>
                      上一题
                    </el-button>
                  </div>
                  <div class="attempt-runner__action-center">
                    <el-button :loading="progRunning" @click="handleProgRun">运行样例</el-button>
                    <el-button type="primary" :loading="progSubmitting" @click="handleProgSubmit">
                      评测本题
                    </el-button>
                    <TsStatusPill
                      v-if="currentProgScore != null"
                      :label="`本题得分 ${currentProgScore}`"
                      tone="success"
                    />
                  </div>
                  <div class="attempt-runner__action-right">
                    <el-button
                      v-if="store.currentIndex < store.totalQuestions - 1"
                      type="primary"
                      plain
                      @click="handleNext"
                    >
                      下一题
                      <el-icon><ArrowRight /></el-icon>
                    </el-button>
                    <el-button v-else type="danger" @click="handleSubmit">交卷</el-button>
                  </div>
                </div>
              </el-card>
            </div>

            <el-card v-else shadow="never">
              <div class="attempt-runner__question-header">
                <div>
                  <span class="attempt-runner__question-index">
                    第 {{ store.currentIndex + 1 }} 题
                  </span>
                  <TsStatusPill
                    class="attempt-runner__question-type"
                    :label="questionTypeLabel(currentQuestion.type)"
                    :tone="questionTone(currentQuestion.type)"
                  />
                </div>
                <span class="attempt-runner__score">{{ currentQuestion.score }} 分</span>
              </div>

              <h3 class="attempt-runner__question-title">{{ currentQuestion.title }}</h3>

              <QuestionContent
                :content="currentQuestion.content"
                :type="currentQuestion.type"
                :options="currentQuestion.options"
                :model-value="currentAnswer"
                @update:model-value="handleAnswer"
              />

              <div class="attempt-runner__action-bar">
                <div class="attempt-runner__action-left">
                  <el-button :disabled="store.currentIndex === 0" @click="handlePrevious">
                    <el-icon><ArrowLeft /></el-icon>
                    上一题
                  </el-button>
                </div>
                <div class="attempt-runner__action-center" />
                <div class="attempt-runner__action-right">
                  <el-button
                    v-if="store.currentIndex < store.totalQuestions - 1"
                    type="primary"
                    plain
                    @click="handleNext"
                  >
                    下一题
                    <el-icon><ArrowRight /></el-icon>
                  </el-button>
                  <el-button v-else type="danger" @click="handleSubmit">交卷</el-button>
                </div>
              </div>
            </el-card>
          </template>

          <TsEmptyState
            v-else
            title="该考试没有题目"
            description="请联系管理员检查试卷组卷。"
          />
        </main>
      </div>

      <AutoAnswerSettingsDialog v-model="dialogVisible" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { ArrowLeft, ArrowRight, Clock } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  listAttemptBroadcasts,
  reportFocusLeave,
  runExamProgramming,
  submitExamProgramming,
} from '@/api/attempts'
import { toErrorMessage } from '@/api/errors'
import { getExam, listExamQuestions } from '@/api/exams'
import type { AnswerValue, Exam, ExamBroadcast, JudgeDetail, QuestionType } from '@/api/types'
import AnswerProgramming from '@/components/attempt/AnswerProgramming.vue'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import QuestionNavigator from '@/components/attempt/QuestionNavigator.vue'
import AutoAnswerSettingsDialog from '@/components/practice/AutoAnswerSettingsDialog.vue'
import QuestionContent from '@/components/question/QuestionContent.vue'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import TsTimeline, { type TimelineItem } from '@/components/ui/TsTimeline.vue'
import { useAutoAnswerPrefs } from '@/composables/useAutoAnswerPrefs'
import { useExamCountdown } from '@/composables/useExamCountdown'
import { RoutePaths } from '@/router/routes'
import { useAttemptStore } from '@/stores/attempt'
import { formatDateTime } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const store = useAttemptStore()
const { prefs, dialogVisible, summary, openSettings } = useAutoAnswerPrefs()

const exam = ref<Exam | null>(null)
const loading = ref(true)
const error = ref('')
const retrying = ref(false)
const autoSubmitting = ref(false)
const focusLeaveCount = ref(0)
const focusLeaveLimit = ref<number | null>(null)
const focusReporting = ref(false)
const progRunning = ref(false)
const progSubmitting = ref(false)
const progDetails = ref<Record<number, JudgeDetail | null>>({})
const progScores = ref<Record<number, number | null>>({})
const lastBroadcastId = ref(0)
const broadcastTimer = ref<ReturnType<typeof setInterval> | null>(null)
const latestBroadcast = ref<ExamBroadcast | null>(null)
const sessionEvents = ref<TimelineItem[]>([])

const attemptId = computed(() => Number(route.params.id))
const currentQuestion = computed(() => store.currentQuestion)
const isProgramming = computed(
  () => currentQuestion.value?.type === 'PROGRAMMING' && !!currentQuestion.value.programming,
)
const currentAnswer = computed(() => {
  const question = store.currentQuestion
  if (!question) return null
  return store.answers[question.id] ?? null
})
const currentProgDetail = computed(() => {
  const q = store.currentQuestion
  return q ? progDetails.value[q.id] ?? null : null
})
const currentProgScore = computed(() => {
  const q = store.currentQuestion
  return q ? progScores.value[q.id] ?? null : null
})
const focusLeaveRemaining = computed(() => {
  if (focusLeaveLimit.value == null || focusLeaveLimit.value <= 0) return null
  return Math.max(0, focusLeaveLimit.value - focusLeaveCount.value)
})
const focusLeaveLabel = computed(() => {
  if (focusLeaveLimit.value != null) {
    return `切屏 ${focusLeaveCount.value}/${focusLeaveLimit.value}（剩 ${focusLeaveRemaining.value}）`
  }
  return `切屏 ${focusLeaveCount.value}`
})
const focusLeaveTone = computed(() => {
  if (focusLeaveRemaining.value === 0) return 'danger' as const
  if (focusLeaveCount.value > 0) return 'warning' as const
  return 'neutral' as const
})
const countdown = useExamCountdown(
  () => store.deadline,
  () => store.serverNow,
)

const saveStatusLabel = computed(() => {
  switch (store.saveStatus) {
    case 'saving':
      return '保存中'
    case 'saved':
      return '已保存'
    case 'error':
      return '保存失败'
    default:
      return '未修改'
  }
})

const saveStatusTone = computed(() => {
  switch (store.saveStatus) {
    case 'saving':
      return 'warning' as const
    case 'saved':
      return 'success' as const
    case 'error':
      return 'danger' as const
    default:
      return 'neutral' as const
  }
})

const sessionTimeline = computed(() => [...sessionEvents.value].reverse())

function pushSessionEvent(item: Omit<TimelineItem, 'id'> & { id?: string | number }): void {
  sessionEvents.value.push({
    id: item.id ?? `${Date.now()}-${sessionEvents.value.length}`,
    title: item.title,
    detail: item.detail,
    time: item.time ?? formatDateTime(new Date().toISOString()),
    tone: item.tone,
  })
}

function questionTone(type: QuestionType): 'neutral' | 'info' | 'success' | 'warning' | 'danger' {
  if (type === 'PROGRAMMING') return 'info'
  if (type === 'SHORT_ANSWER') return 'warning'
  return 'neutral'
}

async function handleAnswer(value: AnswerValue): Promise<void> {
  const question = store.currentQuestion
  if (!question) return
  store.setAnswer(question.id, value)
  progDetails.value[question.id] = null
  progScores.value[question.id] = null
  if (!prefs.value.autoSubmit) return
  if (question.type !== 'SINGLE_CHOICE') return
  if (value === null || value === undefined || value === '') return
  if (prefs.value.autoNext && store.currentIndex < store.totalQuestions - 1) {
    await store.flush()
    store.next()
  }
}

async function handleProgRun(): Promise<void> {
  const question = store.currentQuestion
  const attempt = store.attempt
  if (!question || !attempt) return
  progRunning.value = true
  try {
    await store.flush()
    const result = await runExamProgramming(attempt.id, question.id, store.answers[question.id])
    progDetails.value[question.id] = result.judge_detail ?? null
    pushSessionEvent({
      title: `运行样例 · 第 ${store.currentIndex + 1} 题`,
      detail: result.is_correct ? '公开样例通过' : '公开样例未全部通过',
      tone: result.is_correct ? 'success' : 'warning',
    })
    if (result.judge_detail?.message) {
      ElMessage.warning(result.judge_detail.message)
    } else if (result.is_correct) {
      ElMessage.success('公开样例通过')
    } else {
      ElMessage.info('公开样例未全部通过')
    }
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    progRunning.value = false
  }
}

async function handleProgSubmit(): Promise<void> {
  const question = store.currentQuestion
  const attempt = store.attempt
  if (!question || !attempt) return
  progSubmitting.value = true
  try {
    await store.flush()
    const result = await submitExamProgramming(attempt.id, question.id, store.answers[question.id])
    progDetails.value[question.id] = result.judge_detail ?? null
    progScores.value[question.id] = result.earned_score ?? null
    pushSessionEvent({
      title: `评测本题 · 第 ${store.currentIndex + 1} 题`,
      detail: `得分 ${result.earned_score ?? 0}`,
      tone: result.is_correct ? 'success' : 'warning',
    })
    if (result.judge_detail?.message) {
      ElMessage.warning(result.judge_detail.message)
    } else if (result.is_correct) {
      ElMessage.success(`本题通过，得分 ${result.earned_score ?? 0}`)
    } else {
      ElMessage.info(`本题已评测，得分 ${result.earned_score ?? 0}`)
    }
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    progSubmitting.value = false
  }
}

async function pollBroadcasts(): Promise<void> {
  const attempt = store.attempt
  if (!attempt || attempt.status !== 'IN_PROGRESS') return
  try {
    const res = await listAttemptBroadcasts(attempt.id, lastBroadcastId.value)
    const items = res.items ?? []
    if (items.length) {
      const newest = items[items.length - 1]!
      lastBroadcastId.value = newest.id
      latestBroadcast.value = newest
      pushSessionEvent({
        id: `broadcast-${newest.id}`,
        title: '考试广播',
        detail: newest.body,
        time: formatDateTime(newest.created_at),
        tone: 'warning',
      })
      ElMessage.warning({ message: `考试通知：${newest.body}`, duration: 8000 })
    }
  } catch {
    /* ignore poll errors */
  }
}

async function handleSelect(index: number): Promise<void> {
  await store.flush()
  store.goTo(index)
}

async function handleNext(): Promise<void> {
  await store.flush()
  store.next()
}

async function handlePrevious(): Promise<void> {
  await store.flush()
  store.previous()
}

async function handleRetry(): Promise<void> {
  retrying.value = true
  try {
    const ok = await store.retryUnsaved()
    if (ok) {
      ElMessage.success('全部答案已保存')
    } else {
      ElMessage.error('仍有答案未能保存，请检查网络后重试')
    }
  } finally {
    retrying.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (store.submitting || autoSubmitting.value) return

  const unanswered = store.totalQuestions - store.answeredCount
  const message =
    unanswered > 0
      ? `还有 ${unanswered} 道题未作答，未作答的题目将计 0 分。确定交卷吗？`
      : '所有题目已作答，确定交卷吗？'

  try {
    await ElMessageBox.confirm(message, '确认交卷', {
      confirmButtonText: '确认交卷',
      cancelButtonText: '继续作答',
      type: 'warning',
    })
  } catch {
    return
  }

  const result = await store.submit()
  if (result) {
    ElMessage.success('交卷成功')
    await router.replace(RoutePaths.attemptResult(result.attempt_id))
  } else if (store.error) {
    ElMessage.error(store.error)
  }
}

async function handleAutoSubmit(): Promise<void> {
  if (autoSubmitting.value || !store.attempt) return
  if (store.attempt.status !== 'IN_PROGRESS') {
    await router.replace(RoutePaths.attemptResult(store.attempt.id))
    return
  }
  autoSubmitting.value = true

  ElMessage.warning('考试时间已到，正在自动交卷')
  await store.flush()
  const result = await store.submit()

  if (result) {
    await router.replace(RoutePaths.attemptResult(result.attempt_id))
  } else {
    await router.replace(RoutePaths.attemptResult(store.attempt.id))
  }
}

async function onVisibilityHidden(): Promise<void> {
  if (document.visibilityState !== 'hidden') return
  const attempt = store.attempt
  if (!attempt || attempt.status !== 'IN_PROGRESS' || focusReporting.value) return
  focusReporting.value = true
  try {
    const res = await reportFocusLeave(attempt.id)
    focusLeaveCount.value = res.focus_leave_count
    pushSessionEvent({
      title: '切屏',
      detail:
        focusLeaveLimit.value != null
          ? `累计 ${res.focus_leave_count} 次 / 上限 ${focusLeaveLimit.value}`
          : `累计 ${res.focus_leave_count} 次`,
      tone: res.forced ? 'danger' : 'warning',
    })
    if (res.forced) {
      ElMessage.error('切屏次数已达上限，试卷已强制交卷')
      await router.replace(RoutePaths.attemptResult(attempt.id))
      return
    }
    const remain =
      focusLeaveLimit.value != null
        ? Math.max(0, focusLeaveLimit.value - res.focus_leave_count)
        : null
    ElMessage.warning(
      remain != null
        ? `检测到离开考试页面，还可切屏 ${remain} 次`
        : '检测到离开考试页面，请尽快返回作答',
    )
  } catch {
    /* ignore transient network errors during leave */
  } finally {
    focusReporting.value = false
  }
}

onMounted(async () => {
  const id = attemptId.value
  if (!Number.isInteger(id) || id <= 0) {
    error.value = '作答编号无效'
    loading.value = false
    return
  }

  store.reset()

  try {
    await store.load(id)
    const attempt = store.attempt
    if (!attempt) throw new Error('作答加载失败')

    if (attempt.status !== 'IN_PROGRESS') {
      await router.replace(RoutePaths.attemptResult(attempt.id))
      return
    }

    focusLeaveCount.value = attempt.focus_leave_count ?? 0

    const examData = await getExam(attempt.exam_id)
    exam.value = examData
    focusLeaveLimit.value =
      examData.focus_leave_limit != null && examData.focus_leave_limit > 0
        ? examData.focus_leave_limit
        : null
    store.setDuration(examData.duration_minutes)

    const questions = await listExamQuestions(attempt.exam_id)
    store.setQuestions(questions.items)

    progDetails.value = { ...store.answerJudgeDetails }
    progScores.value = { ...store.answerScores }

    document.addEventListener('visibilitychange', onVisibilityHidden)
    broadcastTimer.value = setInterval(() => {
      void pollBroadcasts()
    }, 15000)
    void pollBroadcasts()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
})

watch(countdown.expired, (hasExpired) => {
  if (hasExpired) {
    void handleAutoSubmit()
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', onVisibilityHidden)
  if (broadcastTimer.value) {
    clearInterval(broadcastTimer.value)
    broadcastTimer.value = null
  }
  void store.flush()
})
</script>

<style scoped lang="scss">
.attempt-runner {
  display: flex;
  flex-direction: column;
  gap: var(--ts-space-lg);
  height: 100%;

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--ts-space-lg);
    padding: var(--ts-space-md) var(--ts-space-lg);
    background: var(--ts-bg-card);
    border: 1px solid var(--ts-border-color);
    border-radius: 12px;
    box-shadow: 0 1px 2px rgb(17 24 39 / 4%);
    position: sticky;
    top: 0;
    z-index: 5;
    flex-wrap: wrap;
  }

  &__title {
    display: flex;
    align-items: center;
    gap: var(--ts-space-md);
    flex-wrap: wrap;

    h2 {
      margin: 0;
      font-size: 17px;
      font-weight: 600;
      letter-spacing: -0.01em;
    }
  }

  &__toolbar {
    display: flex;
    align-items: center;
    gap: var(--ts-space-md);
    flex-wrap: wrap;
  }

  &__timer {
    display: flex;
    align-items: center;
    gap: var(--ts-space-xs);
    padding: 6px 12px;
    font-family: var(--ts-font-mono);
    font-size: 15px;
    font-variant-numeric: tabular-nums;
    letter-spacing: 0.02em;
    color: var(--ts-text-primary);
    background: var(--ts-bg-raised);
    border: 1px solid var(--ts-border-color);
    border-radius: 8px;

    &.is-urgent {
      color: #b91c1c;
      background: #fef2f2;
      border-color: rgb(220 38 38 / 30%);
      animation: none;
    }
  }

  &__broadcast {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    padding: 8px 12px;
    border: 1px solid rgb(217 119 6 / 22%);
    border-radius: 10px;
    background: rgb(217 119 6 / 7%);
  }

  &__broadcast-body {
    flex: 1;
    min-width: 0;
    font-size: 13px;
    color: #92400e;
  }

  &__body {
    display: flex;
    gap: var(--ts-space-lg);
    align-items: stretch;
    flex: 1;
    min-height: 0;
  }

  &__sidebar {
    width: 220px;
    flex-shrink: 0;
    padding: var(--ts-space-lg);
    background: var(--ts-bg-card);
    border: 1px solid var(--ts-border-color);
    border-radius: 12px;
    box-shadow: 0 1px 2px rgb(17 24 39 / 4%);
    position: sticky;
    top: calc(var(--ts-header-height) + var(--ts-space-lg));
    display: flex;
    flex-direction: column;
    gap: var(--ts-space-lg);
    max-height: calc(100vh - var(--ts-header-height) - 120px);
    overflow: auto;
  }

  &__activity-title {
    margin: 0 0 8px;
    font-size: 12px;
    font-weight: 600;
    color: var(--ts-text-secondary);
  }

  &__content {
    flex: 1;
    min-width: 0;
    min-height: 0;

    &.is-programming {
      display: flex;
      flex-direction: column;
    }
  }

  &__split {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
    gap: 16px;
    align-items: stretch;
    min-height: 0;
    flex: 1;
  }

  &__stem,
  &__panel {
    min-height: 0;
    display: flex;
    flex-direction: column;

    :deep(.el-card__body) {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      padding: 14px 16px;
    }
  }

  &__stem :deep(.el-card__body) {
    overflow: auto;
  }

  &__panel :deep(.el-card__body) {
    overflow: auto;
  }

  &__question-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--ts-space-md);
  }

  &__question-index {
    font-size: 14px;
    font-weight: 600;
  }

  &__question-type {
    margin-left: var(--ts-space-sm);
  }

  &__score {
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__question-title {
    margin: 0 0 var(--ts-space-lg);
    font-size: 16px;
    font-weight: 600;
    line-height: 1.6;
  }

  &__action-bar {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: var(--ts-space-md);
    margin-top: var(--ts-space-xl);
    padding-top: var(--ts-space-lg);
    border-top: 1px solid var(--ts-border-color);

    &--panel {
      margin-top: auto;
      flex-shrink: 0;
    }
  }

  &__action-left {
    justify-self: start;
  }

  &__action-center {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;
  }

  &__action-right {
    justify-self: end;
  }
}

@media (max-width: 1100px) {
  .attempt-runner__split {
    grid-template-columns: 1fr;
  }

  .attempt-runner__stem :deep(.el-card__body),
  .attempt-runner__panel :deep(.el-card__body) {
    overflow: visible;
  }
}

@media (max-width: 960px) {
  .attempt-runner__body {
    flex-direction: column;
  }

  .attempt-runner__sidebar {
    width: 100%;
    position: static;
    max-height: none;
  }

  .attempt-runner__action-bar {
    grid-template-columns: 1fr;
  }

  .attempt-runner__action-left,
  .attempt-runner__action-right,
  .attempt-runner__action-center {
    justify-self: stretch;
    display: flex;
    justify-content: space-between;
  }
}
</style>
