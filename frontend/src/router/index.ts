/**
 * Application router.
 */

import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

import { authGuard, titleGuard } from './guards'
import { RoutePaths } from './routes'

const routes: RouteRecordRaw[] = [
  {
    path: RoutePaths.login,
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { public: true, blank: true, title: '登录' },
  },
  {
    path: RoutePaths.register,
    name: 'register',
    component: () => import('@/views/auth/RegisterView.vue'),
    meta: { public: true, blank: true, title: '学生注册' },
  },
  {
    path: RoutePaths.registerAdmin,
    name: 'register-admin',
    component: () => import('@/views/auth/AdminRegisterView.vue'),
    meta: { public: true, blank: true, title: '管理员注册' },
  },

  {
    path: RoutePaths.home,
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'home',
        component: () => import('@/views/student/HomeView.vue'),
        meta: { requiresAuth: true, title: '首页' },
      },
      {
        path: 'learning-materials',
        name: 'learning-materials',
        component: () => import('@/views/student/LearningMaterialsView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '学习资料' },
      },
      {
        path: 'questions',
        name: 'question-bank',
        component: () => import('@/views/student/QuestionBankView.vue'),
        meta: { requiresAuth: true, title: '题库' },
      },
      {
        path: 'questions/:id',
        name: 'question-detail',
        component: () => import('@/views/student/QuestionDetailView.vue'),
        meta: { requiresAuth: true, title: '题目详情' },
      },
      {
        path: 'practice',
        name: 'practice-center',
        component: () => import('@/views/student/PracticeCenterView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '刷题中心' },
      },
      {
        path: 'practice/questions',
        name: 'practice-bank',
        component: () => import('@/views/student/PracticeBankView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '题库练习' },
      },
      {
        path: 'practice/questions/:id',
        name: 'practice-solo',
        component: () => import('@/views/student/PracticeSoloView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '单题练习', escBack: false },
      },
      {
        path: 'practice/history',
        name: 'practice-history',
        component: () => import('@/views/student/PracticeHistoryView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '练习记录' },
      },
      {
        path: 'practice/wrong',
        name: 'practice-wrong',
        component: () => import('@/views/student/WrongQuestionView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '错题集' },
      },
      {
        path: 'practice/sets',
        name: 'practice-sets',
        component: () => import('@/views/student/PracticeSetsView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '题单' },
      },
      {
        path: 'practice/exam-papers',
        name: 'practice-exam-papers',
        component: () => import('@/views/student/PracticeExamPapersView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '试卷练习' },
      },
      {
        path: 'practice/exam-papers/:examId',
        name: 'practice-exam-paper',
        component: () => import('@/views/student/PracticeExamPaperDetailView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '试卷练习' },
      },
      {
        path: 'practice/sets/:id',
        name: 'practice-set-detail',
        component: () => import('@/views/student/PracticeSetDetailView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '题单详情' },
      },
      {
        path: 'practice/progress',
        name: 'practice-progress',
        component: () => import('@/views/student/PracticeProgressView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '我的进展' },
      },
      {
        path: 'practice/sessions/:id',
        name: 'practice-runner',
        component: () => import('@/views/student/PracticeRunnerView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '练习作答', escBack: false },
      },
      {
        path: 'practice/sessions/:id/result',
        name: 'practice-result',
        component: () => import('@/views/student/PracticeResultView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '练习结果' },
      },
      {
        path: 'exams',
        name: 'exam-list',
        component: () => import('@/views/student/ExamListView.vue'),
        meta: { requiresAuth: true, title: '考试列表' },
      },
      {
        path: 'exam/entry',
        name: 'exam-entry-code',
        component: () => import('@/views/student/ExamEntryView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '输入考试码' },
      },
      {
        path: 'exam/entry/:token',
        name: 'exam-entry-token',
        component: () => import('@/views/student/ExamEntryView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '考试入口' },
      },
      {
        path: 'exams/:id',
        name: 'exam-detail',
        component: () => import('@/views/student/ExamDetailView.vue'),
        meta: { requiresAuth: true, title: '考试详情' },
      },
      {
        path: 'my-attempts',
        name: 'my-attempts',
        component: () => import('@/views/student/MyAttemptsView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '我的交卷' },
      },
      {
        path: 'homeworks',
        name: 'homeworks',
        component: () => import('@/views/student/HomeworkListView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '我的作业' },
      },
      {
        path: 'homeworks/:id',
        name: 'homework-detail',
        component: () => import('@/views/student/HomeworkRunnerView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '作业作答', escBack: false },
      },
      {
        path: 'profile',
        name: 'student-profile',
        component: () => import('@/views/student/StudentProfileView.vue'),
        meta: { requiresAuth: true, roles: ['student'], title: '个人资料' },
      },
      {
        path: 'feedback',
        name: 'feedback',
        component: () => import('@/views/feedback/FeedbackView.vue'),
        meta: { requiresAuth: true, title: '问题反馈' },
      },
      {
        path: 'messages',
        name: 'messages',
        component: () => import('@/views/chat/MessagesView.vue'),
        meta: { requiresAuth: true, title: '消息' },
      },
      {
        path: 'attempts/:id',
        name: 'attempt-runner',
        component: () => import('@/views/student/AttemptRunnerView.vue'),
        // Only students may attempt an exam; the backend rejects admins with 403.
        // Disable Esc-back so a stray keypress cannot leave mid-exam.
        meta: { requiresAuth: true, roles: ['student'], title: '考试作答', escBack: false },
      },
      {
        path: 'attempts/:id/result',
        name: 'attempt-result',
        component: () => import('@/views/student/AttemptResultView.vue'),
        meta: { requiresAuth: true, title: '成绩单' },
      },
      {
        path: 'admin',
        name: 'admin-dashboard',
        component: () => import('@/views/admin/DashboardView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '管理概览' },
      },
      {
        path: 'admin/questions',
        name: 'admin-question-list',
        component: () => import('@/views/admin/QuestionListView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '题库管理' },
      },
      {
        path: 'admin/questions/import/confirm',
        name: 'admin-question-import-confirm',
        component: () => import('@/views/admin/QuestionImportConfirmView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '确认导入题目' },
      },
      {
        path: 'admin/questions/import/reviews',
        name: 'admin-question-import-reviews',
        component: () => import('@/views/admin/QuestionImportReviewView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '导入重复审核' },
      },
      {
        path: 'admin/questions/import/batches',
        name: 'admin-question-import-batches',
        component: () => import('@/views/admin/QuestionImportBatchesView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '导入批次' },
      },
      {
        path: 'admin/import/word',
        name: 'admin-word-import',
        component: () => import('@/views/admin/WordImportWizardView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: 'Word 导入' },
      },
      {
        path: 'admin/questions/new',
        name: 'admin-question-create',
        component: () => import('@/views/admin/QuestionEditorView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '新建题目' },
      },
      {
        path: 'admin/questions/:id/edit',
        name: 'admin-question-edit',
        component: () => import('@/views/admin/QuestionEditorView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '编辑题目' },
      },
      {
        path: 'admin/tags',
        name: 'admin-tag-manager',
        component: () => import('@/views/admin/TagManagerView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '标签管理' },
      },
      {
        path: 'admin/stages',
        name: 'admin-stage-manager',
        component: () => import('@/views/admin/StageManagerView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '学习阶段' },
      },
      {
        path: 'admin/categories',
        name: 'admin-category-manager',
        component: () => import('@/views/admin/CategoryManagerView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '考试分类' },
      },
      {
        path: 'admin/paper-templates',
        name: 'admin-paper-templates',
        component: () => import('@/views/admin/PaperTemplateView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '组卷模板' },
      },
      {
        path: 'admin/practice/sets',
        name: 'admin-practice-sets',
        component: () => import('@/views/admin/AdminPracticeSetsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '练习题单' },
      },
      {
        path: 'admin/classes',
        name: 'admin-classes',
        component: () => import('@/views/admin/ClassManagerView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '班级管理' },
      },
      {
        path: 'admin/students',
        name: 'admin-students',
        component: () => import('@/views/admin/StudentListView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '学生列表' },
      },
      {
        path: 'admin/roster',
        name: 'admin-roster',
        component: () => import('@/views/admin/RosterImportView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '花名册管理' },
      },
      {
        path: 'admin/student-registrations',
        name: 'admin-student-registrations',
        component: () => import('@/views/admin/StudentRegistrationsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '学生注册审核' },
      },
      {
        path: 'admin/grades',
        name: 'admin-grades',
        component: () => import('@/views/admin/GradeArchiveView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '成绩管理' },
      },
      {
        path: 'admin/grading',
        name: 'admin-grading-queue',
        component: () => import('@/views/admin/GradingQueueView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '待阅 / 成绩' },
      },
      {
        path: 'admin/learning-materials',
        name: 'admin-learning-materials',
        component: () => import('@/views/admin/LearningMaterialsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '学习资料' },
      },
      {
        path: 'admin/students/:userId/grades',
        name: 'admin-student-grades',
        component: () => import('@/views/admin/StudentGradesView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '成绩档案' },
      },
      {
        path: 'admin/students/:userId/grades/:attemptId',
        name: 'admin-student-grade-paper',
        component: () => import('@/views/admin/StudentGradePaperView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '卷面回看' },
      },
      {
        path: 'admin/class-changes',
        name: 'admin-class-changes',
        component: () => import('@/views/admin/ClassChangeReviewView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '改班审核' },
      },
      {
        path: 'admin/feedback',
        name: 'admin-feedback',
        component: () => import('@/views/admin/FeedbackReviewView.vue'),
        meta: {
          requiresAuth: true,
          roles: ['admin'],
          requiresSupervisory: true,
          title: '问题反馈处理',
        },
      },
      {
        path: 'admin/admin-registrations',
        name: 'admin-registrations',
        component: () => import('@/views/admin/AdminRegistrationsView.vue'),
        meta: {
          requiresAuth: true,
          roles: ['admin'],
          requiresSupervisory: true,
          title: '管理员审核',
        },
      },
      {
        path: 'admin/admins',
        name: 'admin-accounts',
        component: () => import('@/views/admin/AdminAccountsView.vue'),
        meta: {
          requiresAuth: true,
          roles: ['admin'],
          requiresSupervisory: true,
          title: '管理员账号',
        },
      },
      {
        path: 'admin/departments',
        name: 'admin-departments',
        component: () => import('@/views/admin/DepartmentManagerView.vue'),
        meta: {
          requiresAuth: true,
          roles: ['admin'],
          requiresSupervisory: true,
          title: '部门管理',
        },
      },
      {
        path: 'admin/exams',
        name: 'admin-exam-list',
        component: () => import('@/views/admin/ExamListView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '考试管理' },
      },
      {
        path: 'admin/homeworks',
        name: 'admin-homeworks',
        component: () => import('@/views/admin/HomeworkListView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '作业管理' },
      },
      {
        path: 'admin/homeworks/:id',
        name: 'admin-homework-edit',
        component: () => import('@/views/admin/HomeworkEditorView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '作业编辑' },
      },
      {
        path: 'admin/announcements',
        name: 'admin-announcements',
        component: () => import('@/views/admin/AnnouncementsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '通知管理' },
      },
      {
        path: 'admin/recycle-bin',
        name: 'admin-recycle-bin',
        component: () => import('@/views/admin/RecycleBinView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '回收站' },
      },
      {
        path: 'admin/analytics',
        name: 'admin-analytics',
        component: () => import('@/views/admin/AnalyticsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '数据分析' },
      },
      {
        path: 'admin/system',
        name: 'admin-system',
        component: () => import('@/views/admin/SystemInfoView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '系统说明' },
      },
      {
        path: 'admin/exams/new',
        name: 'admin-exam-create',
        component: () => import('@/views/admin/ExamEditorView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '新建考试' },
      },
      {
        path: 'admin/exams/:id/edit',
        name: 'admin-exam-edit',
        component: () => import('@/views/admin/ExamEditorView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '编辑考试' },
      },
      {
        path: 'admin/exams/:id/attempts',
        name: 'admin-exam-attempts',
        component: () => import('@/views/admin/ExamAttemptsView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '考试作答' },
      },
      {
        path: 'admin/exams/:id/scores',
        name: 'admin-exam-scores',
        component: () => import('@/views/admin/ExamScoresView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '考试成绩' },
      },
      {
        path: 'admin/exams/:id/grading',
        name: 'admin-exam-grading',
        component: () => import('@/views/admin/ExamGradingView.vue'),
        meta: { requiresAuth: true, roles: ['admin'], title: '人工阅卷' },
      },
    ],
  },
  {
    path: RoutePaths.forbidden,
    name: 'forbidden',
    component: () => import('@/views/error/ForbiddenView.vue'),
    meta: { public: true, blank: true, title: '无权访问' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/error/NotFoundView.vue'),
    meta: { public: true, blank: true, title: '页面不存在' },
  },
]

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(authGuard)
router.beforeEach(titleGuard)

export default router
