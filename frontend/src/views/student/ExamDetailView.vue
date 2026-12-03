/**
 * Exam detail page: shows the description, question count and the entry
 * point for starting an attempt.
 *
 * Exam lifecycle on this page:
 *   no attempt            -> "开始考试"
 *   IN_PROGRESS attempt   -> "继续考试" (resume, server returns 200)
 *   SUBMITTED / TIMED_OUT -> score + "查看成绩单"
 * The backend enforces one attempt per student per exam (409 on re-start).
 */

<template>
  <div v-loading="loading" class="ts-page exam-detail">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-else-if="exam">
      <div class="ts-page-header">
        <div>
          <h2 class="ts-page-title">{{ exam.title }}</h2>
          <p class="ts-page-subtitle">创建于 {{ formatDateTime(exam.created_at) }}</p>
        </div>
        <el-button :icon="Back" @click="goBack">返回考试列表</el-button>
      </div>

      <el-alert
        v-if="myAttempt && myAttempt.status === 'IN_PROGRESS'"
        type="warning"
        show-icon
        :closable="false"
        title="你有正在进行中的考试，可继续作答"
      />

      <el-alert
        v-if="myAttempt && myAttempt.status !== 'IN_PROGRESS'"
        type="success"
        show-icon
        :closable="false"
        :title="`你已参加过本场考试，得分 ${myAttempt.total_score ?? '—'} / ${myAttempt.max_score}`"
      />

      <el-card shadow="never">
        <el-descriptions :column="3" border>
          <el-descriptions-item label="考试时长">
            {{ exam.duration_minutes }} 分钟
          </el-descriptions-item>
          <el-descriptions-item label="题目数量">
            {{ questions.length }}
          </el-descriptions-item>
          <el-descriptions-item label="总分">
            {{ totalScore }}
          </el-descriptions-item>
          <el-descriptions-item v-if="exam.starts_at" label="开始时间">
            {{ formatDateTime(exam.starts_at) }}
          </el-descriptions-item>
          <el-descriptions-item v-if="exam.ends_at" label="结束时间">
            {{ formatDateTime(exam.ends_at) }}
          </el-descriptions-item>
        </el-descriptions>

        <el-divider />

        <h4 class="exam-detail__section-title">考试说明</h4>
        <p class="exam-detail__description">
          {{ exam.description || '暂无说明' }}
        </p>
      </el-card>

      <el-card shadow="never">
        <template #header>
          <div class="exam-detail__card-header">
            <span>题目列表</span>
            <span class="exam-detail__count">共 {{ questions.length }} 题</span>
          </div>
        </template>

        <el-empty v-if="questions.length === 0" description="该考试还没有题目" />

        <el-table v-else :data="questions" style="width: 100%">
          <el-table-column prop="position" label="题号" width="80" align="center" />
          <el-table-column prop="title" label="标题" min-width="260" show-overflow-tooltip />
          <el-table-column label="题型" width="110" align="center">
            <template #default="{ row }">
              <el-tag :type="questionTypeTag(row.type)" effect="plain" size="small">
                {{ questionTypeLabel(row.type) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="score" label="分值" width="90" align="center" />
        </el-table>
      </el-card>

      <div class="exam-detail__actions">
        <el-button
          v-if="showStart"
          type="primary"
          size="large"
          :icon="VideoPlay"
          :loading="starting"
          @click="handleStart"
        >
          开始考试
        </el-button>
        <el-button
          v-else-if="showResume"
          type="warning"
          size="large"
          :icon="VideoPlay"
          :loading="starting"
          @click="handleResume"
        >
          继续考试
        </el-button>
        <el-button
          v-else-if="showResult"
          type="success"
          size="large"
          :loading="starting"
          @click="handleViewResult"
        >
          查看成绩单
        </el-button>
        <el-alert
          v-else-if="!auth.isStudent"
          type="info"
          show-icon
          :closable="false"
          title="管理员账号不能参加考试"
        />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Back, VideoPlay } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listMyAttempts, startAttempt } from '@/api/attempts'
import { ApiError, toErrorMessage } from '@/api/errors'
import type { AttemptSummary, Exam, ExamQuestionItem } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { useExamStore } from '@/stores/exam'
import { formatDateTime } from '@/utils/format'
import { questionTypeLabel, questionTypeTag } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const store = useExamStore()

const exam = ref<Exam | null>(null)
const questions = ref<ExamQuestionItem[]>([])
const myAttempt = ref<AttemptSummary | null>(null)
const loading = ref(true)
const starting = ref(false)
const error = ref('')

const totalScore = computed(() => questions.value.reduce((sum, item) => sum + item.score, 0))

/** No attempt yet: fresh entry point. */
const showStart = computed(
  () => auth.isStudent && myAttempt.value === null && questions.value.length > 0,
)
/** Unfinished paper: resume instead of creating a parallel attempt. */
const showResume = computed(
  () => auth.isStudent && myAttempt.value?.status === 'IN_PROGRESS',
)
/** Finished paper: entry back to the submitted paper / result. */
const showResult = computed(
  () =>
    auth.isStudent &&
    myAttempt.value !== null &&
    (myAttempt.value.status === 'SUBMITTED' || myAttempt.value.status === 'TIMED_OUT'),
)

async function handleStart(): Promise<void> {
  if (!exam.value || starting.value) return

  starting.value = true
  try {
    const attempt = await startAttempt(exam.value.id)
    ElMessage.success('考试已开始')
    await router.push(RoutePaths.attempt(attempt.id))
  } catch (err) {
    // Already submitted (409): guide the student back to the result instead
    // of leaving them stuck on a dead "开始考试" button.
    if (err instanceof ApiError && err.isConflict && myAttempt.value) {
      ElMessage.warning('该考试已交卷，每场考试仅可参加一次')
      await router.push(RoutePaths.attemptResult(myAttempt.value.id))
      return
    }
    ElMessage.error(toErrorMessage(err))
    await refreshMyAttempt()
  } finally {
    starting.value = false
  }
}

async function handleResume(): Promise<void> {
  if (myAttempt.value) {
    await router.push(RoutePaths.attempt(myAttempt.value.id))
    return
  }
  await handleStart()
}

function handleViewResult(): void {
  if (myAttempt.value) {
    void router.push(RoutePaths.attemptResult(myAttempt.value.id))
  }
}

function goBack(): void {
  void router.push(RoutePaths.exams)
}

async function refreshMyAttempt(): Promise<void> {
  if (!auth.isStudent || !exam.value) return
  try {
    const page = await listMyAttempts({ exam_id: exam.value.id, page: 1, page_size: 1 })
    myAttempt.value = page.items[0] ?? null
  } catch {
    // History is a progressive enhancement; exam info still renders.
    myAttempt.value = null
  }
}

onMounted(async () => {
  const id = Number(route.params.id)
  if (!Number.isInteger(id) || id <= 0) {
    error.value = '考试编号无效'
    loading.value = false
    return
  }

  try {
    exam.value = await store.fetchDetail(id)
    const result = await store.fetchQuestions(id)
    questions.value = result.items
    await refreshMyAttempt()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped lang="scss">
.exam-detail {
  &__section-title {
    margin: 0 0 var(--ts-space-md);
    font-size: 15px;
  }

  &__description {
    margin: 0;
    line-height: 1.8;
    color: var(--ts-text-regular);
    white-space: pre-wrap;
  }

  &__card-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  &__count {
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__actions {
    display: flex;
    justify-content: center;
    padding: var(--ts-space-sm) 0;
  }
}
</style>
