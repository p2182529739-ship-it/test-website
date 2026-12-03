/**
 * Practice bank list: filter by module/type/difficulty/status, open solo page.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">题库练习</h2>
        <p class="ts-page-desc">按状态筛选单题练习；套卷抽题请回刷题中心</p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.practice)">套卷练习</el-button>
        <el-button @click="router.push(RoutePaths.practiceWrong)">错题本</el-button>
      </div>
    </header>

    <el-card shadow="never" style="margin-bottom: 16px">
      <div class="ts-toolbar" style="flex-wrap: wrap; gap: 8px">
        <el-select
          v-model="questionType"
          clearable
          placeholder="全部可练题型"
          style="width: 180px"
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
        <el-select
          v-model="status"
          clearable
          placeholder="全部状态"
          style="width: 140px"
          @change="reload"
        >
          <el-option label="未做" value="UNSEEN" />
          <el-option label="做过" value="ATTEMPTED" />
          <el-option label="已通过" value="SOLVED" />
          <el-option label="已掌握" value="MASTERED" />
        </el-select>
        <el-checkbox v-model="objectiveOnly" @change="reload">仅客观题</el-checkbox>
      </div>
    </el-card>

    <el-card shadow="never" v-loading="loading" class="practice-bank__card">
      <Transition :name="pageFlipName" mode="out-in">
        <div :key="page">
          <el-table
            :data="items"
            empty-text="暂无题目"
            stripe
            size="small"
            class="practice-bank__table"
            @row-click="openSolo"
          >
            <el-table-column prop="question_code" label="题号" width="120" show-overflow-tooltip />
            <el-table-column prop="title" label="标题" min-width="220" show-overflow-tooltip />
            <el-table-column label="题型" width="100">
              <template #default="{ row }">{{ questionTypeLabel(row.type) }}</template>
            </el-table-column>
            <el-table-column label="难度" width="90">
              <template #default="{ row }">
                <el-tag :type="difficultyTag(row.difficulty)" size="small" effect="plain">
                  {{ difficultyLabel(row.difficulty) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="statusTag(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="80" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click.stop="openSolo(row)">练习</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </Transition>
      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePage"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { listPracticeBank } from '@/api/practice'
import type {
  Difficulty,
  PracticeBankQuestion,
  PracticeSolveStatus,
  QuestionType,
} from '@/api/types'
import { RoutePaths } from '@/router/routes'
import {
  DIFFICULTIES,
  difficultyLabel,
  difficultyTag,
  questionTypeLabel,
} from '@/utils/questionType'

const PRACTICE_TYPES: QuestionType[] = [
  'SINGLE_CHOICE',
  'MULTIPLE_CHOICE',
  'TRUE_FALSE',
  'FILL_BLANK',
  'PROGRAMMING',
]

const router = useRouter()
const loading = ref(false)
const items = ref<PracticeBankQuestion[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const pageFlipName = ref('ts-flip-next')
const questionType = ref<QuestionType | ''>('')
const difficulty = ref<Difficulty | ''>('')
const status = ref<PracticeSolveStatus | ''>('')
const objectiveOnly = ref(false)

function statusLabel(value: PracticeSolveStatus): string {
  if (value === 'UNSEEN') return '未做'
  if (value === 'ATTEMPTED') return '做过'
  if (value === 'SOLVED') return '已通过'
  return '已掌握'
}

function statusTag(value: PracticeSolveStatus): 'info' | 'warning' | 'success' | 'primary' {
  if (value === 'UNSEEN') return 'info'
  if (value === 'ATTEMPTED') return 'warning'
  if (value === 'SOLVED') return 'success'
  return 'primary'
}

function openSolo(row: PracticeBankQuestion): void {
  void router.push(RoutePaths.practiceQuestion(row.id))
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listPracticeBank({
      question_type: questionType.value,
      difficulty: difficulty.value,
      status: status.value,
      objective_only: objectiveOnly.value,
      page: page.value,
      page_size: pageSize,
    })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function reload(): void {
  page.value = 1
  void load()
}

function handlePage(next: number): void {
  pageFlipName.value = next >= page.value ? 'ts-flip-next' : 'ts-flip-prev'
  page.value = next
  void load()
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.practice-bank__table {
  font-size: 12.5px;

  :deep(.el-table__row) {
    cursor: pointer;
  }

  :deep(.el-table .cell) {
    padding: 6px 8px;
    line-height: 1.35;
  }
}

.practice-bank__card :deep(.el-card__body) {
  padding-bottom: 12px;
}
</style>
