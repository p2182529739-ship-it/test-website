/**
 * Confirm / edit questions parsed from a Word document before committing.
 */

<template>
  <div class="ts-page import-confirm">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">确认导入题目</h2>
        <p class="ts-page-subtitle">{{ store.sourceName }} · {{ store.questions.length }} 道题</p>
      </div>
      <div class="import-confirm__header-actions">
        <el-button :icon="Refresh" :disabled="!store.hasDraft" @click="restoreDraft">恢复已保存草稿</el-button>
        <el-button
          type="danger"
          plain
          :icon="Delete"
          :disabled="!store.hasDraft"
          @click="deleteDraft"
        >
          删除草稿
        </el-button>
        <el-button :icon="ArrowLeft" @click="goBack">返回题库</el-button>
      </div>
    </div>

    <el-alert
      v-if="!store.questions.length"
      title="没有待确认的题目。请重新选择 Word/Excel 文件，或返回题库管理。"
      type="info"
      show-icon
      :closable="false"
    />
    <template v-else>
      <el-alert v-for="warning in store.warnings" :key="warning" :title="warning" type="warning" show-icon :closable="false" />
      <el-alert v-for="error in errors" :key="error" :title="error" type="error" show-icon :closable="false" />

      <div class="import-confirm__summary">
        <span>待处理 <strong>{{ store.questions.length }}</strong> 题</span>
        <span>可直接入库 <strong>{{ importableCount }}</strong></span>
        <span>重复待审 <strong>{{ duplicateCount }}</strong></span>
        <span>编程题 <strong>{{ programmingCount }}</strong></span>
        <span v-if="store.draft?.saved_at">草稿保存于 {{ savedAt }}</span>
        <el-button link type="primary" :icon="DocumentAdd" @click="saveDraft">保存草稿</el-button>
      </div>

      <el-table :data="store.questions" row-key="question_code" class="import-confirm__table">
        <el-table-column prop="question_code" label="题号" width="190" />
        <el-table-column label="标题" width="120">
          <template #default="{ row }">
            <span :class="{ 'import-confirm__title-pending': isTitlePlaceholder(row.title) }">
              {{ isTitlePlaceholder(row.title) ? '待补充' : row.title }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="题干" min-width="280">
          <template #default="{ row }">
            <span class="import-confirm__stem">{{ previewStem(row.content) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="题型" width="110">
          <template #default="{ row }">{{ questionTypeLabel(row.type) }}</template>
        </el-table-column>
        <el-table-column label="难度" width="90">
          <template #default="{ row }">{{ difficultyLabel(row.difficulty) }}</template>
        </el-table-column>
        <el-table-column label="检查状态" min-width="240">
          <template #default="{ row }">
            <el-tag
              v-if="row.is_duplicate && duplicateMode(row) === 'review'"
              type="danger"
              effect="plain"
            >
              重复·审核{{ row.duplicate_of_code ? ` · ${row.duplicate_of_code}` : '' }}
            </el-tag>
            <el-tag
              v-else-if="row.is_duplicate && duplicateMode(row) === 'update'"
              type="primary"
              effect="plain"
            >
              更新原题{{ row.duplicate_of_code ? ` · ${row.duplicate_of_code}` : '' }}
            </el-tag>
            <el-tag
              v-else-if="row.is_duplicate && duplicateMode(row) === 'skip'"
              type="info"
              effect="plain"
            >
              跳过重复
            </el-tag>
            <el-tag
              v-else-if="row.is_duplicate && duplicateMode(row) === 'force_new'"
              type="warning"
              effect="plain"
            >
              强制新建
            </el-tag>
            <el-tag v-if="visibleWarnings(row).length" type="warning" effect="plain">
              {{ visibleWarnings(row).length }} 条提醒
            </el-tag>
            <el-tag
              v-else-if="row.type === 'PROGRAMMING' && !isPendingDuplicate(row)"
              type="success"
              effect="plain"
            >
              {{ row.programming?.test_cases?.length ?? 0 }} 个测试用例
            </el-tag>
            <el-tag v-else-if="!isPendingDuplicate(row)" type="success" effect="plain">
              待最终校验
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" align="right">
          <template #default="{ row, $index }">
            <el-dropdown
              v-if="row.is_duplicate"
              trigger="click"
              @command="(cmd: string) => setDuplicateMode($index, cmd)"
            >
              <el-button link type="warning">重复处理</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="review">送审</el-dropdown-item>
                  <el-dropdown-item command="update">更新原题</el-dropdown-item>
                  <el-dropdown-item command="force_new">强制新建</el-dropdown-item>
                  <el-dropdown-item command="skip">跳过</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button link type="primary" @click="openQuestion($index)">检查 / 编辑</el-button>
          </template>
        </el-table-column>
      </el-table>
    </template>

    <footer v-show="!editorVisible" class="import-confirm__footer">
      <span v-if="lastSavedAt">草稿已保存 {{ lastSavedAt }}</span>
      <span v-else>修改会自动保存到当前浏览器</span>
      <div>
        <el-button @click="goBack">返回</el-button>
        <el-button :icon="DocumentAdd" @click="saveDraft">保存草稿</el-button>
        <el-button
          type="primary"
          :icon="Upload"
          :loading="importing"
          :disabled="!store.questions.length"
          @click="commitImport"
        >
          确认处理 {{ store.questions.length }} 题
        </el-button>
      </div>
    </footer>

    <Teleport to="body">
      <div
        v-if="editorVisible && editingQuestion"
        class="import-review-mask"
        @keydown.esc.prevent="saveProgressAndExit"
      >
        <div
          class="import-review-panel"
          role="dialog"
          aria-modal="true"
          :aria-label="`检查题目 ${editingQuestion.question_code}`"
          @click.stop
        >
          <header class="import-review-panel__header">
            <div>
              <strong>检查题目 · {{ editingQuestion.question_code }}</strong>
              <span v-if="checkProgressText" class="import-review-panel__progress">{{ checkProgressText }}</span>
            </div>
            <button type="button" class="import-review-panel__close" aria-label="关闭" @click="saveProgressAndExit">
              ×
            </button>
          </header>

          <!-- Remount on each question so Element Plus inputs don't keep stale empty state
               when「保存并检查下一题」swaps the edit buffer without closing the panel. -->
          <div
            :key="`${activeQuestionIndex}-${editingQuestion.question_code}`"
            ref="editorScrollRef"
            class="import-review-panel__body"
          >
            <el-alert
              v-for="warning in visibleWarnings(editingQuestion)"
              :key="warning"
              :title="warning"
              type="warning"
              show-icon
              :closable="false"
            />
            <el-form label-position="top" @submit.prevent>
              <div class="import-confirm__form-grid">
                <el-form-item label="题号">
                  <el-input v-model="editingQuestion.question_code" />
                </el-form-item>
                <el-form-item label="题型">
                  <el-select
                    :model-value="editingQuestion.type"
                    style="width: 100%"
                    popper-class="import-review-popper"
                    @update:model-value="updateType"
                  >
                    <el-option
                      v-for="type in QUESTION_TYPES"
                      :key="type"
                      :label="questionTypeLabel(type)"
                      :value="type"
                    />
                  </el-select>
                </el-form-item>
                <el-form-item label="难度">
                  <el-select
                    v-model="editingQuestion.difficulty"
                    style="width: 100%"
                    popper-class="import-review-popper"
                  >
                    <el-option label="简单" value="EASY" />
                    <el-option label="中等" value="MEDIUM" />
                    <el-option label="困难" value="HARD" />
                  </el-select>
                </el-form-item>
              </div>
              <el-form-item label="题目标题">
                <el-input
                  v-model="editingQuestion.title"
                  maxlength="255"
                  show-word-limit
                  placeholder="导入不自动识别标题，请在此填写后再入库"
                />
              </el-form-item>
              <el-form-item label="题目内容">
                <el-input v-model="editingQuestion.content" type="textarea" :rows="7" />
              </el-form-item>
              <div class="import-confirm__form-grid">
                <el-form-item label="正确答案">
                  <el-input :model-value="answerText(editingQuestion.answer)" @update:model-value="updateAnswer" />
                </el-form-item>
                <el-form-item label="标签">
                  <el-select
                    v-model="editingQuestion.tag_ids"
                    multiple
                    filterable
                    collapse-tags
                    collapse-tags-tooltip
                    placeholder="选择标签"
                    style="width: 100%"
                    popper-class="import-review-popper"
                  >
                    <el-option
                      v-for="tag in availableTags"
                      :key="tag.id"
                      :label="tag.full_path || tag.name"
                      :value="tag.id"
                    />
                  </el-select>
                </el-form-item>
              </div>
              <el-form-item label="解析">
                <el-input v-model="editingQuestion.explanation" type="textarea" :rows="3" />
              </el-form-item>

              <template v-if="editingQuestion.type === 'PROGRAMMING' && editingQuestion.programming">
                <el-divider content-position="left">运行设置</el-divider>
                <el-form-item label="允许语言">
                  <el-select
                    v-model="editingQuestion.programming.allowed_languages"
                    multiple
                    filterable
                    allow-create
                    style="width: 100%"
                    popper-class="import-review-popper"
                  >
                    <el-option
                      v-for="language in PROGRAMMING_LANGUAGE_OPTIONS"
                      :key="language.value"
                      :label="language.label"
                      :value="language.value"
                    />
                  </el-select>
                </el-form-item>
                <div class="import-confirm__form-grid">
                  <el-form-item label="时间限制（毫秒）">
                    <el-input-number
                      v-model="editingQuestion.programming.time_limit_ms"
                      :min="1"
                      :max="120000"
                      controls-position="right"
                    />
                  </el-form-item>
                  <el-form-item label="内存限制（KB）">
                    <el-input-number
                      v-model="editingQuestion.programming.memory_limit_kb"
                      :min="1024"
                      :max="1048576"
                      controls-position="right"
                    />
                  </el-form-item>
                </div>
                <el-divider content-position="left">测试用例</el-divider>
                <div
                  v-for="(testCase, index) in editingQuestion.programming.test_cases"
                  :key="index"
                  class="import-confirm__case"
                >
                  <div class="import-confirm__case-title">
                    <strong>用例 {{ index + 1 }}</strong>
                    <el-button link type="danger" @click="removeTestCase(index)">移除</el-button>
                  </div>
                  <el-form-item label="输入">
                    <el-input v-model="testCase.input_data" type="textarea" :rows="2" />
                  </el-form-item>
                  <el-form-item label="预期输出">
                    <el-input v-model="testCase.expected_output" type="textarea" :rows="2" />
                  </el-form-item>
                  <div class="import-confirm__case-options">
                    <el-checkbox v-model="testCase.is_public">公开给学生</el-checkbox>
                    <el-input-number v-model="testCase.score" :min="0" :max="100000" controls-position="right" />
                  </div>
                </div>
                <el-button :icon="Plus" @click="addTestCase">添加测试用例</el-button>
              </template>
            </el-form>
          </div>

          <footer class="import-review-panel__footer">
            <el-button @click="saveProgressAndExit">保存进度并退出</el-button>
            <el-button type="primary" @click="saveAndGoNext">
              {{ nextCheckIndex === null ? '保存并完成检查' : '保存并检查下一题' }}
            </el-button>
          </footer>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ArrowLeft, Delete, DocumentAdd, Plus, Refresh, Upload } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, toRaw, watch } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError, toErrorMessage } from '@/api/errors'
