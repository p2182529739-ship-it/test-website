/**
 * Question type metadata and display helpers.
 */

import type { Difficulty, QuestionType } from '@/api/types'

interface QuestionTypeMeta {
  label: string
  /** Element Plus tag type. */
  tagType: 'primary' | 'success' | 'warning' | 'danger' | 'info'
  /** Question types that render a set of options. */
  hasOptions: boolean
}

export const QUESTION_TYPE_META: Record<QuestionType, QuestionTypeMeta> = {
  SINGLE_CHOICE: { label: '单选题', tagType: 'primary', hasOptions: true },
  MULTIPLE_CHOICE: { label: '多选题', tagType: 'success', hasOptions: true },
  TRUE_FALSE: { label: '判断题', tagType: 'info', hasOptions: false },
  FILL_BLANK: { label: '填空题', tagType: 'warning', hasOptions: false },
  PROGRAMMING: { label: '编程题', tagType: 'danger', hasOptions: false },
  SHORT_ANSWER: { label: '问答题', tagType: 'info', hasOptions: false },
}

export function questionTypeLabel(type: QuestionType): string {
  return QUESTION_TYPE_META[type]?.label ?? type
}

export function questionTypeTag(type: QuestionType): QuestionTypeMeta['tagType'] {
  return QUESTION_TYPE_META[type]?.tagType ?? 'info'
}

export function hasOptions(type: QuestionType): boolean {
  return QUESTION_TYPE_META[type]?.hasOptions ?? false
}

/* ------------------------------------------------------------------ */
/* Difficulty                                                          */
/* ------------------------------------------------------------------ */

export const DIFFICULTY_META: Record<Difficulty, { label: string; tagType: 'success' | 'warning' | 'danger' }> =
  {
    EASY: { label: '简单', tagType: 'success' },
    MEDIUM: { label: '中等', tagType: 'warning' },
    HARD: { label: '困难', tagType: 'danger' },
  }

export function difficultyLabel(difficulty: Difficulty): string {
  return DIFFICULTY_META[difficulty]?.label ?? difficulty
}

export function difficultyTag(difficulty: Difficulty): 'success' | 'warning' | 'danger' {
  return DIFFICULTY_META[difficulty]?.tagType ?? 'info'
}

/** All question types, in display order. */
export const QUESTION_TYPES = Object.keys(QUESTION_TYPE_META) as QuestionType[]

/** All difficulty levels, in display order. */
export const DIFFICULTIES = Object.keys(DIFFICULTY_META) as Difficulty[]
