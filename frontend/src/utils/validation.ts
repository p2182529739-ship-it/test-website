/**
 * Validation rules mirrored from the backend's `QuestionIn.check_question`
 * (`backend/app/question_schemas.py`).
 *
 * The frontend validates only to catch mistakes early and avoid a pointless
 * round trip. It must never be more permissive than the backend — if in doubt,
 * reject locally.
 */

import type { QuestionInput, QuestionType } from '@/api/types'

/** Matches the backend's planned `question_code` constraint. */
export const QUESTION_CODE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$/

export const USERNAME_PATTERN = /^[a-zA-Z0-9_]+$/

export const MAX_POSITION = 999
export const MAX_SCORE = 1000
export const MAX_DURATION_MINUTES = 1440

/**
 * Validates a question payload against the backend rules.
 *
 * Returns a list of human-readable error messages. An empty list means the
 * payload is acceptable.
 */
export function validateQuestionInput(input: QuestionInput): string[] {
  const errors: string[] = []

  if (!input.question_code?.trim()) {
    errors.push('题号不能为空')
  } else if (!QUESTION_CODE_PATTERN.test(input.question_code)) {
    errors.push('题号只能包含字母、数字、下划线、点和短横线，且以字母或数字开头')
  } else if (input.question_code.length > 40) {
    errors.push('题号长度不能超过 40 个字符')
  }

  if (!input.title?.trim()) {
    errors.push('标题不能为空')
  } else if (input.title.length > 255) {
    errors.push('标题长度不能超过 255 个字符')
  }

  if (!input.content?.trim()) {
    errors.push('题干不能为空')
  }

  // tag_ids must be unique positive integers.
  const tagIds = input.tag_ids ?? []
  if (new Set(tagIds).size !== tagIds.length) {
    errors.push('标签不能重复选择')
  }
  if (tagIds.some((id) => !Number.isInteger(id) || id < 1)) {
    errors.push('标签参数无效')
  }
  if (tagIds.length > 50) {
    errors.push('标签数量不能超过 50 个')
  }

  errors.push(...validateAnswerForType(input.type, input.answer))
  errors.push(...validateProgrammingConfig(input))

  return errors
}

/**
 * Validates that the answer matches the question type, mirroring the
 * backend's per-type checks.
 */
export function validateAnswerForType(type: QuestionType, answer: unknown): string[] {
  const errors: string[] = []

  switch (type) {
    case 'SINGLE_CHOICE': {
      if (typeof answer !== 'string' || !answer.trim()) {
        errors.push('单选题必须选择一个选项')
      }
      break
    }

    case 'MULTIPLE_CHOICE': {
      if (!Array.isArray(answer) || answer.length === 0) {
        errors.push('多选题必须至少选择一个选项')
      } else if (!answer.every((item) => typeof item === 'string' && item.trim())) {
        errors.push('多选题答案格式无效')
      } else if (new Set(answer).size !== answer.length) {
        errors.push('多选题答案不能重复')
      }
      break
    }

    case 'TRUE_FALSE': {
      if (typeof answer !== 'boolean') {
        errors.push('判断题答案必须是正确或错误')
      }
      break
    }

    case 'FILL_BLANK': {
      if (typeof answer === 'string') {
        if (!answer.trim()) errors.push('填空题答案不能为空')
      } else if (Array.isArray(answer)) {
        if (answer.length === 0) {
          errors.push('填空题答案不能为空')
        } else if (!answer.every((item) => typeof item === 'string' && item.trim())) {
          errors.push('填空题答案格式无效')
        }
      } else {
        errors.push('填空题答案格式无效')
      }
      break
    }

    case 'PROGRAMMING': {
      if (answer !== null) {
        errors.push('编程题答案必须为空')
      }
      break
    }

    case 'SHORT_ANSWER': {
      if (typeof answer !== 'string' || !answer.trim()) {
        errors.push('问答题必须填写参考答案')
      }
      break
    }
  }

  return errors
}

/**
 * Validates the programming configuration block against the backend rules.
 */
export function validateProgrammingConfig(input: QuestionInput): string[] {
  const errors: string[] = []
  const programming = input.programming

  if (input.type === 'PROGRAMMING') {
    if (!programming) {
      errors.push('编程题必须配置评测参数')
      return errors
    }

    const languages = programming.allowed_languages ?? []
    if (languages.length === 0) {
      errors.push('编程题至少需要一种允许的语言')
    } else if (languages.length > 20) {
      errors.push('允许的语言数量不能超过 20 种')
    } else if (new Set(languages).size !== languages.length) {
      errors.push('允许的语言不能重复')
    } else if (languages.some((lang) => !lang.trim())) {
      errors.push('允许的语言不能为空')
    }

    if (programming.time_limit_ms < 1 || programming.time_limit_ms > 120000) {
      errors.push('时间限制需在 1 毫秒到 120 秒之间')
    }
    if (programming.memory_limit_kb < 1024 || programming.memory_limit_kb > 1048576) {
      errors.push('内存限制需在 1 MB 到 1024 MB 之间')
    }

    const cases = programming.test_cases ?? []
    if (cases.length > 200) {
      errors.push('测试用例不能超过 200 个')
    }
    if (cases.some((tc) => tc.score < 0 || tc.score > 100000)) {
      errors.push('测试用例分值需在 0 到 100000 之间')
    }
    if (cases.some((tc) => tc.input_data.length > 100000)) {
      errors.push('测试用例输入不能超过 100000 个字符')
    }
    if (cases.some((tc) => tc.expected_output.length > 100000)) {
      errors.push('测试用例期望输出不能超过 100000 个字符')
    }

    return errors
  }

  // A non-programming question must not carry a programming configuration.
  if (programming) {
    errors.push('只有编程题才能配置评测参数')
  }

  return errors
}

