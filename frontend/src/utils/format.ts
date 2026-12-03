/**
 * Formatting helpers shared across views.
 */

import type { AnswerValue, QuestionType } from '@/api/types'

/**
 * Formats an ISO timestamp as a local date-time string.
 * Returns an em dash when the value is missing or unparsable.
 */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  )
}

/** Compact local date-time without seconds, for dense tables. */
export function formatDateTimeShort(value: string | null | undefined): string {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

/** Formats a duration in seconds as `MM:SS` (or `HH:MM:SS` past one hour). */
export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '00:00'

  const total = Math.floor(seconds)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = total % 60

  const pad = (n: number) => String(n).padStart(2, '0')
  return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(secs)}` : `${pad(minutes)}:${pad(secs)}`
}

/**
 * Renders an answer for display in the result table.
 */
export function formatAnswer(type: QuestionType, answer: AnswerValue): string {
  if (answer === null || answer === undefined) return '未作答'

  switch (type) {
    case 'TRUE_FALSE':
      return answer === true ? '正确' : '错误'

    case 'MULTIPLE_CHOICE':
      return Array.isArray(answer) ? answer.join('、') : String(answer)

    case 'PROGRAMMING':
      if (typeof answer === 'object' && answer !== null && 'code' in answer) {
        const code = (answer as { code?: unknown }).code
        return typeof code === 'string' && code.trim() ? '已提交代码' : '未作答'
      }
      return typeof answer === 'string' && answer.trim() ? '已提交代码' : '未作答'

    default:
      return typeof answer === 'string' ? answer || '未作答' : String(answer)
  }
}

/** Truncates long text for list previews. */
export function truncate(text: string, maxLength = 120): string {
  if (!text) return ''
  const normalized = text.replace(/\s+/g, ' ').trim()
  if (normalized.length <= maxLength) return normalized
  return `${normalized.slice(0, maxLength)}…`
}

/** Formats a score ratio as a percentage string. */
export function formatScoreRatio(score: number | null, max: number | null | undefined): string {
  if (score === null || max == null || !max) return '—'
  return `${((score / max) * 100).toFixed(1)}%`
}
