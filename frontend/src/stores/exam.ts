/**
 * Exam state: list, detail and the assembly editor.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import {
  addExamQuestion,
  createExam as createExamRequest,
  getExam,
  listExamQuestions,
  listExams,
  patchExam,
  patchExamQuestion,
  publishExam,
  removeExamQuestion,
} from '@/api/exams'
import type {
  Exam,
  ExamInput,
  ExamQuestionItem,
  ExamQuestionList,
  ExamQuery,
  ExamStatus,
  PublishResult,
} from '@/api/types'

export const useExamStore = defineStore('exam', () => {
  const items = ref<Exam[]>([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref('')

  const current = ref<Exam | null>(null)
  const examQuestions = ref<ExamQuestionItem[]>([])
  const examQuestionsLoading = ref(false)
  const examQuestionsError = ref('')

  const draftExams = computed(() => items.value.filter((exam) => exam.status === 'DRAFT'))
  const publishedExams = computed(() => items.value.filter((exam) => exam.status === 'PUBLISHED'))

  const totalQuestions = computed(() => examQuestions.value.length)
  const totalScore = computed(() =>
    examQuestions.value.reduce((sum, item) => sum + item.score, 0),
  )

  async function fetchList(params: ExamQuery = {}): Promise<Exam[]> {
    loading.value = true
    error.value = ''

    try {
      const page = await listExams(params)
      items.value = page.items
      total.value = page.total
      return page.items
    } catch (err) {
      error.value = err instanceof Error ? err.message : '考试列表加载失败'
      items.value = []
      total.value = 0
      throw err
    } finally {
      loading.value = false
    }
  }

  async function fetchDetail(examId: number): Promise<Exam> {
    const exam = await getExam(examId)
    current.value = exam
    return exam
  }

  async function fetchQuestions(examId: number): Promise<ExamQuestionList> {
    examQuestionsLoading.value = true
    examQuestionsError.value = ''

    try {
      const result = await listExamQuestions(examId)
      examQuestions.value = result.items
      return result
    } catch (err) {
      examQuestionsError.value = err instanceof Error ? err.message : '题目列表加载失败'
      examQuestions.value = []
      throw err
    } finally {
      examQuestionsLoading.value = false
    }
  }

  async function updateExam(examId: number, payload: Parameters<typeof patchExam>[1]): Promise<Exam> {
    const exam = await patchExam(examId, payload)
    current.value = exam
    // Keep the list in sync so the table shows the new values.
    const index = items.value.findIndex((item) => item.id === examId)
    if (index !== -1) {
      items.value[index] = exam
    }
    return exam
  }

  /** Creates a draft exam and makes it the current one. */
  async function createExam(payload: ExamInput): Promise<Exam> {
    const exam = await createExamRequest(payload)
    current.value = exam
    items.value = [exam, ...items.value]
    total.value += 1
    return exam
  }

  async function addQuestion(
    examId: number,
    payload: { question_id: number; position: number; score: number },
  ): Promise<ExamQuestionItem> {
    const item = await addExamQuestion(examId, payload)
    await fetchQuestions(examId)
    return item
  }

  async function updateQuestion(
    examId: number,
    questionId: number,
    payload: { position?: number; score?: number },
  ): Promise<ExamQuestionItem> {
    const item = await patchExamQuestion(examId, questionId, payload)
    await fetchQuestions(examId)
    return item
  }

  async function removeQuestion(examId: number, questionId: number): Promise<void> {
    await removeExamQuestion(examId, questionId)
    await fetchQuestions(examId)
  }

  async function publish(examId: number): Promise<PublishResult> {
    const result = await publishExam(examId)
    // Reload so the status, counts and list all reflect the published exam.
    await fetchDetail(examId)
    await fetchQuestions(examId)
    return result
  }

  function clearCurrent(): void {
    current.value = null
    examQuestions.value = []
    examQuestionsError.value = ''
  }

  /** Filters the list by status without hitting the API. */
  function filterByStatus(status: ExamStatus | ''): Exam[] {
    if (!status) return items.value
    return items.value.filter((exam) => exam.status === status)
  }

  return {
    items,
    total,
    loading,
    error,
    current,
    examQuestions,
    examQuestionsLoading,
    examQuestionsError,
    draftExams,
    publishedExams,
    totalQuestions,
    totalScore,
    fetchList,
    fetchDetail,
    fetchQuestions,
    createExam,
    updateExam,
    addQuestion,
    updateQuestion,
    removeQuestion,
    publish,
    clearCurrent,
    filterByStatus,
  }
})
