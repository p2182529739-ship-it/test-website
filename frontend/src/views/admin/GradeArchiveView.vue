/**
 * Grade management page — filter layout mirrors the standalone grade-admin UI:
 * row1 keyword + search; row2 school / major / class + search + export.
 */

<template>
  <div class="ts-page grade-mgmt">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">成绩管理</h2>
      </div>
    </header>

    <div class="grade-mgmt__filters">
      <div class="grade-mgmt__row">
        <el-input
          v-model="filters.keyword"
          clearable
          placeholder="姓名或学号"
          class="grade-mgmt__input grade-mgmt__input--wide"
          @keyup.enter="search"
          @clear="search"
        />
        <el-button type="primary" :icon="Search" :loading="loading" @click="search" />
        <el-button type="primary" plain @click="openStudentFocus">按学生查看</el-button>
      </div>

      <div class="grade-mgmt__row">
        <el-select
          v-model="filters.school_name"
          clearable
          filterable
          allow-create
          default-first-option
          placeholder="学校(必须精确)"
          class="grade-mgmt__input"
          @change="onSchoolChange"
        >
          <el-option v-for="name in meta.schools" :key="name" :label="name" :value="name" />
        </el-select>
        <el-select
          v-model="filters.major_name"
          clearable
          filterable
          allow-create
          default-first-option
          placeholder="专业"
          class="grade-mgmt__input"
          @change="onMajorChange"
        >
          <el-option v-for="name in filteredMajors" :key="name" :label="name" :value="name" />
        </el-select>
        <el-select
          v-model="filters.class_id"
          clearable
          filterable
          placeholder="班级"
          class="grade-mgmt__input"
          @change="search"
        >
          <el-option
            v-for="item in filteredClasses"
            :key="item.id"
            :label="item.name"
            :value="item.id"
          />
        </el-select>
        <el-select
          v-model="filters.exam_id"
          clearable
          filterable
          placeholder="考试(导出必选)"
          class="grade-mgmt__input grade-mgmt__input--exam"
          @change="search"
        >
          <el-option
            v-for="exam in meta.exams"
            :key="exam.id"
            :label="exam.title"
            :value="exam.id"
          />
        </el-select>
        <el-button type="primary" :icon="Search" :loading="loading" @click="search" />
        <el-button type="primary" :loading="exporting" @click="exportExcel">
          导出本场成绩
        </el-button>
      </div>
    </div>

    <div v-loading="loading" class="grade-mgmt__table-wrap">
      <div class="grade-mgmt__table-body">
        <el-table
          :data="items"
          border
          stripe
          size="small"
          height="100%"
          empty-text="No Data"
          style="width: 100%"
        >
          <el-table-column prop="student_no" label="学号" min-width="110" />
          <el-table-column prop="student_name" label="姓名" min-width="80" />
          <el-table-column label="学校" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">{{ row.school_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="专业" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">{{ row.major_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="班级" min-width="100" show-overflow-tooltip>
            <template #default="{ row }">{{ row.class_name || '—' }}</template>
          </el-table-column>
          <el-table-column
            prop="exam_title"
            label="科目"
            min-width="160"
            show-overflow-tooltip
          />
          <el-table-column label="成绩" width="96" align="center">
            <template #default="{ row }">
              <span v-if="row.scoring_status === 'ABSENT'">—</span>
              <span v-else>{{ formatScore(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="备注" width="96" align="center">
            <template #default="{ row }">
              <el-tag
                v-if="row.scoring_status === 'ABSENT'"
                type="info"
                size="small"
                effect="plain"
              >
                {{ row.remark || '未考试' }}
              </el-tag>
              <span v-else>{{ scoringLabel(row.scoring_status) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="148" fixed="right" align="center">
            <template #default="{ row }">
              <el-button
                v-if="row.attempt_id && row.scoring_status !== 'ABSENT'"
                link
                type="primary"
                size="small"
                @click="openPaper(row)"
              >
                查看
              </el-button>
              <span v-else class="grade-mgmt__muted">—</span>
              <el-button link type="primary" size="small" @click="openStudent(row)">
                全部成绩
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="grade-mgmt__pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          background
          small
          layout="total, sizes, prev, pager, next, jumper"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Search } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { downloadScoreExport } from '@/api/exams'
import { exportExamGrades, fetchGradeMeta, listOrgGrades } from '@/api/grades'
import type { GradeFilterMeta, ScoringStatus, StudentGradeItem } from '@/api/types'
import { RoutePaths } from '@/router/routes'

const router = useRouter()
const loading = ref(false)
const exporting = ref(false)
const items = ref<StudentGradeItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)

const meta = reactive<GradeFilterMeta>({
  schools: [],
  majors: [],
  classes: [],
  exams: [],
})

const filters = reactive<{
  school_name: string | null
  major_name: string | null
  class_id: number | null
  exam_id: number | null
  keyword: string
}>({
  school_name: null,
  major_name: null,
  class_id: null,
  exam_id: null,
  keyword: '',
})

const filteredClasses = computed(() =>
  meta.classes.filter((item) => {
    if (filters.school_name && item.school_name !== filters.school_name) return false
    if (filters.major_name && item.major_name !== filters.major_name) return false
    return true
  }),
)

const filteredMajors = computed(() => {
  if (!filters.school_name) return meta.majors
  const set = new Set(
    meta.classes
      .filter((c) => c.school_name === filters.school_name && c.major_name)
      .map((c) => c.major_name as string),
  )
  return meta.majors.filter((m) => set.has(m))
})

function scoringLabel(status: ScoringStatus): string {
  if (status === 'ABSENT') return '未考试'
  if (status === 'PENDING_GRADE') return '待阅卷'
  if (status === 'PUBLISHED') return '已公布'
  return '已阅卷'
}

function formatScore(row: StudentGradeItem): string {
  if (row.total_score == null) return '—'
  return `${row.total_score}/${row.max_score}`
}

function queryParams(extra?: { page?: number; page_size?: number }) {
  return {
    page: extra?.page ?? page.value,
    page_size: extra?.page_size ?? pageSize.value,
    school_name: filters.school_name?.trim() || undefined,
    major_name: filters.major_name?.trim() || undefined,
    class_id: filters.class_id || undefined,
    exam_id: filters.exam_id || undefined,
    keyword: filters.keyword.trim() || undefined,
  }
}

async function loadMeta(): Promise<void> {
  const data = await fetchGradeMeta()
  meta.schools = data.schools
  meta.majors = data.majors
  meta.classes = data.classes
  meta.exams = data.exams
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listOrgGrades(queryParams())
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

function search(): void {
  page.value = 1
  void load()
}

function onSchoolChange(): void {
  if (filters.major_name && !filteredMajors.value.includes(filters.major_name)) {
    filters.major_name = null
  }
  if (filters.class_id && !filteredClasses.value.some((c) => c.id === filters.class_id)) {
    filters.class_id = null
  }
  search()
}

function onMajorChange(): void {
  if (filters.class_id && !filteredClasses.value.some((c) => c.id === filters.class_id)) {
    filters.class_id = null
  }
  search()
}

function handlePageChange(next: number): void {
  page.value = next
  void load()
}

function handleSizeChange(size: number): void {
  pageSize.value = size
  page.value = 1
  void load()
}

function openPaper(row: StudentGradeItem): void {
  if (!row.attempt_id) return
  router.push({
    path: RoutePaths.adminStudentGradePaper(row.user_id, row.attempt_id),
    query: { name: row.student_name, no: row.student_no },
  })
}

function openStudent(row: StudentGradeItem): void {
  router.push({
    path: RoutePaths.adminStudentGrades(row.user_id),
    query: { name: row.student_name, no: row.student_no },
  })
}

async function openStudentFocus(): Promise<void> {
  const keyword = filters.keyword.trim()
  if (!keyword) {
    ElMessage.warning('请先输入姓名或学号')
    return
  }
  try {
    const data = await listOrgGrades({
      page: 1,
      page_size: 1,
      keyword,
    })
    const first = data.items[0]
    if (!first) {
      ElMessage.info('未找到该学生成绩')
      return
    }
    openStudent(first)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function exportExcel(): Promise<void> {
  if (!filters.exam_id) {
    ElMessage.warning('请先选择一场考试，再按班级（可选）导出')
    return
  }
  exporting.value = true
  try {
    const job = await exportExamGrades({
      exam_id: filters.exam_id,
      class_id: filters.class_id || undefined,
    })
    const blob = await downloadScoreExport(job.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = job.file_name
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success(
      `已导出 ${job.row_count} 人（含成绩汇总 / 答卷明细 / 试卷结构）`,
    )
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  try {
    await loadMeta()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
  await load()
})
</script>

<style scoped>
/* Fit page into the layout viewport so the list scrolls inside the table. */
.grade-mgmt {
  /* Leave a little bottom breathing room above the viewport edge. */
  height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
  min-height: 0;
  gap: 10px;
  overflow: hidden;
  margin-bottom: 4px;
}

.grade-mgmt :deep(.ts-page-title) {
  font-size: 18px;
  line-height: 1.3;
}

.grade-mgmt .ts-page-header {
  flex-shrink: 0;
  margin: 0;
}

.grade-mgmt__filters {
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex-shrink: 0;
  margin-bottom: 0;
}

.grade-mgmt__row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.grade-mgmt__input {
  width: 200px;
}

.grade-mgmt__input--wide {
  width: 280px;
}

.grade-mgmt__input--exam {
  width: 240px;
}

.grade-mgmt__table-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  overflow: hidden;
  padding: 0;
}

.grade-mgmt__table-body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.grade-mgmt__table-body :deep(.el-table) {
  font-size: 12.5px;
  --el-table-border-radius: 0;
  border-radius: 0;
}

.grade-mgmt__table-body :deep(.el-table .cell) {
  padding: 4px 8px;
  line-height: 1.35;
}

.grade-mgmt__table-body :deep(.el-table th.el-table__cell) {
  font-size: 12px;
  font-weight: 600;
}

.grade-mgmt__pager {
  display: flex;
  justify-content: flex-start;
  flex-shrink: 0;
  padding: 8px 12px 10px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.grade-mgmt__muted {
  color: var(--el-text-color-placeholder);
  margin-right: 4px;
  font-size: 12px;
}
</style>
