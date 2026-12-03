/**
 * Student homework list.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">我的作业</h2>
        <p class="ts-page-subtitle">按班级指派的编程/客观题作业</p>
      </div>
    </div>

    <el-card v-loading="loading" shadow="never">
      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无作业"
        description="老师发布并指派班级后会出现在这里。也可以先去刷题。"
        action-label="去练习"
        @action="goPractice"
      />
      <el-table v-else :data="items" @row-click="goDetail">
        <el-table-column prop="title" label="标题" min-width="180" />
        <el-table-column label="进度" width="120">
          <template #default="{ row }">
            {{ row.submitted_count }} / {{ row.question_count }}
          </template>
        </el-table-column>
        <el-table-column label="得分" width="120">
          <template #default="{ row }">
            <span v-if="row.earned_total != null">{{ row.earned_total }} / {{ row.max_total }}</span>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="截止" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.due_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="goDetail(row)">进入</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { listStudentHomeworks } from '@/api/homeworks'
import type { StudentHomeworkSummary } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const items = ref<StudentHomeworkSummary[]>([])

function goDetail(row: StudentHomeworkSummary): void {
  void router.push(RoutePaths.homeworkDetail(row.id))
}

function goPractice(): void {
  void router.push(RoutePaths.practice)
}

onMounted(async () => {
  loading.value = true
  try {
    items.value = await listStudentHomeworks()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
})
</script>
