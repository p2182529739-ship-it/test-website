/**
 * Personal wrong-question book built from practice history.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">错题集</h2>
        <p class="ts-page-subtitle">{{ total }} 道</p>
      </div>
      <div>
        <el-button @click="goHistory">练习记录</el-button>
        <el-button type="primary" :disabled="total === 0" :loading="starting" @click="startRetry">
          错题重练
        </el-button>
      </div>
    </div>

    <el-card shadow="never" class="wrong-book__filters">
      <div class="ts-toolbar">
        <el-select
          v-model="questionType"
          clearable
          placeholder="全部题型"
          style="width: 160px"
          @change="reload"
        >
          <el-option
            v-for="type in PRACTICE_TYPES"
            :key="type"
            :label="questionTypeLabel(type)"
            :value="type"
          />
        </el-select>
        <el-select
          v-model="difficulty"
          clearable
          placeholder="全部难度"
          style="width: 140px"
          @change="reload"
        >
          <el-option
            v-for="level in DIFFICULTIES"
            :key="level"
            :label="difficultyLabel(level)"
            :value="level"
          />
        </el-select>
      </div>
    </el-card>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never">
      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无错题"
        description="练习答错的题目会自动收录，方便针对性重练。"
        action-label="去练习"
        @action="goPractice"
      />
      <div v-else class="wrong-book__list">
        <article v-for="item in items" :key="item.question_id" class="wrong-book__item">
          <header class="wrong-book__item-header">
            <div class="wrong-book__item-meta">
              <el-tag :type="questionTypeTag(item.type)" effect="plain" size="small">
                {{ questionTypeLabel(item.type) }}
              </el-tag>
              <el-tag :type="difficultyTag(item.difficulty)" effect="light" size="small">
                {{ difficultyLabel(item.difficulty) }}
              </el-tag>
              <span class="ts-mono">{{ item.question_code }}</span>
              <span class="wrong-book__miss">错过 {{ item.wrong_count }} 次</span>
            </div>
            <span class="ts-mono">{{ formatDateTime(item.last_wrong_at) }}</span>
          </header>
          <h3>{{ item.title }}</h3>
          <QuestionContent
            :content="item.content"
            :type="item.type"
            :options="item.options"
            :model-value="item.last_my_answer"
          />
          <div class="wrong-book__reveal">
            <p>
              <strong>我的答案：</strong>
              {{ formatAnswer(item.type, item.last_my_answer) }}
            </p>
            <p>
              <strong>正确答案：</strong>
              {{ formatAnswer(item.type, item.correct_answer) }}
            </p>
            <p v-if="item.explanation">
              <strong>解析：</strong>
              {{ item.explanation }}
            </p>
          </div>
          <div class="wrong-book__item-actions">
            <el-button type="primary" link @click="goSolo(item.question_id)">单题重练</el-button>
            <el-button
              link
              :loading="masteringId === item.question_id"
              @click="handleMaster(item.question_id)"
            >
              移出错题本
            </el-button>
          </div>
        </article>
      </div>

      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ElMessage } from 'element-plus'

import { toErrorMessage } from '@/api/errors'
import { listWrongQuestions, masterWrongQuestion } from '@/api/practice'
import type { Difficulty, QuestionType, WrongQuestion } from '@/api/types'
import QuestionContent from '@/components/question/QuestionContent.vue'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { RoutePaths } from '@/router/routes'
import { usePracticeStore } from '@/stores/practice'
import { formatAnswer, formatDateTime } from '@/utils/format'
import {
  DIFFICULTIES,
  difficultyLabel,
  difficultyTag,
  questionTypeLabel,
  questionTypeTag,
} from '@/utils/questionType'

const PRACTICE_TYPES: QuestionType[] = [
  'SINGLE_CHOICE',
  'MULTIPLE_CHOICE',
  'TRUE_FALSE',
  'FILL_BLANK',
  'PROGRAMMING',
]

const router = useRouter()
const practice = usePracticeStore()

const items = ref<WrongQuestion[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const loading = ref(false)
const starting = ref(false)
const masteringId = ref<number | null>(null)
const error = ref('')
const questionType = ref<QuestionType | ''>('')
const difficulty = ref<Difficulty | ''>('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listWrongQuestions({
      page: page.value,
      page_size: pageSize.value,
      question_type: questionType.value,
      difficulty: difficulty.value,
    })
    items.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function reload(): void {
  page.value = 1
  void load()
}

function handlePageChange(value: number): void {
  page.value = value
  void load()
}

async function startRetry(): Promise<void> {
  starting.value = true
  error.value = ''
  try {
    const count = Math.min(total.value, 20)
    const session = await practice.start({
      count,
      feedback_mode: 'IMMEDIATE',
      from_wrong_book: true,
      question_type: questionType.value || null,
      difficulty: difficulty.value || null,
    })
    await router.push(RoutePaths.practiceSession(session.id))
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    starting.value = false
  }
}

function goPractice(): void {
  void router.push(RoutePaths.practice)
}

function goHistory(): void {
  void router.push(RoutePaths.practiceHistory)
}

function goSolo(questionId: number): void {
  void router.push(RoutePaths.practiceQuestion(questionId))
}

async function handleMaster(questionId: number): Promise<void> {
  masteringId.value = questionId
  try {
    await masterWrongQuestion(questionId)
    ElMessage.success('已移出错题本')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    masteringId.value = null
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.wrong-book {
  &__filters {
    margin-bottom: 16px;
  }

  &__list {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  &__item-actions {
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }

  &__item {
    padding-bottom: 16px;
    border-bottom: 1px solid var(--ts-border-color);

    &:last-child {
      border-bottom: none;
      padding-bottom: 0;
    }

    h3 {
      margin: 10px 0 12px;
      font-size: 16px;
    }
  }

  &__item-header {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  &__item-meta {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }

  &__miss {
    font-size: 12px;
    color: var(--el-color-danger);
  }

  &__reveal {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 14px;
    line-height: 1.7;

    p {
      margin: 0;
    }
  }
}
</style>
