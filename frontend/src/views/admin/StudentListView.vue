/**
 * Admin roster: any org admin can create / edit / delete students.
 */

<template>
  <div class="ts-page student-list">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">学生列表</h2>
      </div>
      <div class="student-list__actions">
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
        <el-button size="small" type="primary" @click="openCreate">新增学生</el-button>
      </div>
    </header>

    <div class="student-list__filters">
      <div class="student-list__filter-row">
        <el-input
          v-model="keyword"
          clearable
          size="small"
          placeholder="搜索身份证、姓名或手机号"
          class="student-list__keyword"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-select
          v-model="classId"
          clearable
          size="small"
          placeholder="全部班级"
          class="student-list__class"
          @change="handleSearch"
        >
          <el-option v-for="item in classes" :key="item.id" :label="item.name" :value="item.id" />
        </el-select>
        <el-button size="small" type="primary" :loading="loading" @click="handleSearch">查询</el-button>
      </div>
    </div>

    <div v-loading="loading" class="student-list__table-wrap">
      <div class="student-list__table-body">
        <Transition :name="pageFlipName" mode="out-in">
          <div :key="page" class="student-list__table-frame">
            <el-table
              :data="students"
              empty-text="暂无学生"
              stripe
              size="small"
              style="width: 100%"
            >
              <el-table-column prop="real_name" label="姓名" min-width="80" show-overflow-tooltip>
                <template #default="{ row }">{{ row.real_name || '—' }}</template>
              </el-table-column>
              <el-table-column prop="id_card" label="身份证" min-width="160" show-overflow-tooltip>
                <template #default="{ row }">{{ row.id_card || '—' }}</template>
              </el-table-column>
              <el-table-column prop="phone" label="手机号" width="120" show-overflow-tooltip>
                <template #default="{ row }">{{ row.phone || '—' }}</template>
              </el-table-column>
              <el-table-column prop="class_name" label="班级" min-width="120" show-overflow-tooltip>
                <template #default="{ row }">{{ row.class_name || '—' }}</template>
              </el-table-column>
              <el-table-column prop="school_name" label="学校" min-width="120" show-overflow-tooltip>
                <template #default="{ row }">{{ row.school_name || '—' }}</template>
              </el-table-column>
              <el-table-column prop="major_name" label="专业" min-width="120" show-overflow-tooltip>
                <template #default="{ row }">{{ row.major_name || '—' }}</template>
              </el-table-column>
              <el-table-column label="登录" width="80" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
                    {{ row.is_active ? '可用' : '停用' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="168" align="center">
                <template #default="{ row }">
                  <el-button link type="primary" size="small" @click="openGrades(row)">成绩</el-button>
                  <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
                  <el-button
                    link
                    type="danger"
                    size="small"
                    :loading="actingId === row.id"
                    @click="handleDelete(row)"
                  >
                    删除
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </Transition>
      </div>
      <div class="student-list__footer">
        <span class="student-list__count">共 {{ total }} 人</span>
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePage"
        />
      </div>
    </div>

    <el-dialog
      v-model="dialogVisible"
      :title="editing ? '编辑学生' : '新增学生'"
      width="460px"
      @closed="resetForm"
    >
      <el-form label-position="top">
        <el-form-item label="姓名" required>
          <el-input v-model="form.real_name" maxlength="50" />
        </el-form-item>
        <el-form-item label="身份证号" required>
          <el-input
            v-model="form.id_card"
            maxlength="18"
            placeholder="业务身份标识，必填"
            :disabled="Boolean(editing)"
          />
        </el-form-item>
        <el-form-item label="手机号（登录账号）" required>
          <el-input v-model="form.phone" maxlength="11" />
        </el-form-item>
        <el-form-item label="班级" required>
          <el-select v-model="form.class_id" style="width: 100%" placeholder="选择班级">
            <el-option v-for="item in classes" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="学校">
          <el-input v-model="form.school_name" maxlength="120" placeholder="可选" />
        </el-form-item>
        <el-form-item label="专业">
          <el-input v-model="form.major_name" maxlength="120" placeholder="可选" />
        </el-form-item>
        <el-form-item :label="editing ? '新密码（可选）' : '初始密码'" :required="!editing">
          <el-input v-model="form.password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="登录权限">
          <el-switch v-model="form.is_active" active-text="可用" inactive-text="停用" />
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
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  createOrgStudent,
  deleteOrgStudent,
  listClasses,
  listOrgStudents,
  updateOrgStudent,
} from '@/api/orgs'
import type { ClassRoom, OrgStudent } from '@/api/types'
import { RoutePaths } from '@/router/routes'

const router = useRouter()

const loading = ref(false)
const saving = ref(false)
const actingId = ref<number | null>(null)
const dialogVisible = ref(false)
const editing = ref<OrgStudent | null>(null)
const students = ref<OrgStudent[]>([])
const classes = ref<ClassRoom[]>([])
const keyword = ref('')
const classId = ref<number | null>(null)
const page = ref(1)
const pageSize = 10
const total = ref(0)
const pageFlipName = ref('ts-flip-next')

const form = reactive({
  real_name: '',
  phone: '',
  id_card: '',
  class_id: null as number | null,
  school_name: '',
  major_name: '',
  password: '',
  is_active: true,
})

function resetForm(): void {
  editing.value = null
  form.real_name = ''
  form.phone = ''
  form.id_card = ''
  form.class_id = classes.value[0]?.id ?? null
  form.school_name = ''
  form.major_name = ''
  form.password = ''
  form.is_active = true
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listOrgStudents({
      keyword: keyword.value,
      classId: classId.value,
      page: page.value,
      pageSize,
    })
    students.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    students.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  void load()
}

function handlePage(next: number): void {
  pageFlipName.value = next >= page.value ? 'ts-flip-next' : 'ts-flip-prev'
  page.value = next
  void load()
}

function openGrades(row: OrgStudent): void {
  router.push({
    path: RoutePaths.adminStudentGrades(row.id),
    query: {
      name: row.real_name || undefined,
      no: row.id_card || row.phone || row.username || undefined,
    },
  })
}

function openCreate(): void {
  resetForm()
  dialogVisible.value = true
}

function openEdit(row: OrgStudent): void {
  editing.value = row
  form.real_name = row.real_name || ''
  form.phone = row.phone || ''
  form.id_card = row.id_card || ''
  form.class_id = row.class_id ?? null
  form.school_name = row.school_name || ''
  form.major_name = row.major_name || ''
  form.password = ''
  form.is_active = row.is_active
  dialogVisible.value = true
}

async function save(): Promise<void> {
  if (!form.real_name.trim() || !form.phone.trim() || !form.class_id) {
    ElMessage.warning('请填写姓名、手机号并选择班级')
    return
  }
  if (!form.id_card.trim()) {
    ElMessage.warning('请填写身份证号')
    return
  }
  if (!editing.value && form.password.length < 8) {
    ElMessage.warning('初始密码至少 8 位')
    return
  }
  if (editing.value && form.password && form.password.length < 8) {
    ElMessage.warning('新密码至少 8 位')
    return
  }

  saving.value = true
  try {
    if (editing.value) {
      const payload: {
        real_name: string
        phone: string
        id_card: string
        class_id: number
        school_name: string | null
        major_name: string | null
        is_active: boolean
        password?: string
      } = {
        real_name: form.real_name.trim(),
        phone: form.phone.trim(),
        id_card: form.id_card.trim(),
        class_id: form.class_id,
        school_name: form.school_name.trim() || null,
        major_name: form.major_name.trim() || null,
        is_active: form.is_active,
      }
      if (form.password) payload.password = form.password
      await updateOrgStudent(editing.value.id, payload)
      ElMessage.success('学生已更新')
    } else {
      await createOrgStudent({
        password: form.password,
        real_name: form.real_name.trim(),
        phone: form.phone.trim(),
        id_card: form.id_card.trim(),
        class_id: form.class_id,
        school_name: form.school_name.trim() || null,
        major_name: form.major_name.trim() || null,
        is_active: form.is_active,
      })
      ElMessage.success('学生已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: OrgStudent): Promise<void> {
  const label = row.real_name || row.id_card || row.phone || row.username
  try {
    await ElMessageBox.confirm(
      `确认删除学生「${label}」？将永久移除登录账号，并清理其练习与考试作答记录。`,
      '删除学生账户',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await deleteOrgStudent(row.id)
    ElMessage.success('学生账户已删除')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

onMounted(async () => {
  try {
    classes.value = await listClasses()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
  await load()
})
</script>

<style scoped>
.student-list {
  height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
  min-height: 0;
  gap: 10px;
  overflow: hidden;
  margin-bottom: 4px;
}

.student-list :deep(.ts-page-title) {
  font-size: 18px;
  line-height: 1.3;
}

.student-list .ts-page-header {
  flex-shrink: 0;
  margin: 0;
}

.student-list__actions {
  display: flex;
  gap: 8px;
}

.student-list__filters {
  flex-shrink: 0;
}

.student-list__filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.student-list__keyword {
  width: 240px;
  max-width: 100%;
}

.student-list__class {
  width: 180px;
}

.student-list__table-wrap {
  flex: 1;
  min-height: 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  overflow: hidden;
}

.student-list__table-body {
  flex: 1;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}

.student-list__table-frame {
  height: 100%;
}

.student-list__table-body :deep(.el-table) {
  font-size: 12.5px;
  --el-table-border-radius: 0;
  border-radius: 0;
}

.student-list__table-body :deep(.el-table .cell) {
  padding: 4px 8px;
  line-height: 1.35;
}

.student-list__table-body :deep(.el-table th.el-table__cell) {
  font-size: 12px;
  font-weight: 600;
}

.student-list__footer {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 8px 12px 10px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.student-list__count {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
