/**
 * Grading rules mirrored from the backend's `grade_answer()`
 * (`backend/app/attempt_routes.py`).
 *
 * This exists so the admin preview and the unit tests agree with the server.
 * The server remains the only authority for actual scoring.
 */

import type { AnswerValue, QuestionType } from '@/api/types'

/** Normalizes a single option key the way the backend does. */
function normalizeKey(value: string): string {
  return value.trim().toLowerCase()
}

/**
 * Returns whether the submitted answer is correct.
 *
 * `null` means "not graded" — the backend returns `(None, None)` for
 * programming questions until Judge0 is integrated.
 */
export function isAnswerCorrect(
  type: QuestionType,
  expected: AnswerValue,
  submitted: AnswerValue,
): boolean | null {
  switch (type) {
    case 'SINGLE_CHOICE': {
      if (typeof expected !== 'string' || typeof submitted !== 'string') return false
      return normalizeKey(expected) === normalizeKey(submitted)
    }

    case 'MULTIPLE_CHOICE': {
      if (!Array.isArray(expected) || !Array.isArray(submitted)) return false
      if (!expected.every((item) => typeof item === 'string')) return false
      if (!submitted.every((item) => typeof item === 'string')) return false

      const expectedSet = new Set(expected.map(normalizeKey))
      const submittedSet = new Set(submitted.map(normalizeKey))
      return (
        expectedSet.size === submittedSet.size &&
        [...expectedSet].every((key) => submittedSet.has(key))
      )
    }

    case 'TRUE_FALSE': {
      if (typeof expected !== 'boolean' || typeof submitted !== 'boolean') return false
      return expected === submitted
    }

    case 'FILL_BLANK': {
      if (typeof submitted !== 'string') return false
      const accepted = Array.isArray(expected) ? expected : [expected]
      return accepted.some(
        (item) => typeof item === 'string' && normalizeKey(item) === normalizeKey(submitted),
      )
    }

    case 'PROGRAMMING':
      // Server grades via Judge0; client preview cannot run cases.
      return null

    case 'SHORT_ANSWER':
      // Manual grading only.
      return null

    default:
      return false
  }
}

/**
 * Computes the score the backend would award for objective types.
 *
 * Programming is graded server-side by Judge0; client preview returns 0.
 */
export function computeEarnedScore(
  type: QuestionType,
  expected: AnswerValue,
  submitted: AnswerValue,
  score: number,
): number {
  return isAnswerCorrect(type, expected, submitted) ? score : 0
}

/**
 * True when the question type is auto-gradable on the server.
 * PROGRAMMING is auto-graded via Judge0 when enabled; SHORT_ANSWER stays manual.
 */
export function isAutoGraded(type: QuestionType): boolean {
  return type !== 'SHORT_ANSWER'
}
