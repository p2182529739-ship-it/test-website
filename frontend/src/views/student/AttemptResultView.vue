/**
 * Attempt result page.
 *
 * The backend currently returns the student's answer and the score but no
 * standard answer or explanation (BACKEND_REMEDIATION_PLAN B2). The UI is
 * ready for those fields and degrades gracefully when they are absent.
 */

<template>
  <div v-loading="loading" class="ts-page attempt-result">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-else-if="result">
      <div class="ts-page-header">
        <div>
          <h2 class="ts-page-title">成绩单</h2>
          <p class="ts-page-subtitle">
            提交于 {{ formatDateTime(result.submitted_at) }} ·
            <el-tag :type="statusTag" size="small" effect="plain">{{ statusLabel }}</el-tag>
          </p>
        </div>
        <el-button :icon="Back" @click="goHome">返回首页</el-button>
      </div>

      <el-alert
        v-if="result.scores_pending"
        class="attempt-result__pending-banner"
        type="info"
        show-icon
        :closable="false"
        title="已交卷，成绩待公布"
        description="管理员公布成绩后，可在此查看分数与答题明细。"
      />

      <el-row v-else :gutter="16">
        <el-col :xs="24" :sm="8">
          <el-card shadow="never" class="attempt-result__summary">
            <div class="attempt-result__score">
              <span class="attempt-result__score-value">{{ result.total_score ?? '—' }}</span>
              <span class="attempt-result__score-max">/ {{ result.max_score ?? '—' }}</span>
            </div>
            <div class="attempt-result__ratio">{{ ratio }}</div>
          </el-card>
        </el-col>

        <el-col :xs="24" :sm="16">
          <el-card shadow="never">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="考试编号">{{ result.exam_id }}</el-descriptions-item>
              <el-descriptions-item label="作答编号">{{ result.attempt_id }}</el-descriptions-item>
              <el-descriptions-item label="状态">
                <el-tag :type="statusTag" size="small">{{ statusLabel }}</el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="题目数量">
                {{ result.answers.length }}
              </el-descriptions-item>
            </el-descriptions>
          </el-card>
        </el-col>
      </el-row>

      <el-card v-if="!result.scores_pending" shadow="never">
        <template #header>
          <span>答题明细</span>
        </template>

        <el-table :data="result.answers" style="width: 100%">
          <el-table-column prop="position" label="题号" width="80" align="center" />
          <el-table-column label="题型" width="110" align="center">
            <template #default="{ row }">
              <el-tag :type="questionTypeTag(row.type)" effect="plain" size="small">
                {{ questionTypeLabel(row.type) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="title" label="标题" min-width="200" show-overflow-tooltip />
          <el-table-column label="我的答案" min-width="160">
            <template #default="{ row }">
              {{ formatAnswer(row.type, row.answer) }}
            </template>
          </el-table-column>
          <el-table-column label="得分" width="90" align="center">
            <template #default="{ row }">
              <span v-if="row.needs_manual_grading" class="attempt-result__pending">待阅卷</span>
              <span v-else>{{ row.earned_score ?? 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column label="结果" width="100" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.needs_manual_grading" type="info" size="small">待阅卷</el-tag>
              <el-tag v-else-if="row.is_correct" type="success" size="small">正确</el-tag>
              <el-tag v-else type="danger" size="small">错误</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="评测 / 评语" min-width="220">
            <template #default="{ row }">
              <JudgeDetailPanel v-if="row.judge_detail" :detail="row.judge_detail" />
              <span v-else>{{ row.grader_comment || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
        <el-empty
          v-if="result.answers.length === 0"
          description="试卷已归档，仅保留成绩汇总"
        />
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Back } from '@element-plus/icons-vue'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getAttemptResult } from '@/api/attempts'
import { toErrorMessage } from '@/api/errors'
import type { ExamResult } from '@/api/types'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import { RoutePaths } from '@/router/routes'
import { formatAnswer, formatDateTime, formatScoreRatio } from '@/utils/format'
import { questionTypeLabel, questionTypeTag } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()

const result = ref<ExamResult | null>(null)
const loading = ref(true)
const error = ref('')

const ratio = computed(() => {
  if (!result.value) return '—'
  return formatScoreRatio(result.value.total_score, result.value.max_score)
})

const statusLabel = computed(() => {
  switch (result.value?.status) {
    case 'SUBMITTED':
      return '已交卷'
    case 'TIMED_OUT':
      return '超时交卷'
    case 'IN_PROGRESS':
      return '进行中'
    default:
      return '未知'
  }
})

const statusTag = computed<'success' | 'warning' | 'info'>(() => {
  switch (result.value?.status) {
    case 'SUBMITTED':
      return 'success'
    case 'TIMED_OUT':
      return 'warning'
    default:
      return 'info'
  }
})

function goHome(): void {
  void router.replace(RoutePaths.home)
}

onMounted(async () => {
  const id = Number(route.params.id)
  if (!Number.isInteger(id) || id <= 0) {
    error.value = '作答编号无效'
    loading.value = false
    return
  }

  try {
    result.value = await getAttemptResult(id)
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped lang="scss">
.attempt-result__pending-banner {
  margin-bottom: 16px;
}

.attempt-result {
  &__summary {
    text-align: center;
  }

  &__score {
    display: flex;
    align-items: baseline;
    justify-content: center;
    gap: var(--ts-space-xs);
  }

  &__score-value {
    font-family: var(--ts-font-mono);
    font-size: 40px;
    color: var(--ts-text-primary);
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
  }

  &__score-max {
    font-size: 18px;
    color: var(--ts-text-secondary);
  }

  &__ratio {
    margin-top: var(--ts-space-xs);
    font-size: 16px;
    color: var(--ts-text-regular);
  }

  &__note {
    margin-top: var(--ts-space-md);
    font-size: 12px;
    color: var(--ts-text-secondary);
  }

  &__pending {
    color: var(--ts-text-secondary);
    font-size: 13px;
  }
}
</style>
