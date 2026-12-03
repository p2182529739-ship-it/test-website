/**
 * Admin homework editor: meta, questions, class assignees, publish/close, scores.
 */

<template>
  <div v-loading="loading" class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ detail?.title || '作业编辑' }}</h2>
        <p class="ts-page-subtitle">{{ statusLabel(detail?.status) }}</p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.adminHomeworks)">返回列表</el-button>
        <el-button
          v-if="detail?.status === 'DRAFT'"
          type="primary"
          :loading="publishing"
          @click="handlePublish"
        >
          发布
        </el-button>
        <el-button
          v-if="detail?.status === 'PUBLISHED'"
          type="warning"
          :loading="closing"
          @click="handleClose"
        >
          关闭
        </el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-if="detail">
      <el-card shadow="never" class="block">
        <template #header>基本信息</template>
        <el-form label-position="top">
          <el-form-item label="标题">
            <el-input v-model="form.title" :disabled="detail.status !== 'DRAFT'" maxlength="255" />
          </el-form-item>
          <el-form-item label="说明">
            <el-input v-model="form.description" type="textarea" :rows="3" />
          </el-form-item>
          <el-form-item label="截止时间">
            <el-date-picker
              v-model="form.due_at"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss.SSSZ"
              placeholder="可选"
            />
          </el-form-item>
          <el-form-item label="允许逾期提交">
            <el-switch v-model="form.allow_late" />
          </el-form-item>
          <el-form-item label="每题最大正式提交次数（0=不限）">
            <el-input-number v-model="form.max_submissions" :min="0" :max="100" />
          </el-form-item>
          <el-button type="primary" :loading="saving" @click="handleSaveMeta">保存</el-button>
        </el-form>
      </el-card>

      <el-card shadow="never" class="block">
        <template #header>
          <div class="row-between">
            <span>题目</span>
            <el-button
              v-if="detail.status === 'DRAFT'"
              size="small"
              type="primary"
              @click="pickerOpen = true"
            >
              从题库添加
            </el-button>
          </div>
        </template>
        <el-table :data="questions" size="small">
          <el-table-column prop="position" label="#" width="50" />
          <el-table-column prop="question_code" label="题号" width="120" />
          <el-table-column prop="title" label="标题" min-width="180" />
          <el-table-column label="分值" width="120">
            <template #default="{ row }">
              <el-input-number
                v-model="row.score"
                :min="0"
                :max="1000"
                size="small"
                :disabled="detail.status !== 'DRAFT'"
              />
            </template>
          </el-table-column>
          <el-table-column v-if="detail.status === 'DRAFT'" label="操作" width="90">
            <template #default="{ $index }">
              <el-button link type="danger" @click="removeQuestion($index)">移除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-button
          v-if="detail.status === 'DRAFT'"
          class="mt"
          :loading="savingQuestions"
          @click="handleSaveQuestions"
        >
          保存题目列表
        </el-button>
      </el-card>

      <el-card shadow="never" class="block">
        <template #header>指派班级</template>
        <el-select
          v-model="classIds"
          multiple
          filterable
          placeholder="选择班级"
          style="width: 100%"
          :disabled="detail.status === 'CLOSED'"
        >
          <el-option
            v-for="c in classes"
            :key="c.id"
            :label="c.name"
            :value="c.id"
          />
        </el-select>
        <el-button class="mt" type="primary" :loading="savingAssignees" @click="handleSaveAssignees">
          保存班级
        </el-button>
      </el-card>

      <el-card v-if="detail.status !== 'DRAFT'" shadow="never" class="block">
        <template #header>成绩（最新正式提交）</template>
        <el-table :data="scores" size="small" empty-text="暂无提交">
          <el-table-column prop="username" label="学生" width="140" />
          <el-table-column prop="question_title" label="题目" min-width="160" />
          <el-table-column prop="attempt_no" label="次数" width="70" />
          <el-table-column prop="earned_score" label="得分" width="80" />
          <el-table-column label="时间" min-width="160">
            <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
      </el-card>
    </template>

    <el-dialog v-model="pickerOpen" title="从题库添加" width="640px" destroy-on-close>
      <el-input
        v-model="pickerKeyword"
        placeholder="搜索题号/标题"
        clearable
        @keyup.enter="searchQuestions"
      />
      <el-button class="mt" @click="searchQuestions">搜索</el-button>
      <el-table :data="pickerRows" size="small" class="mt" @row-click="addQuestion">
        <el-table-column prop="question_code" label="题号" width="120" />
        <el-table-column prop="title" label="标题" min-width="200" />
        <el-table-column prop="type" label="类型" width="110" />
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  closeHomework,
  getAdminHomework,
  listHomeworkScores,
  patchHomework,
  publishHomework,
  replaceHomeworkAssignees,
  replaceHomeworkQuestions,
} from '@/api/homeworks'
import { listClasses } from '@/api/orgs'
import { listQuestions } from '@/api/questions'
import type {
  ClassRoom,
  HomeworkDetail,
  HomeworkQuestionItem,
  HomeworkScoreRow,
  HomeworkStatus,
  Question,
} from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const homeworkId = computed(() => Number(route.params.id))

