/**
 * Admin roster management: browse/filter, manual CRUD, Excel import + batch history.
 */

<template>
  <div class="ts-page roster-manager">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">花名册管理</h2>
        <p class="ts-page-subtitle">
          组织内学生花名册：可手动维护，也支持 Excel/CSV 导入（按身份证对齐）
        </p>
      </div>
      <div class="ts-page-actions">
        <el-button :loading="templateLoading" @click="downloadTemplate">下载模板</el-button>
        <el-upload
          :show-file-list="false"
          :http-request="handleUpload"
          accept=".xlsx,.csv,.xlsm"
        >
          <el-button :loading="importing">导入文件</el-button>
        </el-upload>
        <el-button type="primary" @click="openCreate">新增学生</el-button>
      </div>
    </header>

    <el-alert
      v-if="lastResult"
      class="roster-manager__result"
      :type="lastResult.failed_rows ? 'warning' : 'success'"
      :closable="true"
      show-icon
      :title="`批次 #${lastResult.batch_id}：成功 ${lastResult.success_rows} / 失败 ${lastResult.failed_rows} / 新建班级 ${lastResult.classes_created}`"
      :description="lastResult.error_summary || undefined"
      @close="lastResult = null"
    />

    <el-card shadow="never" class="roster-manager__card">
      <div class="roster-manager__toolbar">
        <el-input
          v-model="keyword"
          clearable
          placeholder="身份证 / 姓名 / 手机 / 班级"
          style="max-width: 260px"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-select
          v-model="className"
          clearable
          filterable
          placeholder="全部班级"
          style="width: 180px"
          @change="handleSearch"
        >
          <el-option v-for="name in classNames" :key="name" :label="name" :value="name" />
        </el-select>
        <el-radio-group v-model="claimedFilter" class="ts-segmented" @change="handleSearch">
          <el-radio-button label="all">全部</el-radio-button>
          <el-radio-button label="claimed">已认领</el-radio-button>
          <el-radio-button label="unclaimed">未注册</el-radio-button>
        </el-radio-group>
        <el-button :loading="loading" @click="handleSearch">查询</el-button>
      </div>

      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无花名册"
        description="可手动新增，或下载模板后批量导入。"
        action-label="新增学生"
        @action="openCreate"
      />

      <Transition v-else :name="pageFlipName" mode="out-in">
        <div :key="page" v-loading="loading">
          <el-table :data="items" stripe>
            <el-table-column prop="real_name" label="姓名" min-width="100" />
            <el-table-column label="身份证" min-width="180">
              <template #default="{ row }">{{ maskIdCard(row.id_card) }}</template>
            </el-table-column>
            <el-table-column prop="phone" label="手机" min-width="120">
              <template #default="{ row }">{{ row.phone || '—' }}</template>
            </el-table-column>
            <el-table-column prop="school_name" label="学校" min-width="120">
              <template #default="{ row }">{{ row.school_name || '—' }}</template>
            </el-table-column>
            <el-table-column prop="major_name" label="专业" min-width="120">
              <template #default="{ row }">{{ row.major_name || '—' }}</template>
            </el-table-column>
            <el-table-column prop="class_name" label="班级" min-width="120" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <TsStatusPill
                  :label="row.claimed_user_id ? '已认领' : '未注册'"
                  :tone="row.claimed_user_id ? 'success' : 'neutral'"
                />
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
                <el-button
                  link
                  type="danger"
                  :disabled="!!row.claimed_user_id"
                  @click="handleDelete(row)"
                >
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </Transition>

      <div v-if="total > 0" class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePage"
        />
      </div>
    </el-card>

    <el-card shadow="never" class="roster-manager__card">
      <h3 class="roster-manager__section-title">导入历史</h3>
      <el-table v-loading="batchesLoading" :data="batches" stripe empty-text="暂无导入记录">
        <el-table-column prop="id" label="批次" width="80" />
        <el-table-column prop="filename" label="文件" min-width="180" />
        <el-table-column prop="total_rows" label="行数" width="80" />
        <el-table-column prop="success_rows" label="成功" width="80" />
        <el-table-column prop="failed_rows" label="失败" width="80" />
        <el-table-column label="时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="错误摘要" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.error_summary || '—' }}</template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="dialogOpen"
      :title="editingId ? '编辑花名册' : '新增学生'"
      width="520px"
      destroy-on-close
    >
      <el-form label-position="top">
        <el-form-item label="姓名" required>
          <el-input v-model="form.real_name" maxlength="50" />
        </el-form-item>
        <el-form-item label="身份证" required>
          <el-input v-model="form.id_card" maxlength="32" />
        </el-form-item>
        <el-form-item label="班级" required>
          <el-input v-model="form.class_name" maxlength="255" placeholder="不存在时会自动创建班级" />
        </el-form-item>
        <el-form-item label="手机">
          <el-input v-model="form.phone" maxlength="20" />
        </el-form-item>
        <el-form-item label="学校">
          <el-input v-model="form.school_name" maxlength="120" />
        </el-form-item>
        <el-form-item label="专业">
          <el-input v-model="form.major_name" maxlength="120" />
        </el-form-item>
        <el-form-item label="学号（可选）">
          <el-input v-model="form.student_no" maxlength="50" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import type { UploadRequestOptions } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  createRosterStudent,
  deleteRosterStudent,
  downloadRosterTemplate,
  importRoster,
  listRoster,
  listRosterBatches,
  listRosterClassNames,
  updateRosterStudent,
  type RosterStudentInput,
} from '@/api/roster'
import type { RosterBatch, RosterImportResult, RosterStudent } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import { formatDateTime } from '@/utils/format'

