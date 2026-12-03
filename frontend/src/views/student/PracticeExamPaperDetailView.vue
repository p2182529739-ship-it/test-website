/**
 * Browse a finished exam paper (live bank questions) and start brush/mock practice.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ detail?.title || '试卷练习' }}</h2>
        <p class="ts-page-subtitle">
          题面取自题库当前版本；练习不计正式成绩
          <template v-if="detail">
            · 可练 {{ detail.practiceable_count }} 题
            <span v-if="detail.skipped_count > 0">（跳过 {{ detail.skipped_count }} 题）</span>
          </template>
        </p>
      </div>
      <div class="practice-exam-detail__actions">
        <el-button @click="router.push(RoutePaths.practiceExamPapers)">返回列表</el-button>
        <el-button
          type="primary"
          :disabled="!detail || detail.practiceable_count === 0"
          @click="showStart = true"
        >
          开始练习
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="practice-exam-detail__alert"
    />

    <el-alert
      v-if="detail && detail.skipped_count > 0"
      type="info"
      show-icon
      :closable="false"
      class="practice-exam-detail__alert"
      title="部分题目不可练习（已删除或题型不支持），开始时将自动跳过。"
    />

    <el-card v-loading="loading" shadow="never">
      <el-table v-if="detail" :data="detail.questions" style="width: 100%">
        <el-table-column prop="position" label="#" width="64" align="center" />
        <el-table-column label="题号" width="120">
          <template #default="{ row }">{{ row.question_code || '—' }}</template>
        </el-table-column>
        <el-table-column label="题型" width="110">
          <template #default="{ row }">
            {{ row.type ? questionTypeLabel(row.type) : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="难度" width="90">
          <template #default="{ row }">
            {{ row.difficulty ? difficultyLabel(row.difficulty) : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="标题" min-width="220">
          <template #default="{ row }">{{ row.title || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.practiceable" type="success" size="small" effect="plain">可练</el-tag>
            <el-tag v-else type="info" size="small" effect="plain">
              {{ skipReasonLabel(row.skip_reason) }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="showStart" title="选择练习流程" width="440px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="流程">
          <el-radio-group v-model="mode">
            <el-radio-button value="BRUSH">刷题</el-radio-button>
            <el-radio-button value="MOCK">模考</el-radio-button>
          </el-radio-group>
          <p class="practice-exam-detail__hint">
            {{
              mode === 'BRUSH'
                ? '逐题作答，可即时查看对错与解析。'
                : '整卷作答，交卷后再看结果；不计正式成绩，无切屏监考。'
            }}
          </p>
        </el-form-item>
        <el-form-item v-if="mode === 'MOCK'" label="计时">
          <el-switch v-model="useExamDuration" active-text="使用原考试时长" />
          <p v-if="detail && useExamDuration" class="practice-exam-detail__hint">
            {{ detail.duration_minutes }} 分钟
          </p>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showStart = false">取消</el-button>
        <el-button type="primary" :loading="starting" @click="handleStart">开始</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { getPracticeExamPaper, startPracticeExamPaper } from '@/api/practice'
import type { PaperPracticeMode, PracticeExamPaperDetail } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { difficultyLabel, questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()

const examId = computed(() => Number(route.params.examId))
const loading = ref(false)
const starting = ref(false)
const error = ref('')
const detail = ref<PracticeExamPaperDetail | null>(null)
const showStart = ref(false)
const mode = ref<PaperPracticeMode>('BRUSH')
const useExamDuration = ref(false)

function skipReasonLabel(reason: string | null): string {
  switch (reason) {
    case 'deleted':
      return '已删除'
    case 'unsupported_type':
      return '不支持'
    case 'missing':
      return '缺失'
    default:
      return '不可练'
  }
}

async function load(): Promise<void> {
  if (!Number.isFinite(examId.value) || examId.value <= 0) {
    error.value = '无效的试卷编号'
    return
  }
  loading.value = true
  error.value = ''
  try {
    detail.value = await getPracticeExamPaper(examId.value)
  } catch (err) {
    detail.value = null
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function handleStart(): Promise<void> {
  if (!detail.value) return
  starting.value = true
  try {
    const session = await startPracticeExamPaper(examId.value, {
      mode: mode.value,
      use_exam_duration: mode.value === 'MOCK' ? useExamDuration.value : false,
    })
    if (session.skipped_unavailable_count > 0) {
      ElMessage.info(`已跳过 ${session.skipped_unavailable_count} 道不可练习题目`)
    }
    showStart.value = false
    await router.push(RoutePaths.practiceSession(session.id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    starting.value = false
  }
}

watch(examId, () => {
  void load()
})

onMounted(() => {
  void load()
})
</script>

<style scoped>
.practice-exam-detail__actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.practice-exam-detail__alert {
  margin-bottom: 16px;
}

.practice-exam-detail__hint {
  margin: 8px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  line-height: 1.5;
}
</style>
