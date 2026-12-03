/**
 * Question bank state: filters, list and detail cache.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { getQuestion, listQuestions } from '@/api/questions'
import type { Difficulty, Page, Question, QuestionType } from '@/api/types'

export interface QuestionFilters {
  type: QuestionType | ''
  difficulty: Difficulty | ''
  tag_id: number | null
  stage_id: number | null
  category_id: number | null
  keyword: string
}

/** Detail cache lifetime in milliseconds. */
const DETAIL_TTL = 5 * 60 * 1000

interface CacheEntry {
  question: Question
  timestamp: number
}

export const useQuestionBankStore = defineStore('questionBank', () => {
  const items = ref<Question[]>([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref('')

  const filters = ref<QuestionFilters>({
    type: '',
    difficulty: '',
    tag_id: null,
    stage_id: null,
    category_id: null,
    keyword: '',
  })

  const detailCache = new Map<number, CacheEntry>()

  const isEmpty = computed(() => !loading.value && items.value.length === 0)

  function setFilter<K extends keyof QuestionFilters>(key: K, value: QuestionFilters[K]): void {
    filters.value[key] = value
  }

  function resetFilters(): void {
    filters.value = {
      type: '',
      difficulty: '',
      tag_id: null,
      stage_id: null,
      category_id: null,
      keyword: '',
    }
  }

  async function fetchList(params: { page: number; page_size: number }): Promise<Page<Question>> {
    loading.value = true
    error.value = ''

    try {
      const page = await listQuestions({
        ...params,
        type: filters.value.type,
        difficulty: filters.value.difficulty,
        tag_id: filters.value.tag_id,
        stage_id: filters.value.stage_id,
        category_id: filters.value.category_id,
        keyword: filters.value.keyword.trim() || undefined,
      })

      items.value = page.items
      total.value = page.total
      return page
    } catch (err) {
      error.value = err instanceof Error ? err.message : '题库加载失败'
      items.value = []
      total.value = 0
      throw err
    } finally {
      loading.value = false
    }
  }

  async function fetchDetail(questionId: number, force = false): Promise<Question> {
    const cached = detailCache.get(questionId)
    const isFresh = cached && Date.now() - cached.timestamp < DETAIL_TTL

    if (!force && isFresh && cached) {
      return cached.question
    }

    const question = await getQuestion(questionId)
    detailCache.set(questionId, { question, timestamp: Date.now() })
    return question
  }

  /** Invalidates a cached question after an edit. */
  function invalidate(questionId: number): void {
    detailCache.delete(questionId)
  }

  function clearCache(): void {
    detailCache.clear()
  }

  return {
    items,
    total,
    loading,
    error,
    filters,
    isEmpty,
    setFilter,
    resetFilters,
    fetchList,
    fetchDetail,
    invalidate,
    clearCache,
  }
})
