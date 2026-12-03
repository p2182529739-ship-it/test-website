/**
 * Problem set detail: ordered items, progress, searchable add-from-bank.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ detail?.title || '题单' }}</h2>
        <p v-if="detail" class="ts-page-subtitle">
          {{ detail.solved_count }} / {{ detail.item_count }} 已通过
          · {{ detail.visibility === 'ORG' ? '组织可见' : '私有' }}
        </p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.practiceSets)">返回题单</el-button>
        <el-button
          v-if="detail?.is_owner"
          type="primary"
          plain
          @click="pickerOpen = true"
        >
          从题库添加
        </el-button>
        <el-button type="primary" :disabled="!detail?.item_count" @click="handleStart">
          继续练习
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="detail?.description"
      :title="detail.description"
      type="info"
      :closable="false"
      show-icon
    />

    <el-card v-loading="loading" shadow="never" class="set-detail__card">
      <div v-if="detail?.is_owner" class="set-detail__owner">
        <el-button type="danger" plain @click="handleDelete">删除题单</el-button>
      </div>

      <el-empty v-if="!loading && detail && detail.items.length === 0" description="题单暂无题目，点击「从题库添加」" />
      <el-table v-else-if="detail" :data="detail.items">
        <el-table-column prop="position" label="#" width="60" />
        <el-table-column prop="question_code" label="编号" width="120" />
        <el-table-column prop="title" label="标题" min-width="200" />
        <el-table-column label="题型" width="110">
          <template #default="{ row }">{{ questionTypeLabel(row.type) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">{{ statusLabel(row.status) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link @click="goSolo(row.question_id)">练习</el-button>
            <el-button
              v-if="detail?.is_owner"
              link
              type="danger"
              :loading="removingId === row.question_id"
              @click="handleRemove(row.question_id)"
            >
              移出
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <QuestionPickerDialog
      v-model="pickerOpen"
      title="从题库加入题单"
      :exclude-ids="existingIds"
      @confirm="handlePickerConfirm"
    />
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  addQuestionToPracticeSet,
  deletePracticeSet,
  getPracticeSet,
  removeQuestionFromPracticeSet,
  startPracticeSet,
} from '@/api/practice'
import type { PracticeSetDetail, PracticeSolveStatus, Question } from '@/api/types'
import QuestionPickerDialog from '@/components/practice/QuestionPickerDialog.vue'
import { RoutePaths } from '@/router/routes'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const removingId = ref<number | null>(null)
const detail = ref<PracticeSetDetail | null>(null)
const pickerOpen = ref(false)

const setId = computed(() => Number(route.params.id))
const existingIds = computed(() => detail.value?.items.map((i) => i.question_id) ?? [])

function statusLabel(value: PracticeSolveStatus): string {
  if (value === 'UNSEEN') return '未做'
  if (value === 'ATTEMPTED') return '做过'
  if (value === 'SOLVED') return '已通过'
  return '已掌握'
}

async function load(): Promise<void> {
  loading.value = true
  try {
    detail.value = await getPracticeSet(setId.value)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
    detail.value = null
  } finally {
    loading.value = false
  }
}

function goSolo(questionId: number): void {
  void router.push(RoutePaths.practiceQuestion(questionId))
}

async function handleStart(): Promise<void> {
  try {
    const result = await startPracticeSet(setId.value)
    if (result.done || result.next_question_id == null) {
      ElMessage.success('本题单已全部完成')
      await load()
      return
    }
    void router.push(RoutePaths.practiceQuestion(result.next_question_id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handlePickerConfirm(questions: Question[]): Promise<void> {
  if (!questions.length) return
  try {
    let latest = detail.value
    for (const q of questions) {
      latest = await addQuestionToPracticeSet(setId.value, q.id)
    }
    detail.value = latest
    ElMessage.success(`已加入 ${questions.length} 题`)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
    await load()
  }
}

async function handleRemove(questionId: number): Promise<void> {
  removingId.value = questionId
  try {
    detail.value = await removeQuestionFromPracticeSet(setId.value, questionId)
    ElMessage.success('已移出')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    removingId.value = null
  }
}

async function handleDelete(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定删除该题单？', '删除确认', { type: 'warning' })
    await deletePracticeSet(setId.value)
    ElMessage.success('已删除')
    void router.push(RoutePaths.practiceSets)
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(toErrorMessage(err))
  }
}

watch(setId, () => {
  void load()
})

onMounted(() => {
  void load()
})
</script>

<style scoped>
.set-detail__card {
  margin-top: 16px;
}

.set-detail__owner {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}
</style>
