/**
 * Practice history list for the current student.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">练习记录</h2>
        <p class="ts-page-subtitle">{{ total }} 次</p>
      </div>
      <div>
        <el-button @click="goWrongBook">错题集</el-button>
        <el-button type="primary" @click="goCenter">开始练习</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never">
      <el-empty v-if="!loading && items.length === 0" description="暂无练习记录" />
      <el-table v-else :data="items" style="width: 100%">
        <el-table-column prop="id" label="编号" width="80" />
        <el-table-column label="模块" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.tag_path || '全部题库' }}</template>
        </el-table-column>
        <el-table-column label="模式" width="110" align="center">
          <template #default="{ row }">
            {{ row.feedback_mode === 'IMMEDIATE' ? '即时解析' : '统一解析' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 'FINISHED' ? 'success' : 'warning'" size="small">
              {{ row.status === 'FINISHED' ? '已完成' : '进行中' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="正确/总数" width="110" align="center">
          <template #default="{ row }">
            {{ row.correct_count }} / {{ row.actual_count }}
          </template>
        </el-table-column>
        <el-table-column label="正确率" width="90" align="center">
          <template #default="{ row }">
            {{ row.accuracy == null ? '—' : `${Math.round(row.accuracy * 100)}%` }}
          </template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'IN_PROGRESS'"
              link
              type="warning"
              @click="goSession(row.id)"
            >
              继续
            </el-button>
            <el-button v-else link type="primary" @click="goResult(row.id)">查看</el-button>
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

import { toErrorMessage } from '@/api/errors'
import { listPracticeHistory } from '@/api/practice'
import type { PracticeSessionSummary } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const items = ref<PracticeSessionSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listPracticeHistory({ page: page.value, page_size: pageSize.value })
    items.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function handlePageChange(value: number): void {
  page.value = value
  void load()
}

function goCenter(): void {
  void router.push(RoutePaths.practice)
}

function goWrongBook(): void {
  void router.push(RoutePaths.practiceWrong)
}

function goSession(id: number): void {
  void router.push(RoutePaths.practiceSession(id))
}

function goResult(id: number): void {
  void router.push(RoutePaths.practiceResult(id))
}

onMounted(() => {
  void load()
})
</script>
