/**
 * Admin exam list: filter by status, edit drafts, publish.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">考试管理</h2>
        <p class="ts-page-subtitle">{{ store.total }} 套试卷</p>
      </div>
      <div class="exam-list__actions">
        <el-button :loading="templateLoading" @click="downloadPaperTemplate">
          下载 Excel 试卷模板
        </el-button>
        <el-button @click="goWordImport">导入试卷</el-button>
        <el-button @click="goRecycleBin">回收站</el-button>
        <el-button type="primary" :icon="Plus" @click="goCreate">新建考试</el-button>
      </div>
    </div>

    <el-card shadow="never" class="ts-toolbar-card exam-list__filters">
      <div class="exam-list__toolbar">
        <el-input
          v-model="keyword"
          placeholder="搜索标题或说明"
          clearable
          class="exam-list__search"
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />

        <el-radio-group v-model="status" class="ts-segmented" @change="handleSearch">
          <el-radio-button label="">全部</el-radio-button>
          <el-radio-button label="DRAFT">草稿</el-radio-button>
          <el-radio-button label="PUBLISHED">已发布</el-radio-button>
        </el-radio-group>

        <el-select
          v-model="runtimeStatus"
          clearable
          placeholder="运行态"
          class="exam-list__runtime"
          @change="handleSearch"
        >
          <el-option label="未发布" value="DRAFT" />
          <el-option label="未开始" value="SCHEDULED" />
          <el-option label="进行中" value="ONGOING" />
          <el-option label="已结束" value="ENDED" />
          <el-option label="已归档" value="ARCHIVED" />
        </el-select>

        <el-select
          v-model="categoryId"
          clearable
          filterable
          placeholder="考试分类"
          class="exam-list__category"
          @change="handleSearch"
        >
          <el-option
            v-for="category in categories"
            :key="category.id"
            :label="category.full_path || category.name"
            :value="category.id"
          />
        </el-select>
      </div>
      <p v-if="focusHint" class="exam-list__focus">{{ focusHint }}</p>
    </el-card>

    <el-alert v-if="store.error" :title="store.error" type="error" show-icon :closable="false" />

    <el-card v-loading="store.loading" shadow="never" class="ts-table-card">
      <div v-if="selectedRows.length" class="exam-list__batch">
        <span>已选 {{ selectedRows.length }} 场</span>
        <el-button type="danger" plain :loading="batching" @click="handleBatchDelete">批量移入回收站</el-button>
        <el-button link @click="clearSelection">取消选择</el-button>
      </div>
      <TsEmptyState
        v-if="!store.loading && store.items.length === 0"
        title="暂无考试"
        description="从空白卷或导入 Excel 试卷开始组卷。"
        action-label="新建考试"
        @action="goCreate"
      />
      <el-table
        v-else
        ref="tableRef"
        class="exam-list__table"
        :data="store.items"
        row-key="id"
        :expand-row-keys="expandedRootKeys"
        :row-class-name="paperRowClass"
        @selection-change="handleSelectionChange"
        @expand-change="handleExpandChange"
      >
        <el-table-column type="expand" width="36">
          <template #default="{ row }">
            <div v-loading="sittingsLoading[paperRootId(row)]" class="exam-list__sittings">
              <el-empty
                v-if="!(sittingsByRoot[paperRootId(row)]?.length)"
                description="暂无场次"
                :image-size="48"
              />
              <el-table
                v-else
                :data="sittingsByRoot[paperRootId(row)]"
                row-key="id"
                size="small"
                class="exam-list__sittings-table"
              >
                <el-table-column prop="id" label="ID" width="64" align="center" />
                <el-table-column label="场次" width="120">
                  <template #default="{ row: sitting }">
                    {{ sitting.sitting_label || (sitting.id === paperRootId(row) ? '首场' : `#${sitting.id}`) }}
                  </template>
                </el-table-column>
                <el-table-column label="运行态" width="88" align="center">
                  <template #default="{ row: sitting }">
                    <el-tag :type="runtimeTagType(sitting.runtime_status)" size="small">
                      {{ runtimeLabel(sitting.runtime_status) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="范围" min-width="120">
                  <template #default="{ row: sitting }">
                    <span v-if="sitting.class_names?.length" :title="sitting.class_names.join('、')">
                      {{ sitting.class_names.join('、') }}
                    </span>
                    <span v-else-if="sitting.assignee_kind === 'MEMBERS'" class="exam-list__muted">指定成员</span>
                    <span v-else class="exam-list__muted">组织开放</span>
                  </template>
                </el-table-column>
                <el-table-column label="考试窗口" min-width="168">
                  <template #default="{ row: sitting }">
                    <div v-if="sitting.starts_at || sitting.ends_at" class="exam-list__window">
                      <span>{{ formatDateTimeShort(sitting.starts_at) }}</span>
                      <span class="exam-list__window-sep">至</span>
                      <span>{{ formatDateTimeShort(sitting.ends_at) }}</span>
                    </div>
                    <span v-else class="exam-list__muted">未设置</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="132" align="right">
                  <template #default="{ row: sitting }">
                    <div class="exam-list__ops">
                      <el-button link type="primary" @click="goEdit(sitting.id)">
                        {{ sitting.status === 'DRAFT' ? '编辑' : '查看' }}
                      </el-button>
                      <el-dropdown
                        trigger="click"
                        @command="(cmd: string) => handleMoreCommand(cmd, sitting)"
                      >
                        <el-button link type="primary">更多</el-button>
                        <template #dropdown>
                          <el-dropdown-menu>
                            <el-dropdown-item
                              v-if="sitting.status === 'DRAFT'"
                              command="publish"
                            >
                              发布
                            </el-dropdown-item>
                            <el-dropdown-item
                              v-if="sitting.status === 'PUBLISHED'"
                              command="scores"
                            >
                              学生成绩
                            </el-dropdown-item>
                            <el-dropdown-item command="sit">开新场次</el-dropdown-item>
                            <el-dropdown-item command="delete" divided>
                              <span class="exam-list__danger">删除</span>
                            </el-dropdown-item>
                          </el-dropdown-menu>
                        </template>
                      </el-dropdown>
                    </div>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column type="selection" width="44" reserve-selection />
        <el-table-column prop="id" label="ID" width="64" align="center" />
        <el-table-column label="考试" min-width="200">
          <template #default="{ row }">
            <div class="exam-list__title-cell">
              <span class="exam-list__title" :title="row.title">{{ row.title }}</span>
              <span class="exam-list__meta">创建于 {{ formatDateTimeShort(row.created_at) }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="时长" width="88" align="center">
          <template #default="{ row }">{{ row.duration_minutes }} 分</template>
        </el-table-column>
        <el-table-column label="运行态" width="96" align="center">
          <template #default="{ row }">
            <el-tag :type="runtimeTagType(row.runtime_status)" size="small">
              {{ runtimeLabel(row.runtime_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="成绩" width="88" align="center">
          <template #default="{ row }">
            <el-tag
              v-if="row.status === 'PUBLISHED'"
              :type="row.scores_published ? 'success' : 'info'"
              size="small"
              effect="plain"
            >
              {{ row.scores_published ? '已公布' : '待公布' }}
            </el-tag>
            <span v-else class="exam-list__muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="范围" min-width="120">
          <template #default="{ row }">
            <span v-if="row.class_names?.length" :title="row.class_names.join('、')">
              {{ row.class_names.join('、') }}
            </span>
            <span v-else-if="row.assignee_kind === 'MEMBERS'" class="exam-list__muted">指定成员</span>
            <span v-else class="exam-list__muted">组织开放</span>
          </template>
        </el-table-column>
        <el-table-column label="场次" width="110" align="center">
          <template #default="{ row }">
            <el-button
              v-if="(row.sitting_count ?? row.lineage_count ?? 1) > 1"
              link
              type="primary"
              @click="togglePaperExpand(row)"
            >
              {{ isPaperExpanded(row) ? '收起' : `${row.sitting_count ?? row.lineage_count} 场` }}
            </el-button>
            <span v-else class="exam-list__muted">单场</span>
          </template>
        </el-table-column>
        <el-table-column label="考试窗口" min-width="168">
          <template #default="{ row }">
            <div v-if="row.starts_at || row.ends_at" class="exam-list__window">
              <span>{{ formatDateTimeShort(row.starts_at) }}</span>
              <span class="exam-list__window-sep">至</span>
              <span>{{ formatDateTimeShort(row.ends_at) }}</span>
            </div>
            <span v-else class="exam-list__muted">未设置</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="132" fixed="right" align="right">
          <template #default="{ row }">
            <div class="exam-list__ops">
              <el-button link type="primary" @click="goEdit(row.id)">
                {{ row.status === 'DRAFT' ? '编辑' : '查看' }}
              </el-button>
              <el-dropdown trigger="click" @command="(cmd: string) => handleMoreCommand(cmd, row)">
                <el-button link type="primary">更多</el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item v-if="row.status === 'DRAFT'" command="publish">
                      发布
                    </el-dropdown-item>
                    <el-dropdown-item command="sit">开新场次</el-dropdown-item>
                    <el-dropdown-item command="clone">克隆改卷</el-dropdown-item>
                    <template v-if="row.status === 'PUBLISHED'">
                      <el-dropdown-item divided command="scores">学生成绩</el-dropdown-item>
                      <el-dropdown-item command="grading">阅卷</el-dropdown-item>
                      <el-dropdown-item command="attempts">作答记录</el-dropdown-item>
                      <el-dropdown-item
                        v-if="!row.scores_published"
                        command="publish-scores"
                      >
                        公布成绩
                      </el-dropdown-item>
                    </template>
                    <el-dropdown-item command="delete" divided>
                      <span class="exam-list__danger">删除</span>
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
        </el-table-column>
      </el-table>


      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="store.total"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>

    <el-dialog
      v-model="sittingVisible"
      title="开新场次"
      width="520px"
      destroy-on-close
      @closed="resetSittingForm"
    >
      <p class="exam-list__sitting-hint">
        沿用「{{ sittingSource?.title }}」全部题目，仅设置本场时间与参加范围。与「克隆改卷」不同，不会在列表中新增另一套卷。
      </p>
      <el-form label-position="top">
        <el-form-item label="考试时间窗口" required>
          <el-date-picker
            v-model="sittingRange"
            type="datetimerange"
            range-separator="至"
            start-placeholder="开始时间"
            end-placeholder="结束时间"
            :default-time="sittingDefaultTime"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="指定班级（可选）">
          <el-select
            v-model="sittingClassIds"
            multiple
            filterable
            clearable
            placeholder="不选则稍后在编辑页指定，或组织开放"
            style="width: 100%"
          >
            <el-option
              v-for="room in classOptions"
              :key="room.id"
              :label="room.name"
              :value="room.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sittingVisible = false">取消</el-button>
        <el-button type="primary" :loading="sittingSaving" @click="submitSitting">创建          创建场次草稿
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox, type TableInstance } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listExamCategories } from '@/api/categories'
import { mapErrorMessageFromText, toErrorMessage } from '@/api/errors'
import {
  batchDeleteExams,
  cloneExam,
  createSitting,
  deleteExam,
  listExams,
  publishExamScores,
} from '@/api/exams'
import { listClasses } from '@/api/orgs'
import type { ClassRoom, Exam, ExamCategory, ExamRuntimeStatus, ExamStatus } from '@/api/types'
import { downloadWordImportTemplate } from '@/api/wordImport'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { usePagination } from '@/composables/usePagination'
import { RoutePaths } from '@/router/routes'
import { useExamStore } from '@/stores/exam'
import { formatDateTimeShort } from '@/utils/format'

const store = useExamStore()
const route = useRoute()
const router = useRouter()
const pagination = usePagination({ pageSize: 20 })

const keyword = ref('')
const status = ref<ExamStatus | ''>('')
const runtimeStatus = ref<ExamRuntimeStatus | ''>('')
const categoryId = ref<number | undefined>()
const categories = ref<ExamCategory[]>([])
const classOptions = ref<ClassRoom[]>([])
const tableRef = ref<TableInstance>()
const selectedRows = ref<Exam[]>([])
const batching = ref(false)
const templateLoading = ref(false)
const cloningId = ref<number | null>(null)
const sittingVisible = ref(false)
const sittingSaving = ref(false)
const sittingSource = ref<Exam | null>(null)
const sittingRange = ref<[Date, Date] | null>(null)
const sittingClassIds = ref<number[]>([])
const sittingDefaultTime: [Date, Date] = [
  new Date(2000, 0, 1, 0, 0, 0),
  new Date(2000, 0, 1, 23, 59, 59),
]
/** Per-paper expand: list row ids currently open. */
const expandedRootKeys = ref<number[]>([])
const sittingsByRoot = ref<Record<number, Exam[]>>({})
const sittingsLoading = ref<Record<number, boolean>>({})