const loading = ref(false)
const batchesLoading = ref(false)
const importing = ref(false)
const templateLoading = ref(false)
const saving = ref(false)
const items = ref<RosterStudent[]>([])
const batches = ref<RosterBatch[]>([])
const classNames = ref<string[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const pageFlipName = ref('ts-flip-next')
const keyword = ref('')
const className = ref('')
const claimedFilter = ref<'all' | 'claimed' | 'unclaimed'>('all')
const lastResult = ref<RosterImportResult | null>(null)

const dialogOpen = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({
  real_name: '',
  id_card: '',
  class_name: '',
  phone: '',
  school_name: '',
  major_name: '',
  student_no: '',
})

function maskIdCard(value: string | null): string {
  if (!value || value.length < 8) return value || '—'
  return `${value.slice(0, 4)}**********${value.slice(-4)}`
}

function claimedParam(): boolean | undefined {
  if (claimedFilter.value === 'claimed') return true
  if (claimedFilter.value === 'unclaimed') return false
  return undefined
}

async function reloadClassNames(): Promise<void> {
  try {
    classNames.value = await listRosterClassNames()
  } catch {
    classNames.value = []
  }
}

async function reloadRoster(): Promise<void> {
  loading.value = true
  try {
    const data = await listRoster({
      keyword: keyword.value.trim() || undefined,
      class_name: className.value || undefined,
      claimed: claimedParam(),
      page: page.value,
      page_size: pageSize,
    })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

async function reloadBatches(): Promise<void> {
  batchesLoading.value = true
  try {
    batches.value = await listRosterBatches()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    batches.value = []
  } finally {
    batchesLoading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  void reloadRoster()
}

function handlePage(next: number): void {
  pageFlipName.value = next >= page.value ? 'ts-flip-next' : 'ts-flip-prev'
  page.value = next
  void reloadRoster()
}

function resetForm(): void {
  form.real_name = ''
  form.id_card = ''
  form.class_name = ''
  form.phone = ''
  form.school_name = ''
  form.major_name = ''
  form.student_no = ''
}

function openCreate(): void {
  editingId.value = null
  resetForm()
  dialogOpen.value = true
}

function openEdit(row: RosterStudent): void {
  editingId.value = row.id
  form.real_name = row.real_name
  form.id_card = row.id_card
  form.class_name = row.class_name
  form.phone = row.phone || ''
  form.school_name = row.school_name || ''
  form.major_name = row.major_name || ''
  form.student_no = row.student_no || ''
  dialogOpen.value = true
}

function buildPayload(): RosterStudentInput {
  return {
    real_name: form.real_name.trim(),
    id_card: form.id_card.trim(),
    class_name: form.class_name.trim(),
    phone: form.phone.trim() || null,
    school_name: form.school_name.trim() || null,
    major_name: form.major_name.trim() || null,
    student_no: form.student_no.trim() || null,
  }
}

async function handleSave(): Promise<void> {
  const payload = buildPayload()
  if (payload.real_name.length < 2) {
    ElMessage.warning('请填写姓名')
    return
  }
  if (!payload.id_card) {
    ElMessage.warning('请填写身份证')
    return
  }
  if (!payload.class_name) {
    ElMessage.warning('请填写班级')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateRosterStudent(editingId.value, payload)
      ElMessage.success('已更新')
    } else {
      await createRosterStudent(payload)
      ElMessage.success('已新增')
    }
    dialogOpen.value = false
    await Promise.all([reloadRoster(), reloadClassNames()])
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: RosterStudent): Promise<void> {
  if (row.claimed_user_id) {
    ElMessage.warning('已认领记录不能删除')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认删除「${row.real_name}」的花名册记录？此操作不可恢复。`,
      '删除花名册',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteRosterStudent(row.id)
    ElMessage.success('已删除')
    await Promise.all([reloadRoster(), reloadClassNames()])
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function downloadTemplate(): Promise<void> {
  templateLoading.value = true
  try {
    const blob = await downloadRosterTemplate()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'roster-template.xlsx'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    templateLoading.value = false
  }
}

async function handleUpload(options: UploadRequestOptions): Promise<void> {
  const file = options.file as File
  importing.value = true
  try {
    lastResult.value = await importRoster(file)
    ElMessage.success('导入完成')
    page.value = 1
    await Promise.all([reloadRoster(), reloadBatches(), reloadClassNames()])
    options.onSuccess?.(lastResult.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    options.onError?.(error as Error)
  } finally {
    importing.value = false
  }
}

onMounted(() => {
  void reloadRoster()
  void reloadBatches()
  void reloadClassNames()
})
</script>

<style scoped lang="scss">
.roster-manager {
  &__result {
    margin-bottom: 0;
  }

  &__card + &__card {
    margin-top: 0;
  }

  &__toolbar {
    display: flex;
    gap: 8px;
    margin-bottom: 12px;
    flex-wrap: wrap;
    align-items: center;
  }

  &__section-title {
    margin: 0 0 12px;
    font-size: 15px;
    font-weight: 600;
  }
}

.ts-page-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
</style>
