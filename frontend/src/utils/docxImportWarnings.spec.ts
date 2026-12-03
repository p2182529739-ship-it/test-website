import { describe, expect, it } from 'vitest'

import type { DocxQuestionDraft } from '@/api/tags'

import { computeDocxQuestionWarnings } from './docxImportWarnings'

function base(overrides: Partial<DocxQuestionDraft> = {}): DocxQuestionDraft {
  return {
    question_code: 'Q1',
    type: 'SINGLE_CHOICE',
    title: '标题',
    content: '待补充题干',
    difficulty: 'EASY',
    answer: null,
    explanation: null,
    tag_ids: [],
    programming: null,
    warnings: ['题干为空', '没有识别到正确答案'],
    ...overrides,
  }
}

describe('computeDocxQuestionWarnings', () => {
  it('clears stem and answer warnings after the user fills them', () => {
    const warnings = computeDocxQuestionWarnings(
      base({
        title: '已填写标题',
        content: '下列哪个正确？\nA. 1\nB. 2',
        answer: 'A',
        warnings: ['题干为空', '没有识别到正确答案'],
      }),
    )
    expect(warnings).toEqual([])
  })

  it('keeps title warning until a real title is set', () => {
    const pending = computeDocxQuestionWarnings(
      base({
        title: '待补充标题',
        content: '题干',
        answer: 'A',
        warnings: ['标题待补充，入库前请管理员填写'],
      }),
    )
    expect(pending.some((item) => item.includes('标题待补充'))).toBe(true)

    const filled = computeDocxQuestionWarnings(
      base({
        title: '中断嵌套',
        content: '题干',
        answer: 'A',
        warnings: ['标题待补充，入库前请管理员填写'],
      }),
    )
    expect(filled).toEqual([])
  })

  it('keeps programming warning until cases are complete', () => {
    const incomplete = computeDocxQuestionWarnings(
      base({
        type: 'PROGRAMMING',
        title: '编程题',
        content: '写一个函数',
        answer: null,
        programming: {
          allowed_languages: ['python3'],
          time_limit_ms: 2000,
          memory_limit_kb: 131072,
          test_cases: [{ input_data: '', expected_output: '1', is_public: false, score: 1 }],
        },
        warnings: ['请确认允许语言和限制，并至少补充一组测试用例'],
      }),
    )
    expect(incomplete.some((item) => item.includes('测试用例'))).toBe(true)

    const complete = computeDocxQuestionWarnings(
      base({
        type: 'PROGRAMMING',
        title: '编程题',
        content: '写一个函数',
        answer: null,
        programming: {
          allowed_languages: ['python3'],
          time_limit_ms: 2000,
          memory_limit_kb: 131072,
          test_cases: [{ input_data: '1', expected_output: '1', is_public: false, score: 1 }],
        },
        warnings: ['请确认允许语言和限制，并至少补充一组测试用例'],
      }),
    )
    expect(complete).toEqual([])
  })

  it('drops tag hint after tags are selected', () => {
    const warnings = computeDocxQuestionWarnings(
      base({
        title: '已填写',
        content: '题干',
        answer: 'A',
        tag_ids: [1],
        warnings: ['识别到标签文本，请在预览中选择系统标签'],
      }),
    )
    expect(warnings).toEqual([])
  })
})
