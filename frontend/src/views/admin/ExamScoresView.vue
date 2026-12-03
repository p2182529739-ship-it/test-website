/**
 * Per-exam student score roster (includes assigned students who never started).
 */

<template>
  <div v-loading="loading" class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">考试成绩 — {{ examTitle }}</h2>
        <p class="ts-page-subtitle">
          <template v-if="currentSittingLabel">场次 {{ currentSittingLabel }}；</template>
          共 {{ total }} 人；指定名单中未开考显示「未考试」，不计 0 分
        </p>
      </div>
      <div class="exam-scores__actions">
        <el-button :loading="exporting" @click="handleExport">导出成绩</el-button>
        <el-button @click="goAttempts">作答记录</el-button>
        <el-button type="primary" @click="goGrading">人工阅卷</el-button>
        <el-button :icon="Back" @click="goBack">返回考试管理</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card shadow="never" class="ts-toolbar-card">
      <div class="ts-toolbar">
        <el-select
          v-if="sittings.length > 1"
          v-model="selectedExamId"
          filterable
          placeholder="场次（日期编号）"
          style="min-width: 220px"
          @change="handleSittingChange"
        >
          <el-option
            v-for="sitting in sittings"
            :key="sitting.id"
            :label="sittingOptionLabel(sitting)"
            :value="sitting.id"
          />
        </el-select>
        <el-select
          v-if="showClassFilter"
          v-model="classId"
          clearable
          filterable
          placeholder="班级"
          style="min-width: 160px"
          @change="handleSearch"
        >
          <el-option
            v-for="room in classOptions"
            :key="room.id"
            :label="room.name"
            :value="room.id"
          />
        </el-select>
        <el-input
          v-model="studentNo"
          clearable
          placeholder="身份证 / 姓名"
          style="max-width: 220px"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-select
          v-model="statusFilter"
          clearable
          placeholder="状态"
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option label="全部" value="" />
          <el-option label="未考试" value="ABSENT" />
          <el-option label="待阅卷" value="PENDING_GRADE" />
          <el-option label="已阅卷" value="GRADED" />
          <el-option label="已公布" value="PUBLISHED" />
        </el-select>
        <el-button type="primary" :loading="loading" @click="handleSearch">查询</el-button>
      </div>
    </el-card>

    <el-card shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && items.length === 0" description="暂无成绩记录" />
      <el-table v-else :data="items" stripe style="width: 100%">
        <el-table-column label="身份证" min-width="168">
          <template #default="{ row }">{{ row.id_card || row.student_no || '—' }}</template>
        </el-table-column>
        <el-table-column prop="student_name" label="姓名" min-width="100" />
        <el-table-column label="班级" min-width="120">
          <template #default="{ row }">{{ row.class_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="成绩" width="120" align="center">
          <template #default="{ row }">
            <span v-if="row.scoring_status === 'ABSENT'" class="exam-scores__absent">未考试</span>
            <span v-else-if="row.total_score == null">—</span>
            <span v-else>{{ row.total_score }}/{{ row.max_score }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="scoringTag(row.scoring_status)" size="small" effect="plain">
              {{ scoringLabel(row.scoring_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="交卷时间" min-width="160">
          <template #default="{ row }">
            {{ row.scoring_status === 'ABSENT' ? '—' : formatDateTime(row.submitted_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.attempt_id && row.scoring_status !== 'ABSENT'"
              link
              type="primary"
              @click="openPaper(row)"
            >
              查看卷面
            </el-button>
            <span v-else class="exam-scores__muted">—</span>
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

import { toErrorMessage } from '@/api/errors'
import { createScoreExport, downloadScoreExport, getExam, listExams } from '@/api/exams'
import { listExamScores } from '@/api/grades'
import { listClasses } from '@/api/orgs'
import type { ClassRoom, Exam, ExamScoreItem, ScoringStatus } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatDateTime, formatDateTimeShort } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const routeExamId = Number(route.params.id)
const selectedExamId = ref(routeExamId)
const examTitle = ref(`#${route.params.id}`)
const currentSittingLabel = ref<string | null>(null)
const assigneeKind = ref<Exam['assignee_kind']>('OPEN')
const sittings = ref<Exam[]>([])
const allClasses = ref<ClassRoom[]>([])
const classNames = ref<string[]>([])
const classId = ref<number | undefined>()
const items = ref<ExamScoreItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const studentNo = ref('')
const statusFilter = ref('')
const loading = ref(false)
const exporting = ref(false)
const error = ref('')

const classOptions = computed(() => {
  const names = new Set(classNames.value)
  if (!names.size) return allClasses.value
  return allClasses.value.filter((room) => names.has(room.name))
})

const showClassFilter = computed(
  () =>
    (assigneeKind.value === 'CLASS' || assigneeKind.value === 'MIXED') &&
    classOptions.value.length > 0,
)

function sittingOptionLabel(sitting: Exam): string {
  const label = sitting.sitting_label || `#${sitting.id}`
  const window = sitting.starts_at ? formatDateTimeShort(sitting.starts_at) : '未排期'
  const scope =
    sitting.class_names?.length
      ? sitting.class_names.join('、')
      : sitting.assignee_kind === 'MEMBERS'
        ? '指定成员'
        : '组织开放'
  return `${label} · ${window} · ${scope}`
}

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

async function loadList(): Promise<void> {
  const examId = selectedExamId.value
  if (!Number.isInteger(examId) || examId <= 0) {
    error.value = '考试编号无效'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const data = await listExamScores(examId, {
      page: page.value,
      page_size: pageSize.value,
      student_no: studentNo.value.trim() || undefined,
      scoring_status: statusFilter.value || undefined,
      class_id: classId.value,
    })
    items.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = toErrorMessage(err)
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  void loadList()
}

function handlePageChange(next: number): void {
  page.value = next
  void loadList()
}

async function handleSittingChange(): Promise<void> {
  classId.value = undefined
  page.value = 1
  const sitting = sittings.value.find((item) => item.id === selectedExamId.value)
  if (sitting) {
    examTitle.value = sitting.title
    currentSittingLabel.value = sitting.sitting_label ?? null
    assigneeKind.value = sitting.assignee_kind ?? 'OPEN'
    classNames.value = sitting.class_names ?? []
  }
  void router.replace(RoutePaths.adminExamScores(selectedExamId.value))
  await loadList()
}

function openPaper(row: ExamScoreItem): void {
  if (!row.attempt_id) return
  void router.push({
    path: RoutePaths.adminStudentGradePaper(row.user_id, row.attempt_id),
    query: { name: row.student_name, no: row.student_no },
  })
}

function goAttempts(): void {
  void router.push(RoutePaths.adminExamAttempts(selectedExamId.value))
}

function goGrading(): void {
  void router.push(RoutePaths.adminExamGrading(selectedExamId.value))
}

function goBack(): void {
  void router.push(RoutePaths.adminExams)
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    const job = await createScoreExport(selectedExamId.value, {
      format: 'xlsx',
      class_id: classId.value,
    })
    const blob = await downloadScoreExport(job.id)
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = job.file_name
    anchor.click()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${job.row_count} 条成绩`)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  try {
    const exam = await getExam(routeExamId)
    examTitle.value = exam.title
    currentSittingLabel.value = exam.sitting_label ?? null
    assigneeKind.value = exam.assignee_kind ?? 'OPEN'
    classNames.value = exam.class_names ?? []
    const rootId = exam.root_exam_id || exam.id
    const page = await listExams({ root_exam_id: rootId, page_size: 100 })
    sittings.value = page.items
    if (!sittings.value.some((item) => item.id === selectedExamId.value)) {
      sittings.value = [exam, ...sittings.value]
    }
    allClasses.value = await listClasses().catch(() => [])
  } catch {
    /* keep fallback title */
  }
  await loadList()
})
</script>

<style scoped>
.exam-scores__actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.exam-scores__absent {
  color: var(--el-text-color-secondary);
  font-weight: 500;
}

.exam-scores__muted {
  color: var(--el-text-color-placeholder);
}
</style>
