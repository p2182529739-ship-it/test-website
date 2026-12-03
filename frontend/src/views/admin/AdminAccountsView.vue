/**
 * Supervisory admin: create / enable / disable non-supervisory admin accounts.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">管理员账号</h2>
      </div>
      <el-button type="primary" @click="openCreate">新增管理员</el-button>
    </header>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无管理员" stripe>
        <el-table-column prop="account" label="账号" min-width="120" />
        <el-table-column prop="real_name" label="姓名" min-width="100" />
        <el-table-column prop="department_name" label="部门" min-width="120" />
        <el-table-column prop="phone" label="手机号" min-width="120" />
        <el-table-column label="审核" width="100">
          <template #default="{ row }">
            <el-tag size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="登录" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
              {{ row.is_active ? '可用' : '已停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="!row.department_is_supervisory && row.status === 'APPROVED'"
              link
              :type="row.is_active ? 'danger' : 'primary'"
              :loading="actingId === row.id"
              @click="toggle(row)"
            >
              {{ row.is_active ? '移除权限' : '恢复权限' }}
            </el-button>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="新增非主管部门管理员" width="460px">
      <el-form label-position="top">
        <el-form-item label="账号" required>
          <el-input v-model="form.account" />
        </el-form-item>
        <el-form-item label="姓名" required>
          <el-input v-model="form.real_name" />
        </el-form-item>
        <el-form-item label="手机号" required>
          <el-input v-model="form.phone" maxlength="11" />
        </el-form-item>
        <el-form-item label="身份证号" required>
          <el-input v-model="form.id_card" maxlength="18" />
        </el-form-item>
        <el-form-item label="部门" required>
          <el-select v-model="form.department_id" style="width: 100%" placeholder="选择平级部门">
            <el-option
              v-for="dept in peerDepartments"
              :key="dept.id"
              :label="dept.name"
              :value="dept.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="初始密码" required>
          <el-input v-model="form.password" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import { createAdminAccount, listAdmins, updateAdminPrivilege } from '@/api/admins'
import { listPublicDepartments } from '@/api/departments'
import { toErrorMessage } from '@/api/errors'
import type { AdminProfile, Department } from '@/api/types'

const loading = ref(false)
const saving = ref(false)
const actingId = ref<number | null>(null)
const items = ref<AdminProfile[]>([])
const departments = ref<Department[]>([])
const dialogVisible = ref(false)

const form = reactive({
  account: '',
  real_name: '',
  phone: '',
  id_card: '',
  department_id: null as number | null,
  password: '',
})

const peerDepartments = computed(() =>
  departments.value.filter((d) => d.is_active && !d.is_supervisory),
)

async function load(): Promise<void> {
  loading.value = true
  try {
    const [admins, depts] = await Promise.all([listAdmins(), listPublicDepartments()])
    items.value = admins
    departments.value = depts
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  form.account = ''
  form.real_name = ''
  form.phone = ''
  form.id_card = ''
  form.department_id = peerDepartments.value[0]?.id ?? null
  form.password = ''
  dialogVisible.value = true
}

async function create(): Promise<void> {
  if (!form.department_id) {
    ElMessage.warning('请选择部门')
    return
  }
  saving.value = true
  try {
    await createAdminAccount({
      account: form.account.trim(),
      password: form.password,
      real_name: form.real_name.trim(),
      phone: form.phone.trim(),
      id_card: form.id_card.trim().toUpperCase(),
      department_id: form.department_id,
    })
    ElMessage.success('已创建')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function toggle(row: AdminProfile): Promise<void> {
  const next = !row.is_active
  const action = next ? '恢复' : '移除'
  try {
    await ElMessageBox.confirm(`确认${action}「${row.account}」的登录权限？`, `${action}权限`, {
      type: 'warning',
    })
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await updateAdminPrivilege(row.id, next)
    ElMessage.success('已更新')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.muted {
  color: var(--ts-text-muted);
}
</style>
