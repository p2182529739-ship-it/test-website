/**
 * Admin: org practice sets + daily challenge, with searchable question picker.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">练习题单</h2>
        <p class="ts-page-subtitle">组织内可见题单与每日一题配置</p>
      </div>
      <el-button type="primary" @click="openCreate">新建组织题单</el-button>
    </div>

    <el-card shadow="never" class="block">
      <template #header>每日一题</template>
      <div class="daily-row">
        <el-button @click="openDailyPicker">从题库选择</el-button>
        <span v-if="daily?.question_id" class="muted">
          当前：{{ daily.question_code }} · {{ daily.title }}
        </span>
        <span v-else class="muted">今日尚未配置</span>
      </div>
    </el-card>

    <el-card v-loading="loading" shadow="never" class="block">
      <el-empty v-if="!loading && sets.length === 0" description="暂无组织题单" />
      <el-table v-else :data="sets" @row-click="openManage">
        <el-table-column prop="title" label="标题" min-width="180" />
        <el-table-column label="题目数" width="100">
          <template #default="{ row }">{{ row.item_count }}</template>
        </el-table-column>
        <el-table-column label="可见性" width="100">
          <template #default="{ row }">{{ row.visibility === 'ORG' ? '组织' : '私有' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="openManage(row)">管理题目</el-button>
            <el-button link type="danger" @click.stop="removeSet(row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="showCreate" title="新建组织题单" width="440px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="createTitle" maxlength="120" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDesc" type="textarea" :rows="3" />
        </el-form-item>
        <p class="muted">创建后可在「管理题目」中从题库搜索添加。</p>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-drawer
      v-model="manageOpen"
      :title="manageDetail?.title || '管理题目'"
      size="min(640px, 96vw)"
      destroy-on-close
    >
      <div class="manage-actions">
        <el-button type="primary" @click="addPickerOpen = true">从题库添加</el-button>
      </div>
      <el-empty
        v-if="manageDetail && manageDetail.items.length === 0"
        description="尚未添加题目"
      />
      <el-table v-else-if="manageDetail" :data="manageDetail.items" size="small">
        <el-table-column prop="position" label="#" width="50" />
        <el-table-column prop="question_code" label="题号" width="110" />
        <el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" @click="removeManageItem(row.question_id)">移出</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>

    <QuestionPickerDialog
      v-model="addPickerOpen"
      title="从题库加入题单"
      :exclude-ids="manageExcludeIds"
      @confirm="handleAddConfirm"
    />
    <QuestionPickerDialog
      v-model="dailyPickerOpen"
      title="选择每日一题"
      :multiple="false"
      @confirm="handleDailyConfirm"
    />
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  adminCreatePracticeSet,
  adminDeletePracticeSet,
  adminGetPracticeDaily,
  adminGetPracticeSet,
  adminListPracticeSets,
  adminPutPracticeDaily,
  adminReplacePracticeSetItems,
} from '@/api/practice'
import type {
  PracticeDailyChallenge,
  PracticeSetDetail,
  PracticeSetSummary,
  Question,
} from '@/api/types'
import QuestionPickerDialog from '@/components/practice/QuestionPickerDialog.vue'

const loading = ref(false)
const creating = ref(false)
const sets = ref<PracticeSetSummary[]>([])
const daily = ref<PracticeDailyChallenge | null>(null)
const showCreate = ref(false)
const createTitle = ref('')
const createDesc = ref('')

const manageOpen = ref(false)
const manageDetail = ref<PracticeSetDetail | null>(null)
const addPickerOpen = ref(false)
const dailyPickerOpen = ref(false)

const manageExcludeIds = computed(
  () => manageDetail.value?.items.map((i) => i.question_id) ?? [],
)

async function load(): Promise<void> {
  loading.value = true
  try {
    const [list, d] = await Promise.all([adminListPracticeSets(), adminGetPracticeDaily()])
    sets.value = list
    daily.value = d
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  createTitle.value = ''
  createDesc.value = ''
  showCreate.value = true
}

function openDailyPicker(): void {
  dailyPickerOpen.value = true
}

async function openManage(row: PracticeSetSummary): Promise<void> {
  try {
    manageDetail.value = await adminGetPracticeSet(row.id)
    manageOpen.value = true
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleCreate(): Promise<void> {
  const title = createTitle.value.trim()
  if (!title) {
    ElMessage.warning('请填写标题')
    return
  }
  creating.value = true
  try {
    const created = await adminCreatePracticeSet({
      title,
      description: createDesc.value.trim() || null,
      visibility: 'ORG',
      question_ids: [],
    })
    showCreate.value = false
    ElMessage.success('已创建，请添加题目')
    await load()
    manageDetail.value = created
    manageOpen.value = true
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    creating.value = false
  }
}

async function handleAddConfirm(questions: Question[]): Promise<void> {
  if (!manageDetail.value || !questions.length) return
  try {
    const current = manageDetail.value.items.map((i) => i.question_id)
    const merged = Array.from(new Set([...current, ...questions.map((q) => q.id)]))
    manageDetail.value = await adminReplacePracticeSetItems(manageDetail.value.id, merged)
    ElMessage.success(`已加入 ${questions.length} 题`)
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function removeManageItem(questionId: number): Promise<void> {
  if (!manageDetail.value) return
  try {
    const next = manageDetail.value.items
      .map((i) => i.question_id)
      .filter((id) => id !== questionId)
    manageDetail.value = await adminReplacePracticeSetItems(manageDetail.value.id, next)
    ElMessage.success('已移出')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleDailyConfirm(questions: Question[]): Promise<void> {
  const q = questions[0]
  if (!q) return
  try {
    daily.value = await adminPutPracticeDaily({ question_id: q.id })
    ElMessage.success('已设置今日题目')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function removeSet(setId: number): Promise<void> {
  try {
    await ElMessageBox.confirm('确定删除该组织题单？', '删除确认', { type: 'warning' })
    await adminDeletePracticeSet(setId)
    ElMessage.success('已删除')
    if (manageDetail.value?.id === setId) {
      manageOpen.value = false
      manageDetail.value = null
    }
    await load()
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(toErrorMessage(err))
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.block {
  margin-top: 16px;
}

.daily-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.manage-actions {
  margin-bottom: 12px;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
</style>
