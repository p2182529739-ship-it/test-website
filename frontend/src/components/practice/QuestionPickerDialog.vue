/**
 * Searchable question picker for practice sets / daily challenge.
 * Keyword matches code, title, or content (same as bank list).
 */

<template>
  <el-dialog
    :model-value="modelValue"
    :title="title"
    width="min(860px, 96vw)"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
    @opened="onOpened"
  >
    <div class="picker__toolbar">
      <el-input
        v-model="keyword"
        clearable
        placeholder="搜索题号、标题或题干"
        style="width: 240px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <el-select v-model="questionType" clearable placeholder="题型" style="width: 140px" @change="reload">
        <el-option
          v-for="type in QUESTION_TYPES"
          :key="type"
          :label="questionTypeLabel(type)"
          :value="type"
        />
      </el-select>
      <el-select v-model="difficulty" clearable placeholder="难度" style="width: 120px" @change="reload">
        <el-option
          v-for="level in DIFFICULTIES"
          :key="level"
          :label="difficultyLabel(level)"
          :value="level"
        />
      </el-select>
      <el-button type="primary" @click="reload">筛选</el-button>
    </div>

    <el-table
      v-loading="loading"
      :data="items"
      size="small"
      empty-text="没有匹配的题目"
      @row-click="toggleRow"
    >
      <el-table-column v-if="multiple" width="48">
        <template #default="{ row }">
          <el-checkbox
            :model-value="selectedIds.has(row.id)"
            :disabled="excluded.has(row.id)"
            @click.stop
            @change="toggleRow(row)"
          />
        </template>
      </el-table-column>
      <el-table-column prop="question_code" label="题号" width="120" show-overflow-tooltip />
      <el-table-column prop="title" label="标题" min-width="200" show-overflow-tooltip />
      <el-table-column label="题型" width="100">
        <template #default="{ row }">{{ questionTypeLabel(row.type) }}</template>
      </el-table-column>
      <el-table-column label="难度" width="90">
        <template #default="{ row }">{{ difficultyLabel(row.difficulty) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <span v-if="excluded.has(row.id)" class="picker__muted">已在题单</span>
          <el-button
            v-else-if="!multiple"
            link
            type="primary"
            @click.stop="pickSingle(row)"
          >
            选择
          </el-button>
          <span v-else-if="selectedIds.has(row.id)" class="picker__picked">已选</span>
        </template>
      </el-table-column>
    </el-table>

    <div class="picker__pager">
      <el-pagination
        layout="total, prev, pager, next"
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        @current-change="handlePage"
      />
    </div>

    <template v-if="multiple" #footer>
      <span class="picker__count">已选 {{ selectedIds.size }} 题</span>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :disabled="selectedIds.size === 0" @click="confirmMulti">
        加入题单
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { toErrorMessage } from '@/api/errors'
import { listQuestions } from '@/api/questions'
import type { Difficulty, Question, QuestionType } from '@/api/types'
import {
  DIFFICULTIES,
  QUESTION_TYPES,
  difficultyLabel,
  questionTypeLabel,
} from '@/utils/questionType'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    multiple?: boolean
    excludeIds?: number[]
  }>(),
  {
    title: '选择题目',
    multiple: true,
    excludeIds: () => [],
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  confirm: [questions: Question[]]
}>()

const loading = ref(false)
const items = ref<Question[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const keyword = ref('')
const questionType = ref<QuestionType | ''>('')
const difficulty = ref<Difficulty | ''>('')
const selected = ref<Map<number, Question>>(new Map())

const excluded = computed(() => new Set(props.excludeIds))
const selectedIds = computed(() => new Set(selected.value.keys()))

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listQuestions({
      page: page.value,
      page_size: pageSize,
      keyword: keyword.value.trim() || undefined,
      type: questionType.value || undefined,
      difficulty: difficulty.value || undefined,
    })
    items.value = data.items
    total.value = data.total
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function reload(): void {
  page.value = 1
  void load()
}

function handlePage(p: number): void {
  page.value = p
  void load()
}

function onOpened(): void {
  selected.value = new Map()
  keyword.value = ''
  questionType.value = ''
  difficulty.value = ''
  page.value = 1
  void load()
}

function toggleRow(row: Question): void {
  if (!props.multiple || excluded.value.has(row.id)) return
  const next = new Map(selected.value)
  if (next.has(row.id)) next.delete(row.id)
  else next.set(row.id, row)
  selected.value = next
}

function pickSingle(row: Question): void {
  if (excluded.value.has(row.id)) return
  emit('confirm', [row])
  emit('update:modelValue', false)
}

function confirmMulti(): void {
  emit('confirm', Array.from(selected.value.values()))
  emit('update:modelValue', false)
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) selected.value = new Map()
  },
)
</script>

<style scoped>
.picker__toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.picker__pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.picker__count {
  margin-right: auto;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.picker__muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.picker__picked {
  color: var(--el-color-primary);
  font-size: 12px;
}
</style>