const focusHint = computed(() => {
  if (route.query.focus === 'grading') return '提示：打开「阅卷」处理待评分主观题；可结合运行态筛选。'
  if (route.query.runtime === 'DRAFT') return '当前筛选：草稿试卷（组卷内容尚未发布）。'
  return '每套试卷可单独展开场次；同卷多班/多批次用「开新场次」，改题用「克隆改卷」。'
})

function paperRootId(exam: Exam): number {
  return exam.root_exam_id || exam.id
}

function isPaperExpanded(exam: Exam): boolean {
  return expandedRootKeys.value.includes(exam.id)
}

function paperRowClass({ row }: { row: Exam }): string {
  return (row.sitting_count ?? row.lineage_count ?? 1) > 1 ? '' : 'exam-list__no-expand'
}

function runtimeLabel(value?: ExamRuntimeStatus): string {
  switch (value) {
    case 'SCHEDULED':
      return '未开始'
    case 'ONGOING':
      return '进行中'
    case 'ENDED':
      return '已结束'
    case 'ARCHIVED':
      return '已归档'
    case 'DRAFT':
    default:
      return '草稿'
  }
}

function runtimeTagType(value?: ExamRuntimeStatus): 'info' | 'success' | 'warning' | 'danger' {
  switch (value) {
    case 'ONGOING':
      return 'success'
    case 'SCHEDULED':
      return 'warning'
    case 'ENDED':
      return 'danger'
    case 'ARCHIVED':
      return 'info'
    default:
      return 'info'
  }
}

