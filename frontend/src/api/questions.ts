/**
 * Question bank endpoints.
 */

import { http } from './http'
import type { Page, Question, QuestionInput, QuestionPatch, QuestionQuery } from './types'

/**
 * Lists questions with optional filters.
 *
 * The backend caps `page_size` at 100 and returns different item shapes for
 * admins (includes `answer`/`explanation`) and students.
 */
export function listQuestions(params: QuestionQuery = {}): Promise<Page<Question>> {
  const query: Record<string, string | number> = {}

  if (params.page != null) query.page = params.page
  if (params.page_size != null) query.page_size = params.page_size
  if (params.type) query.type = params.type
  if (params.difficulty) query.difficulty = params.difficulty
  if (params.tag_id != null) query.tag_id = params.tag_id
  if (params.tag_ids?.length) query.tag_ids = params.tag_ids.join(',')
  if (params.tag_match) query.tag_match = params.tag_match
  if (params.stage_id != null) query.stage_id = params.stage_id
  if (params.stage_ids?.length) query.stage_ids = params.stage_ids.join(',')
  if (params.category_id != null) query.category_id = params.category_id
  if (params.category_ids?.length) query.category_ids = params.category_ids.join(',')
  if (params.keyword) query.keyword = params.keyword

  return http.get('/questions', { params: query })
}

export function getQuestion(questionId: number): Promise<Question> {
  return http.get(`/questions/${questionId}`)
}

/** Creates a question. Used for new records only. */
export function createQuestion(payload: QuestionInput): Promise<Question> {
  return http.post('/questions', payload)
}

/**
 * Full replacement. This rebuilds the programming configuration and all
 * test cases (new ids), so it must not be used for routine edits.
 * Prefer `patchQuestion`.
 */
export function replaceQuestion(questionId: number, payload: QuestionInput): Promise<Question> {
  return http.put(`/questions/${questionId}`, payload)
}

/** Partial update — only the provided keys are applied. */
export function patchQuestion(questionId: number, payload: QuestionPatch): Promise<Question> {
  return http.patch(`/questions/${questionId}`, payload)
}

export function deleteQuestion(questionId: number): Promise<void> {
  return http.delete(`/questions/${questionId}`)
}

export interface BatchResult {
  succeeded: number[]
  failed: Array<{ id: number; detail: string; item_type?: string | null }>
}

export function batchDeleteQuestions(ids: number[]): Promise<BatchResult> {
  return http.post('/questions/batch-delete', { ids })
}
