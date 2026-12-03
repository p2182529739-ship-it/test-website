/**
 * Validation mirror tests — these must agree with the backend's
 * `QuestionIn.check_question` validator.
 */

import { describe, expect, it } from 'vitest'

import type { QuestionInput } from '@/api/types'

import {
  validateAdminRegisterInput,
  validateAnswerForType,
  validateExamInput,
  validateExamPublishWindow,
  validateProgrammingConfig,
  validateQuestionInput,
  validateRegisterInput,
} from './validation'

function baseInput(overrides: Partial<QuestionInput> = {}): QuestionInput {
  return {
    question_code: 'Q-001',
    type: 'SINGLE_CHOICE',
    title: '标题',
    content: '题干\nA. x\nB. y',
    difficulty: 'EASY',
    answer: 'A',
    explanation: null,
    tag_ids: [],
    programming: null,
    ...overrides,
  }
}

describe('validateQuestionInput', () => {
  it('accepts a valid single-choice question', () => {
    expect(validateQuestionInput(baseInput())).toEqual([])
  })

  it('rejects a blank question code', () => {
    const errors = validateQuestionInput(baseInput({ question_code: '  ' }))
    expect(errors.some((error) => error.includes('题号'))).toBe(true)
  })

  it('rejects a question code with invalid characters', () => {
    const errors = validateQuestionInput(baseInput({ question_code: 'Q 001' }))
    expect(errors.length).toBeGreaterThan(0)
  })

  it('rejects duplicate tag ids', () => {
    const errors = validateQuestionInput(baseInput({ tag_ids: [1, 1] }))
    expect(errors.some((error) => error.includes('标签不能重复'))).toBe(true)
  })

  it('rejects a non-positive tag id', () => {
    const errors = validateQuestionInput(baseInput({ tag_ids: [0] }))
    expect(errors.some((error) => error.includes('标签参数无效'))).toBe(true)
  })
})

describe('validateAnswerForType', () => {
  it('requires a non-empty string for a single choice', () => {
    expect(validateAnswerForType('SINGLE_CHOICE', '').length).toBeGreaterThan(0)
    expect(validateAnswerForType('SINGLE_CHOICE', 'A')).toEqual([])
  })

  it('requires a non-empty unique list for a multiple choice', () => {
    expect(validateAnswerForType('MULTIPLE_CHOICE', []).length).toBeGreaterThan(0)
    expect(validateAnswerForType('MULTIPLE_CHOICE', ['A', 'A']).length).toBeGreaterThan(0)
    expect(validateAnswerForType('MULTIPLE_CHOICE', ['A', 'B'])).toEqual([])
  })

  it('requires a boolean for a true/false question', () => {
    expect(validateAnswerForType('TRUE_FALSE', 'true').length).toBeGreaterThan(0)
    expect(validateAnswerForType('TRUE_FALSE', true)).toEqual([])
  })

  it('accepts a string or a list for a fill-in-the-blank question', () => {
    expect(validateAnswerForType('FILL_BLANK', 'Paris')).toEqual([])
    expect(validateAnswerForType('FILL_BLANK', ['Paris', 'London'])).toEqual([])
    expect(validateAnswerForType('FILL_BLANK', []).length).toBeGreaterThan(0)
    expect(validateAnswerForType('FILL_BLANK', '').length).toBeGreaterThan(0)
  })

  it('requires null for a programming question', () => {
    expect(validateAnswerForType('PROGRAMMING', 'x').length).toBeGreaterThan(0)
    expect(validateAnswerForType('PROGRAMMING', null)).toEqual([])
  })
})

describe('validateProgrammingConfig', () => {
  it('requires a configuration for a programming question', () => {
    const errors = validateProgrammingConfig(baseInput({ type: 'PROGRAMMING', answer: null }))
    expect(errors.some((error) => error.includes('评测参数'))).toBe(true)
  })

  it('rejects a programming configuration on a non-programming question', () => {
    const errors = validateProgrammingConfig(
      baseInput({
        programming: {
          allowed_languages: ['python'],
          time_limit_ms: 2000,
          memory_limit_kb: 131072,
          test_cases: [],
        },
      }),
    )
    expect(errors.some((error) => error.includes('只有编程题'))).toBe(true)
  })

  it('rejects duplicate languages', () => {
    const errors = validateProgrammingConfig(
      baseInput({
        type: 'PROGRAMMING',
        answer: null,
        programming: {
          allowed_languages: ['python', 'python'],
          time_limit_ms: 2000,
          memory_limit_kb: 131072,
          test_cases: [],
        },
      }),
    )
    expect(errors.some((error) => error.includes('语言不能重复'))).toBe(true)
  })

  it('rejects an out-of-range time limit', () => {
    const errors = validateProgrammingConfig(
      baseInput({
        type: 'PROGRAMMING',
        answer: null,
        programming: {
          allowed_languages: ['python'],
          time_limit_ms: 0,
          memory_limit_kb: 131072,
          test_cases: [],
        },
      }),
    )
    expect(errors.some((error) => error.includes('时间限制'))).toBe(true)
  })
})

