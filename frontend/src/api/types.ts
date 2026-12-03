/**
 * Type definitions mirroring the backend Pydantic schemas.
 *
 * Naming convention:
 *   backend `XxxIn`   -> `XxxInput`
 *   backend `XxxOut`  -> `Xxx`
 *   backend `XxxPatch`-> `XxxPatch`
 *
 * This file is the single source of truth for backend contracts. Components
 * must never inline backend field types.
 */

/* ------------------------------------------------------------------ */
/* Enumerations                                                        */
/* ------------------------------------------------------------------ */

export type QuestionType =
  | 'SINGLE_CHOICE'
  | 'MULTIPLE_CHOICE'
  | 'TRUE_FALSE'
  | 'FILL_BLANK'
  | 'PROGRAMMING'
  | 'SHORT_ANSWER'

export interface QaRubric {
  title: string
  points: number
  description?: string | null
}

export type Difficulty = 'EASY' | 'MEDIUM' | 'HARD'

export type ExamStatus = 'DRAFT' | 'PUBLISHED'
export type ExamRuntimeStatus = 'DRAFT' | 'SCHEDULED' | 'ONGOING' | 'ENDED' | 'ARCHIVED'

export type AttemptStatus = 'IN_PROGRESS' | 'SUBMITTED' | 'TIMED_OUT'

export type UserRole = 'admin' | 'student'

/* ------------------------------------------------------------------ */
/* Auth                                                                */
/* ------------------------------------------------------------------ */

export interface User {
  id: number
  username: string
  email: string
  role: UserRole
  is_active: boolean
  org_id?: number
  is_supervisory?: boolean
  department_name?: string | null
}

/** Result of student self-registration (auto-approve returns is_active=true). */
export interface StudentRegisterResult extends User {
  signup_id: number
  status: string
}

export type FeedbackStatus = 'OPEN' | 'FIXING' | 'DONE'

export interface FeedbackTicket {
  id: number
  title: string
  content: string
  status: FeedbackStatus
  conversation_id?: number | null
  reply?: string | null
  replied_by?: number | null
  replied_by_username?: string | null
  replied_at?: string | null
  created_at: string
  updated_at: string
  user_id: number
  submitter_username: string
  submitter_role: UserRole | string
  submitter_real_name?: string | null
  submitter_phone?: string | null
  submitter_student_no?: string | null
  submitter_account?: string | null
}

export interface ChatContact {
  user_id: number
  username: string
  display_name: string
  role: string
  role_label: string
  class_id?: number | null
  class_name?: string | null
}

export interface ChatParticipant {
  user_id: number
  username: string
  display_name: string
  role: string
  role_label: string
}

export interface ChatConversation {
  id: number
  org_id: number
  kind: 'DIRECT' | 'FEEDBACK' | 'GROUP' | string
  subject?: string | null
  title: string
  created_by?: number | null
  created_at: string
  updated_at: string
  last_message_at?: string | null
  last_message_preview?: string | null
  unread_count: number
  pinned?: boolean
  muted?: boolean
  participants: ChatParticipant[]
}

