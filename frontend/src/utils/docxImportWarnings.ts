/**
 * Recompute DOCX import warnings from the current draft fields so alerts
 * clear once the user fills in the missing pieces.
 */

import type { DocxQuestionDraft } from '@/api/tags'

/** Matches backend `TITLE_PLACEHOLDER` — import does not auto-fill titles. */
export const TITLE_PLACEHOLDER = '待补充标题'

export function isTitlePlaceholder(title: string | null | undefined): boolean {
  const trimmed = (title || '').trim()
  return !trimmed || trimmed === TITLE_PLACEHOLDER
}

function hasAnswer(answer: DocxQuestionDraft['answer']): boolean {
  if (answer === null || answer === undefined) return false
  if (typeof answer === 'boolean') return true
  if (Array.isArray(answer)) return answer.length > 0
  return String(answer).trim().length > 0
}

function stemLooksEmpty(content: string): boolean {
  const trimmed = content.trim()
  return !trimmed || trimmed === '待补充题干'
}

/**
 * Returns the warnings that still apply to the edited question.
 * Informational parse hints that are no longer relevant are dropped.
 */
export function computeDocxQuestionWarnings(question: DocxQuestionDraft): string[] {
  const warnings: string[] = []
  const original = Array.isArray(question.warnings) ? question.warnings : []

  if (isTitlePlaceholder(question.title)) {
    warnings.push('标题待补充，入库前请管理员填写')
  }

  if (stemLooksEmpty(question.content || '')) {
    warnings.push('题干为空')
  }

  if (question.type === 'SINGLE_CHOICE' || question.type === 'MULTIPLE_CHOICE') {
    if (!hasAnswer(question.answer)) {
      warnings.push('没有识别到正确答案')
    }
  } else if (question.type === 'TRUE_FALSE') {
    if (typeof question.answer !== 'boolean') {
      warnings.push('判断题答案格式无法识别')
    }
  } else if (question.type === 'FILL_BLANK' || question.type === 'SHORT_ANSWER') {
    if (!hasAnswer(question.answer)) {
      warnings.push(
        question.type === 'SHORT_ANSWER' ? '没有识别到问答题参考答案' : '没有识别到填空题答案',
      )
    }
  } else if (question.type === 'PROGRAMMING') {
    const programming = question.programming
    const languages = programming?.allowed_languages ?? []
    const cases = programming?.test_cases ?? []
    const casesReady =
      cases.length > 0 &&
      cases.every((item) => item.input_data.trim() && item.expected_output.trim())
    if (!languages.length || !casesReady) {
      warnings.push('请确认允许语言和限制，并至少补充一组测试用例')
    }
  }

  const dupMode = question.on_duplicate || (question.force_import ? 'force_new' : null)
  if (question.is_duplicate && dupMode !== 'force_new' && dupMode !== 'update' && dupMode !== 'skip') {
    warnings.push(
      question.duplicate_of_code
        ? `与题库题目 ${question.duplicate_of_code} 内容完全相同，将进入审核队列（也可选更新原题）`
        : '内容与已有题目相同，将进入审核队列（也可选更新原题）',
    )
  }
  if (question.is_duplicate && dupMode === 'update') {
    warnings.push(
      question.duplicate_of_code
        ? `将覆盖更新原题 ${question.duplicate_of_code}（保留题号与历史考试快照）`
        : '将覆盖更新匹配到的原题（保留题号与历史考试快照）',
    )
  }
  if (question.is_duplicate && dupMode === 'skip') {
    warnings.push('本行重复题将跳过，不入库')
  }

  // Tag hint only while the user has not selected any system tags.
  if (
    original.some((item) => item.includes('识别到标签文本')) &&
    (!question.tag_ids || question.tag_ids.length === 0)
  ) {
    warnings.push('识别到标签文本，请在预览中选择系统标签')
  }

  // Keep option-related hints only when content still has no option lines.
  if (
    (question.type === 'SINGLE_CHOICE' || question.type === 'MULTIPLE_CHOICE') &&
    original.some((item) => item.includes('没有识别到选择题选项')) &&
    !/^\s*(?:[A-Z]\s*[.．、)）]|[（(]\s*[A-Z]\s*[)）])/m.test(question.content || '')
  ) {
    warnings.push('没有识别到选择题选项')
  }

  return warnings
}
