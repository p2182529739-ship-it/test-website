/**
 * Grading mirror tests.
 *
 * These must stay in step with the backend's `grade_answer()`.
 */

import { describe, expect, it } from 'vitest'

import { computeEarnedScore, isAnswerCorrect, isAutoGraded } from './grading'

describe('isAnswerCorrect', () => {
  describe('SINGLE_CHOICE', () => {
    it('accepts a matching option', () => {
      expect(isAnswerCorrect('SINGLE_CHOICE', 'C', 'C')).toBe(true)
    })

    it('ignores case, matching the backend', () => {
      expect(isAnswerCorrect('SINGLE_CHOICE', 'C', 'c')).toBe(true)
    })

    it('ignores surrounding whitespace', () => {
      expect(isAnswerCorrect('SINGLE_CHOICE', ' C ', 'c')).toBe(true)
    })

    it('rejects a different option', () => {
      expect(isAnswerCorrect('SINGLE_CHOICE', 'C', 'A')).toBe(false)
    })

    it('rejects a non-string submission', () => {
      expect(isAnswerCorrect('SINGLE_CHOICE', 'C', null)).toBe(false)
      expect(isAnswerCorrect('SINGLE_CHOICE', 'C', ['C'])).toBe(false)
    })
  })

  describe('MULTIPLE_CHOICE', () => {
    it('accepts the same set in a different order', () => {
      expect(isAnswerCorrect('MULTIPLE_CHOICE', ['A', 'C'], ['C', 'A'])).toBe(true)
    })

    it('ignores case', () => {
      expect(isAnswerCorrect('MULTIPLE_CHOICE', ['A', 'C'], ['a', 'c'])).toBe(true)
    })

    it('rejects a partial selection', () => {
      expect(isAnswerCorrect('MULTIPLE_CHOICE', ['A', 'C'], ['A'])).toBe(false)
    })

    it('rejects an extra selection', () => {
      expect(isAnswerCorrect('MULTIPLE_CHOICE', ['A'], ['A', 'B'])).toBe(false)
    })

    it('rejects a non-array submission', () => {
      expect(isAnswerCorrect('MULTIPLE_CHOICE', ['A'], 'A')).toBe(false)
    })
  })

  describe('TRUE_FALSE', () => {
    it('accepts a matching boolean', () => {
      expect(isAnswerCorrect('TRUE_FALSE', true, true)).toBe(true)
      expect(isAnswerCorrect('TRUE_FALSE', false, false)).toBe(true)
    })

    it('rejects a mismatch', () => {
      expect(isAnswerCorrect('TRUE_FALSE', true, false)).toBe(false)
    })

    it('rejects truthy strings, matching the backend strictness', () => {
      expect(isAnswerCorrect('TRUE_FALSE', true, 'true')).toBe(false)
    })
  })

  describe('FILL_BLANK', () => {
    it('accepts a matching string', () => {
      expect(isAnswerCorrect('FILL_BLANK', 'Paris', 'Paris')).toBe(true)
    })

    it('ignores case and whitespace', () => {
      expect(isAnswerCorrect('FILL_BLANK', 'Paris', ' paris ')).toBe(true)
    })

    it('accepts any of several accepted answers', () => {
      expect(isAnswerCorrect('FILL_BLANK', ['Paris', 'London'], 'London')).toBe(true)
    })

    it('rejects an answer outside the accepted list', () => {
      expect(isAnswerCorrect('FILL_BLANK', ['Paris', 'London'], 'Berlin')).toBe(false)
    })

    it('rejects a non-string submission', () => {
      expect(isAnswerCorrect('FILL_BLANK', 'Paris', ['Paris'])).toBe(false)
    })
  })

  describe('PROGRAMMING', () => {
    it('is not graded', () => {
      expect(isAnswerCorrect('PROGRAMMING', null, null)).toBeNull()
    })
  })
})

describe('computeEarnedScore', () => {
  it('awards the full score for a correct answer', () => {
    expect(computeEarnedScore('SINGLE_CHOICE', 'A', 'A', 10)).toBe(10)
  })

  it('awards nothing for an incorrect answer', () => {
    expect(computeEarnedScore('SINGLE_CHOICE', 'A', 'B', 10)).toBe(0)
  })

  it('awards nothing for an ungraded programming question', () => {
    expect(computeEarnedScore('PROGRAMMING', null, null, 20)).toBe(0)
  })
})

describe('isAutoGraded', () => {
  it('treats objective and programming as auto-graded; short answer stays manual', () => {
    expect(isAutoGraded('SINGLE_CHOICE')).toBe(true)
    expect(isAutoGraded('MULTIPLE_CHOICE')).toBe(true)
    expect(isAutoGraded('TRUE_FALSE')).toBe(true)
    expect(isAutoGraded('FILL_BLANK')).toBe(true)
    expect(isAutoGraded('PROGRAMMING')).toBe(true)
    expect(isAutoGraded('SHORT_ANSWER')).toBe(false)
  })
})