import { commitDocxQuestions, listTags } from '@/api/tags'
import type { DocxQuestionDraft } from '@/api/tags'
import type { Tag } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { useQuestionImportStore } from '@/stores/questionImport'
import { computeDocxQuestionWarnings, isTitlePlaceholder } from '@/utils/docxImportWarnings'
import { PROGRAMMING_LANGUAGE_OPTIONS } from '@/utils/programmingLanguages'
import { QUESTION_TYPES, difficultyLabel, questionTypeLabel } from '@/utils/questionType'

const router = useRouter()
const store = useQuestionImportStore()
const errors = ref<string[]>([])
const availableTags = ref<Tag[]>([])
const editorVisible = ref(false)
const activeQuestionIndex = ref<number | null>(null)
const editingQuestion = ref<DocxQuestionDraft | null>(null)
const editorScrollRef = ref<HTMLElement | null>(null)
const importing = ref(false)
const lastSavedAt = ref('')
const ready = ref(false)
let persistingDraft = false

const programmingCount = computed(
  () => store.questions.filter((question) => question.type === 'PROGRAMMING').length,
)
const duplicateCount = computed(
  () =>
    store.questions.filter(
      (question) => question.is_duplicate && duplicateMode(question) === 'review',
    ).length,
)
const importableCount = computed(() => store.questions.length - duplicateCount.value)
const savedAt = computed(() =>
  store.draft?.saved_at ? new Date(store.draft.saved_at).toLocaleString() : '',
)

