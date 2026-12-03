/**
 * Admin: cross-exam grade archive for one student.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">成绩档案</h2>
        <p class="ts-page-subtitle">
          {{ studentLabel }} · 共 {{ total }} 场
        </p>
      </div>
      <div class="student-grades__actions">
        <el-button @click="goArchive">成绩管理</el-button>
        <el-button :icon="Back" @click="goBack">返回学生列表</el-button>
      </div>
    </header>

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && items.length === 0" description="暂无考试成绩" />
      <el-table v-else :data="items" style="width: 100%" stripe>
        <el-table-column prop="exam_title" label="考试" min-width="180" />
        <el-table-column prop="class_name" label="班级" min-width="120">
          <template #default="{ row }">{{ row.class_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="得分" width="120" align="center">
          <template #default="{ row }">
            <span v-if="row.scoring_status === 'ABSENT'">未考试</span>
            <span v-else-if="row.total_score == null">—</span>
            <span v-else>{{ row.total_score }} / {{ row.max_score }}</span>
          </template>
        </el-table-column>
        <el-table-column label="阅卷状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="scoringTag(row.scoring_status)" size="small">
              {{ scoringLabel(row.scoring_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="交卷" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.submitted_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.attempt_id && row.scoring_status !== 'ABSENT'"
              link
              type="primary"
              @click="openPaper(row)"
            >
              查看卷面
            </el-button>
            <span v-else>—</span>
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
import { Back } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listStudentGrades } from '@/api/grades'
import { toErrorMessage } from '@/api/errors'
import type { ScoringStatus, StudentGradeItem } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const userId = Number(route.params.userId)
const studentName = computed(() => String(route.query.name || ''))
const studentNo = computed(() => String(route.query.no || ''))
const studentLabel = computed(() => {
  const name = studentName.value
  const no = studentNo.value
  if (name && no) return `${name}（${no}）`
  return name || no || `学生 #${userId}`
})

const loading = ref(false)
const items = ref<StudentGradeItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20

function scoringLabel(status: ScoringStatus): string {
  if (status === 'ABSENT') return '未考试'
  if (status === 'PENDING_GRADE') return '待阅卷'
  if (status === 'PUBLISHED') return '已公布'
  return '已阅卷'
}

function scoringTag(status: ScoringStatus): 'warning' | 'success' | 'info' {
  if (status === 'ABSENT') return 'info'
  if (status === 'PENDING_GRADE') return 'warning'
  if (status === 'PUBLISHED') return 'success'
  return 'info'
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listStudentGrades(userId, {
      page: page.value,
      page_size: pageSize,
    })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function handlePageChange(next: number): void {
  page.value = next
  void load()
}

function openPaper(row: StudentGradeItem): void {
  if (!row.attempt_id || row.scoring_status === 'ABSENT') return
  router.push({
    path: RoutePaths.adminStudentGradePaper(userId, row.attempt_id),
    query: { name: studentName.value || undefined, no: studentNo.value || undefined },
  })
}

function goBack(): void {
  router.push(RoutePaths.adminStudents)
}

function goArchive(): void {
  router.push(RoutePaths.adminGrades)
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.student-grades__actions {
  display: flex;
  gap: 8px;
}
</style>