/**
 * Validates the exam metadata fields.
 */
export function validateExamInput(input: {
  title: string
  description: string | null
  duration_minutes: number
  starts_at?: string | null
  ends_at?: string | null
}): string[] {
  const errors: string[] = []

  if (!input.title?.trim()) {
    errors.push('考试标题不能为空')
  } else if (input.title.length > 255) {
    errors.push('考试标题长度不能超过 255 个字符')
  }

  if (input.description && input.description.length > 10000) {
    errors.push('考试说明长度不能超过 10000 个字符')
  }

  if (!Number.isInteger(input.duration_minutes)) {
    errors.push('考试时长必须是整数')
  } else if (input.duration_minutes < 1 || input.duration_minutes > MAX_DURATION_MINUTES) {
    errors.push(`考试时长需在 1 到 ${MAX_DURATION_MINUTES} 分钟之间`)
  }

  if (input.starts_at && input.ends_at) {
    const starts = Date.parse(input.starts_at)
    const ends = Date.parse(input.ends_at)
    if (Number.isNaN(starts) || Number.isNaN(ends)) {
      errors.push('考试时间格式无效')
    } else if (starts >= ends) {
      errors.push('考试开始时间必须早于结束时间')
    }
  } else if (input.starts_at || input.ends_at) {
    errors.push('开始时间与结束时间需同时填写')
  }

  return errors
}

/** Extra checks before publish: window must still be open. */
export function validateExamPublishWindow(input: {
  starts_at?: string | null
  ends_at?: string | null
  now?: number
}): string[] {
  const errors: string[] = []
  if (!input.starts_at || !input.ends_at) {
    errors.push('发布前必须设置考试开始时间和结束时间')
    return errors
  }
  const starts = Date.parse(input.starts_at)
  const ends = Date.parse(input.ends_at)
  const now = input.now ?? Date.now()
  if (Number.isNaN(starts) || Number.isNaN(ends)) {
    errors.push('考试时间格式无效')
  } else if (starts >= ends) {
    errors.push('考试开始时间必须早于结束时间')
  } else if (ends <= now) {
    errors.push('考试结束时间必须晚于当前时间，请调整时间窗口后再发布')
  }
  return errors
}

/**
 * Validates student registration against the backend's `RegisterRequest`.
 */
export function validateRegisterInput(input: {
  password: string
  real_name: string
  phone: string
  id_card: string
  class_id: number
}): string[] {
  const errors: string[] = []

  if (!input.real_name?.trim()) {
    errors.push('姓名不能为空')
  } else if (input.real_name.trim().length < 2 || input.real_name.trim().length > 50) {
    errors.push('姓名长度需在 2 到 50 个字符之间')
  }

  if (!input.phone?.trim()) {
    errors.push('手机号不能为空')
  } else if (!/^1\d{10}$/.test(input.phone.trim())) {
    errors.push('手机号须为 11 位中国大陆号码')
  }

  if (!input.id_card?.trim()) {
    errors.push('身份证号不能为空')
  } else if (!/^\d{17}[\dXx]$/.test(input.id_card.trim())) {
    errors.push('身份证号格式不正确')
  }

  if (!input.class_id || input.class_id <= 0) {
    errors.push('请选择班级')
  }

  if (!input.password) {
    errors.push('密码不能为空')
  } else if (input.password.length < 8 || input.password.length > 128) {
    errors.push('密码长度需在 8 到 128 个字符之间')
  }

  return errors
}

/** Validates admin registration against `AdminRegisterRequest`. */
export function validateAdminRegisterInput(input: {
  account: string
  password: string
  real_name: string
  phone: string
  id_card: string
  department_id: number
}): string[] {
  const errors: string[] = []

  if (!input.account?.trim()) {
    errors.push('账号不能为空')
  } else if (input.account.length < 3 || input.account.length > 50) {
    errors.push('账号长度需在 3 到 50 个字符之间')
  } else if (!USERNAME_PATTERN.test(input.account)) {
    errors.push('账号只能包含字母、数字和下划线')
  }

  if (!input.password) {
    errors.push('密码不能为空')
  } else if (input.password.length < 8 || input.password.length > 128) {
    errors.push('密码长度需在 8 到 128 个字符之间')
  }

  if (!input.real_name?.trim()) {
    errors.push('姓名不能为空')
  } else if (input.real_name.trim().length < 2 || input.real_name.trim().length > 50) {
    errors.push('姓名长度需在 2 到 50 个字符之间')
  }

  if (!input.phone?.trim()) {
    errors.push('手机号不能为空')
  } else if (!/^1\d{10}$/.test(input.phone.trim())) {
    errors.push('手机号须为 11 位中国大陆号码')
  }

  if (!input.id_card?.trim()) {
    errors.push('身份证号不能为空')
  } else if (!/^\d{17}[\dXx]$/.test(input.id_card.trim())) {
    errors.push('身份证号格式不正确')
  }

  if (!input.department_id || input.department_id <= 0) {
    errors.push('请选择部门')
  }

  return errors
}
