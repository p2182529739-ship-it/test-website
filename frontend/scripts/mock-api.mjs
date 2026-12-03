/**
 * Minimal mock API server for frontend smoke tests.
 *
 * Implements just enough of the backend contract to exercise the frontend
 * without a PostgreSQL instance. Run with:
 *
 *   node scripts/mock-api.mjs
 *
 * It listens on port 8000 so the Vite proxy picks it up unchanged.
 */

import { createServer } from 'node:http'

const PORT = 8000

const questions = [
  {
    id: 1,
    question_code: 'JS-001',
    type: 'SINGLE_CHOICE',
    title: '哪个关键字用于声明常量？',
    content: '哪个关键字用于声明常量？\nA. var\nB. const\nC. let\nD. function',
    options: [
      { key: 'A', text: 'var' },
      { key: 'B', text: 'const' },
      { key: 'C', text: 'let' },
      { key: 'D', text: 'function' },
    ],
    difficulty: 'EASY',
    created_at: '2026-10-01T08:00:00Z',
    tags: [{ id: 1, name: 'JavaScript', category: '语言' }],
    programming: null,
  },
  {
    id: 2,
    question_code: 'PY-002',
    type: 'MULTIPLE_CHOICE',
    title: '以下哪些是可变的？',
    content: '以下哪些是可变的？\nA. list\nB. tuple\nC. dict\nD. set',
    options: [
      { key: 'A', text: 'list' },
      { key: 'B', text: 'tuple' },
      { key: 'C', text: 'dict' },
      { key: 'D', text: 'set' },
    ],
    difficulty: 'MEDIUM',
    created_at: '2026-10-02T08:00:00Z',
    tags: [{ id: 2, name: 'Python', category: '语言' }],
    programming: null,
  },
  {
    id: 3,
    question_code: 'TF-003',
    type: 'TRUE_FALSE',
    title: 'HTTP 是无状态协议。',
    content: 'HTTP 是无状态协议。',
    options: [],
    difficulty: 'EASY',
    created_at: '2026-10-03T08:00:00Z',
    tags: [],
    programming: null,
  },
]

const exams = [
  {
    id: 1,
    title: '前端基础测验',
    description: '覆盖 JavaScript 与 Python 基础语法的入门测验。',
    duration_minutes: 30,
    status: 'PUBLISHED',
    created_by: 1,
    created_at: '2026-10-05T08:00:00Z',
  },
  {
    id: 2,
    title: '草稿考试',
    description: '尚未发布。',
    duration_minutes: 60,
    status: 'DRAFT',
    created_by: 1,
    created_at: '2026-10-06T08:00:00Z',
  },
]

const examQuestions = {
  1: [
    {
      question_id: 1,
      question_code: 'JS-001',
      type: 'SINGLE_CHOICE',
      title: '哪个关键字用于声明常量？',
      content: '哪个关键字用于声明常量？\nA. var\nB. const\nC. let\nD. function',
      options: [
        { key: 'A', text: 'var' },
        { key: 'B', text: 'const' },
        { key: 'C', text: 'let' },
        { key: 'D', text: 'function' },
      ],
      difficulty: 'EASY',
      position: 1,
      score: 10,
      programming: null,
    },
    {
      question_id: 2,
      question_code: 'PY-002',
      type: 'MULTIPLE_CHOICE',
      title: '以下哪些是可变的？',
      content: '以下哪些是可变的？\nA. list\nB. tuple\nC. dict\nD. set',
      options: [
        { key: 'A', text: 'list' },
        { key: 'B', text: 'tuple' },
        { key: 'C', text: 'dict' },
        { key: 'D', text: 'set' },
      ],
      difficulty: 'MEDIUM',
      position: 2,
      score: 15,
      programming: null,
    },
  ],
}

const attempts = new Map()
const attemptAnswers = new Map()

