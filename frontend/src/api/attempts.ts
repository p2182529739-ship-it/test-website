/**
 * Student attempt endpoints.
 */

import { http, SAVE_TIMEOUT } from './http'
import type {
  AnswerInput,
  Attempt,
  AttemptDetail,
  AttemptStatus,
  ExamAttemptAdminPage,
  ExamResult,
  MyAttemptPage,
} from './types'

/**
 * Starts an attempt. Admin accounts are rejected by the backend with 403 —
 * the UI must not offer this action to admins.
 */
export function startAttempt(examId: number): Promise<Attempt> {
  return http.post(`/exams/${examId}/attempts`)
}

/** Paginated history of my own attempts (student "my papers" entry). */
export function listMyAttempts(params: {
  exam_id?: number
  page?: number
  page_size?: number
}): Promise<MyAttemptPage> {
  return http.get('/attempts/mine', { params })
}

/** Admin grading book: every attempt submitted for one exam. */
export function listExamAttempts(
  examId: number,
  params: { status?: AttemptStatus | '' ; page?: number; page_size?: number } = {},
): Promise<ExamAttemptAdminPage> {
  const query: Record<string, string | number> = {}
  if (params.status) query.status = params.status
  if (params.page != null) query.page = params.page
  if (params.page_size != null) query.page_size = params.page_size
  return http.get(`/exams/${examId}/attempts`, { params: query })
}

/** Loads an attempt together with the answers saved so far. */
export function getAttempt(attemptId: number): Promise<AttemptDetail> {
  return http.get(`/attempts/${attemptId}`)
}

/**
 * Saves a single answer.
 *
 * The endpoint accepts one question per request; the body carries
 * `exam_question_id` rather than using it in the URL.
 */
export function saveAnswer(attemptId: number, payload: AnswerInput): Promise<unknown> {
  return http.put(`/attempts/${attemptId}/answers`, payload, { timeout: SAVE_TIMEOUT })
}

/** Submits the attempt, triggering grading. Returns the full result. */
export function submitAttempt(attemptId: number): Promise<ExamResult> {
  return http.post(`/attempts/${attemptId}/submit`)
}

/** Soft anti-cheat: report that the exam tab/window lost focus. */
export function reportFocusLeave(
  attemptId: number,
): Promise<{
  attempt_id: number
  focus_leave_count: number
  last_focus_left_at: string
  forced?: boolean
}> {
  return http.post(`/attempts/${attemptId}/focus-leave`)
}

/** Run public sample cases for one programming question (no score). */
export function runExamProgramming(
  attemptId: number,
  examQuestionId: number,
  answer: unknown,
): Promise<import('./types').ExamProgrammingJudgeResult> {
  return http.post(`/attempts/${attemptId}/questions/${examQuestionId}/run`, {
    exam_question_id: examQuestionId,
    answer,
  })
}

/** Full-case judge for one programming question (updates mid-exam score). */
export function submitExamProgramming(
  attemptId: number,
  examQuestionId: number,
  answer: unknown,
): Promise<import('./types').ExamProgrammingJudgeResult> {
  return http.post(`/attempts/${attemptId}/questions/${examQuestionId}/submit`, {
    exam_question_id: examQuestionId,
    answer,
  })
}

/** Poll exam broadcasts published while the attempt is in progress. */
export function listAttemptBroadcasts(
  attemptId: number,
  afterId = 0,
): Promise<{ items: import('./types').ExamBroadcast[] }> {
  return http.get(`/attempts/${attemptId}/broadcasts`, { params: { after_id: afterId } })
}

/** Admin force-closes an in-progress attempt. */
export function forceSubmitAttempt(attemptId: number): Promise<ExamResult> {
  return http.post(`/admin/attempts/${attemptId}/force-submit`)
}

/** Admin: focus-leave / force-submit timeline for one attempt. */
export function listAttemptBehaviorEvents(
  attemptId: number,
): Promise<{ items: import('./types').AttemptBehaviorEvent[] }> {
  return http.get(`/admin/attempts/${attemptId}/behavior-events`)
}

/** Loads a submitted result. Returns 409 while the attempt is in progress. */
export function getAttemptResult(attemptId: number): Promise<ExamResult> {
  return http.get(`/attempts/${attemptId}/result`)
}
