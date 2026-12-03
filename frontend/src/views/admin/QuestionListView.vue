/**
 * Admin question list: search, inspect and delete questions.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">题库管理</h2>
        <p class="ts-page-subtitle">共 {{ store.total }} 道题目</p>
      </div>
      <div class="question-list__actions">
        <el-button :icon="Download" @click="downloadTemplate">下载 Excel 模板（按题型分表）</el-button>
        <el-button :icon="Upload" @click="goWordImport">导入题目</el-button>
        <el-button :icon="Upload" @click="chooseImportFile">导入文件</el-button>
        <el-button type="primary" :icon="Plus" @click="goCreate">新建题目</el-button>
        <el-button @click="goImportReviews">重复审核</el-button>
        <el-button @click="goRecycleBin">回收站</el-button>
        <input
          ref="importInput"
          class="question-list__file"
          type="file"
          accept=".xlsx,.zip,.docx,.doc,.pdf,.txt,.md"
          @change="handleImportFile"
        />
      </div>
    </div>

    <el-card shadow="never" class="ts-toolbar-card">
      <div class="ts-toolbar">
        <el-input
          v-model="keyword"
          placeholder="搜索标题、题干或题号"
          clearable
          style="width: 260px"
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />

        <el-select
          v-model="selectedType"
          placeholder="全部题型"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option
            v-for="type in QUESTION_TYPES"
            :key="type"
            :label="questionTypeLabel(type)"
            :value="type"
          />
        </el-select>

        <el-select
          v-model="selectedDifficulty"
          placeholder="全部难度"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option
            v-for="level in DIFFICULTIES"
            :key="level"
            :label="difficultyLabel(level)"
            :value="level"
          />
        </el-select>

        <el-select
          v-model="selectedTagId"
          placeholder="全部标签"
          clearable
          filterable
          style="width: 220px"
          @change="handleSearch"
        >
          <el-option
            v-for="tag in activeTags"
            :key="tag.id"
            :label="tag.full_path || tag.name"
            :value="tag.id"
          />
        </el-select>

        <el-select
          v-model="selectedStageId"
          placeholder="全部学习阶段"
          clearable
          filterable
          style="width: 220px"
          @change="handleSearch"
        >
          <el-option
            v-for="stage in activeStages"
            :key="stage.id"
            :label="stage.full_path || stage.name"
            :value="stage.id"
          />
        </el-select>

        <el-select
          v-model="selectedCategoryId"
          placeholder="全部考试分类"
          clearable
          filterable
          style="width: 220px"
          @change="handleSearch"
        >
          <el-option
            v-for="category in activeCategories"
            :key="category.id"
            :label="category.full_path || category.name"
            :value="category.id"
          />
        </el-select>

        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button :icon="Refresh" @click="handleReset">重置</el-button>
      </div>
    </el-card>

    <el-alert v-if="store.error" :title="store.error" type="error" show-icon :closable="false" />
    <el-alert
      v-if="hasImportDraft"
      class="question-list__draft"
      type="info"
      show-icon
      :closable="false"
      :title="`有一份待确认导入草稿：${importStore.sourceName}，共 ${importStore.questions.length} 道题`"
    >
      <template #default>
        <el-button link type="primary" @click="continueImportDraft">继续确认</el-button>
        <el-button link type="danger" @click="deleteImportDraft">删除草稿</el-button>
      </template>
    </el-alert>

    <el-card shadow="never" class="docx-dropzone" @dragover.prevent @drop.prevent="handleDrop">
      <div class="docx-dropzone__content">
        <el-icon :size="22"><Upload /></el-icon>
        <div>
          <strong>拖入题目文件，预览确认后再入库</strong>
          <span>
            Excel 按题型分表（标签/难度为下拉）；Word 可先下模板再导入；重复题可送审/更新/跳过
          </span>
        </div>
        <el-button :icon="Upload" @click="chooseImportFile">选择文件</el-button>
      </div>
    </el-card>

    <el-card v-loading="store.loading" shadow="never" class="ts-table-card">
      <div v-if="selectedRows.length" class="question-list__batch">
        <span>已选 {{ selectedRows.length }} 道</span>
        <el-button type="danger" plain :loading="batching" @click="handleBatchDelete">批量移入回收站</el-button>
        <el-button link @click="clearSelection">取消选择</el-button>
      </div>
      <el-empty v-if="store.isEmpty" description="没有符合条件的题目" />
      <el-table
        v-else
        ref="tableRef"
        :data="store.items"
        style="width: 100%"
        row-key="id"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="48" reserve-selection />
        <el-table-column prop="question_code" label="题号" width="140" />
        <el-table-column prop="title" label="标题" min-width="240" show-overflow-tooltip />
        <el-table-column label="题型" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="questionTypeTag(row.type)" effect="plain" size="small">
              {{ questionTypeLabel(row.type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="难度" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="difficultyTag(row.difficulty)" size="small" effect="light">
              {{ difficultyLabel(row.difficulty) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标签" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.tags?.map((tag: Tag) => tag.full_path || tag.name).join('；') || '—' }}
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="goEdit(row.id)">编辑</el-button>
            <el-popconfirm
              title="确认移入回收站？已发布考试与刷题历史靠快照保留，不受影响；移入后不能再被新试卷/新练习引用。"
              confirm-button-text="移入回收站"
              cancel-button-text="取消"
              @confirm="handleDelete(row)"
            >
              <template #reference><el-button link type="danger">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>

      <div class="ts-pagination">
        <el-pagination
          layout="total, sizes, prev, pager, next"
          :total="store.total"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          :page-sizes="pagination.pageSizes"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { Download, Plus, Refresh, Search, Upload } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox, type TableInstance } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { mapErrorMessageFromText, toErrorMessage, toImportErrorMessage } from '@/api/errors'
import { batchDeleteQuestions, deleteQuestion } from '@/api/questions'
import { listExamCategories } from '@/api/categories'
import { listLearningStages } from '@/api/stages'
import {
  downloadQuestionImportTemplate,
  listTags,
  previewDocxQuestions,
  previewExcelQuestions,
} from '@/api/tags'
import type { Difficulty, ExamCategory, LearningStage, Question, QuestionType, Tag } from '@/api/types'
import { usePagination } from '@/composables/usePagination'
import { RoutePaths } from '@/router/routes'
import { useQuestionBankStore } from '@/stores/questionBank'
import { useQuestionImportStore } from '@/stores/questionImport'
import { formatDateTime } from '@/utils/format'
import { DIFFICULTIES, QUESTION_TYPES, difficultyLabel, difficultyTag, questionTypeLabel, questionTypeTag } from '@/utils/questionType'

const store = useQuestionBankStore()
const router = useRouter()
const pagination = usePagination({ pageSize: 20 })
const importStore = useQuestionImportStore()
const hasImportDraft = computed(() => importStore.hasDraft)

const keyword = ref('')
const selectedType = ref<QuestionType | ''>('')
const selectedDifficulty = ref<Difficulty | ''>('')
const selectedTagId = ref<number | null>(null)
const selectedStageId = ref<number | null>(null)
const selectedCategoryId = ref<number | null>(null)
const tags = ref<Tag[]>([])
const stages = ref<LearningStage[]>([])
const categories = ref<ExamCategory[]>([])
const activeTags = computed(() => tags.value.filter((tag) => tag.is_active))
const activeStages = computed(() => stages.value.filter((stage) => stage.is_active))
const activeCategories = computed(() => categories.value.filter((category) => category.is_active))
const importInput = ref<HTMLInputElement>()
const importing = ref(false)
const tableRef = ref<TableInstance>()
const selectedRows = ref<Question[]>([])
const batching = ref(false)

function handleSelectionChange(rows: Question[]): void {
  selectedRows.value = rows
}

function clearSelection(): void {
  tableRef.value?.clearSelection()
  selectedRows.value = []
}

function showImportFailure(error: unknown): void {
  const message = toImportErrorMessage(error)
  const lines = message.split('\n').filter(Boolean)
  if (lines.length > 1) {
    void ElMessageBox.alert(lines.join('\n'), '导入失败', {
      type: 'error',
      confirmButtonText: '知道了',
      customClass: 'question-import-error-box',
    })
    return
  }
  ElMessage.error(message)
}

async function downloadTemplate(): Promise<void> {
  try {
    const blob = await downloadQuestionImportTemplate()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '题目导入模板.xlsx'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

function chooseImportFile(): void {
  importInput.value?.click()
}

function handleDrop(event: DragEvent): void {
  const file = event.dataTransfer?.files[0]
  if (!file) return
  if (!/\.(docx|doc|pdf|txt|md|xlsx|zip)$/i.test(file.name)) {
    ElMessage.warning('请选择 .docx / .doc / .pdf / .txt / .xlsx 或 .zip 文件')
    return
  }
  const input = importInput.value
  if (!input) return
  const transfer = new DataTransfer()
  transfer.items.add(file)
  input.files = transfer.files
  void handleImportFile({ target: input } as unknown as Event)
}

async function handleImportFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || importing.value) return
  if (file.size <= 0) {
    ElMessage.error('文件内容为空，请重新选择本地文件后再导入')
    input.value = ''
    return
  }
  importing.value = true
  try {
    const isExcelPack = /\.(xlsx|zip)$/i.test(file.name)
    const isDocument = /\.(docx|doc|pdf|txt|md)$/i.test(file.name)
    if (!isExcelPack && !isDocument) {
      ElMessage.warning('请选择 .docx / .doc / .pdf / .txt / .xlsx 或 .zip 文件')
      return
    }
    const preview = isExcelPack ? await previewExcelQuestions(file) : await previewDocxQuestions(file)
    if (!Array.isArray(preview.questions) || preview.questions.length === 0) {
      ElMessage.warning(
        isExcelPack ? '表格中没有可导入的题目，请检查模板后重试' : '文档中没有可导入的题目，请检查题号格式后重试',
      )
      return
    }
    const storageWarning = importStore.saveDraft({
      source_name: file.name,
      batch_id: preview.batch_id ?? null,
      questions: preview.questions,
      warnings: preview.warnings ?? [],
    })
    if (storageWarning) ElMessage.warning(storageWarning)
    if (!importStore.questions.length) {
      ElMessage.error('题目已识别但草稿未能保存，请重试或清理浏览器站点数据后再导入')
      return
    }
    const dup = preview.duplicate_count ?? 0
    const errCount = preview.error_count ?? (preview.errors?.length ?? 0)
    const assets = preview.assets_rewritten ?? 0
    const parts = [`已识别 ${importStore.questions.length} 道可确认题目`]
    if (dup > 0) parts.push(`含 ${dup} 道内容重复`)
    if (errCount > 0) parts.push(`${errCount} 行校验失败已跳过`)
    if (assets > 0) parts.push(`已替换 ${assets} 张图片`)
    ElMessage.success(`${parts.join('，')}，请确认后导入`)
    await router.push(RoutePaths.adminQuestionImportConfirm)
  } catch (error) {
    showImportFailure(error)
  } finally {
    importing.value = false
    input.value = ''
  }
}

function continueImportDraft(): void {
  importStore.refreshDraft()
  void router.push(RoutePaths.adminQuestionImportConfirm)
}

async function deleteImportDraft(): Promise<void> {
  if (!importStore.hasDraft) return
  try {
    await ElMessageBox.confirm(
      `将清除「${importStore.sourceName}」的 ${importStore.questions.length} 道待确认题目，且无法恢复。确定删除吗？`,
      '删除导入草稿',
      {
        type: 'warning',
        confirmButtonText: '删除草稿',
        cancelButtonText: '取消',
        appendTo: document.body,
      },
    )
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(toErrorMessage(error) || '无法打开删除确认')
    return
  }
  importStore.clearDraft()
  ElMessage.success('导入草稿已删除')
}

async function loadList(): Promise<void> {
  importStore.refreshDraft()
  await store.fetchList({ page: pagination.page.value, page_size: pagination.pageSize.value })
  pagination.setTotal(store.total)
}

function handleSearch(): void {
  store.setFilter('type', selectedType.value)
  store.setFilter('difficulty', selectedDifficulty.value)
  store.setFilter('tag_id', selectedTagId.value)
  store.setFilter('stage_id', selectedStageId.value)
  store.setFilter('category_id', selectedCategoryId.value)
  store.setFilter('keyword', keyword.value)
  pagination.reset()
  void loadList()
}

function handleReset(): void {
  keyword.value = ''
  selectedType.value = ''
  selectedDifficulty.value = ''
  selectedTagId.value = null
  selectedStageId.value = null
  selectedCategoryId.value = null
  store.resetFilters()
  pagination.reset()
  void loadList()
}

function handlePageChange(page: number): void {
  pagination.page.value = page
  void loadList()
}

function handleSizeChange(size: number): void {
  pagination.setPageSize(size)
  void loadList()
}

function goCreate(): void {
  void router.push(RoutePaths.adminQuestionCreate)
}

function goWordImport(): void {
  void router.push({ path: '/admin/import/word', query: { mode: 'bank' } })
}

function goImportReviews(): void {
  void router.push(RoutePaths.adminQuestionImportReviews)
}

function goRecycleBin(): void {
  void router.push(RoutePaths.adminRecycleBin)
}

function goEdit(id: number): void {
  void router.push(RoutePaths.adminQuestionEdit(id))
}

async function handleDelete(question: Question): Promise<void> {
  try {
    await deleteQuestion(question.id)
    store.invalidate(question.id)
    ElMessage.success('题目已移入回收站')
    await loadList()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function handleBatchDelete(): Promise<void> {
  const ids = selectedRows.value.map((row) => row.id)
  if (!ids.length) return
  try {
    await ElMessageBox.confirm(
      `将选中的 ${ids.length} 道题目移入回收站。已发布考试与刷题历史靠快照保留；移入后不能再被新试卷/新练习引用。`,
      '批量删除',
      { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  batching.value = true
  try {
    const result = await batchDeleteQuestions(ids)
    clearSelection()
    if (result.failed.length === 0) {
      ElMessage.success(`已移入回收站 ${result.succeeded.length} 道`)
    } else if (result.succeeded.length === 0) {
      const sample = result.failed
        .slice(0, 3)
        .map((item) => `#${item.id} ${mapErrorMessageFromText(409, item.detail)}`)
        .join('；')
      ElMessage.error(`全部失败：${sample}`)
    } else {
      ElMessage.warning(
        `成功 ${result.succeeded.length} 道，失败 ${result.failed.length} 道`,
      )
    }
    await loadList()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    batching.value = false
  }
}

onMounted(async () => {
  try {
    tags.value = await listTags()
  } catch {
    tags.value = []
  }
  try {
    stages.value = await listLearningStages()
  } catch {
    stages.value = []
  }
  try {
    categories.value = await listExamCategories()
  } catch {
    categories.value = []
  }
  await loadList()
})
</script>

<style scoped lang="scss">
.question-list__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.question-list__batch {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 14px;
  color: var(--ts-text-muted, #666);
}

.question-list__file {
  display: none;
}

.docx-dropzone {
  margin-bottom: 16px;
  border: 1px dashed var(--el-border-color);
  background: var(--el-fill-color-lighter);
}

.docx-dropzone__content {
  display: flex;
  align-items: center;
  gap: 12px;
}

.docx-dropzone__content {
  justify-content: center;
  min-height: 58px;
}

.docx-dropzone__content > div {
  display: grid;
  gap: 4px;
}

.docx-dropzone__content span {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.question-list__draft {
  margin-bottom: 16px;
}

@media (max-width: 700px) {
  .docx-dropzone__content {
    justify-content: flex-start;
    flex-wrap: wrap;
  }

  .docx-import__row {
    flex-wrap: wrap;
  }

  .docx-import__settings-labels,
  .docx-import__testcase {
    grid-template-columns: 1fr;
  }
}
</style>

<style lang="scss">
.question-import-error-box .el-message-box__message {
  white-space: pre-wrap;
  max-height: 360px;
  overflow: auto;
  word-break: break-word;
}
</style>
