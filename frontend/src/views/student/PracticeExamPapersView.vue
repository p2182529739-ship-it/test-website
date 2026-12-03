/**
 * List finished exam papers available for non-scored practice.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">试卷练习</h2>
        <p class="ts-page-subtitle">
          已考完的试卷可按当前题库重练；不计正式成绩，可自选刷题或模考流程
        </p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.practice)">刷题中心</el-button>
      </div>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="practice-exam-papers__alert"
    />

    <el-card v-loading="loading" shadow="never">
      <TsEmptyState
        v-if="!loading && papers.length === 0"
        title="暂无可练习试卷"
        description="参加考试并交卷后，对应试卷会出现在这里。"
        action-label="查看我的交卷"
        @action="router.push(RoutePaths.myAttempts)"
      />

      <el-table v-else :data="papers" style="width: 100%" @row-click="openPaper">
        <el-table-column prop="title" label="试卷" min-width="200" />
        <el-table-column label="题量" width="140" align="center">
          <template #default="{ row }">
            可练 {{ row.practiceable_count }} / 共 {{ row.question_count }}
          </template>
        </el-table-column>
        <el-table-column label="原考试时长" width="120" align="center">
          <template #default="{ row }">{{ row.duration_minutes }} 分钟</template>
        </el-table-column>
        <el-table-column label="交卷状态" width="110" align="center">
          <template #default="{ row }">
            {{ row.attempt_status === 'TIMED_OUT' ? '超时交卷' : '已交卷' }}
          </template>
        </el-table-column>
        <el-table-column label="交卷时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.finished_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="openPaper(row)">浏览练习</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { listPracticeExamPapers } from '@/api/practice'
import type { PracticeExamPaperSummary } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const error = ref('')
const papers = ref<PracticeExamPaperSummary[]>([])

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    papers.value = await listPracticeExamPapers()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function openPaper(row: PracticeExamPaperSummary): void {
  void router.push(RoutePaths.practiceExamPaper(row.exam_id))
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.practice-exam-papers__alert {
  margin-bottom: 16px;
}
</style>
