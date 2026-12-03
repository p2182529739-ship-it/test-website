/**
 * Content parser tests.
 *
 * These mirror the backend-side parser (BACKEND_REMEDIATION_PLAN B1) and
 * cover the legacy format where options are embedded in `content`.
 */

import { describe, expect, it } from 'vitest'

import type { Question } from '@/api/types'

import { parseQuestionContent, resolveQuestionContent, stripOptionLines } from './content'

function makeQuestion(content: string, options: Question['options'] = []): Question {
  return {
    id: 1,
    question_code: 'Q-001',
    type: 'SINGLE_CHOICE',
    title: 'Test',
    content,
    options,
    difficulty: 'EASY',
    created_at: '2026-01-01T00:00:00Z',
    tags: [],
    programming: null,
  }
}

describe('parseQuestionContent', () => {
  it('parses a stem with four lettered options', () => {
    const result = parseQuestionContent('Which keyword?\nA. int\nB. float\nC. return')

    expect(result.stem).toBe('Which keyword?')
    expect(result.options).toEqual([
      { key: 'A', text: 'int' },
      { key: 'B', text: 'float' },
      { key: 'C', text: 'return' },
    ])
  })

  it('parses Chinese punctuation variants', () => {
    const result = parseQuestionContent('题干\nA、选项一\nB、选项二')

    expect(result.options).toEqual([
      { key: 'A', text: '选项一' },
      { key: 'B', text: '选项二' },
    ])
  })

  it('parses the full-width dot variant', () => {
    const result = parseQuestionContent('题干\nA．选项一\nB．选项二')

    expect(result.options).toHaveLength(2)
    expect(result.options[0]).toEqual({ key: 'A', text: '选项一' })
  })

  it('parses the closing parenthesis variant', () => {
    const result = parseQuestionContent('题干\nA) 选项一\nB) 选项二')

    expect(result.options).toHaveLength(2)
  })

  it('keeps a multi-line stem intact', () => {
    const result = parseQuestionContent('第一行\n第二行\nA. x\nB. y')

    expect(result.stem).toBe('第一行\n第二行')
  })

  it('requires at least two options to treat the content as a list', () => {
    const result = parseQuestionContent('Smith went home.\nA. Yesterday')

    expect(result.options).toEqual([])
    expect(result.stem).toContain('Smith went home.')
  })

  it('returns the whole content as the stem when there are no options', () => {
    const result = parseQuestionContent('Just a question without options')

    expect(result.options).toEqual([])
    expect(result.stem).toBe('Just a question without options')
  })

  it('handles an empty string', () => {
    const result = parseQuestionContent('')

    expect(result.stem).toBe('')
    expect(result.options).toEqual([])
  })

  it('trims trailing whitespace from option text', () => {
    const result = parseQuestionContent('题干\nA.   int   \nB. float')

    expect(result.options[0]?.text).toBe('int')
  })

  it('stops collecting options at a non-option line', () => {
    const result = parseQuestionContent('题干\nA. one\nB. two\n说明文字\nC. three')

    expect(result.options).toHaveLength(2)
    expect(result.stem).toBe('题干\n说明文字\nC. three')
  })

  it('keeps markdown images that follow the option block', () => {
    const result = parseQuestionContent(
      '观察示意图\nA. 选项一\nB. 选项二\nC. 选项三\nD. 选项四\n![题目图片](asset://img_demo.png)',
    )

    expect(result.options).toHaveLength(4)
    expect(result.stem).toBe('观察示意图\n![题目图片](asset://img_demo.png)')
  })
})

describe('stripOptionLines', () => {
  it('removes the option lines and keeps the stem', () => {
    expect(stripOptionLines('题干\nA. x\nB. y')).toBe('题干')
  })

  it('keeps trailing image markdown after options', () => {
    expect(
      stripOptionLines('题干\nA. x\nB. y\n![题目图片](asset://img_demo.png)'),
    ).toBe('题干\n![题目图片](asset://img_demo.png)')
  })

  it('returns the content unchanged when there are no options', () => {
    expect(stripOptionLines('纯题干')).toBe('纯题干')
  })

  it('handles an empty string', () => {
    expect(stripOptionLines('')).toBe('')
  })
})

describe('resolveQuestionContent', () => {
  it('prefers the structured options supplied by the backend', () => {
    const question = makeQuestion('题干\nA. x\nB. y\n![题目图片](asset://img.png)', [
      { key: 'A', text: 'x' },
      { key: 'B', text: 'y' },
    ])

    const result = resolveQuestionContent(question)

    expect(result.stem).toBe('题干\n![题目图片](asset://img.png)')
    expect(result.options).toHaveLength(2)
  })

  it('falls back to parsing the content when no options are present', () => {
    const question = makeQuestion('题干\nA. x\nB. y', [])

    const result = resolveQuestionContent(question)

    expect(result.options).toHaveLength(2)
  })
})
