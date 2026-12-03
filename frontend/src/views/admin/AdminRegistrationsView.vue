/**
 * Review pending administrator registration applications.
 */

<template>
  <div class="admin-regs ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">管理员审核</h2>
      </div>
      <el-radio-group v-model="statusFilter" @change="load">
        <el-radio-button value="PENDING">待审核</el-radio-button>
        <el-radio-button value="APPROVED">已通过</el-radio-button>
        <el-radio-button value="REJECTED">已驳回</el-radio-button>
      </el-radio-group>
    </header>

    <el-card shadow="never" class="admin-regs__card">
      <el-table v-loading="loading" :data="items" empty-text="暂无记录" stripe>
        <el-table-column prop="account" label="账号" min-width="120" />
        <el-table-column prop="real_name" label="姓名" min-width="100" />
        <el-table-column prop="phone" label="手机号" min-width="120" />
        <el-table-column label="身份证" min-width="160">
          <template #default="{ row }">{{ maskIdCard(row.id_card) }}</template>
        </el-table-column>
        <el-table-column prop="department_name" label="部门" min-width="120" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="申请时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column v-if="statusFilter === 'PENDING'" label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link :loading="actingId === row.id" @click="approve(row)">
              通过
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

import {
  approveAdminRegistration,
  listAdminRegistrations,
  rejectAdminRegistration,
} from '@/api/adminRegistrations'
import { toErrorMessage } from '@/api/errors'
import type { AdminProfile, AdminRegistrationStatus } from '@/api/types'

const loading = ref(false)
const items = ref<AdminProfile[]>([])
const statusFilter = ref<AdminRegistrationStatus>('PENDING')
const actingId = ref<number | null>(null)

function maskIdCard(value: string): string {
  if (!value || value.length < 8) return value
  return `${value.slice(0, 4)}**********${value.slice(-4)}`
}

function statusLabel(status: AdminRegistrationStatus): string {
  if (status === 'PENDING') return '待审核'
  if (status === 'APPROVED') return '已通过'
  return '已驳回'
}

function statusTag(status: AdminRegistrationStatus): 'warning' | 'success' | 'danger' {
  if (status === 'PENDING') return 'warning'
  if (status === 'APPROVED') return 'success'
  return 'danger'
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listAdminRegistrations(statusFilter.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
  } finally {
    loading.value = false
  }
}

async function approve(row: AdminProfile): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认通过管理员「${row.real_name}（${row.account}）」的注册？`, '通过审核', {
      type: 'info',
      confirmButtonText: '通过',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await approveAdminRegistration(row.id)
    ElMessage.success('已通过')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

async function reject(row: AdminProfile): Promise<void> {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('可选填写驳回原因', `驳回「${row.account}」`, {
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
    await rejectAdminRegistration(row.id, reason || undefined)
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

<style scoped lang="scss">
.admin-regs {
  &__card {
    border-radius: 12px;
  }
}
</style>