const loading = ref(true)
const error = ref('')
const detail = ref<HomeworkDetail | null>(null)
const questions = ref<HomeworkQuestionItem[]>([])
const classIds = ref<number[]>([])
const classes = ref<ClassRoom[]>([])
const scores = ref<HomeworkScoreRow[]>([])
const saving = ref(false)
const savingQuestions = ref(false)
const savingAssignees = ref(false)
const publishing = ref(false)
const closing = ref(false)
const pickerOpen = ref(false)
const pickerKeyword = ref('')
const pickerRows = ref<Question[]>([])

const form = reactive({
  title: '',
  description: '',
  due_at: null as string | null,
  allow_late: false,
  max_submissions: 0,
})

function statusLabel(status?: HomeworkStatus): string {
  if (status === 'DRAFT') return '草稿'
  if (status === 'PUBLISHED') return '已发布'
  if (status === 'CLOSED') return '已关闭'
  return ''
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [hw, classList] = await Promise.all([
      getAdminHomework(homeworkId.value),
      listClasses(),
    ])
    detail.value = hw
    questions.value = hw.questions.map((q) => ({ ...q }))
    classIds.value = [...(hw.class_ids || [])]
    classes.value = classList
    form.title = hw.title
    form.description = hw.description || ''
    form.due_at = hw.due_at
    form.allow_late = hw.allow_late
    form.max_submissions = hw.max_submissions
    if (hw.status !== 'DRAFT') {
      scores.value = await listHomeworkScores(hw.id)
    }
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function handleSaveMeta(): Promise<void> {
  saving.value = true
  try {
    const payload =
      detail.value?.status === 'DRAFT'
        ? {
            title: form.title.trim(),
            description: form.description.trim() || null,
            due_at: form.due_at,
            allow_late: form.allow_late,
            max_submissions: form.max_submissions,
          }
        : {
            description: form.description.trim() || null,
            due_at: form.due_at,
            allow_late: form.allow_late,
            max_submissions: form.max_submissions,
          }
    await patchHomework(homeworkId.value, payload)
    ElMessage.success('已保存')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

function removeQuestion(index: number): void {
  questions.value.splice(index, 1)
  questions.value.forEach((q, i) => {
    q.position = i + 1
  })
}

async function handleSaveQuestions(): Promise<void> {
  savingQuestions.value = true
  try {
    await replaceHomeworkQuestions(
      homeworkId.value,
      questions.value.map((q, i) => ({
        question_id: q.question_id,
        position: i + 1,
        score: q.score,
      })),
    )
    ElMessage.success('题目已保存')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    savingQuestions.value = false
  }
}

async function handleSaveAssignees(): Promise<void> {
  savingAssignees.value = true
  try {
    await replaceHomeworkAssignees(homeworkId.value, classIds.value)
    ElMessage.success('班级已保存')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    savingAssignees.value = false
  }
}

async function handlePublish(): Promise<void> {
  try {
    await ElMessageBox.confirm('发布后将快照题干，确定发布？', '发布作业', { type: 'warning' })
  } catch {
    return
  }
  publishing.value = true
  try {
    await publishHomework(homeworkId.value)
    ElMessage.success('已发布')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    publishing.value = false
  }
}

async function handleClose(): Promise<void> {
  closing.value = true
  try {
    await closeHomework(homeworkId.value)
    ElMessage.success('已关闭')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    closing.value = false
  }
}

async function searchQuestions(): Promise<void> {
  const page = await listQuestions({
    keyword: pickerKeyword.value || undefined,
    page: 1,
    page_size: 30,
  })
  pickerRows.value = page.items
}

function addQuestion(row: Question): void {
  if (questions.value.some((q) => q.question_id === row.id)) {
    ElMessage.info('题目已在列表中')
    return
  }
  questions.value.push({
    id: 0,
    question_id: row.id,
    position: questions.value.length + 1,
    score: 10,
    question_code: row.question_code,
    title: row.title,
    type: row.type,
  })
  pickerOpen.value = false
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.block {
  margin-bottom: var(--ts-space-lg);
}
.row-between {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.mt {
  margin-top: var(--ts-space-md);
}
</style>
