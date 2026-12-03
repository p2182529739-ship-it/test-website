/**
 * Admin review of student class-change requests; approval syncs class_members.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">改班审核</h2>
      </div>
      <el-radio-group v-model="statusFilter" @change="load">
        <el-radio-button value="PENDING">待审核</el-radio-button>
        <el-radio-button value="APPROVED">已通过</el-radio-button>
        <el-radio-button value="REJECTED">已驳回</el-radio-button>
      </el-radio-group>
    </header>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无记录" stripe>
        <el-table-column prop="student_no" label="学号" min-width="120" />
        <el-table-column prop="real_name" label="姓名" min-width="100" />
        <el-table-column label="原班级" min-width="120">
          <template #default="{ row }">{{ row.from_class_name || '待选择' }}</template>
        </el-table-column>
        <el-table-column prop="to_class_name" label="目标班级" min-width="120" />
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
        <el-table-column v-else-if="statusFilter === 'REJECTED'" label="原因" min-width="160">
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
  approveClassChange,
  listClassChangeRequests,
  rejectClassChange,
} from '@/api/students'
import type { ClassChangeRequest } from '@/api/types'

const loading = ref(false)
const items = ref<ClassChangeRequest[]>([])
const statusFilter = ref<'PENDING' | 'APPROVED' | 'REJECTED'>('PENDING')
const actingId = ref<number | null>(null)

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listClassChangeRequests(statusFilter.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
  } finally {
    loading.value = false
  }
}

async function approve(row: ClassChangeRequest): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确认将「${row.real_name || row.student_no}」从 ${row.from_class_name || '待选择'} 调至 ${row.to_class_name}？`,
      '通过改班',
      { type: 'info' },
    )
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await approveClassChange(row.id)
    ElMessage.success('已通过并同步班级成员')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

async function reject(row: ClassChangeRequest): Promise<void> {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('可选填写驳回原因', '驳回改班', {
      type: 'warning',
      inputPlaceholder: '驳回原因（可选）',
    })
    reason = String(result.value ?? '').trim()
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await rejectClassChange(row.id, reason || undefined)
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
