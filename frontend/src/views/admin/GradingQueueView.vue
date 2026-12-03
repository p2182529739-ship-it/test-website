/**
 * Org-wide grading queue: exams with pending manual scores or ready to publish.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">待阅 / 成绩</h2>
        <p class="ts-page-subtitle">
          汇总仍有待评主观/编程题的考试；待阅为 0 时可直接公布成绩
        </p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </header>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && items.length === 0" description="暂无待处理考试" />
      <el-table v-else :data="items" stripe style="width: 100%">
        <el-table-column prop="title" label="考试" min-width="200" show-overflow-tooltip />
        <el-table-column label="运行态" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ runtimeLabel(row.runtime_status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="待阅题" width="90" align="center">
          <template #default="{ row }">{{ row.pending_answer_count }}</template>
        </el-table-column>
        <el-table-column label="待阅卷" width="90" align="center">
          <template #default="{ row }">{{ row.pending_attempt_count }}</template>
        </el-table-column>
        <el-table-column label="成绩" width="100" align="center">
          <template #default="{ row }">
            <el-tag
              :type="row.scores_published ? 'success' : 'info'"
              size="small"
              effect="plain"
            >
              {{ row.scores_published ? '已公布' : '未公布' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.pending_answer_count > 0"
              link
              type="warning"
              @click="goGrade(row.exam_id)"
            >
              去阅卷
            </el-button>
            <el-button
              v-if="row.can_publish"
              link
              type="primary"
              :loading="publishingId === row.exam_id"
              @click="handlePublish(row)"
            >
              公布成绩
            </el-button>
            <el-button link type="primary" @click="goScores(row.exam_id)">学生成绩</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { publishExamScores } from '@/api/exams'
import { fetchGradingQueue, type GradingQueueItem } from '@/api/grading'
import { RoutePaths } from '@/router/routes'

const router = useRouter()
const loading = ref(false)
const publishingId = ref<number | null>(null)
const error = ref('')
const items = ref<GradingQueueItem[]>([])

function runtimeLabel(value: string): string {
  switch (value) {
    case 'ONGOING':
      return '进行中'
    case 'ENDED':
      return '已结束'
    case 'SCHEDULED':
      return '未开始'
    case 'ARCHIVED':
      return '已归档'
    default:
      return value
  }
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await fetchGradingQueue()
    items.value = data.items
  } catch (err) {
    error.value = toErrorMessage(err)
    items.value = []
  } finally {
    loading.value = false
  }
}

function goGrade(examId: number): void {
  void router.push(RoutePaths.adminExamGrading(examId))
}

function goScores(examId: number): void {
  void router.push(RoutePaths.adminExamScores(examId))
}

async function handlePublish(row: GradingQueueItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `公布后学生可查看「${row.title}」的分数与解析。确定公布？`,
      '公布成绩',
      { confirmButtonText: '公布', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  publishingId.value = row.exam_id
  try {
    await publishExamScores(row.exam_id)
    ElMessage.success('成绩已公布')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    publishingId.value = null
  }
}

onMounted(() => {
  void load()
})
</script>
