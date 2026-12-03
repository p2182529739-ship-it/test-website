/**
 * Practice runner — answer one question at a time with optional immediate reveal.
 * Programming uses stem-left / editor-right like solo practice and exams.
 */

<template>
  <div
    v-loading="store.loading"
    class="ts-page practice-runner"
    :class="{ 'is-programming': isProgramming }"
  >
    <el-alert v-if="store.error" :title="store.error" type="error" show-icon :closable="false" />

    <template v-else-if="store.session">
      <header class="practice-runner__header">
        <div>
          <p class="ts-mono practice-runner__eyebrow">
            {{ store.session.tag_path || '全部题库' }}
            ·
            {{ store.session.feedback_mode === 'IMMEDIATE' ? '即时解析' : '统一解析' }}
          </p>
          <h2 class="ts-page-title">
            第 {{ store.currentIndex + 1 }} 题 / 共 {{ store.totalQuestions }} 题
          </h2>
          <p class="ts-page-subtitle">
            已提交 {{ store.submittedCount }} · 正确 {{ store.session.correct_count }} · 错误
            {{ store.session.wrong_count }}
          </p>
        </div>
        <div class="practice-runner__toolbar">
          <el-button @click="openSettings">{{ summary }}</el-button>
          <el-button @click="goCenter">暂时退出</el-button>
          <el-button type="primary" :loading="store.finishing" @click="handleFinish">结束练习</el-button>
        </div>
      </header>

      <div class="practice-runner__progress">
        <button
          v-for="(question, index) in store.questions"
          :key="question.position"
          type="button"
          class="practice-runner__dot"
          :class="{
            'is-current': index === store.currentIndex,
            'is-submitted': question.is_submitted,
            'is-correct': question.is_correct === true,
            'is-wrong': question.is_correct === false,
          }"
          @click="store.select(index)"
        >
          {{ index + 1 }}
        </button>
      </div>

      <template v-if="current">
        <div v-if="isProgramming && current.programming" class="practice-runner__split">
          <el-card shadow="never" class="practice-runner__stem">
            <div class="practice-runner__meta">
              <el-tag :type="questionTypeTag(current.type)" effect="plain" size="small">
                {{ questionTypeLabel(current.type) }}
              </el-tag>
              <el-tag :type="difficultyTag(current.difficulty)" effect="light" size="small">
                {{ difficultyLabel(current.difficulty) }}
              </el-tag>
              <span class="ts-mono">{{ current.question_code }}</span>
            </div>
            <h3 class="practice-runner__title">{{ current.title }}</h3>
            <QuestionContent
              :content="current.content"
              :type="current.type"
              :options="current.options"
              :model-value="store.draftAnswer"
            />
            <div v-if="revealed" class="practice-runner__reveal">
              <el-alert
                v-if="current.is_correct !== null"
                :title="current.is_correct ? '回答正确' : '回答错误'"
                :type="current.is_correct ? 'success' : 'error'"
                show-icon
                :closable="false"
              />
              <el-alert
                v-else
                title="本题暂未自动判分"
                type="info"
                show-icon
                :closable="false"
              />
              <JudgeDetailPanel v-if="current.judge_detail" :detail="current.judge_detail" />
              <p v-if="current.explanation">
                <strong>解析：</strong>
                {{ current.explanation }}
              </p>
            </div>
          </el-card>

          <el-card shadow="never" class="practice-runner__panel">
            <div class="practice-runner__editor">
              <AnswerProgramming
                :model-value="store.draftAnswer"
                :allowed-languages="current.programming.allowed_languages"
                :time-limit-ms="current.programming.time_limit_ms"
                :memory-limit-kb="current.programming.memory_limit_kb"
                editor-height="320px"
                @update:model-value="store.draftAnswer = $event"
              />
            </div>
            <div class="practice-runner__nav practice-runner__nav--panel">
              <el-button :disabled="store.currentIndex === 0" @click="store.previous">上一题</el-button>
              <el-button
                v-if="canSubmit"
                type="primary"
                :loading="store.submitting"
                @click="handleSubmit"
              >
                提交答案
              </el-button>
              <el-button
                v-if="store.currentIndex < store.totalQuestions - 1"
                type="primary"
                plain
                :loading="store.submitting"
                @click="handleNext"
              >
                下一题
              </el-button>
              <el-button v-else type="success" :loading="store.finishing" @click="handleFinish">
                查看结果
              </el-button>
            </div>
          </el-card>
        </div>

        <el-card v-else shadow="never" class="practice-runner__card">
          <div class="practice-runner__meta">
            <el-tag :type="questionTypeTag(current.type)" effect="plain" size="small">
              {{ questionTypeLabel(current.type) }}
            </el-tag>
            <el-tag :type="difficultyTag(current.difficulty)" effect="light" size="small">
              {{ difficultyLabel(current.difficulty) }}
            </el-tag>
            <span class="ts-mono">{{ current.question_code }}</span>
          </div>

          <h3 class="practice-runner__title">{{ current.title }}</h3>

          <QuestionContent
            :content="current.content"
            :type="current.type"
            :options="current.options"
            :model-value="store.draftAnswer"
            @update:model-value="handleDraftUpdate"
          />

          <div v-if="revealed" class="practice-runner__reveal">
            <el-alert
              v-if="current.is_correct !== null"
              :title="current.is_correct ? '回答正确' : '回答错误'"
              :type="current.is_correct ? 'success' : 'error'"
              show-icon
              :closable="false"
            />
            <el-alert
              v-else
              title="本题暂未自动判分"
              type="info"
              show-icon
              :closable="false"
            />
            <JudgeDetailPanel v-if="current.judge_detail" :detail="current.judge_detail" />
            <p>
              <strong>正确答案：</strong>
              {{ formatAnswer(current.type, current.correct_answer) }}
            </p>
            <p>
              <strong>我的答案：</strong>
              {{ formatAnswer(current.type, current.answer) }}
            </p>
            <p v-if="current.explanation">
              <strong>解析：</strong>
              {{ current.explanation }}
            </p>
          </div>

          <div class="practice-runner__nav">
            <el-button :disabled="store.currentIndex === 0" @click="store.previous">上一题</el-button>
            <el-button
              v-if="canSubmit"
              type="primary"
              :loading="store.submitting"
              @click="handleSubmit"
            >
              提交答案
            </el-button>
            <el-button
              v-if="store.currentIndex < store.totalQuestions - 1"
              type="primary"
              plain
              :loading="store.submitting"
              @click="handleNext"
            >
              下一题
            </el-button>
            <el-button v-else type="success" :loading="store.finishing" @click="handleFinish">
              查看结果
            </el-button>
          </div>
        </el-card>
      </template>

      <AutoAnswerSettingsDialog v-model="dialogVisible" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { ElMessageBox } from 'element-plus'
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import type { AnswerValue } from '@/api/types'
import AnswerProgramming from '@/components/attempt/AnswerProgramming.vue'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import AutoAnswerSettingsDialog from '@/components/practice/AutoAnswerSettingsDialog.vue'
import QuestionContent from '@/components/question/QuestionContent.vue'
import { useAutoAnswerPrefs } from '@/composables/useAutoAnswerPrefs'
import { RoutePaths } from '@/router/routes'
import { usePracticeStore } from '@/stores/practice'
import { formatAnswer } from '@/utils/format'
import {
  difficultyLabel,
  difficultyTag,
  questionTypeLabel,
  questionTypeTag,
} from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const store = usePracticeStore()
const { prefs, dialogVisible, summary, openSettings } = useAutoAnswerPrefs()

