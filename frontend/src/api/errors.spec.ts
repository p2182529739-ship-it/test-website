/**
 * Error normalization tests.
 */

import { describe, expect, it } from 'vitest'

import { ApiError, mapErrorMessage, normalizeError, toImportErrorMessage } from './errors'

describe('mapErrorMessage', () => {
  it('maps a 401 with invalid credentials to a login-specific message', () => {
    expect(mapErrorMessage(401, 'Invalid credentials')).toBe('用户名或密码错误')
  })

  it('maps an expired token to a re-login prompt', () => {
    expect(mapErrorMessage(401, 'Invalid or expired token')).toBe('登录状态已失效，请重新登录')
  })

  it('maps a 403 to a permission message', () => {
    expect(mapErrorMessage(403, 'Admin access required')).toBe('没有权限执行该操作')
  })

  it('maps a 404 to a not-found message', () => {
    expect(mapErrorMessage(404, 'Exam not found')).toBe('资源不存在或已被删除')
  })

  it('maps the timeout conflict to a specific message', () => {
    expect(mapErrorMessage(409, 'Time is up; this attempt has been closed')).toBe(
      '考试时间已结束，本次作答已关闭',
    )
  })

  it('maps the published-exam conflict', () => {
    expect(mapErrorMessage(409, 'Only draft exams can be modified or deleted')).toBe(
      '只有草稿状态的考试才能修改',
    )
  })

  it('maps the duplicate-question conflict', () => {
    expect(
      mapErrorMessage(409, 'Question already added to this exam, or position is already used'),
    ).toBe('题目重复或题号已被占用')
  })

  it('maps schedule-required publish error', () => {
    expect(mapErrorMessage(400, '发布前必须设置考试开始时间和结束时间')).toBe(
      '发布前必须设置考试开始时间和结束时间',
    )
  })

  it('maps exam-code invalid error', () => {
    expect(mapErrorMessage(404, '考试码无效或已停用')).toBe('考试码无效或已停用')
  })

  it('maps participant denial', () => {
    expect(mapErrorMessage(403, '你不在本场考试的参加名单中')).toBe('你不在本场考试的参加名单中')
  })

  it('keeps richer exam-window Chinese details', () => {
    expect(mapErrorMessage(403, '考试已结束（截止时间 2026-11-24T01:00:00+00:00）')).toBe(
      '考试已结束（截止时间 2026-11-24T01:00:00+00:00）',
    )
    expect(mapErrorMessage(403, '考试尚未开始（开始时间 2026-11-24T12:00:00+00:00）')).toBe(
      '考试尚未开始（开始时间 2026-11-24T12:00:00+00:00）',
    )
    expect(mapErrorMessage(403, '考试已结束')).toBe('考试已结束')
  })

  it('maps the empty-exam publish error', () => {
    expect(mapErrorMessage(400, 'Cannot publish an exam without questions')).toBe(
      '考试没有题目，无法发布',
    )
  })

  it('flattens FastAPI validation errors', () => {
    const detail = [
      { loc: ['body', 'title'], msg: 'Field required', type: 'value_error.missing' },
      { loc: ['body', 'code'], msg: 'Not a valid string', type: 'type_error' },
    ]

    expect(mapErrorMessage(422, detail)).toContain('Field required')
  })

  it('keeps tag-in-use counts in the conflict message', () => {
    expect(mapErrorMessage(409, 'Tag is in use by 3 question(s) and 2 child tag(s)')).toBe(
      '该标签仍被 3 道题目和 2 个子标签引用，无法删除',
    )
  })

  it('maps non-empty class delete conflicts to a clear Chinese message', () => {
    expect(mapErrorMessage(409, '班级仍有学生，请先移出全部学生后再删除')).toBe(
      '班级仍有学生，请先移出全部学生后再删除',
    )
  })

  it('passes through unmatched Chinese 409 details instead of a generic conflict', () => {
    expect(mapErrorMessage(409, '仍有学生注册记录关联该班级，无法删除')).toBe(
      '仍有学生注册记录关联该班级，无法删除',
    )
  })

  it('surfaces import row errors from detail.errors', () => {
    const error = normalizeError({
      response: {
        status: 422,
        data: {
          detail: {
            message: '导入校验失败，未写入任何数据',
            errors: ['第 2 行标签不存在：C语言/数组', '第 5 行缺少必填列：answer'],
          },
        },
      },
    })
    expect(toImportErrorMessage(error)).toContain('第 2 行标签不存在：C语言/数组')
    expect(toImportErrorMessage(error)).toContain('第 5 行缺少必填列：answer')
  })

  it('falls back to the original detail when no rule matches', () => {
    expect(mapErrorMessage(418, 'Teapot')).toBe('Teapot')
  })

  it('falls back to a generic message when there is no detail', () => {
    expect(mapErrorMessage(500, undefined)).toBe('服务器内部错误，请稍后再试')
  })
})

describe('normalizeError', () => {
  it('returns an ApiError unchanged', () => {
    const original = new ApiError(404, 'X', '未找到')
    expect(normalizeError(original)).toBe(original)
  })

  it('normalizes an axios HTTP error', () => {
    const error = normalizeError({
      response: { status: 404, data: { detail: 'Question not found' } },
    })

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(404)
    expect(error.isNotFound).toBe(true)
    expect(error.message).toBe('资源不存在或已被删除')
  })

  it('normalizes the unified error envelope', () => {
    const error = normalizeError({
      response: {
        status: 409,
        data: { error: { code: 'CONFLICT', message: 'Time is up', details: null } },
      },
    })

    expect(error.code).toBe('CONFLICT')
    expect(error.message).toBe('考试时间已结束，本次作答已关闭')
  })

  it('normalizes a network failure', () => {
    const error = normalizeError({ code: 'ERR_NETWORK', message: 'Network Error' })

    expect(error.status).toBe(0)
    expect(error.isNetworkError).toBe(true)
    expect(error.message).toContain('网络连接失败')
  })

  it('normalizes a timeout', () => {
    const error = normalizeError({ code: 'ECONNABORTED', message: 'timeout' })

    expect(error.message).toContain('请求超时')
  })

  it('normalizes an aborted request as a timeout', () => {
    // The HTTP layer aborts requests with an AbortController, which axios
    // reports as ERR_CANCELED rather than ECONNABORTED.
    const error = normalizeError({ code: 'ERR_CANCELED', message: 'canceled' })

    expect(error.status).toBe(0)
    expect(error.code).toBe('ERR_CANCELED')
    expect(error.message).toContain('请求超时')
  })
})
