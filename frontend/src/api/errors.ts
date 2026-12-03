/**
 * Normalized API errors.
 *
 * The backend returns English `detail` strings. Every error surfaced to the
 * user goes through `mapErrorMessage` so the UI stays consistently Chinese
 * while preserving the original text as a fallback.
 */

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details?: unknown

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }

  /** True when the failure was caused by a network problem, not by HTTP. */
  get isNetworkError(): boolean {
    return this.status === 0
  }

  get isUnauthorized(): boolean {
    return this.status === 401
  }

  get isForbidden(): boolean {
    return this.status === 403
  }

  get isNotFound(): boolean {
    return this.status === 404
  }

  get isConflict(): boolean {
    return this.status === 409
  }

  get isValidationError(): boolean {
    return this.status === 422
  }
}

interface MessageRule {
  status: number
  match?: RegExp
  message: string
}

/**
 * Ordered rules. The first rule whose status matches — and whose optional
 * `match` regex hits — wins. More specific rules must come first.
 */
const MESSAGE_RULES: MessageRule[] = [
  // 401
  {
    status: 401,
    match: /invalid credentials/i,
    message: '用户名或密码错误',
  },
  { status: 401, message: '登录状态已失效，请重新登录' },

  // 403
  { status: 403, match: /管理员账号待审核/, message: '管理员账号待审核，请等待已有管理员通过后再登录' },
  { status: 403, match: /注册未通过审核/, message: '管理员注册未通过审核' },
  { status: 403, match: /仅已通过审核的管理员可审核/, message: '仅已通过审核的管理员可审核注册申请' },
  // Prefer the backend's Chinese detail when it already includes the schedule.
  { status: 403, match: /考试尚未开始/, message: '考试尚未开始' },
  { status: 403, match: /考试已结束/, message: '考试已结束' },
  { status: 403, match: /参加名单/, message: '你不在本场考试的参加名单中' },
  { status: 403, match: /无权参加该组织/, message: '无权参加该组织的考试' },
  { status: 403, match: /Only students can enter exams/i, message: '仅学生可以进入考试' },
  { status: 403, match: /Only students can use practice/i, message: '仅学生可以使用刷题功能' },
  { status: 403, message: '没有权限执行该操作' },

  // 404
  { status: 404, match: /考试码无效/, message: '考试码无效或已停用' },
  { status: 404, match: /考试链接无效/, message: '考试链接无效或已停用' },
  { status: 404, match: /Practice session not found|Knowledge module not found|Practice question not found/i, message: '练习记录或知识模块不存在' },
  { status: 404, message: '资源不存在或已被删除' },

  // 409 — each backend detail maps to a distinct message.
  {
    status: 409,
    match: /time is up/i,
    message: '考试时间已结束，本次作答已关闭',
  },
  {
    status: 409,
    match: /no longer accepting answers/i,
    message: '本次作答已结束，无法继续作答',
  },
  {
    status: 409,
    match: /already submitted this exam|only once/i,
    message: '该考试已交卷，每场考试仅可参加一次',
  },
  {
    status: 409,
    match: /submit the attempt before/i,
    message: '请先交卷再查看成绩',
  },
  {
    status: 409,
    match: /only draft exams can be modified/i,
    message: '只有草稿状态的考试才能修改',
  },
  {
    status: 409,
    match: /only draft exams can be published/i,
    message: '只有草稿状态的考试才能发布',
  },
  {
    status: 409,
    match: /already added to this exam|position is already used/i,
    message: '题目重复或题号已被占用',
  },
  {
    status: 409,
    match: /question code already exists|invalid reference/i,
    message: '题号已存在，或引用了不存在的关联数据',
  },
  {
    status: 409,
    match: /sibling tag with this name already exists/i,
    message: '同级已存在同名标签',
  },
  {
    status: 409,
    match: /Tag is in use by (\d+) question\(s\) and (\d+) child tag\(s\)/i,
    message: '该标签仍被题目或子标签引用，无法删除',
  },
  {
    status: 409,
    match: /referenced by an exam snapshot and cannot be permanently deleted/i,
    message: '该题目仍被考试快照引用，可留在回收站；历史考试不受影响，但不能彻底删除',
  },
  {
    status: 409,
    match: /referenced by practice history and cannot be permanently deleted/i,
    message: '该题目仍有刷题历史引用，可留在回收站；历史记录不受影响，但不能彻底删除',
  },
  {
    status: 409,
    match: /referenced by an exam and cannot be permanently deleted/i,
    message: '该题目已被考试引用，无法彻底删除（可先移入回收站）',
  },
  {
    status: 409,
    match: /referenced by practice answers and cannot be permanently deleted/i,
    message: '该题目已有刷题作答记录，无法彻底删除（可先移入回收站）',
  },
  {
    status: 409,
    match: /removed from the bank and can no longer be answered/i,
    message: '该题目已从题库移除，无法继续作答；历史练习记录仍可查看',
  },
  {
    status: 409,
    match: /still referenced by other records/i,
    message: '仍被其他业务数据引用，无法彻底删除',
  },
  {
    status: 409,
    match: /has attempt records and cannot be permanently deleted/i,
    message: '该考试已有作答记录，仅主管部门管理员可彻底删除',
  },
  {
    status: 409,
    match: /used by a published exam/i,
    message: '该题目已被已发布的考试引用，无法进行此类修改',
  },
  {
    status: 409,
    match: /班级名称已存在/,
    message: '同组织下班级名称已存在',
  },
  {
    status: 409,
    match: /班级仍有学生|班级仍有成员|请先将学生|请先移出/,
    message: '班级仍有学生，请先移出全部学生后再删除',
  },
  {
    status: 409,
    match: /学生注册记录关联该班级/,
    message: '仍有学生注册记录关联该班级，无法删除',
  },
  {
    status: 409,
    match: /待审改班申请/,
    message: '存在待审改班申请，请先处理后再删除该班级',
  },
  {
    status: 409,
    match: /班级仍被其他业务数据引用/,
    message: '班级仍被其他业务数据引用，无法删除',
  },
  {
    status: 409,
    match: /该申请已审核/,
    message: '该申请已审核，不能重复操作',
  },
  {
    status: 409,
    match: /请直接登录/,
    message: '该账号已注册，请直接登录',
  },
  {
    status: 409,
    match: /手机号已被注册为登录账号|手机号或身份证号已被注册|手机号已被注册|身份证号已被注册|该身份证号已完成注册|该身份证号已有待审核/,
    message: '手机号或身份证号已被注册，请直接登录',
  },
  {
    status: 409,
    match: /账号、手机号或身份证号已被注册|账号已存在/,
    message: '账号、手机号或身份证号已被注册',
  },
  {
    status: 409,
    match: /unfinished practice session/i,
    message: '开始新练习时将自动结束未完成的练习',
  },

  {
    status: 409,
    match: /No questions match/i,
    message: '当前筛选条件下没有可练习题目',
  },
  {
    status: 409,
    match: /already finished|already submitted; move/i,
    message: '该题已提交或练习已结束',
  },
  // Prefer backend Chinese detail when no specific rule matched.
  {
    status: 409,
    match: /.*/,
    message: '当前状态不允许该操作，请刷新后重试',
  },

  // 400
  {
    status: 400,
    match: /without questions/i,
    message: '考试没有题目，无法发布',
  },
  {
    status: 400,
    match: /发布前必须设置考试开始时间/,
    message: '发布前必须设置考试开始时间和结束时间',
  },
  { status: 400, message: '请求无法处理' },

  {
    status: 422,
    match: /Only \d+ question\(s\) available|cannot pad with duplicates/i,
    message: '可练习题目不足所选数量，请减少题量（不会重复抽题）',
  },
  {
    status: 422,
    match: /Duplicate question type and difficulty rule|同一题型和难度组合只能配置一条规则/i,
    message: '同一题型和难度组合只能配置一条规则，请合并数量或删除重复行',
  },
  {
    status: 422,
    match: /unrestricted difficulty rule cannot be combined|不能同时配置.“不限难度”.和具体难度/i,
    message: '同一题型不能同时配置“不限难度”和具体难度规则',
  },
  {
    status: 422,
    match: /考试结束时间必须晚于当前时间/,
    message: '考试结束时间必须晚于当前时间，请调整时间窗口后再发布',
  },
  {
    status: 422,
    match: /考试开始时间必须早于结束时间/,
    message: '考试开始时间必须早于结束时间',
  },
  // 422 — the generic message applies only when no field-level detail
  // is available; otherwise the backend's per-field message is more useful.
  {
    status: 422,
    match: /.*/,
    message: '表单校验未通过，请检查输入内容',
  },

  // 405 / 415
  { status: 405, message: '不支持的请求方法' },
  { status: 415, message: '不支持的数据格式' },

  // 429
  { status: 429, message: '操作过于频繁，请稍后再试' },

  // 5xx
  { status: 500, message: '服务器内部错误，请稍后再试' },
  { status: 502, message: '网关错误，请稍后再试' },
  { status: 503, message: '服务暂时不可用，请稍后再试' },
  { status: 504, message: '请求超时，请稍后再试' },
]

