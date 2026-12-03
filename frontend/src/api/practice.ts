/**
 * Student practice / wrong-book / solo bank / plan endpoints (P3 + P3.1 + P3.2).
 */

import { http } from './http'
import type {
  Difficulty,
  PracticeAnswerResult,
  PracticeBankPage,
  PracticeDailyChallenge,
  PracticeExamPaperDetail,
  PracticeExamPaperStartInput,
  PracticeExamPaperStartResult,
  PracticeExamPaperSummary,
  PracticeFavoriteItem,
  PracticeHistoryPage,
  PracticeModule,
  PracticeNote,
  PracticePreview,
  PracticeProgressSummary,
  PracticeSessionCreateInput,
  PracticeSessionDetail,
  PracticeSetDetail,
  PracticeSetStartResult,
  PracticeSetSummary,
  PracticeSoloQuestion,
  PracticeSoloSubmitResult,
  PracticeSolveStatus,
  PracticeSubmissionRecord,
  QuestionType,
  WrongQuestionPage,
} from './types'

export function listPracticeModules(): Promise<PracticeModule[]> {
  return http.get('/student/practice/modules')
}

export function previewPracticePool(params: {
  tag_id?: number | null
  stage_id?: number | null
  category_id?: number | null
  question_type?: QuestionType | ''
  difficulty?: Difficulty | ''
  from_wrong_book?: boolean
  objective_only?: boolean
}): Promise<PracticePreview> {
  const query: Record<string, string | number | boolean> = {}
  if (params.tag_id != null) query.tag_id = params.tag_id
  if (params.stage_id != null) query.stage_id = params.stage_id
  if (params.category_id != null) query.category_id = params.category_id
  if (params.question_type) query.question_type = params.question_type
  if (params.difficulty) query.difficulty = params.difficulty
  if (params.from_wrong_book) query.from_wrong_book = true
  if (params.objective_only) query.objective_only = true
  return http.get('/student/practice/preview', { params: query })
}

export function listPracticeBank(params?: {
  tag_id?: number | null
  stage_id?: number | null
  category_id?: number | null
  question_type?: QuestionType | ''
  difficulty?: Difficulty | ''
  status?: PracticeSolveStatus | ''
  objective_only?: boolean
  page?: number
  page_size?: number
}): Promise<PracticeBankPage> {
  const query: Record<string, string | number | boolean> = {}
  if (params?.tag_id != null) query.tag_id = params.tag_id
  if (params?.stage_id != null) query.stage_id = params.stage_id
  if (params?.category_id != null) query.category_id = params.category_id
  if (params?.question_type) query.question_type = params.question_type
  if (params?.difficulty) query.difficulty = params.difficulty
  if (params?.status) query.status = params.status
  if (params?.objective_only) query.objective_only = true
  if (params?.page != null) query.page = params.page
  if (params?.page_size != null) query.page_size = params.page_size
  return http.get('/student/practice/questions', { params: query })
}

export function getPracticeQuestion(questionId: number): Promise<PracticeSoloQuestion> {
  return http.get(`/student/practice/questions/${questionId}`)
}

export function runPracticeQuestion(
  questionId: number,
  answer: unknown,
): Promise<PracticeSoloSubmitResult> {
  return http.post(`/student/practice/questions/${questionId}/run`, { answer })
}

export function submitPracticeQuestion(
  questionId: number,
  answer: unknown,
): Promise<PracticeSoloSubmitResult> {
  return http.post(`/student/practice/questions/${questionId}/submit`, { answer })
}

export function listPracticeQuestionSubmissions(
  questionId: number,
): Promise<PracticeSubmissionRecord[]> {
  return http.get(`/student/practice/questions/${questionId}/submissions`)
}

export function getCurrentPracticeSession(): Promise<PracticeSessionDetail | null> {
  return http.get('/student/practice/sessions/current')
}

export function createPracticeSession(
  payload: PracticeSessionCreateInput,
): Promise<PracticeSessionDetail> {
  return http.post('/student/practice/sessions', payload)
}

export function listPracticeExamPapers(): Promise<PracticeExamPaperSummary[]> {
  return http.get('/student/practice/exam-papers')
}

export function getPracticeExamPaper(examId: number): Promise<PracticeExamPaperDetail> {
  return http.get(`/student/practice/exam-papers/${examId}`)
}

export function startPracticeExamPaper(
  examId: number,
  payload: PracticeExamPaperStartInput,
): Promise<PracticeExamPaperStartResult> {
  return http.post(`/student/practice/exam-papers/${examId}/start`, payload)
}

export function getPracticeSession(sessionId: number): Promise<PracticeSessionDetail> {
  return http.get(`/student/practice/sessions/${sessionId}`)
}

export function savePracticeDraft(
  sessionId: number,
  drafts: Record<string, unknown>,
): Promise<PracticeSessionDetail> {
  return http.post(`/student/practice/sessions/${sessionId}/draft`, { drafts })
}

export function submitPracticeAnswer(
  sessionId: number,
  payload: { position: number; answer: unknown },
): Promise<PracticeAnswerResult> {
  return http.post(`/student/practice/sessions/${sessionId}/answers`, payload)
}

