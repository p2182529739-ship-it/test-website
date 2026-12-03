/**
 * Parser for the legacy question format where options are embedded in the
 * `content` field, e.g.
 *
 * ```
 * Which keyword?
 * A. int
 * B. float
 * C. return
 * ```
 *
 * The backend is planned to return structured `options` (BACKEND_REMEDIATION_PLAN
 * B1). Until then this parser is the source of truth for rendering choice
 * questions, so it must be covered by unit tests and kept in sync with the
 * backend-side parser.
 */

import type { ParsedContent, Question, QuestionOption } from '@/api/types'

/**
 * Matches an option line such as `A. text`, `A、text`, `A) text` or `A．text`.
 * The letter must be a single uppercase character.
 */
const OPTION_LINE = /^\s*([A-Z])\s*[.．、)）]\s*(.*)$/

/**
 * A real option list needs at least two entries. A single matching line is
 * far more likely to be prose ("A. Smith") than an option list.
 */
const MIN_OPTIONS = 2

/**
 * Parses a content string into a stem plus its options.
 *
 * Lines before the first option line form the stem head. Option lines must be
 * consecutive; the first non-option line after them ends the option list.
 * Anything after that (Markdown images, notes) is kept on the stem — Excel
 * import often appends `![题目图片](asset://…)` after A/B/C/D.
 */
export function parseQuestionContent(content: string): ParsedContent {
  if (!content) {
    return { stem: '', options: [] }
  }

  const lines = content.split(/\r?\n/)
  const stemHead: string[] = []
  const stemTail: string[] = []
  const options: QuestionOption[] = []
  let phase: 'head' | 'options' | 'tail' = 'head'

  for (const line of lines) {
    const match = OPTION_LINE.exec(line)

    if (phase === 'head') {
      if (match) {
        phase = 'options'
        options.push({ key: match[1] as string, text: (match[2] ?? '').trim() })
      } else {
        stemHead.push(line)
      }
      continue
    }

    if (phase === 'options') {
      if (match) {
        options.push({ key: match[1] as string, text: (match[2] ?? '').trim() })
      } else {
        phase = 'tail'
        stemTail.push(line)
      }
      continue
    }

    stemTail.push(line)
  }

  if (options.length < MIN_OPTIONS) {
    // Not an option list after all — treat the whole content as the stem.
    return { stem: content, options: [] }
  }

  return {
    stem: [...stemHead, ...stemTail].join('\n').trim(),
    options,
  }
}

/**
 * Removes the option lines from a content string, leaving only the stem.
 * Used when the backend already supplied structured options.
 * Keeps trailing non-option lines (Markdown images, notes) that often follow
 * the A/B/C/D block after Excel import.
 */
export function stripOptionLines(content: string): string {
  if (!content) return ''

  const lines = content.split(/\r?\n/)
  const stemLines: string[] = []

  for (const line of lines) {
    if (OPTION_LINE.test(line)) {
      continue
    }
    stemLines.push(line)
  }

  return stemLines.join('\n').trim()
}

/**
 * Resolves the displayable content of a question.
 *
 * Prefers the structured `options` provided by the backend and falls back to
 * parsing `content` for legacy records.
 */
export function resolveQuestionContent(question: Question): ParsedContent {
  const structured = question.options

  if (structured && structured.length >= MIN_OPTIONS) {
    return {
      stem: stripOptionLines(question.content),
      options: structured,
    }
  }

  return parseQuestionContent(question.content)
}
