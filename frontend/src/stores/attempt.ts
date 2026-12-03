/**
 * Attempt state: the questions of an exam, the local answer map, the save
 * status and the submission flow.
 *
 * The local answer map is the single source of truth while an attempt is in
 * progress. Saves happen on a debounce, flushed immediately when the user
 * changes question, and backed by a localStorage draft as a safety net.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { getAttempt, saveAnswer, submitAttempt } from '@/api/attempts'
import { ApiError } from '@/api/errors'
import type {
  AnswerValue,
  Attempt,
  ExamQuestionItem,
  ExamResult,
  JudgeDetail,
} from '@/api/types'
import { draftStorage } from '@/utils/storage'

export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error'

/** Debounce delay for automatic saves, in milliseconds. */
const SAVE_DEBOUNCE = 800

interface DraftSnapshot {
  answers: Record<number, AnswerValue>
  savedAt: number
}

export const useAttemptStore = defineStore('attempt', () => {
  const attempt = ref<Attempt | null>(null)
  const questions = ref<ExamQuestionItem[]>([])
  const answers = ref<Record<number, AnswerValue>>({})
  /** Mid-exam programming judge results (restored from server / updated by runner). */
  const answerJudgeDetails = ref<Record<number, JudgeDetail | null>>({})
  const answerScores = ref<Record<number, number | null>>({})
  const currentIndex = ref(0)
  const saveStatus = ref<SaveStatus>('idle')
  const error = ref('')
  const submitting = ref(false)
  const result = ref<ExamResult | null>(null)

  /** Question ids whose latest change has not reached the server. */
  const unsavedIds = ref<Set<number>>(new Set())

  let saveTimer: ReturnType<typeof setTimeout> | null = null

  const currentQuestion = computed<ExamQuestionItem | null>(() => {
    return questions.value[currentIndex.value] ?? null
  })

  const totalQuestions = computed(() => questions.value.length)

  /** Number of questions that have an answer saved locally. */
  const answeredCount = computed(() => {
    return Object.values(answers.value).filter((answer) => answer !== null && answer !== undefined)
      .length
  })

  const answeredQuestionIds = computed(() => {
    return new Set(
      Object.entries(answers.value)
        .filter(([, answer]) => answer !== null && answer !== undefined)
        .map(([id]) => Number(id)),
    )
  })

  const hasUnsaved = computed(() => unsavedIds.value.size > 0)

  /** Exam duration in minutes; set by the view before the countdown starts. */
  const durationMinutes = ref(0)

  /**
   * Offset between the server clock and the browser clock, in milliseconds.
   *
   * Client clocks are routinely wrong — a VM with a drifted clock, a user who
   * never synced their device. The server owns the authoritative deadline, so
   * the countdown is computed from the server's clock to avoid treating a
   * skewed client as "time is up" and auto-submitting the exam.
   */
  const serverClockOffset = ref(0)

  /** Current time according to the server clock. */
  const serverNow = computed(() => Date.now() + serverClockOffset.value)

  /**
   * Deadline in epoch milliseconds, derived from the server's start time.
   *
   * Returns null while the duration is still unknown. The duration arrives
   * from a separate request, so treating "not loaded yet" as "already past"
   * would expire the countdown — and auto-submit the exam — on mount.
   */
  const deadline = computed(() => {
    if (!attempt.value) return null
    if (durationMinutes.value <= 0) return null
    const startedAt = new Date(attempt.value.started_at).getTime()
    if (Number.isNaN(startedAt)) return null
    return startedAt + durationMinutes.value * 60 * 1000
  })

  /* ---------------------------------------------------------------- */
  /* Loading                                                           */
  /* ---------------------------------------------------------------- */

  /**
   * Loads an attempt and its saved answers, then merges the local draft.
   */
  async function load(attemptId: number): Promise<void> {
    error.value = ''

    try {
      const detail = await getAttempt(attemptId)
      attempt.value = detail.attempt
      calibrateServerClock(detail.attempt)

      const merged: Record<number, AnswerValue> = {}
      const judges: Record<number, JudgeDetail | null> = {}
      const scores: Record<number, number | null> = {}
      for (const item of detail.answers) {
        merged[item.exam_question_id] = item.answer
        if (item.judge_detail) judges[item.exam_question_id] = item.judge_detail
        if (item.earned_score != null) scores[item.exam_question_id] = item.earned_score
      }
      answerJudgeDetails.value = judges
      answerScores.value = scores

      // The server state wins; the draft only fills in gaps the server
      // has not received yet.
      const draft = draftStorage.read<DraftSnapshot>(attemptId)
      if (draft) {
        for (const [key, value] of Object.entries(draft.answers)) {
          const questionId = Number(key)
          if (!(questionId in merged)) {
            merged[questionId] = value
            unsavedIds.value.add(questionId)
          }
        }
      }

      answers.value = merged
    } catch (err) {
      error.value = err instanceof Error ? err.message : '作答加载失败'
      throw err
    }
  }

  function setQuestions(items: ExamQuestionItem[]): void {
    questions.value = items
  }

  /**
   * Estimates the offset between the server clock and the browser clock.
   *
   * The backend stamps every attempt payload with `server_now` from its own
   * clock, so `offset = server_now - Date.now()` aligns the countdown even
   * when the browser clock is badly wrong (VM drift, unsynced devices).
   */
  function calibrateServerClock(loaded: Attempt): void {
    const serverNow = new Date(loaded.server_now).getTime()
    if (Number.isNaN(serverNow)) return
    serverClockOffset.value = serverNow - Date.now()
  }

  function setDuration(minutes: number): void {
    durationMinutes.value = minutes
  }

  /* ---------------------------------------------------------------- */
  /* Answering                                                          */
  /* ---------------------------------------------------------------- */

  /**
   * Records an answer locally and schedules a save.
   */
  function setAnswer(examQuestionId: number, answer: AnswerValue): void {
    answers.value = { ...answers.value, [examQuestionId]: answer }
    unsavedIds.value.add(examQuestionId)
    writeDraft()
    scheduleSave()
  }

  /** Writes the local draft used to recover from an accidental refresh. */
  function writeDraft(): void {
    if (!attempt.value) return
    draftStorage.write<DraftSnapshot>(attempt.value.id, {
      answers: answers.value,
      savedAt: Date.now(),
    })
  }

  function scheduleSave(): void {
    saveStatus.value = 'saving'

    if (saveTimer) clearTimeout(saveTimer)

    saveTimer = setTimeout(() => {
      void flush()
    }, SAVE_DEBOUNCE)
  }

  /**
   * Persists every unsaved answer immediately.
   *
   * Flushes the whole dirty set (not just the latest key) so fast
   * question switching can never silently drop an answer. Returns true
   * when everything reached the server.
   */
  async function flush(): Promise<boolean> {
    if (saveTimer) {
      clearTimeout(saveTimer)
      saveTimer = null
    }

    if (!attempt.value) return true

    const ids = [...unsavedIds.value]
    if (ids.length === 0) return true

    saveStatus.value = 'saving'

    try {
      for (const questionId of ids) {
        await saveAnswer(attempt.value.id, {
          exam_question_id: questionId,
          answer: answers.value[questionId] ?? null,
        })
        unsavedIds.value.delete(questionId)
      }

      saveStatus.value = 'saved'
      if (attempt.value) {
        if (unsavedIds.value.size === 0) {
          draftStorage.clear(attempt.value.id)
        } else {
          writeDraft()
        }
      }

      return true
    } catch (err) {
      saveStatus.value = 'error'
      error.value = err instanceof Error ? err.message : '答案保存失败'

      // A closed attempt means the server rejected the write for good;
      // drop the dirty set so submit/result can proceed.
      if (err instanceof ApiError && err.isConflict) {
        unsavedIds.value.clear()
      }

      return false
    }
  }

  /** Retries every question that failed to save. */
  async function retryUnsaved(): Promise<boolean> {
    return flush()
  }

  /* ---------------------------------------------------------------- */
  /* Navigation                                                        */
  /* ---------------------------------------------------------------- */

  function goTo(index: number): void {
    if (index < 0 || index >= questions.value.length) return
    currentIndex.value = index
  }

  function next(): void {
    goTo(currentIndex.value + 1)
  }

  function previous(): void {
    goTo(currentIndex.value - 1)
  }

  /* ---------------------------------------------------------------- */
  /* Submission                                                        */
  /* ---------------------------------------------------------------- */

  /**
   * Flushes pending answers and submits the attempt.
   *
   * Returns the result, or null when the submission could not go through.
   */
  async function submit(): Promise<ExamResult | null> {
    if (!attempt.value || submitting.value) return null

    submitting.value = true
    error.value = ''

    try {
      const flushed = await flush()
      if (!flushed) {
        // Unsaved answers would be lost, so refuse to submit silently.
        return null
      }

      const payload = await submitAttempt(attempt.value.id)
      result.value = payload
      draftStorage.clear(attempt.value.id)
      unsavedIds.value.clear()
      saveStatus.value = 'saved'
      return payload
    } catch (err) {
      error.value = err instanceof Error ? err.message : '交卷失败'

      // A closed attempt still has a result the student may view.
      if (err instanceof ApiError && err.isConflict) {
        return null
      }

      return null
    } finally {
      submitting.value = false
    }
  }

  function reset(): void {
    if (attempt.value) {
      draftStorage.clear(attempt.value.id)
    }
    if (saveTimer) clearTimeout(saveTimer)

    attempt.value = null
    questions.value = []
    answers.value = {}
    answerJudgeDetails.value = {}
    answerScores.value = {}
    currentIndex.value = 0
    saveStatus.value = 'idle'
    error.value = ''
    submitting.value = false
    result.value = null
    unsavedIds.value = new Set()
    durationMinutes.value = 0
    serverClockOffset.value = 0
  }

  return {
    attempt,
    questions,
    answers,
    answerJudgeDetails,
    answerScores,
    currentIndex,
    currentQuestion,
    saveStatus,
    error,
    submitting,
    result,
    unsavedIds,
    answeredCount,
    answeredQuestionIds,
    totalQuestions,
    deadline,
    durationMinutes,
    serverNow,
    hasUnsaved,
    load,
    setQuestions,
    setDuration,
    setAnswer,
    flush,
    retryUnsaved,
    goTo,
    next,
    previous,
    submit,
    reset,
  }
})