const current = computed(() => store.currentQuestion)
const isProgramming = computed(
  () => current.value?.type === 'PROGRAMMING' && !!current.value.programming,
)
const revealed = computed(() => {
  if (!current.value || !current.value.is_submitted) return false
  if (!(store.session?.feedback_mode === 'IMMEDIATE' || store.session?.status === 'FINISHED')) {
    return false
  }
  if (current.value.type === 'PROGRAMMING') {
    return current.value.is_correct !== null || !!current.value.judge_detail
  }
  return current.value.correct_answer != null
})
const canSubmit = computed(() => {
  if (!current.value || !store.session || store.isFinished) return false
  if (store.session.feedback_mode === 'IMMEDIATE' && current.value.is_submitted) return false
  return true
})

function hasAnswer(value: AnswerValue): boolean {
  if (value === null || value === undefined) return false
  if (typeof value === 'string') return value.trim().length > 0
  if (Array.isArray(value)) return value.length > 0
  return true
}

async function submitIfNeeded(): Promise<boolean> {
  if (!current.value || !canSubmit.value) return false
  if (!hasAnswer(store.draftAnswer)) return false
  if (current.value.is_submitted) return false
  try {
    await store.submitCurrent()
    return true
  } catch {
    return false
  }
}

async function handleDraftUpdate(value: AnswerValue): Promise<void> {
  store.draftAnswer = value
  if (!prefs.value.autoSubmit || store.submitting) return
  if (!current.value || current.value.type !== 'SINGLE_CHOICE') return
  if (current.value.is_submitted) return
  if (!hasAnswer(value)) return
  const ok = await submitIfNeeded()
  if (!ok) return
  if (prefs.value.autoNext && store.currentIndex < store.totalQuestions - 1) {
    store.next()
  }
}