/** Deep-clone draft rows. Avoid structuredClone — Pinia/Vue proxies throw DataCloneError. */
function cloneQuestion(question: DocxQuestionDraft): DocxQuestionDraft {
  return JSON.parse(JSON.stringify(toRaw(question))) as DocxQuestionDraft
}

function needsCheck(question: DocxQuestionDraft): boolean {
  return visibleWarnings(question).length > 0
}

const checkIndexes = computed(() =>
  store.questions
    .map((question, index) => (needsCheck(question) ? index : -1))
    .filter((index) => index >= 0),
)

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
  if (activeQuestionIndex.value === null) return checkIndexes.value[0] ?? null
  return findNextCheckIndex(activeQuestionIndex.value)
})

const checkProgressText = computed(() => {
  if (activeQuestionIndex.value === null) return ''
  const total = store.questions.length
  const pending = checkIndexes.value.length
  return `第 ${activeQuestionIndex.value + 1} / ${total} 题 · 仍待检查 ${pending} 题`
})

function persistDraft(): void {
  if (persistingDraft) return
  if (!store.draft?.questions.length) return
  persistingDraft = true
  try {
    const warning = store.saveDraft({
      source_name: store.draft.source_name,
      batch_id: store.draft.batch_id ?? null,
      questions: store.draft.questions,
      warnings: store.draft.warnings,
    })
    lastSavedAt.value = new Date().toLocaleTimeString()
    if (warning) ElMessage.warning(warning)
  } finally {
    persistingDraft = false
  }
}

