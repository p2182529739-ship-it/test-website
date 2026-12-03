/**
 * Admin recycle bin: soft-deleted questions and exams.
 */

import { http } from './http'

export type RecycleItemType = 'question' | 'exam'

export interface RecycleItem {
  item_type: RecycleItemType
  id: number
  title: string
  code?: string | null
  status?: string | null
  deleted_at: string
  deleted_by?: number | null
}

export interface RecyclePage {
  items: RecycleItem[]
  total: number
  page: number
  page_size: number
}

export interface RecycleQuery {
  page?: number
  page_size?: number
  item_type?: RecycleItemType | 'all'
  keyword?: string
}

export function listRecycleBin(params: RecycleQuery = {}): Promise<RecyclePage> {
  const query: Record<string, string | number> = {}
  if (params.page != null) query.page = params.page
  if (params.page_size != null) query.page_size = params.page_size
  if (params.item_type) query.item_type = params.item_type
  if (params.keyword) query.keyword = params.keyword
  return http.get('/admin/recycle-bin', { params: query })
}

export function restoreQuestion(questionId: number): Promise<{ id: number; restored: boolean }> {
  return http.post(`/admin/recycle-bin/questions/${questionId}/restore`)
}

export function purgeQuestion(questionId: number): Promise<void> {
  return http.delete(`/admin/recycle-bin/questions/${questionId}`)
}

export function restoreExam(examId: number): Promise<{ id: number; restored: boolean }> {
  return http.post(`/admin/recycle-bin/exams/${examId}/restore`)
}

export function purgeExam(examId: number): Promise<void> {
  return http.delete(`/admin/recycle-bin/exams/${examId}`)
}

export interface RecycleBatchResult {
  succeeded: number[]
  failed: Array<{ id: number; detail: string; item_type?: RecycleItemType | null }>
}

export function batchRestoreRecycle(
  items: Array<{ item_type: RecycleItemType; id: number }>,
): Promise<RecycleBatchResult> {
  return http.post('/admin/recycle-bin/batch-restore', { items })
}

export function batchPurgeRecycle(
  items: Array<{ item_type: RecycleItemType; id: number }>,
): Promise<RecycleBatchResult> {
  return http.post('/admin/recycle-bin/batch-purge', { items })
}
