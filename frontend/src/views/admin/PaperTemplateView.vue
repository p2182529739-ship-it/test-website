/**
 * Admin paper-template CRUD for one-click assembly rules.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">组卷模板</h2>
        <p class="ts-page-subtitle">保存抽题规则与难度比例，考试编辑时可一键套用</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建模板</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && templates.length === 0" description="还没有组卷模板" />
      <el-table v-else :data="templates" style="width: 100%">
        <el-table-column prop="name" label="模板名称" min-width="180" />
        <el-table-column label="规则" min-width="240">
          <template #default="{ row }">
            {{ summarizeRules(row) }}
          </template>
        </el-table-column>
        <el-table-column label="难度比例" width="160">
          <template #default="{ row }">
            {{ summarizeRatio(row.difficulty_ratio) }}
          </template>
        </el-table-column>
        <el-table-column label="默认" width="90" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.is_default" type="success" size="small">默认</el-tag>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="primary" @click="handleCopy(row)">复制</el-button>
            <el-popconfirm title="确认删除该模板？" confirm-button-text="删除" cancel-button-text="取消" @confirm="handleDelete(row)">
              <template #reference><el-button link type="danger">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑模板' : '新建模板'" width="min(820px, 96vw)" :close-on-click-modal="false">
      <el-form label-position="top">
        <div class="template-form__grid">
          <el-form-item label="模板名称" required>
            <el-input v-model="form.name" maxlength="255" />
          </el-form-item>
          <el-form-item label="设为默认">
            <el-switch v-model="form.is_default" />
          </el-form-item>
        </div>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="标签匹配">
          <el-radio-group v-model="form.tag_match">
            <el-radio-button value="any">任意标签</el-radio-button>
            <el-radio-button value="all">同时满足</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="知识标签">
          <el-select v-model="form.tag_ids" multiple filterable clearable style="width: 100%">
            <el-option v-for="tag in tags" :key="tag.id" :label="tag.full_path || tag.name" :value="tag.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="全局难度比例（可选，应用于未指定难度的规则）">
          <div class="template-form__ratio">
            <span>简单 <el-input-number v-model="form.difficulty_ratio.easy" :min="0" :max="100" /></span>
            <span>中等 <el-input-number v-model="form.difficulty_ratio.medium" :min="0" :max="100" /></span>
            <span>困难 <el-input-number v-model="form.difficulty_ratio.hard" :min="0" :max="100" /></span>
            <span>合计 {{ ratioSum }}%</span>
          </div>
        </el-form-item>
        <el-table :data="form.rules" size="small">
          <el-table-column label="题型" min-width="160">
            <template #default="{ row }">
              <el-select v-model="row.type" style="width: 100%">
                <el-option v-for="type in QUESTION_TYPES" :key="type" :label="questionTypeLabel(type)" :value="type" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="难度" width="140">
            <template #default="{ row }">
              <el-select v-model="row.difficulty" clearable placeholder="按比例" style="width: 100%">
                <el-option label="简单" value="EASY" />
                <el-option label="中等" value="MEDIUM" />
                <el-option label="困难" value="HARD" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="数量" width="120">
            <template #default="{ row }"><el-input-number v-model="row.count" :min="1" :max="500" /></template>
          </el-table-column>
          <el-table-column label="分值" width="120">
            <template #default="{ row }"><el-input-number v-model="row.score" :min="1" :max="1000" /></template>
          </el-table-column>
          <el-table-column label="操作" width="70">
            <template #default="{ $index }">
              <el-button link type="danger" @click="form.rules.splice($index, 1)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-button class="template-form__add" :icon="Plus" @click="addRule">增加规则</el-button>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  copyPaperTemplate,
  createPaperTemplate,
  deletePaperTemplate,
  listPaperTemplates,
  updatePaperTemplate,
} from '@/api/exams'
import { listTags } from '@/api/tags'
import type { DifficultyRatio, GenerationRule, PaperTemplate, QuestionType, Tag } from '@/api/types'
import { QUESTION_TYPES, questionTypeLabel } from '@/utils/questionType'

const loading = ref(false)
const saving = ref(false)
const error = ref('')
const templates = ref<PaperTemplate[]>([])
const tags = ref<Tag[]>([])
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)

const form = reactive({
  name: '',
  description: '',
  tag_ids: [] as number[],
  tag_match: 'any' as 'any' | 'all',
  is_default: false,
  difficulty_ratio: { easy: 30, medium: 50, hard: 20 } as DifficultyRatio,
  rules: [] as Array<GenerationRule & { difficulty?: string | null }>,
})

const ratioSum = computed(
  () => form.difficulty_ratio.easy + form.difficulty_ratio.medium + form.difficulty_ratio.hard,
)

function summarizeRules(row: PaperTemplate): string {
  return row.rules
    .map((rule) => `${questionTypeLabel(rule.type as QuestionType)}×${rule.count}`)
    .join('，')
}

function summarizeRatio(ratio: DifficultyRatio | null): string {
  if (!ratio) return '—'
  const total = ratio.easy + ratio.medium + ratio.hard
  if (!total) return '—'
  return `${ratio.easy}/${ratio.medium}/${ratio.hard}`
}

function addRule(): void {
  form.rules.push({ type: 'SINGLE_CHOICE', difficulty: null, count: 5, score: 5 })
}

function resetForm(): void {
  form.name = ''
  form.description = ''
  form.tag_ids = []
  form.tag_match = 'any'
  form.is_default = false
  form.difficulty_ratio = { easy: 30, medium: 50, hard: 20 }
  form.rules = [{ type: 'SINGLE_CHOICE', difficulty: null, count: 10, score: 2 }]
  editingId.value = null
}

function openCreate(): void {
  resetForm()
  dialogVisible.value = true
}

function openEdit(row: PaperTemplate): void {
  editingId.value = row.id
  form.name = row.name
  form.description = row.description || ''
  form.tag_ids = [...row.tag_ids]
  form.tag_match = row.tag_match
  form.is_default = row.is_default
  form.difficulty_ratio = row.difficulty_ratio
    ? { ...row.difficulty_ratio }
    : { easy: 0, medium: 0, hard: 0 }
  form.rules = row.rules.map((rule) => ({
    type: rule.type,
    difficulty: rule.difficulty || null,
    count: rule.count,
    score: rule.score,
  }))
  dialogVisible.value = true
}

async function loadTemplates(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    templates.value = await listPaperTemplates()
  } catch (err) {
    error.value = toErrorMessage(err)
    templates.value = []
  } finally {
    loading.value = false
  }
}

async function handleSave(): Promise<void> {
  if (!form.name.trim()) {
    ElMessage.warning('请填写模板名称')
    return
  }
  if (!form.rules.length) {
    ElMessage.warning('请至少添加一条抽题规则')
    return
  }
  if (ratioSum.value !== 0 && ratioSum.value !== 100) {
    ElMessage.warning('难度比例总和必须为 0（禁用）或 100')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      tag_ids: form.tag_ids,
      tag_match: form.tag_match,
      is_default: form.is_default,
      difficulty_ratio: ratioSum.value === 100 ? form.difficulty_ratio : null,
      rules: form.rules.map((rule) => ({
        type: rule.type,
        difficulty: rule.difficulty || null,
        count: rule.count,
        score: rule.score,
      })),
    }
    if (editingId.value) {
      await updatePaperTemplate(editingId.value, payload)
    } else {
      await createPaperTemplate(payload)
    }
    ElMessage.success('模板已保存')
    dialogVisible.value = false
    await loadTemplates()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleCopy(row: PaperTemplate): Promise<void> {
  try {
    await copyPaperTemplate(row.id)
    ElMessage.success('已复制模板')
    await loadTemplates()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleDelete(row: PaperTemplate): Promise<void> {
  try {
    await deletePaperTemplate(row.id)
    ElMessage.success('模板已删除')
    await loadTemplates()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

onMounted(async () => {
  try {
    tags.value = (await listTags()).filter((tag) => tag.is_active)
  } catch {
    tags.value = []
  }
  await loadTemplates()
})
</script>

<style scoped lang="scss">
.template-form__grid {
  display: grid;
  grid-template-columns: 1fr 160px;
  gap: 0 16px;
}

.template-form__ratio {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 18px;
  align-items: center;
}

.template-form__add {
  margin-top: 12px;
}
</style>
