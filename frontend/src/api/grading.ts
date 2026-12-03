/**
 * Admin manual-grading queue and per-exam grading helpers.
 */

import { http } from './http'

export interface GradingQueueItem {
  exam_id: number
  title: string
  runtime_status: string
  scores_published: boolean
  pending_answer_count: number
  pending_attempt_count: number
  can_publish: boolean
}

export interface GradingQueuePage {
  items: GradingQueueItem[]
  total: number
}

export function fetchGradingQueue(): Promise<GradingQueuePage> {
  return http.get('/admin/grading/queue')
}