export interface ChatMessage {
  id: number
  conversation_id: number
  sender_id: number
  sender_username: string
  sender_display_name: string
  sender_role: string
  body: string
  created_at: string
  mention_all?: boolean
  mention_user_ids?: number[]
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface RegisterInput {
  password: string
  real_name: string
  phone: string
  id_card: string
  class_id: number
}

export type StudentRegistrationStatus = 'PENDING' | 'APPROVED' | 'REJECTED'

export interface StudentRegistration {
  id: number
  user_id: number | null
  student_no?: string | null
  real_name: string
  phone: string
  id_card: string | null
  class_id: number
  class_name: string | null
  status: StudentRegistrationStatus
  reject_reason: string | null
  auto_approved?: boolean
  roster_joined?: boolean
  created_at: string
  roster_real_name: string | null
  roster_id_card: string | null
  roster_phone: string | null
  roster_class_name: string | null
  roster_school_name: string | null
  roster_major_name: string | null
  name_mismatch: boolean
  id_card_mismatch: boolean
  class_mismatch: boolean
}

export interface RosterStudent {
  id: number
  student_no?: string | null
  real_name: string
  id_card: string
  phone: string | null
  school_name: string | null
  major_name: string | null
  class_name: string
  external_ref: string | null
  claimed_user_id: number | null
  synced_at: string
}

export interface RosterPage {
  items: RosterStudent[]
  total: number
  page: number
  page_size: number
}

export interface RosterBatch {
  id: number
  filename: string
  total_rows: number
  success_rows: number
  failed_rows: number
  error_summary: string | null
  created_by: number
  created_at: string
}

export interface RosterImportResult {
  batch_id: number
  total_rows: number
  success_rows: number
  failed_rows: number
  classes_created: number
  error_summary: string | null
}

export interface PublicClassOption {
  id: number
  name: string
}

export interface StudentProfile {
  user_id: number
  student_no?: string | null
  id_card?: string | null
  real_name: string
  phone: string
  class_id: number | null
  class_name: string | null
  pending_class_change: ClassChangeRequest | null
}

export interface ClassChangeRequest {
  id: number
  user_id: number
  student_no?: string | null
  real_name?: string | null
  from_class_id: number | null
  from_class_name: string | null
  to_class_id: number
  to_class_name: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  reject_reason?: string | null
  created_at: string
  reviewed_at?: string | null
}

export interface AdminRegisterInput {
  account: string
  password: string
  real_name: string
  phone: string
  id_card: string
  department_id: number
}

export type AdminRegistrationStatus = 'PENDING' | 'APPROVED' | 'REJECTED'

export interface Department {
  id: number
  code: string
  name: string
  is_supervisory: boolean
  is_system: boolean
  is_active: boolean
  sort_order: number
}

export interface DepartmentInput {
  code: string
  name: string
  sort_order?: number
  is_active?: boolean
}

export interface DepartmentUpdateInput {
  name?: string
  sort_order?: number
  is_active?: boolean
}

export interface AdminProfile {
  id: number
  account: string
  real_name: string
  phone: string
  id_card: string
  department_id: number
  department_name: string
  department_is_supervisory?: boolean
  user_id: number
  status: AdminRegistrationStatus
  is_active?: boolean
  reject_reason?: string | null
  reviewed_at?: string | null
  created_at?: string | null
}

export interface AdminCreateInput {
  account: string
  password: string
  real_name: string
  phone: string
  id_card: string
  department_id: number
}

export interface LoginInput {
  username: string
  password: string
}

/* ------------------------------------------------------------------ */
/* Tags                                                                */
/* ------------------------------------------------------------------ */

export interface Tag {
  id: number
  name: string
  category: string | null
  parent_id: number | null
  full_path: string | null
  depth: number
  sort_order: number
  is_active: boolean
}

export interface TagInput {
  name: string
  category: string | null
  parent_id?: number | null
  sort_order?: number
  is_active?: boolean
}

/* ------------------------------------------------------------------ */
/* Learning stages                                                     */
/* ------------------------------------------------------------------ */

export interface LearningStage {
  id: number
  name: string
  parent_id: number | null
  full_path: string | null
  depth: number
  sort_order: number
  is_active: boolean
}

export interface LearningStageInput {
  name: string
  parent_id?: number | null
  sort_order?: number
  is_active?: boolean
}

export interface ExamCategory {
  id: number
  name: string
  parent_id: number | null
  full_path: string | null
  depth: number
  sort_order: number
  is_active: boolean
}

export interface ExamCategoryInput {
  name: string
  parent_id?: number | null
  sort_order?: number
  is_active?: boolean
}

/* ------------------------------------------------------------------ */
/* Questions                                                           */
/* ------------------------------------------------------------------ */

/** Structured option derived by the backend (see BACKEND_REMEDIATION_PLAN B1). */
export interface QuestionOption {
  key: string
  text: string
}

/** Options parsed on the frontend as a fallback for legacy records. */
export interface ParsedContent {
  stem: string
  options: QuestionOption[]
}

export interface TestCase {
  id: number
  input_data: string
  expected_output: string
  is_public: boolean
  score: number
}

export interface TestCaseInput {
  input_data: string
  expected_output: string
  is_public: boolean
  score: number
}

export interface ProgrammingConfig {
  id: number
  allowed_languages: string[]
  time_limit_ms: number
  memory_limit_kb: number
  test_cases: TestCase[]
}

export interface ProgrammingInput {
  allowed_languages: string[]
  time_limit_ms: number
  memory_limit_kb: number
  test_cases: TestCaseInput[]
}

/**
 * Answer payloads are type-specific. Keep this deliberately loose because the
 * backend stores `answer` in a JSON column with per-type shapes.
 *
 * Programming answers use an object shape (`{ language, code }`) because the
 * code has to be submitted together with the selected language.
 */
export type AnswerValue = string | string[] | boolean | number | null | ProgrammingAnswer

/** Code submitted for a programming question. */
export interface ProgrammingAnswer {
  language: string
  code: string
}

/** Sanitized Judge0 result shown to students. */
export interface JudgeCaseResult {
  index: number
  is_public?: boolean
  passed?: boolean
  status?: string
  time?: string | number | null
  memory?: number | null
  score?: number
  stdout_preview?: string | null
  /** Present only for public sample cases. */
  expected_output?: string | null
}

export interface AttemptBehaviorEvent {
  id: number
  attempt_id: number
  user_id: number
  exam_id: number
  event_type: string
  payload?: Record<string, unknown> | null
  created_at: string
}

export interface JudgeDetail {
  engine?: string
  status?: 'DONE' | 'SKIPPED' | 'ERROR' | string
  message?: string | null
  language?: string | null
  passed?: number
  total?: number
  cases?: JudgeCaseResult[]
}

export interface QuestionBase {
  id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  options: QuestionOption[]
  difficulty: Difficulty
  created_at: string
  tags: Tag[]
  stages?: LearningStage[]
  categories?: ExamCategory[]
  programming: ProgrammingConfig | null
}

/** Shape returned to students: no answer, no explanation. */
export interface QuestionPublic extends QuestionBase {}

/** Shape returned to admins: includes the solution. */
export interface QuestionAdmin extends QuestionBase {
  answer: AnswerValue
  explanation: string | null
  created_by: number
  qa_rubrics?: QaRubric[] | null
}

/** `GET /api/questions` returns a union depending on the caller role. */
export type Question = QuestionPublic | QuestionAdmin

export interface QuestionInput {
  question_code: string
  type: QuestionType
  title: string
  content: string
  difficulty: Difficulty
  answer: AnswerValue
  explanation: string | null
  tag_ids: number[]
  stage_ids?: number[]
  category_ids?: number[]
  programming: ProgrammingInput | null
  qa_rubrics?: QaRubric[] | null
}

/**
 * Partial update payload. Only the provided keys are sent, so the backend
 * keeps every omitted field unchanged.
 */
export interface QuestionPatch {
  question_code?: string
  type?: QuestionType
  title?: string
  content?: string
  difficulty?: Difficulty
  answer?: AnswerValue
  explanation?: string | null
  tag_ids?: number[]
  stage_ids?: number[]
  category_ids?: number[]
  programming?: ProgrammingInput | null
  qa_rubrics?: QaRubric[] | null
}

export interface QuestionQuery {
  page?: number
  page_size?: number
  type?: QuestionType | ''
  difficulty?: Difficulty | ''
  tag_id?: number | null
  /** Multiple tags for combined filtering. */
  tag_ids?: number[]
  /** `any` matches questions with at least one tag, `all` requires every tag. */
  tag_match?: 'any' | 'all'
  stage_id?: number | null
  stage_ids?: number[]
  category_id?: number | null
  category_ids?: number[]
  keyword?: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

/* ------------------------------------------------------------------ */
/* Exams                                                               */
/* ------------------------------------------------------------------ */

export type ArchiveStatus = 'ACTIVE' | 'ARCHIVED'

export interface ExamCategoryBrief {
  id: number
  name: string
  full_path?: string | null
}

export interface Exam {
  id: number
  title: string
  description: string | null
  duration_minutes: number
  status: ExamStatus
  org_id: number
  starts_at: string | null
  ends_at: string | null
  archived_at?: string | null
  archive_status?: ArchiveStatus
  student_paper_visible?: boolean
  scores_published?: boolean
  /** Null/undefined = count only; >0 force-submit at this focus-leave count. */
  focus_leave_limit?: number | null
  runtime_status?: ExamRuntimeStatus
  source_exam_id?: number | null
  root_exam_id?: number | null
  lineage_count?: number
  sitting_count?: number
  creation_mode?: 'ORIGINAL' | 'CLONE' | 'SITTING'
  sitting_label?: string | null
  assignee_kind?: 'OPEN' | 'CLASS' | 'MEMBERS' | 'MIXED'
  category_ids?: number[]
  categories?: ExamCategoryBrief[]
  class_names?: string[]
  created_by: number
  created_at: string
}

export interface ExamSittingInput {
  starts_at?: string | null
  ends_at?: string | null
  class_ids?: number[]
  user_ids?: number[]
}

export interface ExamPage {
  items: Exam[]
  total: number
  page: number
  page_size: number
}

export interface ExamInput {
  title: string
  description: string | null
  duration_minutes: number
  starts_at?: string | null
  ends_at?: string | null
  scores_published?: boolean
  focus_leave_limit?: number | null
  category_ids?: number[]
}

export interface ExamPatch {
  title?: string
  description?: string | null
  duration_minutes?: number
  starts_at?: string | null
  ends_at?: string | null
  scores_published?: boolean
  focus_leave_limit?: number | null
  category_ids?: number[]
}

export interface ExamAssignee {
  id: number
  exam_id: number
  user_id: number | null
  class_id: number | null
  username: string | null
  class_name: string | null
}

export interface ExamAssigneeInput {
  user_ids: number[]
  class_ids: number[]
}

export interface ExamParticipant {
  user_id: number
  username: string
  class_id: number | null
  class_name: string | null
}

export interface ExamAccessChannel {
  id: number
  exam_id: number
  class_id: number | null
  name: string
  exam_code: string
  token_hint: string
  is_active: boolean
  entry_path: string | null
  entry_token: string | null
}

export interface ExamEntry {
  exam_id: number
  title: string
  description: string | null
  duration_minutes: number
  starts_at: string | null
  ends_at: string | null
  channel_id: number
  channel_name: string
  exam_code: string
  class_id: number | null
}

export interface ClassStaffMember {
  user_id: number
  account: string
  real_name: string
  role: 'ACADEMIC' | 'INSTRUCTOR' | string
  department_name?: string | null
}

export interface ClassStaffOption {
  user_id: number
  account: string
  real_name: string
  department_code: string
  department_name: string
}

export interface ClassRoom {
  id: number
  org_id: number
  name: string
  created_by: number
  created_at: string
  member_count: number
  academic_staff?: ClassStaffMember[]
  instructor_staff?: ClassStaffMember[]
  /** @deprecated school/major live on students */
  school_name?: string | null
  /** @deprecated school/major live on students */
  major_name?: string | null
}

export interface OrgStudent {
  id: number
  username: string
  email: string
  role: UserRole
  org_id: number
  is_active: boolean
  real_name?: string | null
  phone?: string | null
  id_card?: string | null
  student_no?: string | null
  class_id?: number | null
  class_name?: string | null
  school_name?: string | null
  major_name?: string | null
}

export interface ExamQuery {
  page?: number
  page_size?: number
  status?: ExamStatus | ''
  runtime_status?: ExamRuntimeStatus | ''
  keyword?: string
  category_id?: number
  root_exam_id?: number
  class_id?: number
  group_by?: 'root'
}

export interface ExamQuestionItem {
  id: number
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  options: QuestionOption[]
  difficulty: Difficulty
  position: number
  score: number
  programming: ProgrammingConfig | null
}

export interface ExamQuestionList {
  exam_id: number
  items: ExamQuestionItem[]
  total_questions: number
  total_score: number
}

export interface ExamQuestionInput {
  question_id: number
  position: number
  score: number
}

export interface ExamQuestionPatch {
  position?: number
  score?: number
}

export interface PublishResult {
  exam_id: number
  title: string
  status: ExamStatus
  question_count: number
  participant_count?: number
  starts_at?: string | null
  ends_at?: string | null
  access_channels?: ExamAccessChannel[]
}

/* ------------------------------------------------------------------ */
/* Paper generation                                                    */
/* ------------------------------------------------------------------ */

export interface DifficultyRatio {
  easy: number
  medium: number
  hard: number
}

export interface GenerationRule {
  type: QuestionType
  difficulty?: Difficulty | '' | null
  count: number
  score: number
  difficulty_ratio?: DifficultyRatio | null
}

export interface GeneratePaperInput {
  rules?: GenerationRule[]
  tag_ids?: number[]
  tag_match?: 'any' | 'all'
  stage_ids?: number[]
  category_ids?: number[]
  seed?: number
  template_id?: number
  preview?: boolean
  difficulty_ratio?: DifficultyRatio | null
}

export interface GeneratePaperItem {
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  difficulty: Difficulty
  score: number
}

export interface GeneratePaperResult {
  exam_id: number
  seed: number
  preview: boolean
  generated_count: number
  question_ids: number[]
  items: GeneratePaperItem[]
  total_score: number
  expanded_rules?: GenerationRule[]
  template_id?: number | null
}

export interface PaperTemplate {
  id: number
  name: string
  description: string | null
  rules: GenerationRule[]
  tag_ids: number[]
  tag_match: 'any' | 'all'
  difficulty_ratio: DifficultyRatio | null
  is_default: boolean
  created_by: number
  created_at: string
  updated_at: string
}

export interface PaperTemplateInput {
  name: string
  description?: string | null
  rules: GenerationRule[]
  tag_ids?: number[]
  tag_match?: 'any' | 'all'
  difficulty_ratio?: DifficultyRatio | null
  is_default?: boolean
}

export interface PaperGenerationRecord {
  id: number
  exam_id: number
  created_by: number
  seed: number
  rules: GenerationRule[]
  tag_ids: number[]
  tag_match: 'any' | 'all'
  generated_question_ids: number[]
  template_id: number | null
  preview_only: boolean
  created_at: string
  generated_count: number
}

/* ------------------------------------------------------------------ */
/* Attempts                                                            */
/* ------------------------------------------------------------------ */

export interface Attempt {
  id: number
  exam_id: number
  status: AttemptStatus
  started_at: string
  submitted_at: string | null
  total_score: number | null
  max_score: number
  /** Authoritative server clock at response time; used for countdown offset. */
  server_now: string
  focus_leave_count?: number
  last_focus_left_at?: string | null
}

export interface AttemptAnswer {
  exam_question_id: number
  answer: AnswerValue
  earned_score: number | null
  is_correct: boolean | null
  judge_detail?: JudgeDetail | null
}

export interface ExamProgrammingJudgeResult {
  exam_question_id: number
  kind: 'RUN' | 'SUBMIT' | string
  is_correct: boolean | null
  earned_score?: number | null
  judge_detail?: JudgeDetail | null
}

export interface ExamBroadcast {
  id: number
  exam_id: number
  body: string
  created_at: string
  created_by?: number | null
}

export interface AttemptDetail {
  attempt: Attempt
  answers: AttemptAnswer[]
}

/** Compact attempt row for history lists (student + admin). */
export interface AttemptSummary {
  id: number
  exam_id: number
  user_id: number
  username: string | null
  status: AttemptStatus
  started_at: string
  submitted_at: string | null
  total_score: number | null
  max_score: number | null
  scores_published?: boolean
  scores_pending?: boolean
  focus_leave_count?: number
}

export interface MyAttemptPage {
  items: AttemptSummary[]
  total: number
  page: number
  page_size: number
}

export interface ExamAttemptAdminPage {
  exam_id: number
  items: AttemptSummary[]
  total: number
  page: number
  page_size: number
}

export interface AnswerInput {
  exam_question_id: number
  answer: AnswerValue
}

export interface ResultAnswer {
  exam_question_id: number
  position: number
  title: string
  type: QuestionType
  answer: AnswerValue
  earned_score: number | null
  is_correct: boolean | null
  grader_comment?: string | null
  judge_detail?: JudgeDetail | null
  needs_manual_grading?: boolean
}

export interface ShortAnswerScoreSuggestion {
  suggested_score: number
  similarity: number
  method: 'rubrics' | 'reference' | 'empty' | string
  rubric_hits: Array<{
    title: string
    points: number
    awarded: number
    similarity: number
  }>
  summary: string
}

export interface PendingGradeItem {
  exam_question_id: number
  position: number
  score: number
  type: QuestionType
  title: string
  reference_answer: AnswerValue
  qa_rubrics: QaRubric[] | null
  attempt_id: number
  user_id: number
  username: string | null
  student_answer: AnswerValue
  earned_score: number | null
  grader_comment: string | null
  /** SHORT_ANSWER only: keyword/similarity helper score for manual grading. */
  score_suggestion?: ShortAnswerScoreSuggestion | null
}

export type ScoringStatus = 'PENDING_GRADE' | 'GRADED' | 'PUBLISHED' | 'ABSENT'

export interface StudentGradeItem {
  id: number
  user_id: number
  exam_id: number
  attempt_id: number | null
  exam_title: string
  class_id: number | null
  class_name: string | null
  school_name: string | null
  major_name: string | null
  student_no: string
  student_name: string
  attempt_status: AttemptStatus | 'ABSENT'
  submitted_at: string | null
  total_score: number | null
  max_score: number
  scoring_status: ScoringStatus
  objective_score: number | null
  subjective_score: number | null
  pending_manual_count: number
  remark: string | null
}

export interface GradeFilterMeta {
  schools: string[]
  majors: string[]
  classes: Array<{
    id: number
    name: string
    school_name: string | null
    major_name: string | null
  }>
  exams: Array<{ id: number; title: string }>
}

export interface StudentGradePage {
  items: StudentGradeItem[]
  total: number
  page: number
  page_size: number
}

export interface ExamScoreItem {
  id: number
  user_id: number
  attempt_id: number | null
  /** Legacy/optional; projection may store id_card here when 学号 empty. */
  student_no: string
  /** Primary business identity. */
  id_card?: string | null
  student_name: string
  class_id: number | null
  class_name: string | null
  school_name: string | null
  major_name: string | null
  attempt_status: AttemptStatus | 'ABSENT'
  submitted_at: string | null
  total_score: number | null
  max_score: number
  scoring_status: ScoringStatus
  pending_manual_count: number
  remark: string | null
}

export interface ExamScorePage {
  items: ExamScoreItem[]
  total: number
  page: number
  page_size: number
}

export interface GradePaperQuestion {
  exam_question_id: number
  position: number
  type: QuestionType
  title: string
  content: string
  score: number
  reference_answer: AnswerValue
  explanation: string | null
  student_answer: AnswerValue
  earned_score: number | null
  is_correct: boolean | null
  grader_comment: string | null
  needs_manual_grading: boolean
}

export interface StudentGradeDetail {
  grade: StudentGradeItem
  exam_id: number
  exam_title: string
  starts_at: string | null
  ends_at: string | null
  duration_minutes: number
  scores_published: boolean
  questions: GradePaperQuestion[]
}

export interface ScoreExportJob {
  id: number
  exam_id: number
  format: 'xlsx' | 'csv'
  status: string
  file_name: string
  row_count: number
  created_at: string
  download_url: string
}

export interface ExamResult {
  attempt_id: number
  exam_id: number
  status: AttemptStatus
  total_score: number | null
  max_score: number | null
  submitted_at: string | null
  answers: ResultAnswer[]
  paper_visible?: boolean
  archive_status?: ArchiveStatus
  scores_published?: boolean
  scores_pending?: boolean
}

/* ------------------------------------------------------------------ */
/* Practice (P3)                                                       */
/* ------------------------------------------------------------------ */

export type PracticeFeedbackMode = 'IMMEDIATE' | 'END'
export type PracticeStatus = 'IN_PROGRESS' | 'FINISHED'

export interface PracticeModule {
  id: number
  name: string
  full_path: string | null
  parent_id: number | null
  depth: number
  sort_order: number
  question_count: number
  children: PracticeModule[]
}

export type PracticeSolveStatus = 'UNSEEN' | 'ATTEMPTED' | 'SOLVED' | 'MASTERED'

export interface PracticePreview {
  available_count: number
  tag_id: number | null
  tag_path: string | null
  stage_id?: number | null
  category_id?: number | null
  question_type: QuestionType | null
  difficulty: Difficulty | null
  from_wrong_book: boolean
  objective_only?: boolean
}

export interface PracticeSessionCreateInput {
  tag_id?: number | null
  stage_id?: number | null
  category_id?: number | null
  question_type?: QuestionType | null
  difficulty?: Difficulty | null
  count: number
  feedback_mode: PracticeFeedbackMode
  from_wrong_book?: boolean
  objective_only?: boolean
  time_limit_seconds?: number | null
}

export interface PracticeQuestion {
  position: number
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  options: QuestionOption[]
  difficulty: Difficulty
  is_submitted: boolean
  answer: AnswerValue
  is_correct: boolean | null
  correct_answer: AnswerValue
  explanation: string | null
  programming: ProgrammingConfig | null
  judge_detail?: JudgeDetail | null
}

export interface PracticeSessionSummary {
  id: number
  status: PracticeStatus
  feedback_mode: PracticeFeedbackMode
  tag_id: number | null
  tag_path: string | null
  stage_id?: number | null
  category_id?: number | null
  from_wrong_book?: boolean
  time_limit_seconds?: number | null
  source_exam_id?: number | null
  question_type: QuestionType | null
  difficulty: Difficulty | null
  requested_count: number
  actual_count: number
  correct_count: number
  wrong_count: number
  unanswered_count: number
  accuracy: number | null
  started_at: string
  finished_at: string | null
  duration_seconds: number | null
}

export interface PracticeSessionDetail extends PracticeSessionSummary {
  questions: PracticeQuestion[]
  draft_answers?: Record<string, unknown> | null
}

export type PaperPracticeMode = 'BRUSH' | 'MOCK'

export interface PracticeExamPaperSummary {
  exam_id: number
  title: string
  duration_minutes: number
  question_count: number
  practiceable_count: number
  finished_at: string | null
  attempt_status: 'SUBMITTED' | 'TIMED_OUT'
}

export interface PracticeExamPaperQuestion {
  position: number
  question_id: number | null
  question_code: string | null
  type: QuestionType | null
  title: string | null
  difficulty: Difficulty | null
  practiceable: boolean
  skip_reason: string | null
}

export interface PracticeExamPaperDetail {
  exam_id: number
  title: string
  duration_minutes: number
  finished_at: string | null
  attempt_status: 'SUBMITTED' | 'TIMED_OUT'
  questions: PracticeExamPaperQuestion[]
  practiceable_count: number
  skipped_count: number
}

export interface PracticeExamPaperStartInput {
  mode: PaperPracticeMode
  time_limit_seconds?: number | null
  use_exam_duration?: boolean
}

export interface PracticeExamPaperStartResult extends PracticeSessionDetail {
  skipped_unavailable_count: number
}

export interface PracticeBankQuestion {
  id: number
  question_code: string
  type: QuestionType
  title: string
  difficulty: Difficulty
  status: PracticeSolveStatus
}

export interface PracticeBankPage {
  total: number
  page: number
  page_size: number
  items: PracticeBankQuestion[]
}

export interface PracticeSoloQuestion {
  id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  options: QuestionOption[]
  difficulty: Difficulty
  status: PracticeSolveStatus
  programming: ProgrammingConfig | null
}

export interface PracticeSoloSubmitResult {
  question_id: number
  kind: 'RUN' | 'SUBMIT'
  is_correct: boolean | null
  answer: AnswerValue
  correct_answer?: AnswerValue
  explanation?: string | null
  judge_detail?: JudgeDetail | null
  status: PracticeSolveStatus
  revealed: boolean
}

export interface PracticeSubmissionRecord {
  id: number
  question_id: number
  kind: 'RUN' | 'SUBMIT'
  language?: string | null
  is_correct: boolean | null
  judge_detail?: JudgeDetail | null
  created_at: string
}

export type PracticeSetVisibility = 'PRIVATE' | 'ORG'

export interface PracticeFavoriteItem {
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  difficulty: Difficulty
  status: PracticeSolveStatus
  created_at: string
}

export interface PracticeNote {
  question_id: number
  body: string
  updated_at: string
}

export interface PracticeSetItem {
  question_id: number
  position: number
  question_code: string
  type: QuestionType
  title: string
  difficulty: Difficulty
  status: PracticeSolveStatus
}

export interface PracticeSetSummary {
  id: number
  title: string
  description: string | null
  visibility: PracticeSetVisibility
  created_by_role: string
  owner_user_id: number
  item_count: number
  solved_count: number
  created_at: string
  updated_at: string
  is_owner: boolean
}

export interface PracticeSetDetail extends PracticeSetSummary {
  items: PracticeSetItem[]
}

export interface PracticeSetStartResult {
  set_id: number
  next_question_id: number | null
  solved_count: number
  item_count: number
  done: boolean
}

export interface PracticeHeatDay {
  date: string
  count: number
}

export interface PracticeTagAccuracy {
  tag_id: number
  tag_name: string
  attempt_count: number
  correct_count: number
  accuracy: number | null
}

export interface PracticeProgressSummary {
  solved_count: number
  attempted_count: number
  favorite_count: number
  wrong_active_count: number
  streak_days: number
  heat: PracticeHeatDay[]
  tag_accuracy: PracticeTagAccuracy[]
}

export interface PracticeDailyChallenge {
  challenge_date: string
  question_id: number | null
  question_code: string | null
  title: string | null
  type: QuestionType | null
  difficulty: Difficulty | null
  status: PracticeSolveStatus
  completed: boolean
}

export interface PracticeAnswerResult {
  position: number
  is_submitted: boolean
  is_correct: boolean | null
  answer: AnswerValue
  correct_answer: AnswerValue
  explanation: string | null
  judge_detail?: JudgeDetail | null
  revealed: boolean
}

export interface PracticeHistoryPage {
  total: number
  page: number
  page_size: number
  items: PracticeSessionSummary[]
}

export interface WrongQuestion {
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  difficulty: Difficulty
  wrong_count: number
  last_wrong_at: string
  last_session_id?: number | null
  last_my_answer: AnswerValue
  correct_answer: AnswerValue
  explanation: string | null
  content: string
  options: QuestionOption[]
}

export interface WrongQuestionPage {
  total: number
  page: number
  page_size: number
  items: WrongQuestion[]
}

/* ------------------------------------------------------------------ */
/* Homework                                                            */
/* ------------------------------------------------------------------ */

export type HomeworkStatus = 'DRAFT' | 'PUBLISHED' | 'CLOSED'

export interface HomeworkSummary {
  id: number
  org_id: number
  title: string
  description: string | null
  starts_at: string | null
  due_at: string | null
  allow_late: boolean
  max_submissions: number
  status: HomeworkStatus
  created_by: number
  created_at: string
  updated_at: string
  question_count: number
  class_ids: number[]
  class_names: string[]
}

export interface HomeworkQuestionItem {
  id: number
  question_id: number
  position: number
  score: number
  question_code?: string | null
  type?: QuestionType | string | null
  title?: string | null
  content?: string | null
  difficulty?: Difficulty | string | null
  programming?: ProgrammingConfig | null
  options?: QuestionOption[] | null
}

export interface HomeworkDetail extends HomeworkSummary {
  questions: HomeworkQuestionItem[]
}

export interface HomeworkPage {
  items: HomeworkSummary[]
  total: number
  page: number
  page_size: number
}

export interface HomeworkInput {
  title: string
  description?: string | null
  starts_at?: string | null
  due_at?: string | null
  allow_late?: boolean
  max_submissions?: number
}

export interface HomeworkPatch {
  title?: string
  description?: string | null
  starts_at?: string | null
  due_at?: string | null
  allow_late?: boolean
  max_submissions?: number
}

export interface HomeworkQuestionInput {
  question_id: number
  position: number
  score: number
}

export interface HomeworkJudgeResult {
  homework_question_id: number
  kind: 'RUN' | 'SUBMIT' | string
  is_correct: boolean | null
  earned_score?: number | null
  attempt_no?: number | null
  submissions_used?: number | null
  max_submissions?: number | null
  judge_detail?: JudgeDetail | null
}

export interface HomeworkScoreRow {
  user_id: number
  username: string | null
  homework_question_id: number
  question_title: string | null
  attempt_no: number
  is_correct: boolean | null
  earned_score: number | null
  created_at: string
}

export interface StudentHomeworkSummary {
  id: number
  title: string
  description: string | null
  starts_at: string | null
  due_at: string | null
  allow_late: boolean
  max_submissions: number
  status: HomeworkStatus
  question_count: number
  submitted_count: number
  earned_total: number | null
  max_total: number | null
}

export interface HomeworkSubmissionRecord {
  id: number
  kind: 'RUN' | 'SUBMIT' | string
  attempt_no: number
  is_correct: boolean | null
  earned_score: number | null
  judge_detail?: JudgeDetail | null
  created_at: string
}

/* ------------------------------------------------------------------ */
/* Type guards                                                         */
/* ------------------------------------------------------------------ */

/** Narrows a question to the admin shape (i.e. the solution is visible). */
export function isAdminQuestion(question: Question): question is QuestionAdmin {
  return 'answer' in question && 'explanation' in question
}

/** Narrows a question to the student shape (no solution leaked). */
export function isPublicQuestion(question: Question): question is QuestionPublic {
  return !('answer' in question)
}