function applyQueryFilters(): void {
  const runtime = route.query.runtime
  if (typeof runtime === 'string' && runtime) {
    runtimeStatus.value = runtime as ExamRuntimeStatus
    if (runtime === 'DRAFT') status.value = 'DRAFT'
  }
}

function handleSelectionChange(rows: Exam[]): void {
  selectedRows.value = rows
}

function clearSelection(): void {
  tableRef.value?.clearSelection()
  selectedRows.value = []
}

async function loadList(): Promise<void> {
  await store.fetchList({
    page: pagination.page.value,
    page_size: pagination.pageSize.value,
    status: status.value,
    runtime_status: runtimeStatus.value || undefined,
    keyword: keyword.value.trim() || undefined,
    category_id: categoryId.value,
    group_by: 'root',
  })
  pagination.setTotal(store.total)
  // Drop expand cache for papers no longer on this page.
  const visibleIds = new Set(store.items.map((item) => item.id))
  expandedRootKeys.value = expandedRootKeys.value.filter((id) => visibleIds.has(id))
}

async function loadSittingsForPaper(exam: Exam): Promise<void> {
  const rootId = paperRootId(exam)
  sittingsLoading.value = { ...sittingsLoading.value, [rootId]: true }
  try {
    const page = await listExams({ root_exam_id: rootId, page_size: 100 })
    sittingsByRoot.value = { ...sittingsByRoot.value, [rootId]: page.items }
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
    sittingsByRoot.value = { ...sittingsByRoot.value, [rootId]: [] }
  } finally {
    sittingsLoading.value = { ...sittingsLoading.value, [rootId]: false }
  }
}

