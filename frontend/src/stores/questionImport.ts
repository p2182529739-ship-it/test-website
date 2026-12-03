/**
 * Word/Excel import draft. Kept in Pinia so route changes cannot lose the
 * freshly parsed question list (module-level refs are not reliable across
 * lazy-loaded route chunks / HMR).
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type { DocxQuestionDraft } from '@/api/tags'
import { useAuthStore } from '@/stores/auth'

const STORAGE_PREFIX = 'question-import-draft:v1:'
const SESSION_KEY = 'question-import-draft:session:v1'

export interface QuestionImportDraft {
  saved_at: string
  source_name: string
  questions: DocxQuestionDraft[]
  warnings: string[]
  batch_id?: number | null
}

function storageKey(userId: number): string {
  return `${STORAGE_PREFIX}${userId}`
}

function isDraft(value: unknown): value is QuestionImportDraft {
  if (!value || typeof value !== 'object') return false
  const record = value as QuestionImportDraft
  return Array.isArray(record.questions) && typeof record.source_name === 'string'
}

function normalizeDraft(value: QuestionImportDraft): QuestionImportDraft {
  return {
    saved_at: value.saved_at || new Date().toISOString(),
    source_name: value.source_name || '题目导入',
    batch_id: typeof value.batch_id === 'number' ? value.batch_id : null,
    warnings: Array.isArray(value.warnings) ? value.warnings.map(String) : [],
    questions: value.questions.map((question) => ({
      ...question,
      warnings: Array.isArray(question.warnings) ? question.warnings.map(String) : [],
      tag_ids: Array.isArray(question.tag_ids) ? question.tag_ids : [],
      content_hash: question.content_hash ?? null,
      is_duplicate: Boolean(question.is_duplicate),
      duplicate_of_id: question.duplicate_of_id ?? null,
      duplicate_of_code: question.duplicate_of_code ?? null,
      force_import: Boolean(question.force_import),
      on_duplicate: question.on_duplicate ?? (question.force_import ? 'force_new' : null),
      programming: question.programming
        ? {
            allowed_languages: question.programming.allowed_languages ?? ['c', 'cpp'],
            time_limit_ms: question.programming.time_limit_ms ?? 2000,
            memory_limit_kb: question.programming.memory_limit_kb ?? 131072,
            test_cases: Array.isArray(question.programming.test_cases)
              ? question.programming.test_cases
              : [],
          }
        : null,
      qa_rubrics: Array.isArray(question.qa_rubrics) ? question.qa_rubrics : question.qa_rubrics ?? null,
    })),
  }
}

function readJSON(storage: Storage, key: string): QuestionImportDraft | null {
  try {
    const value = storage.getItem(key)
    if (!value) return null
    const parsed = JSON.parse(value) as unknown
    return isDraft(parsed) ? normalizeDraft(parsed) : null
  } catch {
    return null
  }
}

function writeJSON(storage: Storage, key: string, draft: QuestionImportDraft | null): string | null {
  try {
    if (!draft) {
      storage.removeItem(key)
      return null
    }
    storage.setItem(key, JSON.stringify(draft))
    return null
  } catch {
    return '浏览器存储空间不足，草稿仅保留在内存中；请尽快确认导入'
  }
}

export const useQuestionImportStore = defineStore('questionImport', () => {
  const draft = ref<QuestionImportDraft | null>(null)

  const hasDraft = computed(() => Boolean(draft.value?.questions.length))
  const questions = computed(() => draft.value?.questions ?? [])
  const warnings = computed(() => draft.value?.warnings ?? [])
  const sourceName = computed(() => draft.value?.source_name || '导入草稿')
  const batchId = computed(() => draft.value?.batch_id ?? null)

  function currentUserId(): number | undefined {
    return useAuthStore().user?.id
  }

  function hydrateFromStorage(): QuestionImportDraft | null {
    const userId = currentUserId()
    const restored =
      (userId !== undefined ? readJSON(localStorage, storageKey(userId)) : null) ??
      readJSON(sessionStorage, SESSION_KEY)
    if (restored?.questions.length) {
      draft.value = restored
    }
    return draft.value
  }

  function saveDraft(value: Omit<QuestionImportDraft, 'saved_at'> | QuestionImportDraft): string | null {
    const next = normalizeDraft({ ...value, saved_at: new Date().toISOString() })
    draft.value = next
    const sessionWarning = writeJSON(sessionStorage, SESSION_KEY, next)
    const userId = currentUserId()
    const localWarning =
      userId === undefined ? null : writeJSON(localStorage, storageKey(userId), next)
    return localWarning ?? sessionWarning
  }

  function clearDraft(): void {
    draft.value = null
    writeJSON(sessionStorage, SESSION_KEY, null)
    const userId = currentUserId()
    if (userId !== undefined) writeJSON(localStorage, storageKey(userId), null)
  }

  function refreshDraft(): QuestionImportDraft | null {
    if (draft.value?.questions.length) return draft.value
    return hydrateFromStorage()
  }

  function replaceQuestions(next: DocxQuestionDraft[]): void {
    if (!draft.value) return
    saveDraft({
      source_name: draft.value.source_name,
      batch_id: draft.value.batch_id ?? null,
      warnings: draft.value.warnings,
      questions: next,
    })
  }

  return {
    draft,
    hasDraft,
    questions,
    warnings,
    sourceName,
    batchId,
    saveDraft,
    clearDraft,
    refreshDraft,
    hydrateFromStorage,
    replaceQuestions,
  }
})
