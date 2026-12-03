/**
 * Exam-category tree endpoints (independent from knowledge tags / stages).
 */

import { http } from './http'
import type { ExamCategory, ExamCategoryInput } from './types'

export function listExamCategories(): Promise<ExamCategory[]> {
  return http.get('/exam-categories')
}

export function createExamCategory(payload: ExamCategoryInput): Promise<ExamCategory> {
  return http.post('/exam-categories', payload)
}

export function updateExamCategory(
  categoryId: number,
  payload: ExamCategoryInput,
): Promise<ExamCategory> {
  return http.put(`/exam-categories/${categoryId}`, payload)
}

export function deleteExamCategory(categoryId: number): Promise<void> {
  return http.delete(`/exam-categories/${categoryId}`)
}
