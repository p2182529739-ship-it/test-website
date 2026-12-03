/**
 * Exam, exam assembly and publishing endpoints.
 */

import { http } from './http'
import type {
  Exam,
  ExamAccessChannel,
  ExamAssignee,
  ExamAssigneeInput,
  ExamEntry,
  ExamInput,
  ExamPage,
  ExamParticipant,
  ExamPatch,
  ExamQuestionInput,
  ExamQuestionItem,
  ExamQuestionList,
  ExamQuestionPatch,
  ExamQuery,
  ExamResult,
  ExamSittingInput,
  PendingGradeItem,
  PaperGenerationRecord,
  PaperTemplate,
  PaperTemplateInput,
  PublishResult,
  ScoreExportJob,
  GeneratePaperInput,
  GeneratePaperResult,
} from './types'

export function listExams(params: ExamQuery = {}): Promise<ExamPage> {
  const query: Record<string, string | number> = {}

  if (params.page != null) query.page = params.page
  if (params.page_size != null) query.page_size = params.page_size
  if (params.status) query.status = params.status
  if (params.runtime_status) query.runtime_status = params.runtime_status
  if (params.keyword) query.keyword = params.keyword
  if (params.category_id != null) query.category_id = params.category_id
  if (params.root_exam_id != null) query.root_exam_id = params.root_exam_id
  if (params.class_id != null) query.class_id = params.class_id
  if (params.group_by) query.group_by = params.group_by

  return http.get('/exams', { params: query })
}

export function getExam(examId: number): Promise<Exam> {
  return http.get(`/exams/${examId}`)
}

export function createExam(payload: ExamInput): Promise<Exam> {
  return http.post('/exams', payload)
}

/** Editable paper copy (new family). Title gets （副本）. */
export function cloneExam(examId: number): Promise<Exam> {
  return http.post(`/admin/exams/${examId}/clone`)
}

/** Same-paper sitting: new window/roster, questions unchanged. */
export function createSitting(examId: number, payload: ExamSittingInput = {}): Promise<Exam> {
  return http.post(`/admin/exams/${examId}/sittings`, payload)
}

/** Partial update — only works while the exam is still a draft. */
export function patchExam(examId: number, payload: ExamPatch): Promise<Exam> {
  return http.patch(`/exams/${examId}`, payload)
}

/** Soft-delete: moves the exam into the recycle bin. */
export function deleteExam(examId: number): Promise<void> {
  return http.delete(`/exams/${examId}`)
}

export interface ExamBatchResult {
  succeeded: number[]
  failed: Array<{ id: number; detail: string; item_type?: string | null }>
}

export function batchDeleteExams(ids: number[]): Promise<ExamBatchResult> {
  return http.post('/exams/batch-delete', { ids })
}

/* ------------------------------------------------------------------ */
/* Assembly                                                            */
/* ------------------------------------------------------------------ */

/** Lists the questions attached to an exam, ordered by position. */
export function listExamQuestions(examId: number): Promise<ExamQuestionList> {
  return http.get(`/exams/${examId}/questions`)
}

export function addExamQuestion(
  examId: number,
  payload: ExamQuestionInput,
): Promise<ExamQuestionItem> {
  return http.post(`/exams/${examId}/questions`, payload)
}

export function patchExamQuestion(
  examId: number,
  questionId: number,
  payload: ExamQuestionPatch,
): Promise<ExamQuestionItem> {
  return http.patch(`/exams/${examId}/questions/${questionId}`, payload)
}

export function removeExamQuestion(examId: number, questionId: number): Promise<void> {
  return http.delete(`/exams/${examId}/questions/${questionId}`)
}

/* ------------------------------------------------------------------ */
/* Publishing                                                          */
/* ------------------------------------------------------------------ */

/** Publishes a draft exam. Fails with 400 when the exam has no questions. */
export function publishExam(examId: number): Promise<PublishResult> {
  return http.post(`/exams/${examId}/publish`)
}

export function publishExamScores(examId: number): Promise<Exam> {
  return http.post(`/exams/${examId}/publish-scores`)
}

export function createExamBroadcast(
  examId: number,
  body: string,
): Promise<import('./types').ExamBroadcast> {
  return http.post(`/admin/exams/${examId}/broadcasts`, { body })
}

export function listExamBroadcasts(
  examId: number,
): Promise<{ items: import('./types').ExamBroadcast[] }> {
  return http.get(`/admin/exams/${examId}/broadcasts`)
}

export function listExamAssignees(examId: number): Promise<ExamAssignee[]> {
  return http.get(`/exams/${examId}/assignees`)
}

export function replaceExamAssignees(
  examId: number,
  payload: ExamAssigneeInput,
): Promise<ExamAssignee[]> {
  return http.put(`/exams/${examId}/assignees`, payload)
}

export function listExamParticipants(examId: number): Promise<ExamParticipant[]> {
  return http.get(`/exams/${examId}/participants`)
}

export function listExamAccessChannels(examId: number): Promise<ExamAccessChannel[]> {
  return http.get(`/exams/${examId}/access-channels`)
}

export function regenerateExamAccessChannel(
  examId: number,
  channelId: number,
): Promise<ExamAccessChannel> {
  return http.post(`/exams/${examId}/access-channels/${channelId}/regenerate`)
}

export function resolveExamByCode(examCode: string): Promise<ExamEntry> {
  return http.post('/exam-entries/by-code', { exam_code: examCode })
}

export function resolveExamByToken(token: string): Promise<ExamEntry> {
  return http.get(`/exam-entries/${token}`)
}

export function generatePaper(examId: number, payload: GeneratePaperInput): Promise<GeneratePaperResult> {
  return http.post(`/exams/${examId}/generate`, payload)
}

export function listPaperGenerations(examId: number): Promise<PaperGenerationRecord[]> {
  return http.get(`/exams/${examId}/generations`)
}

export function listPaperTemplates(): Promise<PaperTemplate[]> {
  return http.get('/paper-templates')
}

export function createPaperTemplate(payload: PaperTemplateInput): Promise<PaperTemplate> {
  return http.post('/paper-templates', payload)
}

export function updatePaperTemplate(templateId: number, payload: PaperTemplateInput): Promise<PaperTemplate> {
  return http.put(`/paper-templates/${templateId}`, payload)
}

export function copyPaperTemplate(templateId: number): Promise<PaperTemplate> {
  return http.post(`/paper-templates/${templateId}/copy`)
}

export function deletePaperTemplate(templateId: number): Promise<void> {
  return http.delete(`/paper-templates/${templateId}`)
}

export function createScoreExport(
  examId: number,
  params: { format?: 'xlsx' | 'csv'; class_id?: number } = {},
): Promise<ScoreExportJob> {
  return http.post(`/admin/exams/${examId}/export`, {}, { params })
}

export function downloadScoreExport(jobId: number): Promise<Blob> {
  return http.get(`/admin/export-jobs/${jobId}/download`, { responseType: 'blob' })
}

export function listPendingGrading(
  examId: number,
): Promise<{ exam_id: number; items: PendingGradeItem[]; total: number }> {
  return http.get(`/admin/exams/${examId}/grading`)
}

export function submitManualGrade(payload: {
  attempt_id: number
  exam_question_id: number
  earned_score: number
  grader_comment?: string | null
}): Promise<ExamResult> {
  return http.post('/admin/grading', payload)
}

export function runArchiveDue(): Promise<{ archived: number }> {
  return http.post('/admin/exams/archive-due')
}