function saveDraft(): void {
  persistDraft()
  ElMessage.success('导入草稿已保存到当前浏览器')
}

function restoreDraft(): void {
  const restored = store.refreshDraft()
  if (!restored?.questions.length) {
    ElMessage.warning('没有可恢复的草稿')
    return
  }
  errors.value = []
  ready.value = true
  ElMessage.success(`已恢复 ${restored.questions.length} 道题目`)
}

async function deleteDraft(): Promise<void> {
  if (!store.hasDraft) {
    ElMessage.warning('没有可删除的草稿')
    return
  }
  try {
    await ElMessageBox.confirm(
      `将清除「${store.sourceName}」的 ${store.questions.length} 道待确认题目，且无法恢复。确定删除吗？`,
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
  if (editorVisible.value) closeEditor()
  ready.value = false
  store.clearDraft()
  errors.value = []
  lastSavedAt.value = ''
  ElMessage.success('导入草稿已删除')
  await router.push(RoutePaths.adminQuestions)
}

function visibleWarnings(question: DocxQuestionDraft): string[] {
  return computeDocxQuestionWarnings(question)
}

/** One-line stem preview for the list — full text stays in 检查/编辑. */
function previewStem(content: string | null | undefined, max = 48): string {
  const text = (content || '').replace(/\s+/g, ' ').trim()
  if (!text) return '—'
  return text.length > max ? `${text.slice(0, max)}…` : text
}

function syncQuestionWarnings(question: DocxQuestionDraft): void {
  question.warnings = computeDocxQuestionWarnings(question)
}

function setBodyScrollLocked(locked: boolean): void {
  document.body.style.overflow = locked ? 'hidden' : ''
}

function scrollEditorToTop(): void {
  void nextTick(() => {
    if (editorScrollRef.value) editorScrollRef.value.scrollTop = 0
  })
}

function openQuestion(index: number): void {
  const question = store.questions[index]
  if (!question) return
  try {
    activeQuestionIndex.value = index
    editingQuestion.value = cloneQuestion(question)
    editorVisible.value = true
    setBodyScrollLocked(true)
    scrollEditorToTop()
  } catch (error) {
    editorVisible.value = false
    editingQuestion.value = null
    activeQuestionIndex.value = null
    setBodyScrollLocked(false)
    ElMessage.error(toErrorMessage(error) || '无法打开检查面板')
  }
}

function closeEditor(): void {
  editorVisible.value = false
  editingQuestion.value = null
  activeQuestionIndex.value = null
  setBodyScrollLocked(false)
}

/** Write the local edit buffer back into the draft list. */
function commitEditingToStore(): boolean {
  const current = activeQuestionIndex.value
  const draft = editingQuestion.value
  if (current === null || !draft || !store.draft) return false
  syncQuestionWarnings(draft)
  const next = store.questions.map((question, index) => (index === current ? cloneQuestion(draft) : question))
  store.replaceQuestions(next)
  lastSavedAt.value = new Date().toLocaleTimeString()
  return true
}

function saveProgressAndExit(): void {
  try {
    if (!commitEditingToStore()) {
      closeEditor()
      return
    }
    closeEditor()
    ElMessage.success('进度已保存')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

function saveAndGoNext(): void {
  try {
    const current = activeQuestionIndex.value
    if (current === null) {
      closeEditor()
      return
    }
    if (!commitEditingToStore()) return

    const next = findNextCheckIndex(current)
    if (next !== null) {
      openQuestion(next)
      ElMessage.success(`已保存，进入第 ${next + 1} 题`)
      return
    }

    closeEditor()
    const stillPending = store.questions.some((item) => needsCheck(item))
    if (stillPending) {
      ElMessage.warning('进度已保存；仍有题目待检查，可从列表继续打开')
    } else {
      ElMessage.success('已全部检查完成')
    }
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

function duplicateMode(
  question: DocxQuestionDraft,
): 'review' | 'force_new' | 'update' | 'skip' {
  if (question.on_duplicate === 'update') return 'update'
  if (question.on_duplicate === 'skip') return 'skip'
  if (question.on_duplicate === 'force_new' || question.force_import) return 'force_new'
  return 'review'
}

function isPendingDuplicate(question: DocxQuestionDraft): boolean {
  return Boolean(question.is_duplicate && duplicateMode(question) === 'review')
}

function setDuplicateMode(index: number, command: string): void {
  const question = store.questions[index]
  if (!question) return
  const mode = command as DocxQuestionDraft['on_duplicate']
  if (!mode || !['review', 'force_new', 'update', 'skip'].includes(mode)) return
  question.on_duplicate = mode
  question.force_import = mode === 'force_new'
  syncQuestionWarnings(question)
  persistDraft()
}

function updateType(type: DocxQuestionDraft['type']): void {
  if (!editingQuestion.value) return
  // Ignore invalid / echo events from select remounts so we don't wipe answer/content.
  if (!QUESTION_TYPES.includes(type)) return
  if (editingQuestion.value.type === type) {
    if (type === 'PROGRAMMING') {
      editingQuestion.value.programming ??= {
        allowed_languages: ['c', 'cpp'],
        time_limit_ms: 2000,
        memory_limit_kb: 131072,
        test_cases: [],
      }
    }
    return
  }
  editingQuestion.value.type = type
  editingQuestion.value.answer = null
  if (type === 'PROGRAMMING') {
    editingQuestion.value.programming ??= {
      allowed_languages: ['c', 'cpp'],
      time_limit_ms: 2000,
      memory_limit_kb: 131072,
      test_cases: [],
    }
  } else {
    editingQuestion.value.programming = null
  }
}

function answerText(answer: DocxQuestionDraft['answer']): string {
  if (Array.isArray(answer)) return answer.join(', ')
  if (typeof answer === 'boolean') return answer ? '正确' : '错误'
  return answer ?? ''
}

function updateAnswer(value: string): void {
  if (!editingQuestion.value) return
  const question = editingQuestion.value
  if (question.type === 'MULTIPLE_CHOICE') {
    question.answer = value.split(/[，,、\s]+/).filter(Boolean)
  } else if (question.type === 'TRUE_FALSE') {
    const normalized = value.trim().toLowerCase()
    question.answer = ['正确', '对', '是', '√', 'true', '1'].includes(normalized)
      ? true
      : ['错误', '错', '否', '×', 'false', '0'].includes(normalized)
        ? false
        : null
  } else {
    question.answer = value.trim() || null
  }
}

function addTestCase(): void {
  if (!editingQuestion.value?.programming) return
  editingQuestion.value.programming.test_cases.push({
    input_data: '',
    expected_output: '',
    is_public: false,
    score: 1,
  })
}

function removeTestCase(index: number): void {
  editingQuestion.value?.programming?.test_cases.splice(index, 1)
}

function validateProgramming(): boolean {
  const incomplete = store.questions.find(
    (question) =>
      question.type === 'PROGRAMMING' &&
      (!question.programming?.allowed_languages.length ||
        !question.programming.test_cases.length ||
        question.programming.test_cases.some(
          (testCase) => !testCase.input_data.trim() || !testCase.expected_output.trim(),
        )),
  )
  if (!incomplete) return true
  errors.value = [
    `${incomplete.question_code}：编程题需设置允许语言，且至少有一条包含输入和预期输出的测试用例`,
  ]
  return false
}

function validateTitles(): boolean {
  const pending = store.questions.filter((question) => isTitlePlaceholder(question.title))
  if (!pending.length) return true
  errors.value = pending.map(
    (question) => `${question.question_code}：标题待补充，请先填写标题再入库`,
  )
  ElMessage.warning(`还有 ${pending.length} 道题未填写标题`)
  return false
}

async function commitImport(): Promise<void> {
  if (!validateProgramming()) return
  if (!validateTitles()) return
  importing.value = true
  errors.value = []
  try {
    const payload = store.questions.map((question) => ({
      question_code: question.question_code,
      type: question.type,
      title: question.title,
      content: question.content,
      difficulty: question.difficulty,
      answer: question.answer,
      explanation: question.explanation,
      tag_ids: question.tag_ids,
      programming: question.type === 'PROGRAMMING' ? question.programming : null,
      qa_rubrics: question.type === 'SHORT_ANSWER' ? question.qa_rubrics ?? null : null,
      content_hash: question.content_hash ?? null,
      is_duplicate: Boolean(question.is_duplicate),
      duplicate_of_id: question.duplicate_of_id ?? null,
      duplicate_of_code: question.duplicate_of_code ?? null,
      force_import: Boolean(question.force_import),
      on_duplicate: question.on_duplicate ?? (question.force_import ? 'force_new' : null),
    }))
    const result = await commitDocxQuestions(payload, store.sourceName, store.batchId)
    store.clearDraft()
    const queued = result.queued_for_review ?? 0
    const updated = result.updated ?? 0
    const skipped = result.skipped ?? 0
    const parts = [`新建 ${result.created} 道`]
    if (updated) parts.push(`更新 ${updated} 道`)
    if (skipped) parts.push(`跳过 ${skipped} 道`)
    if (queued) parts.push(`${queued} 道进入审核`)
    ElMessage.success(parts.join('，'))
    await router.push(
      queued > 0 ? RoutePaths.adminQuestionImportReviews : RoutePaths.adminQuestions,
    )
  } catch (error) {
    const details = error instanceof ApiError ? error.details : undefined
    if (
      details &&
      typeof details === 'object' &&
      'errors' in details &&
      Array.isArray((details as { errors: unknown }).errors)
    ) {
      errors.value = (details as { errors: unknown[] }).errors.map(String)
    } else {
      ElMessage.error(toErrorMessage(error))
    }
    persistDraft()
  } finally {
    importing.value = false
  }
}

function goBack(): void {
  persistDraft()
  void router.push(RoutePaths.adminQuestions)
}

function onGlobalKeydown(event: KeyboardEvent): void {
  if (!editorVisible.value) return
  if (event.key !== 'Escape') return
  event.preventDefault()
  event.stopPropagation()
  saveProgressAndExit()
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown, true)
  const current = store.refreshDraft()
  if (current?.questions.length) {
    ready.value = true
  } else {
    ElMessage.warning('没有读取到导入草稿，请返回题库重新选择 Word/Excel 文件')
  }
  try {
    availableTags.value = (await listTags()).filter((tag) => tag.is_active)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown, true)
  setBodyScrollLocked(false)
})

// Autosave list edits (force-import etc.), but never while the modal draft buffer is open.
watch(
  () => store.draft?.questions,
  () => {
    if (!ready.value || editorVisible.value) return
    persistDraft()
  },
  { deep: true, flush: 'post' },
)
</script>

<style scoped lang="scss">
.import-confirm {
  padding-bottom: 76px;
}

.import-confirm__header-actions,
.import-confirm__summary,
.import-confirm__footer,
.import-confirm__footer > div,
.import-confirm__case-title,
.import-confirm__case-options {
  display: flex;
  align-items: center;
  gap: 12px;
}

.import-confirm__summary {
  flex-wrap: wrap;
  min-height: 52px;
  margin-top: 12px;
  color: var(--el-text-color-secondary);
}

.import-confirm__summary strong {
  color: var(--el-text-color-primary);
}

.import-confirm__table {
  width: 100%;
}

.import-confirm__title-pending {
  color: var(--el-color-warning);
}

.import-confirm__stem {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  color: var(--el-text-color-regular);
  white-space: nowrap;
  text-overflow: ellipsis;
  vertical-align: bottom;
}

.import-confirm__footer {
  position: fixed;
  z-index: 10;
  right: 0;
  bottom: 0;
  left: 0;
  justify-content: space-between;
  padding: 12px 24px;
  border-top: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
  box-shadow: 0 -4px 14px rgb(0 0 0 / 6%);
}

.import-confirm__footer > span {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.import-confirm__form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 16px;
}

.import-confirm__form-grid :deep(.el-form-item__content) {
  display: block;
  min-width: 0;
}

.import-confirm__form-grid :deep(.el-select),
.import-confirm__form-grid :deep(.el-input-number) {
  width: 100%;
}

.import-confirm__case {
  margin-bottom: 16px;
  padding: 12px;
  border: 1px solid var(--el-border-color-light);
  border-radius: 4px;
}

.import-confirm__case-title,
.import-confirm__case-options {
  justify-content: space-between;
}

.import-review-mask {
  position: fixed;
  inset: 0;
  z-index: 5000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgb(17 24 39 / 48%);
}

.import-review-panel {
  display: flex;
  flex-direction: column;
  width: min(80vw, 1100px);
  height: min(80vh, 900px);
  overflow: hidden;
  background: var(--ts-bg-card, #fff);
  border: 1px solid var(--ts-border-color, rgb(17 24 39 / 10%));
  border-radius: 18px;
  box-shadow:
    0 8px 24px rgb(15 23 42 / 10%),
    0 28px 72px rgb(15 23 42 / 18%);
}

.import-review-panel__header {
  display: flex;
  flex-shrink: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--ts-border-color, rgb(17 24 39 / 10%));
  background: linear-gradient(180deg, rgb(29 78 216 / 4%), transparent);
}

.import-review-panel__header strong {
  display: block;
  font-size: 16px;
}

.import-review-panel__progress {
  display: inline-block;
  margin-top: 4px;
  color: var(--ts-text-secondary, #6b7280);
  font-size: 13px;
}

.import-review-panel__close {
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--ts-text-secondary, #6b7280);
  font-size: 24px;
  line-height: 1;
  cursor: pointer;
}

.import-review-panel__close:hover {
  background: rgb(17 24 39 / 6%);
  color: var(--ts-text-primary, #111827);
}

.import-review-panel__body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px 20px;
}

.import-review-panel__footer {
  display: flex;
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 20px;
  border-top: 1px solid var(--ts-border-color, rgb(17 24 39 / 10%));
  background: var(--ts-bg-raised, #f1f3f6);
}

@media (max-width: 800px) {
  .import-confirm__header-actions {
    flex-wrap: wrap;
  }

  .import-confirm__footer {
    left: 0;
    padding: 10px 12px;
  }

  .import-confirm__footer > span {
    display: none;
  }

  .import-review-mask {
    padding: 12px;
  }

  .import-review-panel {
    width: 100%;
    height: 90vh;
  }
}

@media (max-width: 560px) {
  .import-confirm__form-grid {
    grid-template-columns: 1fr;
  }

  .import-confirm__footer > div {
    width: 100%;
  }

  .import-confirm__footer .el-button {
    flex: 1;
    margin-left: 0;
  }
}
</style>
