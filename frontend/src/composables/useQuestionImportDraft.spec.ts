import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { DocxQuestionDraft } from '@/api/tags'

const { auth } = vi.hoisted(() => ({ auth: { user: { id: 17 } as { id: number } | null } }))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => auth,
}))

const question: DocxQuestionDraft = {
  question_code: 'Q-01',
  type: 'SINGLE_CHOICE',
  title: '测试题目',
  content: '题干内容',
  difficulty: 'EASY',
  answer: 'A',
  explanation: null,
  tag_ids: [],
  programming: null,
  warnings: [],
}

beforeEach(() => {
  auth.user = { id: 17 }
  setActivePinia(createPinia())
  localStorage.clear()
  sessionStorage.clear()
})

afterEach(() => {
  localStorage.clear()
  sessionStorage.clear()
})

describe('useQuestionImportDraft', () => {
  it('keeps parsed questions available across consumers via Pinia', async () => {
    const { useQuestionImportDraft } = await import('./useQuestionImportDraft')
    const first = useQuestionImportDraft()
    first.saveDraft({ source_name: 'sample.docx', questions: [question], warnings: [] })

    const second = useQuestionImportDraft()
    expect(second.refreshDraft()?.questions).toHaveLength(1)
    expect(second.draft.value?.questions[0]?.title).toBe('测试题目')
    second.clearDraft()
  })

  it('restores saved questions for the authenticated user', async () => {
    localStorage.setItem(
      'question-import-draft:v1:17',
      JSON.stringify({
        saved_at: new Date().toISOString(),
        source_name: 'saved.docx',
        questions: [question],
        warnings: [],
      }),
    )

    const { useQuestionImportDraft } = await import('./useQuestionImportDraft')
    const draft = useQuestionImportDraft()
    expect(draft.refreshDraft()?.source_name).toBe('saved.docx')
    expect(draft.hasDraft.value).toBe(true)
  })

  it('keeps an in-memory draft when auth user is not ready yet', async () => {
    auth.user = null
    const { useQuestionImportDraft } = await import('./useQuestionImportDraft')
    const first = useQuestionImportDraft()
    first.saveDraft({ source_name: 'anon.docx', questions: [question], warnings: ['w'] })

    auth.user = { id: 17 }
    const second = useQuestionImportDraft()
    expect(second.refreshDraft()?.questions).toHaveLength(1)
    expect(sessionStorage.getItem('question-import-draft:session:v1')).toContain('anon.docx')
  })
})
