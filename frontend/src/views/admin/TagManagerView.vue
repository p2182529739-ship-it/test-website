/**
 * Admin tag manager.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">标签管理</h2>
        <p class="ts-page-subtitle">{{ tags.length }} 个</p>
      </div>
      <div class="tag-manager__actions">
        <el-button @click="setExpandAll(false)">一键折叠</el-button>
        <el-button @click="setExpandAll(true)">全部展开</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建标签</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && tags.length === 0" description="暂无标签" />
      <el-table
        v-else-if="tags.length > 0"
        ref="tableRef"
        :data="tagTree"
        row-key="id"
        default-expand-all
        :tree-props="{ children: 'children' }"
        style="width: 100%"
      >
        <el-table-column prop="name" label="名称" min-width="200" />
        <el-table-column prop="category" label="分类" min-width="160">
          <template #default="{ row }">{{ row.category || '—' }}</template>
        </el-table-column>
        <el-table-column prop="full_path" label="完整路径" min-width="220" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">{{ row.is_active ? '启用' : '停用' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-popconfirm title="确认删除这个标签？" confirm-button-text="删除" cancel-button-text="取消" @confirm="handleDelete(row)">
              <template #reference><el-button link type="danger">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑标签' : '新建标签'"
      width="420px"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules">
        <el-form-item prop="name">
          <TsField label="名称" :filled="!!form.name" required>
            <el-input v-model="form.name" maxlength="100" show-word-limit />
          </TsField>
        </el-form-item>
        <el-form-item prop="category">
          <TsField label="分类" hint="可选，例如：语言 / 算法" :filled="!!form.category">
            <el-input v-model="form.category" maxlength="100" />
          </TsField>
        </el-form-item>
        <el-form-item prop="parent_id">
          <TsField label="父级标签" :filled="form.parent_id !== null">
            <el-tree-select
              v-model="form.parent_id"
              :data="parentTagOptions"
              :props="{ value: 'id', label: 'name', children: 'children' }"
              check-strictly
              clearable
              node-key="id"
              placeholder="顶级标签"
            />
          </TsField>
        </el-form-item>
        <el-form-item prop="sort_order">
          <TsField label="排序" :filled="true">
            <el-input-number v-model="form.sort_order" :min="0" :max="100000" />
          </TsField>
        </el-form-item>
        <el-form-item prop="is_active">
          <el-checkbox v-model="form.is_active">启用标签</el-checkbox>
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
import { createTag, deleteTag, listTags, updateTag } from '@/api/tags'
import type { Tag } from '@/api/types'
import TsField from '@/components/form/TsField.vue'

const tags = ref<Tag[]>([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)
const tableRef = ref<TableInstance>()

const formRef = ref<FormInstance>()
const form = reactive({
  name: '',
  category: '',
  parent_id: null as number | null,
  sort_order: 0,
  is_active: true,
})

type TagNode = Tag & { children: TagNode[] }

const tagTree = computed<TagNode[]>(() => {
  const nodes = new Map<number, TagNode>()
  for (const tag of tags.value) nodes.set(tag.id, { ...tag, children: [] })
  const roots: TagNode[] = []
  for (const node of nodes.values()) {
    if (node.parent_id && nodes.has(node.parent_id)) nodes.get(node.parent_id)!.children.push(node)
    else roots.push(node)
  }
  const sortTree = (items: TagNode[]): void => {
    items.sort((a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name))
    items.forEach((item) => sortTree(item.children))
  }
  sortTree(roots)
  return roots
})

const parentTagOptions = computed(() => {
  const exclude = (items: TagNode[]): TagNode[] =>
    items.filter((item) => item.id !== editingId.value).map((item) => ({ ...item, children: exclude(item.children) }))
  return exclude(tagTree.value)
})

function walkExpandable(nodes: TagNode[], visit: (node: TagNode) => void): void {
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
  // Expand parents first; collapse leaves first so nested rows stay reachable.
  const nodes: TagNode[] = []
  walkExpandable(tagTree.value, (node) => nodes.push(node))
  if (!expand) nodes.reverse()
  for (const node of nodes) {
    table.toggleRowExpansion(node, expand)
  }
}

const rules: FormRules = {
  name: [
    { required: true, message: '请输入标签名称', trigger: 'blur' },
    { max: 100, message: '标签名称不能超过 100 个字符', trigger: 'blur' },
  ],
}

async function loadTags(): Promise<void> {
  loading.value = true
  error.value = ''

  try {
    tags.value = await listTags()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.category = ''
  form.parent_id = null
  form.sort_order = 0
  form.is_active = true
  dialogVisible.value = true
}

function openEdit(tag: Tag): void {
  editingId.value = tag.id
  form.name = tag.name
  form.category = tag.category ?? ''
  form.parent_id = tag.parent_id
  form.sort_order = tag.sort_order
  form.is_active = tag.is_active
  dialogVisible.value = true
}

function resetForm(): void {
  editingId.value = null
  form.name = ''
  form.category = ''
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
      category: form.category.trim() || null,
      parent_id: form.parent_id,
      sort_order: form.sort_order,
      is_active: form.is_active,
    }

    if (editingId.value !== null) {
      await updateTag(editingId.value, payload)
      ElMessage.success('标签已更新')
    } else {
      await createTag(payload)
      ElMessage.success('标签已创建')
    }

    dialogVisible.value = false
    await loadTags()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleDelete(tag: Tag): Promise<void> {
  try {
    await deleteTag(tag.id)
    ElMessage.success('标签已删除')
    await loadTags()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

onMounted(loadTags)
</script>

<style scoped>
.tag-manager__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