async function handleExpandChange(row: Exam, expandedRows: Exam[]): Promise<void> {
  expandedRootKeys.value = expandedRows.map((item) => item.id)
  if (expandedRows.some((item) => item.id === row.id)) {
    await loadSittingsForPaper(row)
  }
}

function togglePaperExpand(exam: Exam): void {
  const open = isPaperExpanded(exam)
  tableRef.value?.toggleRowExpansion(exam, !open)
}

function openSittingDialog(exam: Exam): void {
  sittingSource.value = exam
  const starts = new Date()
  starts.setSeconds(0, 0)
  const ends = new Date(starts.getTime() + 24 * 60 * 60_000)
  sittingRange.value = [starts, ends]
  sittingClassIds.value = []
  sittingVisible.value = true
}

function resetSittingForm(): void {
  sittingSource.value = null
  sittingRange.value = null
  sittingClassIds.value = []
}

async function submitSitting(): Promise<void> {
  if (!sittingSource.value) return
  if (!sittingRange.value?.[0] || !sittingRange.value?.[1]) {
    ElMessage.warning('请设置考试时间窗口')
    return
  }
  sittingSaving.value = true
  try {
    const draft = await createSitting(sittingSource.value.id, {
      starts_at: sittingRange.value[0].toISOString(),
      ends_at: sittingRange.value[1].toISOString(),
      class_ids: sittingClassIds.value,
    })
    sittingVisible.value = false
    const rootId = paperRootId(sittingSource.value)
    delete sittingsByRoot.value[rootId]
    ElMessage.success(`已创建场次 ${draft.sitting_label ?? ''}，请确认后发布`)
    await router.push(RoutePaths.adminExamEdit(draft.id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    sittingSaving.value = false
  }
}

async function handleClone(exam: Exam): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `将「${exam.title}」复制为可改题的新试卷（新谱系，标题带「副本」）。同卷只换班/时间请用「开新场次」。`,
      '克隆改卷',
      { confirmButtonText: '克隆', cancelButtonText: '取消', type: 'info' },
    )
  } catch {
    return
  }
  cloningId.value = exam.id
  try {
    const draft = await cloneExam(exam.id)
    ElMessage.success('已创建可改题草稿')
    await router.push(RoutePaths.adminExamEdit(draft.id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    cloningId.value = null
  }
}

function handleSearch(): void {
  pagination.reset()
  void loadList()
}

function handlePageChange(page: number): void {
  pagination.page.value = page
  void loadList()
}

function goCreate(): void {
  void router.push(RoutePaths.adminExamCreate)
}

function goWordImport(): void {
  void router.push({ path: '/admin/import/word', query: { mode: 'exam' } })
}

async function downloadPaperTemplate(): Promise<void> {
  templateLoading.value = true
  try {
    const blob = await downloadWordImportTemplate()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '试卷导入模板.xlsx'
    link.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    templateLoading.value = false
  }
}

function goRecycleBin(): void {
  void router.push(RoutePaths.adminRecycleBin)
}

function goEdit(id: number): void {
  void router.push(RoutePaths.adminExamEdit(id))
}

function goAttempts(id: number): void {
  void router.push(RoutePaths.adminExamAttempts(id))
}

function goScores(id: number): void {
  void router.push(RoutePaths.adminExamScores(id))
}

function goGrading(id: number): void {
  void router.push(RoutePaths.adminExamGrading(id))
}

async function handlePublishScores(exam: Exam): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `公布后学生可查看「${exam.title}」的分数与答题解析。确定公布？`,
      '公布成绩',
      { confirmButtonText: '公布', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await publishExamScores(exam.id)
    ElMessage.success('成绩已公布')
    await loadList()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function handlePublish(exam: Exam): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要发布考试「${exam.title}」吗？发布后不能再修改组卷与考试信息。`,
      '发布考试',
      { confirmButtonText: '发布', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  try {
    await store.publish(exam.id)
    ElMessage.success('考试已发布')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleDelete(exam: Exam): Promise<void> {
  try {
    await deleteExam(exam.id)
    ElMessage.success('考试已移入回收站')
    const rootId = paperRootId(exam)
    delete sittingsByRoot.value[rootId]
    // If a sitting under an expanded paper was removed, refresh that panel.
    const stillExpanded = store.items.find(
      (item) => expandedRootKeys.value.includes(item.id) && paperRootId(item) === rootId,
    )
    await loadList()
    if (stillExpanded) {
      await loadSittingsForPaper(stillExpanded)
    }
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function confirmDelete(exam: Exam): Promise<void> {
  const label = exam.sitting_label
    ? `场次 ${exam.sitting_label}（${exam.title}）`
    : `「${exam.title}」`
  try {
    await ElMessageBox.confirm(
      `删除后将移入回收站，可随时恢复。确认删除${label}？`,
      '移入回收站',
      { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await handleDelete(exam)
}

async function handleMoreCommand(command: string, exam: Exam): Promise<void> {
  if (command === 'publish') {
    await handlePublish(exam)
    return
  }
  if (command === 'sit') {
    openSittingDialog(exam)
    return
  }
  if (command === 'clone') {
    await handleClone(exam)
    return
  }
  if (command === 'scores') {
    goScores(exam.id)
    return
  }
  if (command === 'grading') {
    goGrading(exam.id)
    return
  }
  if (command === 'attempts') {
    goAttempts(exam.id)
    return
  }
  if (command === 'publish-scores') {
    await handlePublishScores(exam)
    return
  }
  if (command === 'delete') {
    await confirmDelete(exam)
  }
}

async function handleBatchDelete(): Promise<void> {
  const ids = selectedRows.value.map((row) => row.id)
  if (!ids.length) return
  try {
    await ElMessageBox.confirm(
      `将选中的 ${ids.length} 场考试移入回收站，可随时恢复。`,
      '批量删除',
      { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  batching.value = true
  try {
    const result = await batchDeleteExams(ids)
    clearSelection()
    if (result.failed.length === 0) {
      ElMessage.success(`已移入回收站 ${result.succeeded.length} 场`)
    } else if (result.succeeded.length === 0) {
      const sample = result.failed
        .slice(0, 3)
        .map((item) => `#${item.id} ${mapErrorMessageFromText(409, item.detail)}`)
        .join('；')
      ElMessage.error(`全部失败：${sample}`)
    } else {
      ElMessage.warning(`成功 ${result.succeeded.length} 场，失败 ${result.failed.length} 场`)
    }
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    batching.value = false
  }
}