const GENERIC_BY_STATUS: Record<number, string> = {
  400: '请求无法处理',
  401: '登录状态已失效，请重新登录',
  403: '没有权限执行该操作',
  404: '资源不存在或已被删除',
  409: '当前状态不允许该操作，请刷新后重试',
  422: '表单校验未通过，请检查输入内容',
  429: '操作过于频繁，请稍后再试',
  500: '服务器内部错误，请稍后再试',
}

function normalizeDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg, type}, ...]
    return detail
      .map((item) => {
        if (item && typeof item === 'object' && 'msg' in item) {
          return String((item as { msg: unknown }).msg)
        }
        return String(item)
      })
      .join('; ')
  }
  if (detail && typeof detail === 'object') {
    const record = detail as {
      message?: unknown
      errors?: unknown
      expected?: unknown
      also_accepted?: unknown
      actual?: unknown
    }
    const parts: string[] = []
    if (record.message != null && String(record.message).trim()) {
      parts.push(String(record.message))
    }
    if (Array.isArray(record.errors)) {
      parts.push(...record.errors.map((item) => String(item)).filter(Boolean))
    }
    if (Array.isArray(record.actual) && record.actual.length) {
      parts.push(`当前表头：${record.actual.map(String).join(' | ')}`)
    }
    if (Array.isArray(record.expected) && record.expected.length) {
      parts.push(`期望表头：${record.expected.map(String).join(' | ')}`)
    }
    if (Array.isArray(record.also_accepted) && record.also_accepted.length) {
      parts.push(`或旧版表头：${record.also_accepted.map(String).join(' | ')}`)
    }
    if (parts.length) return parts.join('\n')
  }
  return ''
}

