/**
 * Route meta typings and route path constants.
 */

import type { UserRole } from '@/api/types'

declare module 'vue-router' {
  interface RouteMeta {
    /** The route can be visited without being logged in. */
    public?: boolean
    /** The route requires an authenticated session. */
    requiresAuth?: boolean
    /** Roles allowed to access the route. */
    roles?: UserRole[]
    /** Route limited to supervisory (主管部门) admins. */
    requiresSupervisory?: boolean
    /** Document title suffix. */
    title?: string
    /** The route renders without the main layout (login/register). */
    blank?: boolean
    /**
     * When false, Escape will not navigate back (e.g. exam / practice runners).
     * Defaults to enabled.
     */
    escBack?: boolean
  }
}

export const RoutePaths = {
  login: '/login',
  register: '/register',
  registerAdmin: '/register/admin',
  home: '/',

  questions: '/questions',
  questionDetail: (id: number | string) => `/questions/${id}`,
  practice: '/practice',
  practiceBank: '/practice/questions',
  practiceQuestion: (id: number | string) => `/practice/questions/${id}`,
  practiceSession: (id: number | string) => `/practice/sessions/${id}`,
  practiceResult: (id: number | string) => `/practice/sessions/${id}/result`,
  practiceHistory: '/practice/history',
  practiceWrong: '/practice/wrong',
  practiceSets: '/practice/sets',
  practiceSet: (id: number | string) => `/practice/sets/${id}`,
  practiceExamPapers: '/practice/exam-papers',
  practiceExamPaper: (id: number | string) => `/practice/exam-papers/${id}`,
  practiceProgress: '/practice/progress',
  adminPracticeSets: '/admin/practice/sets',
  exams: '/exams',
  examDetail: (id: number | string) => `/exams/${id}`,
  examEntry: '/exam/entry',
  examEntryToken: (token: string) => `/exam/entry/${token}`,
  myAttempts: '/my-attempts',
  profile: '/profile',
  feedback: '/feedback',
  messages: '/messages',
  attempt: (id: number | string) => `/attempts/${id}`,
  attemptResult: (id: number | string) => `/attempts/${id}/result`,

  adminDashboard: '/admin',
  adminQuestions: '/admin/questions',
  adminQuestionImportConfirm: '/admin/questions/import/confirm',
  adminQuestionImportReviews: '/admin/questions/import/reviews',
  adminQuestionImportBatches: '/admin/questions/import/batches',
  adminWordImportBank: '/admin/import/word?mode=bank',
  adminWordImportExam: '/admin/import/word?mode=exam',
  adminQuestionCreate: '/admin/questions/new',
  adminQuestionEdit: (id: number | string) => `/admin/questions/${id}/edit`,
  adminTags: '/admin/tags',
  adminStages: '/admin/stages',
  adminCategories: '/admin/categories',
  adminPaperTemplates: '/admin/paper-templates',
  adminClasses: '/admin/classes',
  learningMaterials: '/learning-materials',
  adminStudents: '/admin/students',
  adminRoster: '/admin/roster',
  adminStudentRegistrations: '/admin/student-registrations',
  adminGrades: '/admin/grades',
  adminLearningMaterials: '/admin/learning-materials',
  adminStudentGrades: (userId: number | string) => `/admin/students/${userId}/grades`,
  adminStudentGradePaper: (userId: number | string, attemptId: number | string) =>
    `/admin/students/${userId}/grades/${attemptId}`,
  adminClassChanges: '/admin/class-changes',
  adminFeedback: '/admin/feedback',
  adminRegistrations: '/admin/admin-registrations',
  adminAccounts: '/admin/admins',
  adminDepartments: '/admin/departments',
  adminExams: '/admin/exams',
  adminExamCreate: '/admin/exams/new',
  adminExamEdit: (id: number | string) => `/admin/exams/${id}/edit`,
  adminExamAttempts: (id: number | string) => `/admin/exams/${id}/attempts`,
  adminExamScores: (id: number | string) => `/admin/exams/${id}/scores`,
  adminExamGrading: (id: number | string) => `/admin/exams/${id}/grading`,
  adminHomeworks: '/admin/homeworks',
  adminHomeworkEdit: (id: number | string) => `/admin/homeworks/${id}`,
  homeworks: '/homeworks',
  homeworkDetail: (id: number | string) => `/homeworks/${id}`,
  adminGradingQueue: '/admin/grading',
  adminRecycleBin: '/admin/recycle-bin',
  adminAnnouncements: '/admin/announcements',
  adminAnalytics: '/admin/analytics',
  adminSystem: '/admin/system',

  forbidden: '/403',
} as const
