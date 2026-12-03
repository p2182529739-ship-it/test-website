/**
 * Supervisory admin reviews feedback via chat thread and status controls.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">问题反馈处理</h2>
        <p class="ts-page-desc">与学生、教师在工单会话中互通，并更新处理状态</p>
      </div>
      <el-radio-group v-model="statusFilter" @change="load">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="OPEN">待处理</el-radio-button>
        <el-radio-button value="FIXING">处理中</el-radio-button>
        <el-radio-button value="DONE">已完成</el-radio-button>
      </el-radio-group>
    </header>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无反馈" stripe>
        <el-table-column prop="title" label="标题" min-width="140" />
        <el-table-column label="提交账号" min-width="160">
          <template #default="{ row }">
            <div>{{ row.submitter_username }}</div>
            <div class="muted">{{ accountHint(row) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="角色" width="90">
          <template #default="{ row }">{{ row.submitter_role === 'admin' ? '管理员' : '学生' }}</template>
        </el-table-column>
        <el-table-column label="联系人" min-width="140">
          <template #default="{ row }">
            <div>{{ row.submitter_real_name || '—' }}</div>
            <div class="muted">{{ row.submitter_phone || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">沟通</el-button>
            <el-button
              v-if="row.status === 'OPEN'"
              link
              :loading="actingId === row.id"
              @click="markFixing(row)"
            >
              开始处理
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="detailVisible"
      title="处理反馈"
      width="720px"
      @closed="onDetailClosed"
    >
      <template v-if="current">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="账号">{{ current.submitter_username }}</el-descriptions-item>
          <el-descriptions-item label="角色">
            {{ current.submitter_role === 'admin' ? '管理员' : '学生' }}
          </el-descriptions-item>
          <el-descriptions-item label="姓名">{{ current.submitter_real_name || '—' }}</el-descriptions-item>
          <el-descriptions-item label="手机">{{ current.submitter_phone || '—' }}</el-descriptions-item>
          <el-descriptions-item v-if="current.submitter_student_no" label="学号">
            {{ current.submitter_student_no }}
          </el-descriptions-item>
          <el-descriptions-item v-if="current.submitter_account" label="管理账号">
            {{ current.submitter_account }}
          </el-descriptions-item>
          <el-descriptions-item label="状态">{{ statusLabel(current.status) }}</el-descriptions-item>
          <el-descriptions-item label="提交时间">{{ formatTime(current.created_at) }}</el-descriptions-item>
        </el-descriptions>

        <p class="feedback-block"><strong>标题</strong></p>
        <p>{{ current.title }}</p>

        <div class="status-row">
          <span>处理状态</span>
          <el-select v-model="statusDraft" style="width: 160px" @change="saveStatus">
            <el-option label="待处理" value="OPEN" />
            <el-option label="处理中" value="FIXING" />
            <el-option label="已完成" value="DONE" />
          </el-select>
        </div>

        <p class="feedback-block"><strong>沟通记录</strong></p>
        <ChatThreadPanel
          :messages="messages"
          :my-user-id="auth.user?.id ?? 0"
          :loading="messagesLoading"
          :sending="sendingMessage"
          placeholder="回复提交人…"
          @send="sendMessage"
        />
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  listAdminFeedback,
  listFeedbackMessages,
  postFeedbackMessage,
  updateFeedbackStatus,
} from '@/api/feedback'
import type { ChatMessage, FeedbackStatus, FeedbackTicket } from '@/api/types'
import ChatThreadPanel from '@/components/chat/ChatThreadPanel.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const loading = ref(false)
const messagesLoading = ref(false)
const sendingMessage = ref(false)
const actingId = ref<number | null>(null)
const detailVisible = ref(false)
const items = ref<FeedbackTicket[]>([])
const current = ref<FeedbackTicket | null>(null)
const messages = ref<ChatMessage[]>([])
const statusFilter = ref<FeedbackStatus | ''>('OPEN')
const statusDraft = ref<FeedbackStatus>('OPEN')

function statusLabel(status: FeedbackStatus): string {
  if (status === 'OPEN') return '待处理'
  if (status === 'FIXING') return '处理中'
  return '已完成'
}

function statusType(status: FeedbackStatus): 'warning' | 'primary' | 'success' {
  if (status === 'OPEN') return 'warning'
  if (status === 'FIXING') return 'primary'
  return 'success'
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

function accountHint(row: FeedbackTicket): string {
  if (row.submitter_role === 'student') {
    return row.submitter_student_no ? `学号 ${row.submitter_student_no}` : '学生账号'
  }
  return row.submitter_account ? `管理账号 ${row.submitter_account}` : '管理员账号'
}

function onDetailClosed(): void {
  current.value = null
  messages.value = []
}

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listAdminFeedback(statusFilter.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
  } finally {
    loading.value = false
  }
}

async function loadMessages(ticketId: number): Promise<void> {
  messagesLoading.value = true
  try {
    messages.value = await listFeedbackMessages(ticketId)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    messages.value = []
  } finally {
    messagesLoading.value = false
  }
}

async function openDetail(row: FeedbackTicket): Promise<void> {
  current.value = row
  statusDraft.value = row.status
  detailVisible.value = true
  await loadMessages(row.id)
}

async function markFixing(row: FeedbackTicket): Promise<void> {
  actingId.value = row.id
  try {
    await updateFeedbackStatus(row.id, 'FIXING')
    ElMessage.success('已标记为处理中')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    actingId.value = null
  }
}

async function saveStatus(): Promise<void> {
  if (!current.value) return
  try {
    const updated = await updateFeedbackStatus(current.value.id, statusDraft.value)
    current.value = updated
    ElMessage.success('状态已更新')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    statusDraft.value = current.value.status
  }
}

async function sendMessage(payload: { body: string; mention_user_ids: number[] }): Promise<void> {
  if (!current.value) return
  sendingMessage.value = true
  try {
    const msg = await postFeedbackMessage(current.value.id, payload.body)
    messages.value = [...messages.value, msg]
    await load()
    const refreshed = items.value.find((row) => row.id === current.value?.id)
    if (refreshed) {
      current.value = refreshed
      statusDraft.value = refreshed.status
    }
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    sendingMessage.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.feedback-block {
  margin: 16px 0 8px;
}

.status-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 16px 0 8px;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
