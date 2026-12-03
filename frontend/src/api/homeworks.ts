/**
 * Homework (independent PTA-style assignments) API.
 */

import { http } from './http'
import type {
  HomeworkDetail,
  HomeworkInput,
  HomeworkJudgeResult,
  HomeworkPage,
  HomeworkPatch,
  HomeworkQuestionInput,
  HomeworkScoreRow,
  HomeworkSubmissionRecord,
  HomeworkSummary,
  StudentHomeworkSummary,
} from './types'

export function listAdminHomeworks(params: {
  page?: number
  page_size?: number
  status?: string
} = {}): Promise<HomeworkPage> {
  return http.get('/admin/homeworks', { params })
}

export function createHomework(payload: HomeworkInput): Promise<HomeworkSummary> {
  return http.post('/admin/homeworks', payload)
}

export function getAdminHomework(id: number): Promise<HomeworkDetail> {
  return http.get(`/admin/homeworks/${id}`)
}

export function patchHomework(id: number, payload: HomeworkPatch): Promise<HomeworkSummary> {
  return http.patch(`/admin/homeworks/${id}`, payload)
}

export function replaceHomeworkQuestions(
  id: number,
  items: HomeworkQuestionInput[],
): Promise<HomeworkDetail> {
  return http.put(`/admin/homeworks/${id}/questions`, { items })
}

export function replaceHomeworkAssignees(
  id: number,
  classIds: number[],
): Promise<HomeworkSummary> {
  return http.put(`/admin/homeworks/${id}/assignees`, { class_ids: classIds })
}

export function publishHomework(id: number): Promise<HomeworkSummary> {
  return http.post(`/admin/homeworks/${id}/publish`)
}

export function closeHomework(id: number): Promise<HomeworkSummary> {
  return http.post(`/admin/homeworks/${id}/close`)
}

export function listHomeworkScores(id: number): Promise<HomeworkScoreRow[]> {
  return http.get(`/admin/homeworks/${id}/scores`)
}

export function listStudentHomeworks(): Promise<StudentHomeworkSummary[]> {
  return http.get('/student/homeworks')
}

export function getStudentHomework(id: number): Promise<HomeworkDetail> {
  return http.get(`/student/homeworks/${id}`)
}

export function runHomeworkQuestion(
  homeworkId: number,
  homeworkQuestionId: number,
  answer: unknown,
): Promise<HomeworkJudgeResult> {
  return http.post(
    `/student/homeworks/${homeworkId}/questions/${homeworkQuestionId}/run`,
    { answer },
  )
}

export function submitHomeworkQuestion(
  homeworkId: number,
  homeworkQuestionId: number,
  answer: unknown,
): Promise<HomeworkJudgeResult> {
  return http.post(
    `/student/homeworks/${homeworkId}/questions/${homeworkQuestionId}/submit`,
    { answer },
  )
}

export function listHomeworkQuestionSubmissions(
  homeworkId: number,
  homeworkQuestionId: number,
): Promise<HomeworkSubmissionRecord[]> {
  return http.get(
    `/student/homeworks/${homeworkId}/questions/${homeworkQuestionId}/submissions`,
  )
}
