/**
 * Tag endpoints and question import APIs.
 */

import { http } from './http'
import type { Tag, TagInput } from './types'

export function listTags(): Promise<Tag[]> {
  return http.get('/tags')
}

export function downloadQuestionImportTemplate(): Promise<Blob> {
  return http.get('/questions/import/template', { responseType: 'blob' })
}

export function importQuestions(file: File): Promise<{ created: number; errors: string[] }> {
  const body = new FormData()
  body.append('file', file)
  return http.post('/questions/import', body, { timeout: 60000 })
}

export type ImportQuestionType =
  | 'SINGLE_CHOICE'
  | 'MULTIPLE_CHOICE'
  | 'TRUE_FALSE'
  | 'FILL_BLANK'
  | 'PROGRAMMING'
  | 'SHORT_ANSWER'

export interface DocxQuestionDraft {
  question_code: string
  type: ImportQuestionType
  title: string
  content: string
  difficulty: 'EASY' | 'MEDIUM' | 'HARD'
  answer: string | string[] | boolean | null
  explanation: string | null
  tag_ids: number[]
  programming: {
    allowed_languages: string[]
    time_limit_ms: number
    memory_limit_kb: number
    test_cases: Array<{ input_data: string; expected_output: string; is_public: boolean; score: number }>
  } | null
  qa_rubrics?: Array<{ title: string; points: number; description?: string | null }> | null
  warnings: string[]
  content_hash?: string | null
  is_duplicate?: boolean
  duplicate_of_id?: number | null
  duplicate_of_code?: string | null
  force_import?: boolean
  /** review | force_new | update | skip */
  on_duplicate?: 'review' | 'force_new' | 'update' | 'skip' | null
}

export interface DocxPreview {
  questions: DocxQuestionDraft[]
  warnings: string[]
  count?: number
  duplicate_count?: number
  importable_count?: number
  source_name?: string
  /** Excel/ZIP preview: skipped invalid rows */
  error_count?: number
  errors?: string[]
  assets_rewritten?: number
  batch_id?: number
  has_detail_sheets?: boolean
}

export interface ImportBatchItem {
  id: number
  source_name: string
  source_kind: string
  status: 'PENDING_CONFIRM' | 'COMPLETED' | 'FAILED' | 'CANCELLED'
  total_count: number
  valid_count: number
  error_count: number
  duplicate_count: number
  created_count: number
  queued_count: number
  created_by: number
  created_at: string | null
  confirmed_at: string | null
  finished_at: string | null
  errors?: string[]
}

export interface ImportCommitResult {
  created: number
  updated?: number
  skipped?: number
  queued_for_review?: number
  errors: string[]
}

export interface ImportReviewItem {
  id: number
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  source_name: string | null
  content_hash: string
  duplicate_of_id: number | null
  payload: DocxQuestionDraft
  created_by: number
  reviewed_by: number | null
  created_question_id: number | null
  review_note: string | null
  created_at: string | null
  reviewed_at: string | null
}

export function previewDocxQuestions(file: File): Promise<DocxPreview> {
  const body = new FormData()
  body.append('file', file)
  return http.post('/questions/import/preview', body, { timeout: 90000 })
}

/** Excel preview → confirm flow (same draft shape as Word/doc import). */
export function previewExcelQuestions(file: File): Promise<DocxPreview> {
  const body = new FormData()
  body.append('file', file)
  return http.post('/questions/import/excel/preview', body, { timeout: 90000 })
}

export function commitDocxQuestions(
  questions: Array<Omit<DocxQuestionDraft, 'warnings'> & { force_import?: boolean }>,
  sourceName?: string,
  batchId?: number | null,
): Promise<ImportCommitResult & { batch_id?: number | null }> {
  return http.post(
    '/questions/import/docx/commit',
    { questions, source_name: sourceName ?? null, batch_id: batchId ?? null },
    { timeout: 60000 },
  )
}

export function listImportBatches(status?: string): Promise<{ items: ImportBatchItem[]; total: number }> {
  return http.get('/questions/import/batches', { params: status ? { status } : undefined })
}

export function getImportBatch(id: number): Promise<ImportBatchItem> {
  return http.get(`/questions/import/batches/${id}`)
}

export function downloadImportBatchErrors(id: number): Promise<Blob> {
  return http.get(`/questions/import/batches/${id}/errors`, { responseType: 'blob' })
}

export function cancelImportBatch(id: number): Promise<ImportBatchItem> {
  return http.post(`/questions/import/batches/${id}/cancel`)
}

export function listImportReviews(status = 'PENDING'): Promise<{ items: ImportReviewItem[]; total: number }> {
  return http.get('/questions/import/reviews', { params: { status } })
}

export function approveImportReview(id: number, note?: string): Promise<{ approved: boolean; question_id: number }> {
  return http.post(`/questions/import/reviews/${id}/approve`, { note: note ?? null })
}

export function rejectImportReview(id: number, note?: string): Promise<{ rejected: boolean }> {
  return http.post(`/questions/import/reviews/${id}/reject`, { note: note ?? null })
}

export function createTag(payload: TagInput): Promise<Tag> {
  return http.post('/tags', payload)
}

/** Full replacement — the backend requires both name and category. */
export function updateTag(tagId: number, payload: TagInput): Promise<Tag> {
  return http.put(`/tags/${tagId}`, payload)
}

export function deleteTag(tagId: number): Promise<void> {
  return http.delete(`/tags/${tagId}`)
}