async function handleSubmit(): Promise<void> {
  try {
    await store.submitCurrent()
  } catch {
    // store.error already set
  }
}

async function handleNext(): Promise<void> {
  // Brush mode: leaving a question with an answer grades it so explanation is available later.
  if (store.session?.feedback_mode === 'IMMEDIATE' && current.value && !current.value.is_submitted) {
    await submitIfNeeded()
  } else if (
    store.session?.feedback_mode === 'END' &&
    current.value &&
    !current.value.is_submitted &&
    hasAnswer(store.draftAnswer)
  ) {
    await submitIfNeeded()
  }
  store.next()
}

async function handleFinish(): Promise<void> {
  try {
    if (store.session && store.submittedCount < store.totalQuestions) {
      await ElMessageBox.confirm(
        `还有 ${store.totalQuestions - store.submittedCount} 题未提交，确定结束练习吗？`,
        '结束练习',
        { confirmButtonText: '结束', cancelButtonText: '继续作答', type: 'warning' },
      )
    }
    const session = await store.finish()
    await router.replace(RoutePaths.practiceResult(session.id))
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
    store.error = toErrorMessage(err)
  }
}

function goCenter(): void {
  void router.push(RoutePaths.practice)
}

onMounted(async () => {
  const sessionId = Number(route.params.id)
  if (!Number.isFinite(sessionId)) {
    store.error = '无效的练习编号'
    return
  }
  try {
    await store.loadSession(sessionId)
    if (store.session?.status === 'FINISHED') {
      await router.replace(RoutePaths.practiceResult(sessionId))
    }
  } catch {
    // store.error already set
  }
})

watch(
  () => route.params.id,
  async (value) => {
    const sessionId = Number(value)
    if (!Number.isFinite(sessionId)) return
    await store.loadSession(sessionId)
  },
)
</script>

<style scoped lang="scss">
.practice-runner {
  &.is-programming {
    display: flex;
    flex-direction: column;
    height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
    min-height: 0;
    overflow: hidden;
    gap: 12px;
  }

  &__header {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 16px;
    flex-shrink: 0;
  }

  &.is-programming &__header {
    margin-bottom: 8px;
  }

  &__eyebrow {
    margin: 0 0 6px;
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__toolbar {
    display: flex;
    gap: 8px;
    align-items: flex-start;
  }

  &__progress {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 16px;
    flex-shrink: 0;
  }

  &.is-programming &__progress {
    margin-bottom: 8px;
  }

  &__dot {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    border: 1px solid var(--ts-border-color);
    background: transparent;
    color: var(--ts-text-secondary);
    cursor: pointer;
    font-size: 12px;

    &.is-current {
      border-color: var(--ts-accent);
      color: var(--ts-accent);
    }

    &.is-submitted {
      background: color-mix(in srgb, var(--ts-accent) 12%, transparent);
    }

    &.is-correct {
      border-color: var(--el-color-success);
      color: var(--el-color-success);
    }

    &.is-wrong {
      border-color: var(--el-color-danger);
      color: var(--el-color-danger);
    }
  }

  &__split {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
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

  &__editor {
    flex: 1;
    min-height: 0;
    overflow: auto;
  }

  &__meta {
    display: flex;
    gap: 8px;
    align-items: center;
    margin-bottom: 12px;
  }

  &__title {
    margin: 0 0 16px;
    font-size: 18px;
  }

  &__reveal {
    margin-top: 20px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 14px;
    border-top: 1px solid var(--ts-border-color);

    p {
      margin: 0;
      line-height: 1.7;
      font-size: 14px;
    }
  }

  &__nav {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 20px;
    padding-top: 16px;
    border-top: 1px solid var(--ts-border-color);

    &--panel {
      margin-top: auto;
      flex-shrink: 0;
    }
  }
}

@media (max-width: 960px) {
  .practice-runner.is-programming {
    height: auto;
    overflow: visible;
  }

  .practice-runner__split {
    grid-template-columns: 1fr;
  }

  .practice-runner__stem :deep(.el-card__body),
  .practice-runner__panel :deep(.el-card__body) {
    overflow: visible;
  }
}
</style>
