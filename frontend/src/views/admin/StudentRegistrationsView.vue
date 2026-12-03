/**
 * Review pending student self-registrations against the local roster.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">学生注册审核</h2>
        <p class="ts-page-subtitle">学生已可登录；审核通过后加入花名册</p>
      </div>
      <el-radio-group v-model="statusFilter" @change="load">
        <el-radio-button value="PENDING">待入册</el-radio-button>
        <el-radio-button value="APPROVED">已入册</el-radio-button>
        <el-radio-button value="REJECTED">已驳回</el-radio-button>
      </el-radio-group>
    </header>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无记录" stripe>
        <el-table-column label="姓名" min-width="140">
          <template #default="{ row }">
            <div>{{ row.real_name }}</div>
            <div v-if="row.name_mismatch" class="mismatch">
              花名册：{{ row.roster_real_name || '—' }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="身份证" min-width="180">
          <template #default="{ row }">
            <div>{{ maskIdCard(row.id_card) }}</div>
            <div v-if="row.id_card_mismatch" class="mismatch">
              花名册：{{ maskIdCard(row.roster_id_card) }}
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="phone" label="手机" min-width="120" />
        <el-table-column label="班级" min-width="140">
          <template #default="{ row }">
            <div>{{ row.class_name || '—' }}</div>
            <div v-if="row.class_mismatch" class="mismatch">
              花名册：{{ row.roster_class_name || '—' }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="rowStatusTag(row)" size="small">{{ rowStatusLabel(row) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="申请时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column v-if="statusFilter === 'PENDING'" label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link :loading="actingId === row.id" @click="approve(row)">
              加入花名册
            </el-button>
            <el-button type="danger" link :loading="actingId === row.id" @click="reject(row)">
              驳回
            </el-button>
          </template>
        </el-table-column>
        <el-table-column v-else-if="statusFilter === 'REJECTED'" label="驳回原因" min-width="160">
          <template #default="{ row }">{{ row.reject_reason || '—' }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  approveStudentRegistration,
  listStudentRegistrations,
  rejectStudentRegistration,
} from '@/api/roster'
import type { StudentRegistration, StudentRegistrationStatus } from '@/api/types'
import { formatDateTime } from '@/utils/format'

const loading = ref(false)
const items = ref<StudentRegistration[]>([])
const statusFilter = ref<StudentRegistrationStatus>('PENDING')
const actingId = ref<number | null>(null)

function maskIdCard(value: string | null): string {
  if (!value || value.length < 8) return value || '—'
  return `${value.slice(0, 4)}**********${value.slice(-4)}`
}

function rowStatusLabel(row: StudentRegistration): string {
  if (row.status === 'REJECTED') return '已驳回'
  if (row.roster_joined) return '已入册'
  return '待入册'
}

function rowStatusTag(row: StudentRegistration): 'warning' | 'success' | 'danger' {
  if (row.status === 'REJECTED') return 'danger'
  if (row.roster_joined) return 'success'
  return 'warning'
}

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listStudentRegistrations(statusFilter.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
  } finally {
    loading.value = false
  }
}

async function approve(row: StudentRegistration): Promise<void> {
  const warn =
    row.name_mismatch || row.id_card_mismatch || row.class_mismatch
      ? '（与已有花名册记录存在差异，请确认）'
      : ''
  try {
    await ElMessageBox.confirm(
      `确认将学生「${row.real_name}（${maskIdCard(row.id_card)}）」加入花名册？${warn}`,
      '加入花名册',
      { type: 'info', confirmButtonText: '加入', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await approveStudentRegistration(row.id)
    ElMessage.success('已加入花名册')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

async function reject(row: StudentRegistration): Promise<void> {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt(
      '可选填写驳回原因',
      `驳回「${row.real_name || maskIdCard(row.id_card)}」`,
      {
      confirmButtonText: '驳回',
      cancelButtonText: '取消',
      inputPlaceholder: '驳回原因（可选）',
      type: 'warning',
    })
    reason = String(result.value ?? '').trim()
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await rejectStudentRegistration(row.id, reason || undefined)
    ElMessage.success('已驳回')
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
.mismatch {
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-color-danger);
  line-height: 1.4;
}
</style>