/** Prefer multi-line import/validation details when present. */
export function toImportErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = error.details
    const normalized = normalizeDetail(detail)
    if (normalized) return normalized
    return error.message
  }
  return toErrorMessage(error)
}

/**
 * Pulls out the text used to match against the message rules.
 *
 * Both the legacy `{ detail: "..." }` shape and the unified
 * `{ error: { message: "..." } }` envelope are supported.
 */
function extractMatchText(payload: unknown): string {
  if (!payload || typeof payload !== 'object') return ''

  const record = payload as Record<string, unknown>

  const error = record.error
  if (error && typeof error === 'object' && 'message' in error) {
    return normalizeDetail((error as { message: unknown }).message)
  }

  if ('detail' in record) {
    return normalizeDetail(record.detail)
  }

  return ''
}

/**
 * Maps an HTTP status plus the backend detail onto a user-facing Chinese
 * message. Falls back to the original detail, then to a generic message.
 */
export function mapErrorMessage(status: number, detail: unknown): string {
  const normalized = normalizeDetail(detail)
  return mapErrorMessageFromText(status, normalized)
}

/**
 * Same as `mapErrorMessage` but matches the rules against already extracted
 * text. Used by `normalizeError`, which needs to look inside the unified
 * error envelope.
 */
export function mapErrorMessageFromText(status: number, text: string): string {
  for (const rule of MESSAGE_RULES) {
    if (rule.status !== status) continue
    if (!rule.match) return rule.message
    if (text && rule.match.test(text)) {
      // A rule with a catch-all pattern is the last resort, so prefer the
      // original text when it carries more specific information.
      if (rule.match.source === '.*' && text) return text
      // Backend may already return a Chinese detail that extends the mapped phrase
      // (e.g.「考试已结束（截止时间 …）」); keep the richer text.
      if (text.startsWith(rule.message) && text.length > rule.message.length) {
        return text
      }
      const match = text.match(rule.match)
      if (match && /Tag is in use by/i.test(text) && match[1] != null && match[2] != null) {
        return `该标签仍被 ${match[1]} 道题目和 ${match[2]} 个子标签引用，无法删除`
      }
      return rule.message
    }
  }

  if (text) return text
  return GENERIC_BY_STATUS[status] ?? `请求失败（${status}）`
}

