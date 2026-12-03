/**
 * Admin learning-stage manager (independent from knowledge tags).
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">学习阶段</h2>
        <p class="ts-page-subtitle">{{ stages.length }} 个 · 与知识标签独立，用于组卷/刷题筛选</p>
      </div>
      <div class="stage-manager__actions">
        <el-button @click="setExpandAll(false)">一键折叠</el-button>
        <el-button @click="setExpandAll(true)">全部展开</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建阶段</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && stages.length === 0" description="暂无学习阶段" />
      <el-table
        v-else-if="stages.length > 0"
        ref="tableRef"
        :data="stageTree"
        row-key="id"
        default-expand-all
        :tree-props="{ children: 'children' }"
        style="width: 100%"
      >
        <el-table-column prop="name" label="名称" min-width="200" />
        <el-table-column prop="full_path" label="完整路径" min-width="240" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">{{ row.is_active ? '启用' : '停用' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-popconfirm
              title="确认删除这个学习阶段？"
              confirm-button-text="删除"
              cancel-button-text="取消"
              @confirm="handleDelete(row)"
            >
              <template #reference><el-button link type="danger">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑学习阶段' : '新建学习阶段'"
      width="420px"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules">
        <el-form-item prop="name">
          <TsField label="名称" :filled="!!form.name" required>
            <el-input v-model="form.name" maxlength="100" show-word-limit />
          </TsField>
        </el-form-item>
        <el-form-item prop="parent_id">
          <TsField label="父级阶段" :filled="form.parent_id !== null">
            <el-tree-select
              v-model="form.parent_id"
              :data="parentOptions"
              :props="{ value: 'id', label: 'name', children: 'children' }"
              check-strictly
              clearable
              node-key="id"
              placeholder="顶级阶段"
            />
          </TsField>
        </el-form-item>
        <el-form-item prop="sort_order">
          <TsField label="排序" :filled="true">
            <el-input-number v-model="form.sort_order" :min="0" :max="100000" />
          </TsField>
        </el-form-item>
        <el-form-item prop="is_active">
          <el-checkbox v-model="form.is_active">启用</el-checkbox>
        </el-form-item>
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
import type { FormInstance, FormRules, TableInstance } from 'element-plus'
import { computed, nextTick, onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  createLearningStage,
  deleteLearningStage,
  listLearningStages,
  updateLearningStage,
} from '@/api/stages'
import type { LearningStage } from '@/api/types'
import TsField from '@/components/form/TsField.vue'

const stages = ref<LearningStage[]>([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)
const tableRef = ref<TableInstance>()

const formRef = ref<FormInstance>()
const form = reactive({
  name: '',
  parent_id: null as number | null,
  sort_order: 0,
  is_active: true,
})

type StageNode = LearningStage & { children: StageNode[] }

const stageTree = computed<StageNode[]>(() => {
  const nodes = new Map<number, StageNode>()
  for (const stage of stages.value) nodes.set(stage.id, { ...stage, children: [] })
  const roots: StageNode[] = []
  for (const node of nodes.values()) {
    if (node.parent_id && nodes.has(node.parent_id)) nodes.get(node.parent_id)!.children.push(node)
    else roots.push(node)
  }
  const sortTree = (items: StageNode[]): void => {
    items.sort((a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name))
    items.forEach((item) => sortTree(item.children))
  }
  sortTree(roots)
  return roots
})

const parentOptions = computed(() => {
  const exclude = (items: StageNode[]): StageNode[] =>
    items
      .filter((item) => item.id !== editingId.value)
      .map((item) => ({ ...item, children: exclude(item.children) }))
  return exclude(stageTree.value)
})

function walkExpandable(nodes: StageNode[], visit: (node: StageNode) => void): void {
  for (const node of nodes) {
    if (node.children.length > 0) {
      visit(node)
      walkExpandable(node.children, visit)
    }
  }
}

async function setExpandAll(expand: boolean): Promise<void> {
  await nextTick()
  const table = tableRef.value
  if (!table) return
  const nodes: StageNode[] = []
  walkExpandable(stageTree.value, (node) => nodes.push(node))
  if (!expand) nodes.reverse()
  for (const node of nodes) {
    table.toggleRowExpansion(node, expand)
  }
}

const rules: FormRules = {
  name: [
    { required: true, message: '请输入阶段名称', trigger: 'blur' },
    { max: 100, message: '阶段名称不能超过 100 个字符', trigger: 'blur' },
  ],
}

async function loadStages(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    stages.value = await listLearningStages()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.parent_id = null
  form.sort_order = 0
  form.is_active = true
  dialogVisible.value = true
}

function openEdit(stage: LearningStage): void {
  editingId.value = stage.id
  form.name = stage.name
  form.parent_id = stage.parent_id
  form.sort_order = stage.sort_order
  form.is_active = stage.is_active
  dialogVisible.value = true
}

function resetForm(): void {
  editingId.value = null
  form.name = ''
  form.parent_id = null
  form.sort_order = 0
  form.is_active = true
  formRef.value?.clearValidate()
}

async function handleSave(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      parent_id: form.parent_id,
      sort_order: form.sort_order,
      is_active: form.is_active,
    }
    if (editingId.value !== null) {
      await updateLearningStage(editingId.value, payload)
      ElMessage.success('学习阶段已更新')
    } else {
      await createLearningStage(payload)
      ElMessage.success('学习阶段已创建')
    }
    dialogVisible.value = false
    await loadStages()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleDelete(stage: LearningStage): Promise<void> {
  try {
    await deleteLearningStage(stage.id)
    ElMessage.success('学习阶段已删除')
    await loadStages()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

onMounted(loadStages)
</script>

<style scoped>
.stage-manager__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
