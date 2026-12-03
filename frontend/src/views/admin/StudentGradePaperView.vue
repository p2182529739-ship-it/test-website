/**
 * Admin: publish-time paper + student answers for one grade row.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ detail?.exam_title || '卷面回看' }}</h2>
        <p class="ts-page-subtitle">
          {{ studentLabel }}
          <template v-if="detail">
            · {{ detail.grade.total_score ?? '—' }} / {{ detail.grade.max_score }}
            · {{ scoringLabel(detail.grade.scoring_status) }}
          </template>
        </p>
      </div>
      <el-button :icon="Back" @click="goBack">返回成绩档案</el-button>
    </header>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <div v-loading="loading" class="paper">
      <article
        v-for="q in detail?.questions || []"
        :key="q.exam_question_id"
        class="paper__item"
      >
        <header class="paper__item-head">
          <strong>第 {{ q.position }} 题</strong>
          <el-tag size="small" effect="plain">{{ questionTypeLabel(q.type) }}</el-tag>
          <span>满分 {{ q.score }}</span>
          <span>
            得分
            {{
              q.earned_score == null
                ? q.needs_manual_grading
                  ? '待阅'
                  : '—'
                : q.earned_score
            }}
          </span>
          <el-tag
            v-if="q.is_correct != null"
            :type="q.is_correct ? 'success' : 'danger'"
            size="small"
          >
            {{ q.is_correct ? '正确' : '错误' }}
          </el-tag>
        </header>
        <h3 class="paper__title">{{ q.title }}</h3>
        <QuestionContent :content="q.content" :type="q.type" />
        <p class="paper__line">
          <strong>学生答案：</strong>{{ formatAnswer(q.type, q.student_answer) }}
        </p>
        <p class="paper__line">
          <strong>参考答案：</strong>{{ formatAnswer(q.type, q.reference_answer) }}
        </p>
        <p v-if="q.explanation" class="paper__line">
          <strong>解析：</strong>{{ q.explanation }}
        </p>
        <p v-if="q.grader_comment" class="paper__line">
          <strong>阅卷备注：</strong>{{ q.grader_comment }}
        </p>
      </article>
      <el-empty v-if="!loading && detail && detail.questions.length === 0" description="无题目" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Back } from '@element-plus/icons-vue'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getStudentGradePaper } from '@/api/grades'
import { toErrorMessage } from '@/api/errors'
import type { ScoringStatus, StudentGradeDetail } from '@/api/types'
import QuestionContent from '@/components/question/QuestionContent.vue'
import { RoutePaths } from '@/router/routes'
import { formatAnswer } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()

const userId = Number(route.params.userId)
const attemptId = Number(route.params.attemptId)
const studentName = computed(() => String(route.query.name || ''))
const studentNo = computed(() => String(route.query.no || ''))
const studentLabel = computed(() => {
  const name = studentName.value
  const no = studentNo.value
  if (name && no) return `${name}（${no}）`
  return name || no || `学生 #${userId}`
})

const loading = ref(false)
const error = ref('')
const detail = ref<StudentGradeDetail | null>(null)

function scoringLabel(status: ScoringStatus): string {
  if (status === 'PENDING_GRADE') return '待阅卷'
  if (status === 'PUBLISHED') return '已公布'
  return '已阅卷'
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getStudentGradePaper(userId, attemptId)
  } catch (err) {
    error.value = toErrorMessage(err)
    detail.value = null
  } finally {
    loading.value = false
  }
}

function goBack(): void {
  router.push({
    path: RoutePaths.adminStudentGrades(userId),
    query: { name: studentName.value || undefined, no: studentNo.value || undefined },
  })
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.paper {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.paper__item {
  padding: 16px 18px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
}

.paper__item-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 8px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.paper__title {
  margin: 0 0 10px;
  font-size: 16px;
}

.paper__line {
  margin: 8px 0 0;
  line-height: 1.6;
}
</style>