describe('validateExamInput', () => {
  it('accepts a valid exam', () => {
    expect(
      validateExamInput({ title: '期中考试', description: null, duration_minutes: 60 }),
    ).toEqual([])
  })

  it('rejects a blank title', () => {
    const errors = validateExamInput({ title: ' ', description: null, duration_minutes: 60 })
    expect(errors.length).toBeGreaterThan(0)
  })

  it('rejects a duration outside the allowed range', () => {
    expect(
      validateExamInput({ title: '考试', description: null, duration_minutes: 0 }).length,
    ).toBeGreaterThan(0)
    expect(
      validateExamInput({ title: '考试', description: null, duration_minutes: 1441 }).length,
    ).toBeGreaterThan(0)
  })

  it('rejects a schedule where start is not before end', () => {
    const errors = validateExamInput({
      title: '考试',
      description: null,
      duration_minutes: 60,
      starts_at: '2026-11-24T12:00:00.000Z',
      ends_at: '2026-11-24T11:00:00.000Z',
    })
    expect(errors.some((e) => e.includes('开始时间必须早于结束时间'))).toBe(true)
  })
})

describe('validateExamPublishWindow', () => {
  it('rejects a missing window', () => {
    expect(validateExamPublishWindow({}).length).toBeGreaterThan(0)
  })

  it('rejects an already-ended window', () => {
    const now = Date.parse('2026-11-24T10:00:00.000Z')
    const errors = validateExamPublishWindow({
      starts_at: '2026-11-24T08:00:00.000Z',
      ends_at: '2026-11-24T09:00:00.000Z',
      now,
    })
    expect(errors.some((e) => e.includes('结束时间必须晚于当前时间'))).toBe(true)
  })

  it('accepts an open window', () => {
    const now = Date.parse('2026-11-24T10:00:00.000Z')
    expect(
      validateExamPublishWindow({
        starts_at: '2026-11-24T09:00:00.000Z',
        ends_at: '2026-11-24T12:00:00.000Z',
        now,
      }),
    ).toEqual([])
  })
})

describe('validateRegisterInput', () => {
  const valid = {
    password: 'password1',
    real_name: '李四',
    phone: '13900139000',
    id_card: '110101200001011234',
    class_id: 1,
  }

  it('accepts a valid registration', () => {
    expect(validateRegisterInput(valid)).toEqual([])
  })

  it('rejects a malformed id_card', () => {
    const errors = validateRegisterInput({ ...valid, id_card: '123' })
    expect(errors.length).toBeGreaterThan(0)
  })

  it('rejects a short password', () => {
    const errors = validateRegisterInput({ ...valid, password: '123' })
    expect(errors.length).toBeGreaterThan(0)
  })

  it('rejects a malformed phone', () => {
    const errors = validateRegisterInput({ ...valid, phone: '12345' })
    expect(errors.length).toBeGreaterThan(0)
  })

  it('rejects missing class', () => {
    const errors = validateRegisterInput({ ...valid, class_id: 0 })
    expect(errors.length).toBeGreaterThan(0)
  })
})

describe('validateAdminRegisterInput', () => {
  const valid = {
    account: 'admin_zhang',
    password: 'password123',
    real_name: '张三',
    phone: '13800138000',
    id_card: '110101199001011234',
    department_id: 2,
  }

  it('accepts a complete admin profile', () => {
    expect(validateAdminRegisterInput(valid)).toEqual([])
  })

  it('rejects a bad phone number', () => {
    const errors = validateAdminRegisterInput({ ...valid, phone: '123' })
    expect(errors.some((e) => e.includes('手机号'))).toBe(true)
  })

  it('rejects a missing department', () => {
    const errors = validateAdminRegisterInput({ ...valid, department_id: 0 })
    expect(errors.some((e) => e.includes('部门'))).toBe(true)
  })
})