function extractCode(payload: unknown, status: number): string {
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>
    // New unified format: { error: { code, message, details } }
    const error = record.error
    if (error && typeof error === 'object' && 'code' in error) {
      return String((error as { code: unknown }).code)
    }
    // Legacy FastAPI format
    if (typeof record.code === 'string') return record.code
    if (typeof record.detail === 'string') return record.detail
  }
  return `HTTP_${status}`
}

function extractDetails(payload: unknown): unknown {
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>
    const error = record.error
    if (error && typeof error === 'object' && 'details' in error) {
      return (error as { details: unknown }).details
    }
    if ('detail' in record) return record.detail
  }
  return undefined
}

interface AxiosLikeError {
  response?: {
    status?: number
    data?: unknown
  }
  code?: string
  message?: string
  request?: unknown
}

const NETWORK_ERROR_CODES = new Set([
  'ERR_NETWORK',
  'ECONNABORTED',
  'ETIMEDOUT',
  'ECONNREFUSED',
  'ENOTFOUND',
])

/**
 * Converts any thrown value into an `ApiError`.
 *
 * Handles:
 *  - axios HTTP errors (including the unified `{ error: {...} }` envelope)
 *  - network failures and timeouts (status 0)
 *  - values that are already `ApiError`
 */
export function normalizeError(error: unknown): ApiError {
  if (error instanceof ApiError) return error

  const axiosError = error as AxiosLikeError
  const status = axiosError?.response?.status

  if (typeof status === 'number') {
    const payload = axiosError.response?.data
    const detail = extractDetails(payload)
    // Match the rules against the raw backend text so the specific rules
    // (timeout, published exam, ...) are honoured in both payload shapes.
    const matchText = extractMatchText(payload)
    const message = matchText
      ? mapErrorMessageFromText(status, matchText)
      : mapErrorMessage(status, detail)

    return new ApiError(status, extractCode(payload, status), message, detail)
  }

  // No response: network error, timeout, or cancellation.
  const code = axiosError?.code ?? ''
  if (code === 'ERR_CANCELED') {
    // The request was aborted by our own timeout controller.
    return new ApiError(0, code, '请求超时，请检查网络后重试')
  }
  if (NETWORK_ERROR_CODES.has(code)) {
    const message =
      code === 'ECONNABORTED' || code === 'ETIMEDOUT'
        ? '请求超时，请检查网络后重试'
        : '网络连接失败，请检查网络后重试'
    return new ApiError(0, code || 'NETWORK_ERROR', message)
  }

  const fallback = axiosError?.message ?? '请求失败，请稍后再试'
  return new ApiError(0, 'UNKNOWN_ERROR', fallback)
}

/** Extracts a readable message from any thrown value. */
export function toErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '请求失败，请稍后再试'
}
