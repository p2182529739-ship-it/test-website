/**
 * Supervisory department CRUD (other departments; system/supervisory protected).
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">部门管理</h2>
      </div>
      <el-button type="primary" @click="openCreate">新建部门</el-button>
    </header>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无部门" stripe>
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column prop="code" label="编码" min-width="120" />
        <el-table-column prop="sort_order" label="排序" width="80" />
        <el-table-column label="级别" width="120">
          <template #default="{ row }">
            <el-tag v-if="row.is_supervisory" type="danger" size="small">主管部门</el-tag>
            <el-tag v-else type="info" size="small">平级部门</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button
              link
              type="danger"
              :disabled="row.is_system || row.is_supervisory"
              @click="remove(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑部门' : '新建部门'" width="420px">
      <el-form label-position="top">
        <el-form-item v-if="!editing" label="编码">
          <el-input v-model="form.code" placeholder="如 RESEARCH" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.is_active" :disabled="editing?.is_supervisory" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import {
  createDepartment,
  deleteDepartment,
  listAdminDepartments,
  updateDepartment,
} from '@/api/departments'
import { toErrorMessage } from '@/api/errors'
import type { Department } from '@/api/types'

const loading = ref(false)
const saving = ref(false)
const items = ref<Department[]>([])
const dialogVisible = ref(false)
const editing = ref<Department | null>(null)
const form = reactive({
  code: '',
  name: '',
  sort_order: 100,
  is_active: true,
})

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listAdminDepartments()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editing.value = null
  form.code = ''
  form.name = ''
  form.sort_order = 100
  form.is_active = true
  dialogVisible.value = true
}

function openEdit(row: Department): void {
  editing.value = row
  form.code = row.code
  form.name = row.name
  form.sort_order = row.sort_order
  form.is_active = row.is_active
  dialogVisible.value = true
}

async function save(): Promise<void> {
  saving.value = true
  try {
    if (editing.value) {
      await updateDepartment(editing.value.id, {
        name: form.name.trim(),
        sort_order: form.sort_order,
        is_active: form.is_active,
      })
    } else {
      await createDepartment({
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        sort_order: form.sort_order,
        is_active: form.is_active,
      })
    }
    ElMessage.success('已保存')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function remove(row: Department): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除部门「${row.name}」？`, '删除部门', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteDepartment(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

onMounted(() => {
  void load()
})
</script>
