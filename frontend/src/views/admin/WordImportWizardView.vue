/**
 * Four-step Word import wizard: upload → parse → preview → commit (bank or exam).
 */

<template>
  <div class="ts-page word-import">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ mode === 'exam' ? '导入试卷' : '导入题目' }}</h2>
        <p class="ts-page-subtitle">
          Excel（推荐）/ Word 解析 → 人工校对 →
          {{ mode === 'exam' ? '创建草稿考试' : '写入题库' }}
        </p>
      </div>
      <el-button @click="goBack">返回</el-button>
    </div>

    <el-steps :active="store.step - 1" finish-status="success" align-center class="word-import__steps">
      <el-step title="上传文件" />
      <el-step title="解析" />
      <el-step title="预览校对" />
      <el-step title="确认导入" />
    </el-steps>

    <!-- Step 1: upload -->
    <el-card v-if="store.step === 1" shadow="never" class="word-import__card">
      <div class="word-import__template-row">
        <el-button :loading="templateLoading" @click="downloadTemplate">
          下载{{ mode === 'exam' ? 'Excel 试卷模板' : 'Excel 题目模板' }}
        </el-button>
        <span class="word-import__hint">
          按题型分表，标签用一级/二级下拉；也支持 Word/PDF
        </span>
      </div>
      <el-alert
        v-for="note in limits?.notes || []"
        :key="note"
        :title="note"
        type="info"
        show-icon
        :closable="false"
        class="word-import__note"
      />
      <div
        class="word-import__drop"
        @dragover.prevent
        @drop.prevent="onDrop"
      >
        <el-icon :size="28"><UploadFilled /></el-icon>
        <strong>拖入 Excel / Word 试卷，或点击选择文件</strong>
        <span>
          推荐 .xlsx；最大 {{ maxSizeLabel }}。也支持 .zip / .docx / .doc / .pdf / .txt
        </span>
        <el-button type="primary" :loading="parsing" @click="pickFile">选择文件</el-button>
        <input
          ref="fileInput"
          class="word-import__file"
          type="file"
          accept=".xlsx,.zip,.docx,.doc,.pdf,.txt,.md"
          @change="onFileChange"
        />
      </div>
      <el-progress v-if="parsing" :percentage="parseProgress" :stroke-width="10" />
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <div v-if="store.hasDraft" class="word-import__draft">
        <span>检测到未完成的导入草稿</span>
        <el-button link type="primary" @click="restoreDraft">继续校对</el-button>
      </div>
    </el-card>

    <!-- Step 2: parsing -->
    <el-card v-else-if="store.step === 2" shadow="never" class="word-import__card" v-loading="true">
      <p>正在解析文档，请稍候…</p>
    </el-card>

    <!-- Step 3: preview -->
    <template v-else-if="store.step === 3 && store.document">
      <el-alert
        v-for="warning in store.document.warnings"
        :key="warning"
        :title="warning"
        type="warning"
        show-icon
        :closable="false"
        class="word-import__note"
      />

      <el-card v-if="mode === 'exam'" shadow="never" class="word-import__card">
        <div class="word-import__paper">
          <el-input v-model="paperTitle" placeholder="试卷名称" @change="savePaper" />
          <el-input-number v-model="paperDuration" :min="1" :max="1440" @change="savePaper" />
          <span>分钟</span>
          <el-input v-model="paperCourse" placeholder="课程（可选）" @change="savePaper" />
        </div>
      </el-card>

      <el-card shadow="never" class="word-import__card">
        <div class="word-import__toolbar">
          <span>
            共 {{ store.questions.length }} 题 · 已选 {{ store.selectedCount }} ·
            已识别 {{ statusCount('recognized') }} · 待校对 {{ statusCount('needs_review') }} ·
            失败 {{ statusCount('failed') }} · 重复 {{ store.document.duplicate_count }}
          </span>
          <div class="word-import__toolbar-actions">
            <el-select
              v-model="batchTagIds"
              multiple
              filterable
              collapse-tags
              collapse-tags-tooltip
              clearable
              placeholder="批量标签"
              class="word-import__batch-tags"
            >
              <el-option
                v-for="tag in tags"
                :key="tag.id"
                :label="tag.full_path || tag.name"
                :value="tag.id"
              />
            </el-select>
            <el-button size="small" :disabled="!batchTagIds.length" @click="applyBatchTags">
              应用到已选
            </el-button>
            <el-button size="small" @click="selectAll(true)">全选</el-button>
            <el-button size="small" @click="selectAll(false)">全不选</el-button>
            <el-button size="small" type="primary" @click="addBlankQuestion">添加题目</el-button>
          </div>
        </div>

        <el-table :data="store.questions" row-key="client_key">
          <el-table-column label="选" width="56" align="center">
            <template #default="{ row }">
              <el-checkbox v-model="row.selected" @change="store.persist()" />
            </template>
          </el-table-column>
          <el-table-column label="编号" width="70">
            <template #default="{ row }">{{ row.source_number || '—' }}</template>
          </el-table-column>
          <el-table-column label="分组" width="100" show-overflow-tooltip>
            <template #default="{ row }">{{ row.group_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="题型" width="110">
            <template #default="{ row }">
              <el-select
                v-model="row.type"
                size="small"
                style="width: 100%"
                @change="store.persist()"
              >
                <el-option
                  v-for="type in QUESTION_TYPES"
                  :key="type"
                  :label="questionTypeLabel(type)"
                  :value="type"
                />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="标题" width="120">
            <template #default="{ row }">
              {{ isTitlePlaceholder(row.title) ? '待补充' : row.title }}
            </template>
          </el-table-column>
          <el-table-column label="题干" min-width="200">
            <template #default="{ row }">
              <span class="word-import__stem">{{ previewStem(row.content) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="标签" min-width="200">
            <template #default="{ row }">
              <el-select
                v-model="row.tag_ids"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                clearable
                size="small"
                placeholder="选择标签"
                style="width: 100%"
                @change="store.persist()"
              >
                <el-option
                  v-for="tag in tags"
                  :key="tag.id"
                  :label="tag.full_path || tag.name"
                  :value="tag.id"
                />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="分值" width="80" prop="score" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag :type="statusTag(row.parse_status)" size="small" effect="plain">
                {{ statusLabel(row.parse_status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="160" align="right">
            <template #default="{ row, $index }">
              <el-button link type="primary" @click="openEdit($index)">编辑</el-button>
              <el-button link type="danger" @click="removeQuestion($index)">删除</el-button>
              <el-button
                v-if="row.is_duplicate"
                link
                type="warning"
                @click="toggleForce(row)"
              >
                {{ row.force_import ? '改审核' : '强制' }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <div class="word-import__footer">
          <el-button @click="store.step = 1">重新上传</el-button>
          <el-button type="primary" :disabled="!store.selectedCount" @click="store.step = 4">
            下一步：确认导入
          </el-button>
        </div>
      </el-card>
    </template>

    <!-- Step 4: confirm -->
    <el-card v-else-if="store.step === 4" shadow="never" class="word-import__card">
      <el-form label-width="120px">
        <el-form-item label="重复策略">
          <el-radio-group v-model="store.duplicateStrategy">
            <el-radio label="import_all">全部导入</el-radio>
            <el-radio label="skip_duplicates">跳过重复</el-radio>
            <el-radio label="manual">人工处理（重复进审核）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="mode === 'exam'" label="同步题库">
          <el-switch v-model="store.syncToBank" disabled />
          <span class="word-import__hint">
            现有数据模型要求试卷题目引用题库题目，导入试卷会写入题库并建立关联
          </span>
        </el-form-item>
        <el-form-item label="将导入">
          <strong>{{ store.selectedCount }}</strong> 道已选题目
        </el-form-item>
      </el-form>

      <el-alert v-if="resultSummary" :title="resultSummary" type="success" show-icon :closable="false" />
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

      <div class="word-import__footer">
        <el-button @click="store.step = 3">返回校对</el-button>
        <el-button type="primary" :loading="committing" @click="commit">确认导入</el-button>
      </div>
    </el-card>

    <el-dialog
      v-model="editorVisible"
      class="ts-review-dialog"
      modal-class="ts-review-dialog-mask"
      width="80%"
      top="10vh"
      align-center
      append-to-body
      destroy-on-close
      :z-index="5000"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      @closed="onEditorClosed"
    >
      <template #header>
        <div class="word-import__dialog-header">
          <strong>{{ active ? `检查题目 · ${active.source_number || active.question_code}` : '检查题目' }}</strong>
          <span v-if="checkProgressText" class="word-import__dialog-progress">{{ checkProgressText }}</span>
        </div>
      </template>

      <div v-if="active" :key="activeIndex ?? 'none'" class="word-import__editor-shell">
        <div class="word-import__edit">
          <el-alert
            v-for="w in active.warnings"
            :key="w"
            :title="w"
            type="warning"
            show-icon
            :closable="false"
          />
          <el-form label-position="top" @submit.prevent>
            <el-form-item label="题型">
              <el-select v-model="active.type" style="width: 100%">
                <el-option
                  v-for="type in QUESTION_TYPES"
                  :key="type"
                  :label="questionTypeLabel(type)"
                  :value="type"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="难度">
              <el-select v-model="active.difficulty" style="width: 100%">
                <el-option
                  v-for="level in DIFFICULTIES"
                  :key="level"
                  :label="difficultyLabel(level)"
                  :value="level"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="标题">
              <el-input
                v-model="active.title"
                maxlength="255"
                show-word-limit
                placeholder="导入不自动识别标题，请填写后再入库"
              />
            </el-form-item>
            <el-form-item label="题干 / 选项">
              <el-input v-model="active.content" type="textarea" :rows="8" />
            </el-form-item>
            <el-form-item label="答案">
              <el-input :model-value="answerText(active.answer)" @update:model-value="setAnswer" />
            </el-form-item>
            <el-form-item label="解析">
              <el-input v-model="active.explanation" type="textarea" :rows="3" />
            </el-form-item>
            <el-form-item label="分值">
              <el-input-number v-model="active.score" :min="1" :max="1000" />
            </el-form-item>
            <el-form-item label="分组">
              <el-input v-model="active.group_name" />
            </el-form-item>
            <el-form-item label="标签">
              <el-select
                v-model="active.tag_ids"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                clearable
                placeholder="选择系统标签"
                style="width: 100%"
              >
                <el-option
                  v-for="tag in tags"
                  :key="tag.id"
                  :label="tag.full_path || tag.name"
                  :value="tag.id"
                />
              </el-select>
            </el-form-item>
          </el-form>
        </div>

        <div class="word-import__editor-actions">
          <el-button type="default" @click="saveProgressAndExit">保存进度并退出</el-button>
          <el-button type="primary" @click="saveAndGoNext">
            {{ nextCheckIndex === null ? '保存并完成检查' : '保存并检查下一题' }}
          </el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { UploadFilled } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { downloadQuestionImportTemplate, listTags } from '@/api/tags'
import type { Tag } from '@/api/types'
import {
  commitWordBank,
  commitWordExam,
  downloadWordImportTemplate,
  getWordImportLimits,
  previewWordImport,
  type ImportLimits,
  type ImportMode,
  type ParsedQuestion,
  type ParseStatus,
} from '@/api/wordImport'
import { RoutePaths } from '@/router/routes'
import { useWordImportStore } from '@/stores/wordImport'
import { isTitlePlaceholder } from '@/utils/docxImportWarnings'
import {
  DIFFICULTIES,
  QUESTION_TYPES,
  difficultyLabel,
  questionTypeLabel,
} from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const store = useWordImportStore()

const mode = computed<ImportMode>(() =>
  route.query.mode === 'exam' || store.mode === 'exam' ? 'exam' : 'bank',
)

const fileInput = ref<HTMLInputElement>()
const limits = ref<ImportLimits | null>(null)
const parsing = ref(false)
const parseProgress = ref(0)
const committing = ref(false)
const templateLoading = ref(false)
const error = ref('')
const resultSummary = ref('')
const tags = ref<Tag[]>([])
const batchTagIds = ref<number[]>([])
const editorVisible = ref(false)
const activeIndex = ref<number | null>(null)
const active = ref<ParsedQuestion | null>(null)

function needsCheck(question: ParsedQuestion): boolean {
  return (
    question.parse_status === 'needs_review' ||
    question.parse_status === 'failed' ||
    (Array.isArray(question.warnings) && question.warnings.length > 0)
  )
}

function findNextCheckIndex(from: number): number | null {
  const total = store.questions.length
  for (let offset = 1; offset < total; offset += 1) {
    const index = (from + offset) % total
    const question = store.questions[index]
    if (question && needsCheck(question)) return index
  }
  return null
}

const nextCheckIndex = computed(() => {
  if (activeIndex.value === null) return null
  return findNextCheckIndex(activeIndex.value)
})

const checkProgressText = computed(() => {
  if (activeIndex.value === null) return ''
  const pending = store.questions.filter(needsCheck).length
  return `第 ${activeIndex.value + 1} / ${store.questions.length} 题 · 仍待检查 ${pending} 题`
})

const paperTitle = ref('')
const paperDuration = ref(60)
const paperCourse = ref('')

const maxSizeLabel = computed(() => {
  const bytes = limits.value?.max_upload_bytes ?? 5 * 1024 * 1024
  return `${Math.round(bytes / (1024 * 1024))} MB`
})

function statusLabel(status: ParseStatus): string {
  return { recognized: '已识别', needs_review: '待校对', failed: '解析失败' }[status]
}
function statusTag(status: ParseStatus): 'success' | 'warning' | 'danger' {
  const map: Record<ParseStatus, 'success' | 'warning' | 'danger'> = {
    recognized: 'success',
    needs_review: 'warning',
    failed: 'danger',
  }
  return map[status]
}
function statusCount(status: ParseStatus): number {
  return store.questions.filter((q) => q.parse_status === status).length
}

function goBack(): void {
  void router.push(mode.value === 'exam' ? RoutePaths.adminExams : RoutePaths.adminQuestions)
}

async function downloadTemplate(): Promise<void> {
  templateLoading.value = true
  try {
    const blob =
      mode.value === 'exam'
        ? await downloadWordImportTemplate()
        : await downloadQuestionImportTemplate()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = mode.value === 'exam' ? '试卷导入模板.xlsx' : '题目导入模板.xlsx'
    link.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    templateLoading.value = false
  }
}

function applyBatchTags(): void {
  if (!batchTagIds.value.length) return
  let changed = 0
  for (const question of store.questions) {
    if (!question.selected) continue
    const merged = new Set([...(question.tag_ids || []), ...batchTagIds.value])
    question.tag_ids = [...merged]
    changed += 1
  }
  store.persist()
  ElMessage.success(`已为 ${changed} 道已选题目写入标签`)
}

function pickFile(): void {
  fileInput.value?.click()
}

function onDrop(event: DragEvent): void {
  const file = event.dataTransfer?.files?.[0]
  if (file) void parseFile(file)
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) void parseFile(file)
  input.value = ''
}

async function parseFile(file: File): Promise<void> {
  error.value = ''
  resultSummary.value = ''
  if (file.size <= 0) {
    error.value = '文件内容为空'
    return
  }
  const max = limits.value?.max_upload_bytes ?? 5 * 1024 * 1024
  if (file.size > max) {
    error.value = `文件超过 ${maxSizeLabel.value}`
    return
  }
  if (!/\.(xlsx|zip|docx|doc|pdf|txt|md)$/i.test(file.name)) {
    error.value = '请上传 .xlsx（推荐）或 .zip / .docx / .doc / .pdf / .txt'
    return
  }
  parsing.value = true
  parseProgress.value = 20
  store.step = 2
  store.setMode(mode.value)
  try {
    parseProgress.value = 55
    const doc = await previewWordImport(file)
    parseProgress.value = 100
    store.setDocument(doc)
    paperTitle.value = doc.paper.title || file.name.replace(/\.[^.]+$/, '')
    paperDuration.value = doc.paper.duration_minutes || 60
    paperCourse.value = doc.paper.course || ''
    savePaper()
    ElMessage.success(`已解析 ${doc.questions.length} 道题目，请校对`)
  } catch (err) {
    store.step = 1
    error.value = toErrorMessage(err)
  } finally {
    parsing.value = false
  }
}

function savePaper(): void {
  store.updatePaper({
    title: paperTitle.value || null,
    duration_minutes: paperDuration.value,
    course: paperCourse.value || null,
  })
}

function selectAll(value: boolean): void {
  store.replaceQuestions(store.questions.map((q) => ({ ...q, selected: value })))
}

function previewStem(content: string | null | undefined, max = 48): string {
  const text = (content || '').replace(/\s+/g, ' ').trim()
  if (!text) return '—'
  return text.length > max ? `${text.slice(0, max)}…` : text
}

function openEdit(index: number): void {
  const row = store.questions[index]
  if (!row) return
  activeIndex.value = index
  active.value = { ...row, warnings: [...(row.warnings || [])] }
  editorVisible.value = true
  scrollEditorToTop()
}

function onEditorClosed(): void {
  activeIndex.value = null
  active.value = null
  document.body.classList.remove('el-popup-parent--hidden')
  document.body.style.removeProperty('overflow')
  document.body.style.removeProperty('padding-right')
}

function applyActiveEdit(): ParsedQuestion | null {
  if (activeIndex.value === null || !active.value) return null
  const hasStem = Boolean(active.value.content.trim() && active.value.content.trim() !== '待补充题干')
  const hasTitle = !isTitlePlaceholder(active.value.title)
  const hasAnswer =
    active.value.answer !== null &&
    active.value.answer !== undefined &&
    !(Array.isArray(active.value.answer) && active.value.answer.length === 0) &&
    !(typeof active.value.answer === 'string' && !active.value.answer.trim())
  const remainingWarnings: string[] = []
  if (!hasTitle) remainingWarnings.push('标题待补充，入库前请管理员填写')
  if (!hasStem) remainingWarnings.push('请补全题干')
  if (!hasAnswer) remainingWarnings.push('请补全答案')

  const saved: ParsedQuestion = {
    ...active.value,
    warnings: remainingWarnings,
    parse_status: remainingWarnings.length ? 'needs_review' : 'recognized',
  }
  const next = [...store.questions]
  next[activeIndex.value] = saved
  store.replaceQuestions(next)
  active.value = { ...saved }
  return saved
}

function answerText(answer: ParsedQuestion['answer']): string {
  if (Array.isArray(answer)) return answer.join(',')
  if (typeof answer === 'boolean') return answer ? '正确' : '错误'
  return answer ?? ''
}

function setAnswer(value: string): void {
  if (!active.value) return
  if (active.value.type === 'MULTIPLE_CHOICE') {
    active.value.answer = value.split(/[，,、\s]+/).filter(Boolean)
  } else if (active.value.type === 'TRUE_FALSE') {
    const n = value.trim().toLowerCase()
    active.value.answer = ['正确', '对', '是', 'true', '1'].includes(n)
      ? true
      : ['错误', '错', '否', 'false', '0'].includes(n)
        ? false
        : null
  } else {
    active.value.answer = value.trim() || null
  }
}

function scrollEditorToTop(): void {
  void nextTick(() => {
    const body = document.querySelector('.ts-review-dialog .el-dialog__body')
    if (body instanceof HTMLElement) body.scrollTop = 0
  })
}

function saveProgressAndExit(): void {
  if (!applyActiveEdit()) return
  editorVisible.value = false
  ElMessage.success('进度已保存')
}

async function saveAndGoNext(): Promise<void> {
  if (!applyActiveEdit()) return
  const current = activeIndex.value
  if (current === null) {
    editorVisible.value = false
    return
  }

  const next = findNextCheckIndex(current)
  if (next !== null) {
    // Keep the same mounted dialog; just swap the active question.
    const row = store.questions[next]
    if (!row) return
    activeIndex.value = next
    active.value = { ...row, warnings: [...(row.warnings || [])] }
    editorVisible.value = true
    scrollEditorToTop()
    ElMessage.success(`已保存，进入第 ${next + 1} 题`)
    return
  }

  editorVisible.value = false
  const stillPending = store.questions.some((item) => needsCheck(item))
  if (stillPending) {
    ElMessage.warning('进度已保存；仍有题目待检查，可从列表继续打开')
  } else {
    ElMessage.success('已全部检查完成')
  }
}

function removeQuestion(index: number): void {
  const next = store.questions.filter((_, i) => i !== index)
  store.replaceQuestions(next)
}

function toggleForce(row: ParsedQuestion): void {
  store.replaceQuestions(
    store.questions.map((q) =>
      q.client_key === row.client_key ? { ...q, force_import: !q.force_import } : q,
    ),
  )
}

function addBlankQuestion(): void {
  const key = `manual-${Date.now()}`
  store.replaceQuestions([
    ...store.questions,
    {
      client_key: key,
      source_number: String(store.questions.length + 1),
      group_name: null,
      question_code: `MAN-${store.questions.length + 1}-${Date.now().toString(36).slice(-4)}`.slice(0, 40),
      type: 'SINGLE_CHOICE',
      title: '新题目',
      content: '待补充题干\nA. \nB. ',
      difficulty: 'MEDIUM',
      answer: null,
      explanation: null,
      score: 5,
      tag_ids: [],
      tag_hints: [],
      programming: null,
      content_hash: null,
      parse_status: 'needs_review',
      warnings: ['手动添加，请补全内容与答案'],
      raw_text: null,
      selected: true,
      is_duplicate: false,
      duplicate_of_id: null,
      duplicate_of_code: null,
      force_import: false,
    },
  ])
}

async function commit(): Promise<void> {
  if (!store.document) return
  const selected = store.questions.filter((q) => q.selected)
  const missingTitles = selected.filter((q) => isTitlePlaceholder(q.title))
  if (missingTitles.length) {
    error.value = `还有 ${missingTitles.length} 道已选题未填写标题，请先在校对中补充`
    ElMessage.warning(error.value)
    return
  }
  committing.value = true
  error.value = ''
  resultSummary.value = ''
  store.persist()
  try {
    if (mode.value === 'exam') {
      const result = await commitWordExam({
        source_name: store.document.source_name,
        duplicate_strategy: store.duplicateStrategy,
        sync_to_bank: true,
        paper: {
          title: paperTitle.value || store.paper.title,
          description: store.paper.description,
          course: paperCourse.value || store.paper.course,
          duration_minutes: paperDuration.value,
          total_score: store.paper.total_score,
        },
        questions: selected,
      })
      resultSummary.value = `已创建草稿考试「${result.exam_title}」(ID ${result.exam_id})：新建题目 ${result.created_questions}，复用 ${result.reused_questions}，挂接 ${result.linked}，跳过 ${result.skipped}，失败 ${result.failed}`
      store.clear()
      ElMessage.success('试卷导入完成')
      await router.push(RoutePaths.adminExamEdit(result.exam_id))
    } else {
      const result = await commitWordBank({
        source_name: store.document.source_name,
        duplicate_strategy: store.duplicateStrategy,
        questions: selected,
      })
      resultSummary.value = `总 ${result.total} · 成功 ${result.created} · 跳过 ${result.skipped} · 审核队列 ${result.queued_for_review} · 失败 ${result.failed}`
      store.clear()
      ElMessage.success('题库导入完成')
      if (result.queued_for_review > 0) {
        await router.push(RoutePaths.adminQuestionImportReviews)
      } else {
        await router.push(RoutePaths.adminQuestions)
      }
    }
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    committing.value = false
  }
}

function restoreDraft(): void {
  if (store.hydrate(mode.value)) {
    paperTitle.value = store.paper.title || ''
    paperDuration.value = store.paper.duration_minutes || 60
    paperCourse.value = store.paper.course || ''
    ElMessage.success('已恢复草稿')
  }
}

watch(
  () => route.query.mode,
  (value) => {
    store.setMode(value === 'exam' ? 'exam' : 'bank')
  },
  { immediate: true },
)

onMounted(async () => {
  store.setMode(mode.value)
  store.hydrate(mode.value)
  if (store.document) {
    paperTitle.value = store.paper.title || ''
    paperDuration.value = store.paper.duration_minutes || 60
    paperCourse.value = store.paper.course || ''
  }
  try {
    limits.value = await getWordImportLimits()
  } catch {
    limits.value = null
  }
  try {
    tags.value = (await listTags()).filter((t) => t.is_active)
  } catch {
    tags.value = []
  }
})
</script>

<style scoped lang="scss">
.word-import__steps {
  margin-bottom: 20px;
}

.word-import__card {
  margin-bottom: 16px;
}

.word-import__note {
  margin-bottom: 12px;
}

.word-import__template-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.word-import__toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.word-import__batch-tags {
  width: min(260px, 100%);
}

.word-import__drop {
  display: grid;
  justify-items: center;
  gap: 10px;
  padding: 36px 16px;
  border: 1px dashed var(--el-border-color);
  background: var(--el-fill-color-lighter);
  text-align: center;
}

.word-import__drop span {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.word-import__file {
  display: none;
}

.word-import__draft,
.word-import__toolbar,
.word-import__footer,
.word-import__paper {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 14px;
}

.word-import__toolbar {
  justify-content: space-between;
  margin-bottom: 12px;
}

.word-import__footer {
  justify-content: flex-end;
}

.word-import__paper > .el-input {
  width: min(280px, 100%);
}

.word-import__hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.word-import__stem {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  vertical-align: bottom;
}

.word-import__editor-shell {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
}

.word-import__edit {
  display: grid;
  flex: 1;
  gap: 12px;
  min-height: 0;
  overflow: auto;
  padding-bottom: 8px;
}

.word-import__editor-actions {
  display: flex;
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 14px;
  border-top: 1px solid var(--ts-border-color);
  background: var(--ts-bg-raised);
}

.word-import__dialog-header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px 16px;
}

.word-import__dialog-progress {
  font-size: 13px;
  font-weight: 400;
  color: var(--ts-text-secondary);
}
</style>