onMounted(() => {
  applyQueryFilters()
  void listExamCategories()
    .then((items) => {
      categories.value = items
    })
    .catch(() => {
      categories.value = []
    })
  void listClasses()
    .then((items) => {
      classOptions.value = items
    })
    .catch(() => {
      classOptions.value = []
    })
  void loadList()
})

watch(
  () => [route.query.runtime, route.query.focus],
  () => {
    applyQueryFilters()
    pagination.reset()
    void loadList()
  },
)
</script>

<style scoped lang="scss">
.exam-list__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.exam-list__filters {
  :deep(.el-card__body) {
    padding: 14px 16px;
  }
}

.exam-list__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 12px;
}

.exam-list__search {
  width: min(280px, 100%);
}

.exam-list__runtime {
  width: 132px;
}

.exam-list__category {
  width: min(220px, 100%);
}

.exam-list__batch {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 14px;
  color: var(--ts-text-muted, #666);
}

.exam-list__table {
  width: 100%;

  :deep(.el-table__cell) {
    vertical-align: middle;
  }

  :deep(.el-table__body-wrapper) {
    overflow-x: auto;
  }

  :deep(.el-table__fixed-right),
  :deep(.el-table__fixed-right-patch) {
    background: var(--ts-bg-card, #fff);
    box-shadow: -8px 0 16px rgb(17 24 39 / 6%);
  }

  :deep(.el-table__fixed-right .el-table__cell) {
    background: var(--ts-bg-card, #fff);
  }

  :deep(.el-table__fixed-right::before) {
    display: none;
  }

  :deep(.cell) {
    overflow: hidden;
    line-height: 1.45;
  }
}

.exam-list__title-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.exam-list__title {
  overflow: hidden;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.exam-list__meta {
  font-size: 12px;
  color: var(--ts-text-muted, #888);
}

.exam-list__window {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  font-size: 13px;
  line-height: 1.4;
  color: var(--ts-text-regular, #374151);
  font-variant-numeric: tabular-nums;
}

.exam-list__window-sep {
  font-size: 11px;
  line-height: 1;
  color: var(--ts-text-muted, #9ca3af);
}

.exam-list__ops {
  display: inline-flex;
  flex-wrap: nowrap;
  gap: 2px;
  justify-content: flex-end;
  align-items: center;
  white-space: nowrap;

  :deep(.el-button) {
    margin-left: 0;
    height: 28px;
    padding: 0 6px;
  }

  :deep(.el-dropdown) {
    display: inline-flex;
    vertical-align: middle;
  }
}

.exam-list__muted {
  font-size: 12px;
  color: var(--ts-text-muted);
}

.exam-list__danger {
  color: var(--el-color-danger);
}

.exam-list__focus {
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--ts-text-secondary);
}

.exam-list__sitting-hint {
  margin: 0 0 16px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--ts-text-secondary, #666);
}

.exam-list__sittings {
  padding: 4px 8px 12px 36px;
}

.exam-list__sittings-table {
  width: 100%;
  background: transparent;
}

:deep(.exam-list__no-expand .el-table__expand-icon) {
  visibility: hidden;
  pointer-events: none;
}
</style>
