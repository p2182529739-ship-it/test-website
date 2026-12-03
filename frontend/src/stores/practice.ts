/**
 * Student practice session store.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  createPracticeSession,
  finishPracticeSession,
  getCurrentPracticeSession,
  getPracticeSession,
  submitPracticeAnswer,
} from '@/api/practice'
import type {
  AnswerValue,
  PracticeAnswerResult,
  PracticeSessionCreateInput,
  PracticeSessionDetail,
} from '@/api/types'

export const usePracticeStore = defineStore('practice', () => {
  const session = ref<PracticeSessionDetail | null>(null)
  const currentIndex = ref(0)
  const loading = ref(false)
  const submitting = ref(false)
  const finishing = ref(false)
  const error = ref('')
  const draftAnswer = ref<AnswerValue>(null)

  const questions = computed(() => session.value?.questions ?? [])
  const totalQuestions = computed(() => questions.value.length)
  const currentQuestion = computed(() => questions.value[currentIndex.value] ?? null)
  const isFinished = computed(() => session.value?.status === 'FINISHED')
  const submittedCount = computed(
    () => questions.value.filter((item) => item.is_submitted).length,
  )

  function setDraftFromCurrent(): void {
    const question = currentQuestion.value
    draftAnswer.value = question?.answer ?? null
  }

  async function loadSession(sessionId: number): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      session.value = await getPracticeSession(sessionId)
      const firstOpen = session.value.questions.findIndex((item) => !item.is_submitted)
      currentIndex.value = firstOpen >= 0 ? firstOpen : 0
      setDraftFromCurrent()
    } catch (err) {
      error.value = toErrorMessage(err)
      throw err
    } finally {
      loading.value = false
    }
  }

  async function loadCurrent(): Promise<PracticeSessionDetail | null> {
    loading.value = true
    error.value = ''
    try {
      const current = await getCurrentPracticeSession()
      session.value = current
      if (current) {
        const firstOpen = current.questions.findIndex((item) => !item.is_submitted)
        currentIndex.value = firstOpen >= 0 ? firstOpen : 0
        setDraftFromCurrent()
      }
      return current
    } catch (err) {
      error.value = toErrorMessage(err)
      throw err
    } finally {
      loading.value = false
    }
  }

  async function start(payload: PracticeSessionCreateInput): Promise<PracticeSessionDetail> {
    loading.value = true
    error.value = ''
    try {
      session.value = await createPracticeSession(payload)
      currentIndex.value = 0
      setDraftFromCurrent()
      return session.value
    } catch (err) {
      error.value = toErrorMessage(err)
      throw err
    } finally {
      loading.value = false
    }
  }

  function select(index: number): void {
    if (index < 0 || index >= totalQuestions.value) return
    currentIndex.value = index
    setDraftFromCurrent()
  }

  function previous(): void {
    select(currentIndex.value - 1)
  }

  function next(): void {
    select(currentIndex.value + 1)
  }

  async function submitCurrent(): Promise<PracticeAnswerResult> {
    if (!session.value || !currentQuestion.value) {
      throw new Error('No active practice question')
    }
    submitting.value = true
    error.value = ''
    try {
      const result = await submitPracticeAnswer(session.value.id, {
        position: currentQuestion.value.position,
        answer: draftAnswer.value,
      })
      const question = session.value.questions.find(
        (item) => item.position === result.position,
      )
      if (question) {
        const wasSubmitted = question.is_submitted
        question.is_submitted = result.is_submitted
        question.answer = result.answer
        question.is_correct = result.is_correct
        question.correct_answer = result.correct_answer
        question.explanation = result.explanation
        question.judge_detail = result.judge_detail ?? null
        if (session.value.feedback_mode === 'IMMEDIATE' && !wasSubmitted) {
          if (result.is_correct === true) session.value.correct_count += 1
          if (result.is_correct === false) session.value.wrong_count += 1
          session.value.unanswered_count = Math.max(0, session.value.unanswered_count - 1)
        }
      }
      return result
    } catch (err) {
      error.value = toErrorMessage(err)
      throw err
    } finally {
      submitting.value = false
    }
  }

  async function finish(): Promise<PracticeSessionDetail> {
    if (!session.value) throw new Error('No active practice session')
    finishing.value = true
    error.value = ''
    try {
      session.value = await finishPracticeSession(session.value.id)
      setDraftFromCurrent()
      return session.value
    } catch (err) {
      error.value = toErrorMessage(err)
      throw err
    } finally {
      finishing.value = false
    }
  }

  function reset(): void {
    session.value = null
    currentIndex.value = 0
    draftAnswer.value = null
    error.value = ''
  }

  return {
    session,
    currentIndex,
    loading,
    submitting,
    finishing,
    error,
    draftAnswer,
    questions,
    totalQuestions,
    currentQuestion,
    isFinished,
    submittedCount,
    loadSession,
    loadCurrent,
    start,
    select,
    previous,
    next,
    submitCurrent,
    finish,
    reset,
  }
})