function json(res, status, body) {
  const payload = JSON.stringify(body)
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': '*',
    'Access-Control-Allow-Methods': '*',
  })
  res.end(payload)
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = ''
    req.on('data', (chunk) => (data += chunk))
    req.on('end', () => {
      try {
        resolve(data ? JSON.parse(data) : {})
      } catch {
        resolve({})
      }
    })
  })
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', `http://${req.headers.host}`)
  const path = url.pathname
  const method = req.method ?? 'GET'
  const auth = req.headers.authorization ?? ''

  if (method === 'OPTIONS') return json(res, 204, {})

  if (path === '/health') return json(res, 200, { status: 'ok' })

  if (path === '/api/auth/login') {
    const body = await readBody(req)
    if (body.username === 'admin' && body.password === 'admin123') {
      return json(res, 200, { access_token: 'mock-admin-token', token_type: 'bearer' })
    }
    if (body.username === 'student' && body.password === 'student123') {
      return json(res, 200, { access_token: 'mock-student-token', token_type: 'bearer' })
    }
    return json(res, 401, { detail: 'Invalid credentials' })
  }

  if (path === '/api/auth/register') {
    return json(res, 201, {
      id: 99,
      username: 'newuser',
      email: 'new@example.com',
      role: 'student',
      is_active: true,
    })
  }

  if (!auth.startsWith('Bearer ')) {
    return json(res, 401, { detail: 'Invalid or expired token' })
  }

  const isAdmin = auth === 'Bearer mock-admin-token'

  if (path === '/api/users/me') {
    return json(res, 200, {
      id: isAdmin ? 1 : 2,
      username: isAdmin ? 'admin' : 'student',
      email: isAdmin ? 'admin@example.com' : 'student@example.com',
      role: isAdmin ? 'admin' : 'student',
      is_active: true,
    })
  }

  if (path === '/api/tags') {
    return json(res, 200, [
      { id: 1, name: 'JavaScript', category: '语言' },
      { id: 2, name: 'Python', category: '语言' },
    ])
  }

  if (path === '/api/questions' && method === 'GET') {
    const type = url.searchParams.get('type')
    const keyword = url.searchParams.get('keyword')
    let items = questions
    if (type) items = items.filter((q) => q.type === type)
    if (keyword) {
      const kw = keyword.toLowerCase()
      items = items.filter(
        (q) =>
          q.title.toLowerCase().includes(kw) ||
          q.content.toLowerCase().includes(kw) ||
          q.question_code.toLowerCase().includes(kw),
      )
    }
    const withSolution = items.map((q) =>
      isAdmin ? { ...q, answer: 'B', explanation: 'const 用于声明块级常量。', created_by: 1 } : q,
    )
    return json(res, 200, {
      items: withSolution,
      total: withSolution.length,
      page: Number(url.searchParams.get('page') ?? 1),
      page_size: Number(url.searchParams.get('page_size') ?? 20),
    })
  }

  if (path.startsWith('/api/questions/')) {
    const id = Number(path.split('/').pop())
    const question = questions.find((q) => q.id === id)
    if (!question) return json(res, 404, { detail: 'Question not found' })
    return json(res, 200, isAdmin ? { ...question, answer: 'B', explanation: '解析', created_by: 1 } : question)
  }

  if (path === '/api/exams' && method === 'GET') {
    const visible = isAdmin ? exams : exams.filter((e) => e.status === 'PUBLISHED')
    return json(res, 200, {
      items: visible,
      total: visible.length,
      page: 1,
      page_size: 20,
    })
  }

  if (path.startsWith('/api/exams/') && path.endsWith('/questions')) {
    const examId = Number(path.split('/')[3])
    const items = examQuestions[examId] ?? []
    return json(res, 200, {
      exam_id: examId,
      items,
      total_questions: items.length,
      total_score: items.reduce((sum, item) => sum + item.score, 0),
    })
  }

  if (path.startsWith('/api/exams/') && path.endsWith('/attempts') && method === 'POST') {
    const examId = Number(path.split('/')[3])
    if (isAdmin) return json(res, 403, { detail: 'Only students can start an exam attempt' })
    const id = attempts.size + 100
    const attempt = {
      id,
      exam_id: examId,
      status: 'IN_PROGRESS',
      started_at: new Date().toISOString(),
      submitted_at: null,
      total_score: null,
      max_score: 25,
    }
    attempts.set(id, attempt)
    attemptAnswers.set(id, new Map())
    return json(res, 201, attempt)
  }

  const attemptMatch = path.match(/^\/api\/attempts\/(\d+)(\/answers|\/submit|\/result)?$/)
  if (attemptMatch) {
    const attemptId = Number(attemptMatch[1])
    const action = attemptMatch[2]
    const attempt = attempts.get(attemptId)
    if (!attempt) return json(res, 404, { detail: 'Attempt not found' })

    if (action === '/answers' && method === 'PUT') {
      const body = await readBody(req)
      attemptAnswers.get(attemptId).set(body.exam_question_id, body.answer)
      return json(res, 200, {
        exam_question_id: body.exam_question_id,
        answer: body.answer,
        earned_score: null,
        is_correct: null,
      })
    }

    if (action === '/submit' && method === 'POST') {
      const saved = attemptAnswers.get(attemptId)
      const items = examQuestions[attempt.exam_id] ?? []
      const answers = items.map((item) => {
        const submitted = saved.get(item.question_id) ?? null
        const correct = item.type === 'SINGLE_CHOICE' ? submitted === 'B' : null
        return {
          exam_question_id: item.question_id,
          position: item.position,
          title: item.title,
          type: item.type,
          answer: submitted,
          earned_score: correct === null ? null : correct ? item.score : 0,
          is_correct: correct,
        }
      })
      const total = answers.reduce(
        (sum, item) => sum + (item.earned_score ?? 0),
        0,
      )
      attempt.status = 'SUBMITTED'
      attempt.submitted_at = new Date().toISOString()
      attempt.total_score = total
      return json(res, 200, {
        attempt_id: attemptId,
        exam_id: attempt.exam_id,
        status: 'SUBMITTED',
        total_score: total,
        max_score: attempt.max_score,
        submitted_at: attempt.submitted_at,
        answers,
      })
    }

    if (action === '/result' && method === 'GET') {
      const saved = attemptAnswers.get(attemptId)
      const items = examQuestions[attempt.exam_id] ?? []
      const answers = items.map((item) => ({
        exam_question_id: item.question_id,
        position: item.position,
        title: item.title,
        type: item.type,
        answer: saved.get(item.question_id) ?? null,
        earned_score: null,
        is_correct: null,
      }))
      return json(res, 200, {
        attempt_id: attemptId,
        exam_id: attempt.exam_id,
        status: attempt.status,
        total_score: attempt.total_score,
        max_score: attempt.max_score,
        submitted_at: attempt.submitted_at,
        answers,
      })
    }

    return json(res, 200, { attempt, answers: [] })
  }

  if (path.startsWith('/api/exams/')) {
    const examId = Number(path.split('/')[3])
    const exam = exams.find((e) => e.id === examId)
    if (!exam) return json(res, 404, { detail: 'Exam not found' })
    if (!isAdmin && exam.status !== 'PUBLISHED') return json(res, 404, { detail: 'Exam not found' })
    return json(res, 200, exam)
  }

  return json(res, 404, { detail: 'Not found' })
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`mock api listening on http://127.0.0.1:${PORT}`)
  console.log('student: student / student123')
  console.log('admin:   admin / admin123')
})