export function finishPracticeSession(sessionId: number): Promise<PracticeSessionDetail> {
  return http.post(`/student/practice/sessions/${sessionId}/finish`)
}

export function listPracticeHistory(params?: {
  page?: number
  page_size?: number
}): Promise<PracticeHistoryPage> {
  return http.get('/student/practice/history', { params })
}

export function listWrongQuestions(params?: {
  page?: number
  page_size?: number
  question_type?: QuestionType | ''
  difficulty?: Difficulty | ''
}): Promise<WrongQuestionPage> {
  const query: Record<string, string | number> = {}
  if (params?.page != null) query.page = params.page
  if (params?.page_size != null) query.page_size = params.page_size
  if (params?.question_type) query.question_type = params.question_type
  if (params?.difficulty) query.difficulty = params.difficulty
  return http.get('/student/practice/wrong-questions', { params: query })
}

export function masterWrongQuestion(questionId: number): Promise<void> {
  return http.post(`/student/practice/wrong-questions/${questionId}/master`)
}

export function listPracticeFavorites(): Promise<PracticeFavoriteItem[]> {
  return http.get('/student/practice/favorites')
}

export function addPracticeFavorite(questionId: number): Promise<void> {
  return http.post(`/student/practice/favorites/${questionId}`)
}

export function removePracticeFavorite(questionId: number): Promise<void> {
  return http.delete(`/student/practice/favorites/${questionId}`)
}

export function getPracticeNote(questionId: number): Promise<PracticeNote> {
  return http.get(`/student/practice/notes/${questionId}`)
}

export function savePracticeNote(questionId: number, body: string): Promise<PracticeNote> {
  return http.put(`/student/practice/notes/${questionId}`, { body })
}

export function listPracticeSets(): Promise<PracticeSetSummary[]> {
  return http.get('/student/practice/sets')
}

export function createPracticeSet(payload: {
  title: string
  description?: string | null
  question_ids?: number[]
}): Promise<PracticeSetDetail> {
  return http.post('/student/practice/sets', payload)
}

export function getPracticeSet(setId: number): Promise<PracticeSetDetail> {
  return http.get(`/student/practice/sets/${setId}`)
}

export function updatePracticeSet(
  setId: number,
  payload: { title?: string; description?: string | null },
): Promise<PracticeSetDetail> {
  return http.patch(`/student/practice/sets/${setId}`, payload)
}

export function deletePracticeSet(setId: number): Promise<void> {
  return http.delete(`/student/practice/sets/${setId}`)
}

export function replacePracticeSetItems(
  setId: number,
  questionIds: number[],
): Promise<PracticeSetDetail> {
  return http.put(`/student/practice/sets/${setId}/items`, { question_ids: questionIds })
}

export function addQuestionToPracticeSet(
  setId: number,
  questionId: number,
): Promise<PracticeSetDetail> {
  return http.post(`/student/practice/sets/${setId}/items/${questionId}`)
}

export function removeQuestionFromPracticeSet(
  setId: number,
  questionId: number,
): Promise<PracticeSetDetail> {
  return http.delete(`/student/practice/sets/${setId}/items/${questionId}`)
}

export function startPracticeSet(setId: number): Promise<PracticeSetStartResult> {
  return http.post(`/student/practice/sets/${setId}/start`)
}

export function getPracticeProgressSummary(): Promise<PracticeProgressSummary> {
  return http.get('/student/practice/progress/summary')
}

export function getPracticeDaily(challengeDate?: string): Promise<PracticeDailyChallenge> {
  return http.get('/student/practice/daily', {
    params: challengeDate ? { challenge_date: challengeDate } : undefined,
  })
}

export function completePracticeDaily(challengeDate?: string): Promise<PracticeDailyChallenge> {
  return http.post('/student/practice/daily/complete', null, {
    params: challengeDate ? { challenge_date: challengeDate } : undefined,
  })
}

export function adminListPracticeSets(): Promise<PracticeSetSummary[]> {
  return http.get('/admin/practice/sets')
}

export function adminCreatePracticeSet(payload: {
  title: string
  description?: string | null
  visibility?: 'PRIVATE' | 'ORG'
  question_ids?: number[]
}): Promise<PracticeSetDetail> {
  return http.post('/admin/practice/sets', payload)
}

export function adminGetPracticeSet(setId: number): Promise<PracticeSetDetail> {
  return http.get(`/admin/practice/sets/${setId}`)
}

export function adminReplacePracticeSetItems(
  setId: number,
  questionIds: number[],
): Promise<PracticeSetDetail> {
  return http.put(`/admin/practice/sets/${setId}/items`, { question_ids: questionIds })
}

export function adminDeletePracticeSet(setId: number): Promise<void> {
  return http.delete(`/admin/practice/sets/${setId}`)
}

export function adminGetPracticeDaily(challengeDate?: string): Promise<PracticeDailyChallenge> {
  return http.get('/admin/practice/daily', {
    params: challengeDate ? { challenge_date: challengeDate } : undefined,
  })
}

export function adminPutPracticeDaily(payload: {
  challenge_date?: string
  question_id: number
}): Promise<PracticeDailyChallenge> {
  return http.put('/admin/practice/daily', payload)
}
