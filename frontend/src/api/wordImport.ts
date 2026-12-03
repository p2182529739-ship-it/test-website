/**
 * Word paper import API (unified DTO → bank or exam).
 */

import { http } from './http'

export type ParseStatus = 'recognized' | 'needs_review' | 'failed'
export type DuplicateStrategy = 'import_all' | 'skip_duplicates' | 'manual'
export type ImportMode = 'bank' | 'exam'

export interface ParsedProgramming {
  allowed_languages: string[]
  time_limit_ms: number
  memory_limit_kb: number
  test_cases: Array<{
    input_data: string
    expected_output: string
    is_public: boolean
    score: number
  }>
}

export interface ParsedQuestion {
  client_key: string
  source_number: string | null
  group_name: string | null
  question_code: string
  type: string
  title: string
  content: string
  difficulty: string
  answer: string | string[] | boolean | null
  explanation: string | null
  score: number
  tag_ids: number[]
  tag_hints: string[]
  programming: ParsedProgramming | null
  content_hash: string | null
  parse_status: ParseStatus
  warnings: string[]
  raw_text: string | null
  selected: boolean
  is_duplicate: boolean
  duplicate_of_id: number | null
  duplicate_of_code: string | null
  force_import: boolean
}

export interface ParsedPaperMeta {
  title: string | null
  description: string | null
  course: string | null
  duration_minutes: number | null
  total_score: number | null
}

export interface ParsedDocument {
  source_name: string
  source_format: string
  paper: ParsedPaperMeta
  questions: ParsedQuestion[]
  warnings: string[]
  unrecognized_blocks: string[]
  duplicate_count: number
  importable_count: number
}

export interface ImportLimits {
  max_upload_bytes: number
  allowed_extensions: string[]
  preferred_extensions: string[]
  notes: string[]
}

export interface BankCommitResult {
  total: number
  created: number
  skipped: number
  failed: number
  queued_for_review: number
  failures: Array<{
    source_number: string | null
    question_code: string | null
    title: string | null
    reason: string
  }>
}

export interface ExamCommitResult {
  exam_id: number
  exam_title: string
  total: number
  created_questions: number
  reused_questions: number
  linked: number
  skipped: number
  failed: number
  failures: BankCommitResult['failures']
}

export function getWordImportLimits(): Promise<ImportLimits> {
  return http.get('/import/word/limits')
}

/** Excel paper template (typed sheets + tag dropdowns), preferred for exam import. */
export function downloadWordImportTemplate(): Promise<Blob> {
  return http.get('/import/word/template', { responseType: 'blob' })
}

export const downloadPaperImportTemplate = downloadWordImportTemplate

export function previewWordImport(file: File): Promise<ParsedDocument> {
  const body = new FormData()
  body.append('file', file)
  return http.post('/import/word/preview', body, { timeout: 120000 })
}

export function commitWordBank(payload: {
  source_name?: string | null
  duplicate_strategy: DuplicateStrategy
  questions: ParsedQuestion[]
}): Promise<BankCommitResult> {
  return http.post('/import/word/commit-bank', payload, { timeout: 120000 })
}

export function commitWordExam(payload: {
  source_name?: string | null
  duplicate_strategy: DuplicateStrategy
  sync_to_bank: boolean
  paper: ParsedPaperMeta
  questions: ParsedQuestion[]
}): Promise<ExamCommitResult> {
  return http.post('/import/word/commit-exam', payload, { timeout: 120000 })
}
