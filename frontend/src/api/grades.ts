/**
 * Admin student grade archive APIs (student_exam_grades projection).
 */

import { http } from './http'
import type {
  ExamScorePage,
  GradeFilterMeta,
  StudentGradeDetail,
  StudentGradePage,
} from './types'

export interface OrgGradeQuery {
  page?: number
  page_size?: number
  user_id?: number
  exam_id?: number
  class_id?: number
  school_name?: string
  major_name?: string
  scoring_status?: string
  keyword?: string
  min_score?: number
  max_score?: number
}

export function fetchGradeMeta(): Promise<GradeFilterMeta> {
  return http.get('/admin/grades/meta')
}

export function listOrgGrades(params?: OrgGradeQuery): Promise<StudentGradePage> {
  return http.get('/admin/grades', { params })
}

export function listExamScores(
  examId: number,
  params?: {
    page?: number
    page_size?: number
    class_id?: number
    student_no?: string
    scoring_status?: string
    min_score?: number
    max_score?: number
  },
): Promise<ExamScorePage> {
  return http.get(`/admin/exams/${examId}/scores`, { params })
}

export function listStudentGrades(
  userId: number,
  params?: {
    page?: number
    page_size?: number
    exam_id?: number
    class_id?: number
    scoring_status?: string
  },
): Promise<StudentGradePage> {
  return http.get(`/admin/students/${userId}/grades`, { params })
}

export function getStudentGradePaper(
  userId: number,
  attemptId: number,
): Promise<StudentGradeDetail> {
  return http.get(`/admin/students/${userId}/grades/${attemptId}`)
}

export function reconcileExamGrades(
  examId: number,
  force = false,
): Promise<{
  exam_id: number
  participants: number
  upserted_attempts: number
  timed_out: number
  marked_absent: number
  skipped: boolean
}> {
  return http.post(`/admin/exams/${examId}/reconcile-grades`, {}, {
    params: { force },
  })
}

export function exportExamGrades(params: {
  exam_id: number
  class_id?: number
}): Promise<{
  id: number
  exam_id: number
  format: string
  status: string
  file_name: string
  row_count: number
  created_at: string
  download_url: string
}> {
  return http.post('/admin/grades/export', {}, { params })
}
