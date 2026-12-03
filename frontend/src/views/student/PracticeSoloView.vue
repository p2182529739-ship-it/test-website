/**
 * Solo practice: stem left, answer right.
 * Programming packs editor + sticky actions + tabbed result/note/history
 * so the right column stays laptop-height instead of a long scroll stack.
 */

<template>
  <div class="ts-page practice-solo" :class="{ 'is-programming': isProgramming }">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ question?.title || '单题练习' }}</h2>
        <p v-if="question" class="ts-page-subtitle">
          {{ question.question_code }} · {{ questionTypeLabel(question.type) }} ·
          {{ difficultyLabel(question.difficulty) }} · {{ statusLabel(question.status) }}
        </p>
      </div>
      <div class="practice-solo__header-actions">
        <el-button @click="router.push(RoutePaths.practiceBank)">返回题库</el-button>
        <el-button @click="router.push(RoutePaths.practiceWrong)">错题本</el-button>
        <el-button :loading="favoriting" @click="toggleFavorite">
          {{ favorited ? '取消收藏' : '收藏' }}
        </el-button>
      </div>
    </header>

    <el-skeleton v-if="loading" animated :rows="8" />
    <template v-else-if="question">
      <div class="practice-solo__layout">
        <el-card shadow="never" class="practice-solo__stem">
          <QuestionContent
            :content="question.content"
            :type="question.type"
            :options="question.options"
            :model-value="draft"
            @update:model-value="draft = $event"
          />
          <template v-if="isProgramming && question.programming">
            <el-divider />
            <div class="practice-solo__meta-row">
              <TsStatusPill
                :label="`公开样例 ${question.programming.test_cases?.length ?? 0} 组`"
                tone="info"
              />
              <span class="muted">
                时限 {{ question.programming.time_limit_ms }} ms · 内存
                {{ Math.round(question.programming.memory_limit_kb / 1024) }} MB
              </span>
            </div>
          </template>
        </el-card>

        <el-card shadow="never" class="practice-solo__panel">
          <template v-if="isProgramming && question.programming">
            <div class="practice-solo__editor">
              <AnswerProgramming
                :model-value="draft"
                :allowed-languages="question.programming.allowed_languages"
                :time-limit-ms="question.programming.time_limit_ms"
                :memory-limit-kb="question.programming.memory_limit_kb"
                editor-height="260px"
                @update:model-value="draft = $event"
              />
            </div>

            <div class="practice-solo__action-bar">
              <el-button :loading="running" @click="handleRun">运行样例</el-button>
              <el-button type="primary" :loading="submitting" @click="handleSubmit">提交</el-button>
              <TsStatusPill
                v-if="result"
                :label="resultPillLabel"
                :tone="resultPillTone"
              />
            </div>

            <el-tabs v-model="sideTab" class="practice-solo__tabs">
              <el-tab-pane label="评测结果" name="result">
                <div v-if="result" class="practice-solo__result">
                  <JudgeDetailPanel v-if="result.judge_detail" :detail="result.judge_detail" />
                  <p v-else class="muted">本次无详细用例结果</p>
                </div>
                <p v-else class="muted practice-solo__tab-empty">运行样例或提交后，结果会出现在这里</p>
              </el-tab-pane>
              <el-tab-pane label="我的笔记" name="note">
                <el-input
                  v-model="noteBody"
                  type="textarea"
                  :rows="5"
                  maxlength="8000"
                  show-word-limit
                  placeholder="仅自己可见"
                />
                <div class="practice-solo__actions">
                  <el-button type="primary" plain :loading="savingNote" @click="saveNote">
                    保存笔记
                  </el-button>
                </div>
              </el-tab-pane>
              <el-tab-pane :label="`提交记录 (${submissions.length})`" name="history">
                <TsTimeline :items="submissionTimeline" empty-text="暂无运行或提交记录" />
              </el-tab-pane>
            </el-tabs>
          </template>

          <template v-else>
            <p class="muted">在左侧选择或填写答案后提交</p>
            <div class="practice-solo__actions">
              <el-button type="primary" :loading="submitting" @click="handleSubmit">提交答案</el-button>
            </div>

            <div v-if="result" class="practice-solo__result">
              <el-alert
                v-if="result.is_correct !== null"
                :title="result.is_correct ? '通过' : '未通过'"
                :type="result.is_correct ? 'success' : 'error'"
                show-icon
                :closable="false"
              />
              <el-alert
                v-else
                title="暂未自动判分"
                type="info"
                show-icon
                :closable="false"
              />
              <template v-if="result.revealed">
                <p>
                  <strong>正确答案：</strong>
                  {{ formatAnswer(question.type, result.correct_answer ?? null) }}
                </p>
                <p v-if="result.explanation">
                  <strong>解析：</strong>
                  {{ result.explanation }}
                </p>
              </template>
            </div>

            <el-divider />
            <el-tabs v-model="sideTab" class="practice-solo__tabs">
              <el-tab-pane label="我的笔记" name="note">
                <el-input
                  v-model="noteBody"
                  type="textarea"
                  :rows="4"
                  maxlength="8000"
                  show-word-limit
                  placeholder="仅自己可见"
                />
                <div class="practice-solo__actions">
                  <el-button type="primary" plain :loading="savingNote" @click="saveNote">
                    保存笔记
                  </el-button>
                </div>
              </el-tab-pane>
              <el-tab-pane :label="`提交记录 (${submissions.length})`" name="history">
                <TsTimeline :items="submissionTimeline" empty-text="暂无提交记录" />
              </el-tab-pane>
            </el-tabs>
          </template>
        </el-card>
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
  addPracticeFavorite,
  getPracticeNote,
  getPracticeQuestion,
  listPracticeFavorites,
  listPracticeQuestionSubmissions,
  removePracticeFavorite,
  runPracticeQuestion,
  savePracticeNote,
  submitPracticeQuestion,
} from '@/api/practice'
import type {
  AnswerValue,
  PracticeSoloQuestion,
  PracticeSoloSubmitResult,
  PracticeSolveStatus,
  PracticeSubmissionRecord,
} from '@/api/types'
import AnswerProgramming from '@/components/attempt/AnswerProgramming.vue'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import QuestionContent from '@/components/question/QuestionContent.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import TsTimeline, { type TimelineItem } from '@/components/ui/TsTimeline.vue'
import { RoutePaths } from '@/router/routes'
import { formatAnswer, formatDateTime } from '@/utils/format'
import { difficultyLabel, questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const running = ref(false)
const submitting = ref(false)
const favoriting = ref(false)
const savingNote = ref(false)
const favorited = ref(false)
const noteBody = ref('')
const question = ref<PracticeSoloQuestion | null>(null)
const draft = ref<AnswerValue>(null)
const result = ref<PracticeSoloSubmitResult | null>(null)
const submissions = ref<PracticeSubmissionRecord[]>([])
const sideTab = ref<'result' | 'note' | 'history'>('result')

const questionId = computed(() => Number(route.params.id))
const isProgramming = computed(() => question.value?.type === 'PROGRAMMING')

const resultPillLabel = computed(() => {
  if (!result.value) return ''
  if (result.value.is_correct === true) return '通过'
  if (result.value.is_correct === false) return '未通过'
  return '待判分'
})

const resultPillTone = computed(() => {
  if (!result.value) return 'neutral' as const
  if (result.value.is_correct === true) return 'success' as const
  if (result.value.is_correct === false) return 'danger' as const
  return 'info' as const
})

const submissionTimeline = computed<TimelineItem[]>(() =>
  [...submissions.value]
    .sort((a, b) => b.id - a.id)
    .slice(0, 30)
    .map((row) => {
      const kind = row.kind === 'RUN' ? '运行样例' : '正式提交'
      let detail = '—'
      if (row.is_correct === true) detail = '通过'
      else if (row.is_correct === false) detail = '未通过'
      return {
        id: row.id,
        title: kind,
        detail,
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

function statusLabel(value: PracticeSolveStatus): string {
  if (value === 'UNSEEN') return '未做'
  if (value === 'ATTEMPTED') return '做过'
  if (value === 'SOLVED') return '已通过'
  return '已掌握'
}

async function loadSubmissions(): Promise<void> {
  if (!questionId.value) return
  submissions.value = await listPracticeQuestionSubmissions(questionId.value)
}

async function loadMeta(): Promise<void> {
  const [favs, note] = await Promise.all([
    listPracticeFavorites(),
    getPracticeNote(questionId.value),
  ])
  favorited.value = favs.some((f) => f.question_id === questionId.value)
  noteBody.value = note.body
}

async function load(): Promise<void> {
  loading.value = true
  result.value = null
  draft.value = null
  sideTab.value = 'result'
  try {
    question.value = await getPracticeQuestion(questionId.value)
    sideTab.value = question.value.type === 'PROGRAMMING' ? 'result' : 'note'
    await Promise.all([loadSubmissions(), loadMeta()])
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    question.value = null
  } finally {
    loading.value = false
  }
}

async function toggleFavorite(): Promise<void> {
  if (!question.value) return
  favoriting.value = true
  try {
    if (favorited.value) {
      await removePracticeFavorite(question.value.id)
      favorited.value = false
      ElMessage.success('已取消收藏')
    } else {
      await addPracticeFavorite(question.value.id)
      favorited.value = true
      ElMessage.success('已收藏')
    }
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    favoriting.value = false
  }
}

async function saveNote(): Promise<void> {
  if (!question.value) return
  savingNote.value = true
  try {
    const note = await savePracticeNote(question.value.id, noteBody.value)
    noteBody.value = note.body
    ElMessage.success('笔记已保存')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    savingNote.value = false
  }
}

async function handleRun(): Promise<void> {
  if (!question.value) return
  running.value = true
  try {
    result.value = await runPracticeQuestion(question.value.id, draft.value)
    sideTab.value = 'result'
    await loadSubmissions()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    running.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (!question.value) return
  submitting.value = true
  try {
    result.value = await submitPracticeQuestion(question.value.id, draft.value)
    question.value = {
      ...question.value,
      status: result.value.status,
    }
    sideTab.value = isProgramming.value ? 'result' : 'note'
    await loadSubmissions()
    ElMessage.success(result.value.is_correct ? '提交成功，已通过' : '已提交')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    submitting.value = false
  }
}

watch(questionId, () => {
  void load()
})

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.practice-solo {
  &.is-programming {
    height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
    min-height: 0;
    overflow: hidden;
    gap: 12px;
  }

  &__header-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  &__layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
    gap: 16px;
    align-items: stretch;
    min-height: 0;
  }

  &.is-programming &__layout {
    flex: 1;
    min-height: 0;
  }

  &__stem,
  &__panel {
    min-height: 0;
    display: flex;
    flex-direction: column;
  }

  &.is-programming &__stem,
  &.is-programming &__panel {
    :deep(.el-card__body) {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      padding: 14px 16px;
    }
  }

  &.is-programming &__stem :deep(.el-card__body) {
    overflow: auto;
  }

  &__meta-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  &__editor {
    flex: 0 0 auto;
    min-height: 0;
  }

  &__action-bar {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 10px;
    padding: 10px 0;
    border-top: 1px solid var(--ts-border-color);
    border-bottom: 1px solid var(--ts-border-color);
    flex-shrink: 0;
  }

  &__tabs {
    flex: 1;
    min-height: 0;
    margin-top: 4px;
    display: flex;
    flex-direction: column;

    :deep(.el-tabs__header) {
      margin: 0 0 8px;
      flex-shrink: 0;
    }

    :deep(.el-tabs__content) {
      flex: 1;
      min-height: 0;
      overflow: auto;
      padding-right: 2px;
    }

    :deep(.el-tabs__item) {
      font-size: 13px;
      height: 36px;
      line-height: 36px;
    }
  }

  &__actions {
    display: flex;
    gap: 8px;
    margin-top: 12px;
  }

  &__result {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  &__tab-empty {
    margin: 12px 0;
  }
}

.muted {
  color: var(--ts-text-secondary);
  font-size: 13px;
}

@media (max-width: 960px) {
  .practice-solo.is-programming {
    height: auto;
    overflow: visible;
  }

  .practice-solo__layout {
    grid-template-columns: 1fr;
  }

  .practice-solo.is-programming .practice-solo__stem :deep(.el-card__body),
  .practice-solo.is-programming .practice-solo__panel :deep(.el-card__body) {
    overflow: visible;
  }

  .practice-solo__editor :deep(.answer-programming__editor) {
    height: 260px;
  }
}
</style>
