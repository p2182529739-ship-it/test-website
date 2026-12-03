/**
 * Word import wizard draft (bank or exam mode).
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type {
  DuplicateStrategy,
  ImportMode,
  ParsedDocument,
  ParsedPaperMeta,
  ParsedQuestion,
} from '@/api/wordImport'
import { useAuthStore } from '@/stores/auth'

const STORAGE_PREFIX = 'word-import-draft:v1:'

export interface WordImportDraft {
  saved_at: string
  mode: ImportMode
  document: ParsedDocument
  duplicate_strategy: DuplicateStrategy
  sync_to_bank: boolean
}

function storageKey(userId: number, mode: ImportMode): string {
  return `${STORAGE_PREFIX}${mode}:${userId}`
}

export const useWordImportStore = defineStore('wordImport', () => {
  const mode = ref<ImportMode>('bank')
  const document = ref<ParsedDocument | null>(null)
  const duplicateStrategy = ref<DuplicateStrategy>('manual')
  const syncToBank = ref(true)
  const step = ref(1)

  const questions = computed(() => document.value?.questions ?? [])
  const paper = computed<ParsedPaperMeta>(
    () => document.value?.paper ?? { title: null, description: null, course: null, duration_minutes: null, total_score: null },
  )
  const hasDraft = computed(() => Boolean(document.value?.questions.length))
  const selectedCount = computed(() => questions.value.filter((q) => q.selected).length)

  function setMode(next: ImportMode): void {
    mode.value = next
  }

  function setDocument(value: ParsedDocument): void {
    document.value = value
    step.value = 3
    persist()
  }

  function replaceQuestions(next: ParsedQuestion[]): void {
    if (!document.value) return
    document.value = { ...document.value, questions: next }
    persist()
  }

  function updatePaper(patch: Partial<ParsedPaperMeta>): void {
    if (!document.value) return
    document.value = {
      ...document.value,
      paper: { ...document.value.paper, ...patch },
    }
    persist()
  }

  function persist(): string | null {
    const userId = useAuthStore().user?.id
    if (userId === undefined || !document.value) return null
    try {
      const draft: WordImportDraft = {
        saved_at: new Date().toISOString(),
        mode: mode.value,
        document: document.value,
        duplicate_strategy: duplicateStrategy.value,
        sync_to_bank: syncToBank.value,
      }
      localStorage.setItem(storageKey(userId, mode.value), JSON.stringify(draft))
      return null
    } catch {
      return '浏览器存储空间不足，草稿仅保留在内存中'
    }
  }

  function hydrate(preferredMode?: ImportMode): boolean {
    const userId = useAuthStore().user?.id
    if (userId === undefined) return false
    const tryModes: ImportMode[] = preferredMode ? [preferredMode, preferredMode === 'bank' ? 'exam' : 'bank'] : ['bank', 'exam']
    for (const m of tryModes) {
      try {
        const raw = localStorage.getItem(storageKey(userId, m))
        if (!raw) continue
        const draft = JSON.parse(raw) as WordImportDraft
        if (!draft?.document?.questions?.length) continue
        mode.value = draft.mode || m
        document.value = draft.document
        duplicateStrategy.value = draft.duplicate_strategy || 'manual'
        syncToBank.value = draft.sync_to_bank !== false
        step.value = 3
        return true
      } catch {
        /* ignore */
      }
    }
    return false
  }

  function clear(): void {
    const userId = useAuthStore().user?.id
    if (userId !== undefined) {
      localStorage.removeItem(storageKey(userId, 'bank'))
      localStorage.removeItem(storageKey(userId, 'exam'))
    }
    document.value = null
    step.value = 1
  }

  return {
    mode,
    document,
    duplicateStrategy,
    syncToBank,
    step,
    questions,
    paper,
    hasDraft,
    selectedCount,
    setMode,
    setDocument,
    replaceQuestions,
    updatePaper,
    persist,
    hydrate,
    clear,
  }
})
