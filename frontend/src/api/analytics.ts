/**
 * Admin analytics endpoints.
 */

import { http } from './http'

export interface AnalyticsExamSummary {
  exam_id: number
  title: string
  participant_count: number
  submitted_count: number
  average_score: number | null
  pass_rate: number | null
  scores_published: boolean
  max_score_sample: number | null
}

export interface AnalyticsSummary {
  items: AnalyticsExamSummary[]
  pass_threshold_ratio: number
}

export interface KnowledgeTagStat {
  tag_id: number | null
  name: string
  full_path: string
  answered: number
  correct: number
  accuracy: number | null
}

export interface ExamKnowledgeStats {
  exam_id: number
  title: string
  tags: KnowledgeTagStat[]
}

export interface ClassAverageStat {
  class_id: number | null
  class_name: string
  participant_count?: number
  submitted_count: number
  absent_count?: number
  submit_rate?: number | null
  average_score: number | null
}

export interface ExamClassStats {
  exam_id: number
  title: string
  classes: ClassAverageStat[]
}

export interface ScoreBand {
  label: string
  count: number
}

export interface ExamScoreBands {
  exam_id: number
  title: string
  max_score: number
  scored_count: number
  absent_count: number
  bands: ScoreBand[]
}

export interface WrongQuestionStat {
  exam_question_id: number
  position: number
  title: string
  type: string
  answered: number
  wrong: number
  correct: number
  wrong_rate: number
}

export interface ExamWrongQuestions {
  exam_id: number
  title: string
  items: WrongQuestionStat[]
}

export interface AbsentStudentRow {
  user_id: number
  student_no: string
  student_name: string
  class_id: number | null
  class_name: string | null
  remark: string
}

export interface ExamAbsentRoster {
  exam_id: number
  title: string
  total: number
  items: AbsentStudentRow[]
}

export function fetchAnalyticsSummary(): Promise<AnalyticsSummary> {
  return http.get('/admin/analytics/summary')
}

export function fetchExamKnowledge(examId: number): Promise<ExamKnowledgeStats> {
  return http.get(`/admin/analytics/exams/${examId}/knowledge`)
}

export function fetchExamClassAverages(examId: number): Promise<ExamClassStats> {
  return http.get(`/admin/analytics/exams/${examId}/classes`)
}

export function fetchExamScoreBands(examId: number): Promise<ExamScoreBands> {
  return http.get(`/admin/analytics/exams/${examId}/score-bands`)
}

export function fetchExamWrongQuestions(
  examId: number,
  limit = 20,
): Promise<ExamWrongQuestions> {
  return http.get(`/admin/analytics/exams/${examId}/wrong-questions`, {
    params: { limit },
  })
}

export function fetchExamAbsent(examId: number): Promise<ExamAbsentRoster> {
  return http.get(`/admin/analytics/exams/${examId}/absent`)
}

export async function downloadExamAbsentCsv(examId: number): Promise<Blob> {
  return http.get(`/admin/analytics/exams/${examId}/absent.csv`, {
    responseType: 'blob',
  })
}
