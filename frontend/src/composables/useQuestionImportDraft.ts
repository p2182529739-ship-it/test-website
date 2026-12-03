/**
 * Compatibility wrapper around the Pinia import-draft store.
 * Prefer `useQuestionImportStore` in new code.
 */

import { storeToRefs } from 'pinia'

import { useQuestionImportStore } from '@/stores/questionImport'

export type { QuestionImportDraft } from '@/stores/questionImport'

export function useQuestionImportDraft() {
  const store = useQuestionImportStore()
  const { draft, hasDraft } = storeToRefs(store)

  return {
    draft,
    hasDraft,
    saveDraft: store.saveDraft,
    clearDraft: store.clearDraft,
    refreshDraft: store.refreshDraft,
    adoptDraft: (value: unknown) => {
      if (!value || typeof value !== 'object') return null
      const record = value as { questions?: unknown; source_name?: unknown; warnings?: unknown }
      if (!Array.isArray(record.questions) || typeof record.source_name !== 'string') return null
      if (!record.questions.length) return null
      store.saveDraft({
        source_name: record.source_name,
        questions: record.questions as never,
        warnings: Array.isArray(record.warnings) ? record.warnings.map(String) : [],
      })
      return store.draft
    },
  }
}
