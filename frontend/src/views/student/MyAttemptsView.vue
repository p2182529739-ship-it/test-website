/**
 * My attempts (student): every submitted / in-progress paper of mine.
 * This is the missing "my papers" entry — without it a student who leaves
 * the result page has no way back to a submitted paper.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">我的交卷</h2>
        <p class="ts-page-subtitle">共 {{ total }} 场作答（含进行中）</p>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never">
      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无作答记录"
        description="参加考试并交卷后，成绩与试卷会显示在这里。"
        action-label="查看考试"
        @action="goExams"
      />

      <el-table v-else :data="items" style="width: 100%">
        <el-table-column prop="id" label="作答编号" width="100" />
        <el-table-column prop="exam_id" label="考试编号" width="100" align="center" />
        <el-table-column label="状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="得分" width="150" align="center">
          <template #default="{ row }">
            <span v-if="row.status === 'IN_PROGRESS'">—</span>
            <span v-else-if="row.scores_pending">成绩待公布</span>
            <span v-else>{{ row.total_score ?? '待评测' }} / {{ row.max_score ?? '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="交卷时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.submitted_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="240" align="center" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.status === 'IN_PROGRESS'" link type="warning" @click="goAttempt(row.id)">
              继续作答
            </el-button>
            <template v-else>
              <el-button link type="primary" @click="goResult(row.id)">查看成绩单</el-button>
              <el-button link @click="goPractice(row.exam_id)">去练习</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>

      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { listMyAttempts } from '@/api/attempts'
import { toErrorMessage } from '@/api/errors'
import type { AttemptStatus, AttemptSummary } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()

const items = ref<AttemptSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const error = ref('')

function statusLabel(status: AttemptStatus): string {
  switch (status) {
    case 'IN_PROGRESS':
      return '进行中'
    case 'SUBMITTED':
      return '已交卷'
    case 'TIMED_OUT':
      return '超时交卷'
    default:
      return status
  }
}

function statusTag(status: AttemptStatus): 'warning' | 'success' | 'info' {
  switch (status) {
    case 'IN_PROGRESS':
      return 'warning'
    case 'SUBMITTED':
      return 'success'
    case 'TIMED_OUT':
      return 'info'
    default:
      return 'info'
  }
}

async function loadList(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const result = await listMyAttempts({ page: page.value, page_size: pageSize.value })
    items.value = result.items
    total.value = result.total
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function handlePageChange(next: number): void {
  page.value = next
  void loadList()
}

function goAttempt(id: number): void {
  void router.push(RoutePaths.attempt(id))
}

function goResult(id: number): void {
  void router.push(RoutePaths.attemptResult(id))
}

function goPractice(examId: number): void {
  void router.push(RoutePaths.practiceExamPaper(examId))
}

function goExams(): void {
  void router.push(RoutePaths.exams)
}

onMounted(() => {
  void loadList()
})
</script>
