/**
 * Authenticated users submit feedback and continue the chat thread.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">问题反馈</h2>
        <p class="ts-page-desc">提交后可与主管部门在同一工单内继续沟通</p>
      </div>
      <el-button type="primary" @click="dialogVisible = true">提交反馈</el-button>
    </header>

    <el-card shadow="never" style="margin-bottom: 16px">
      <el-radio-group v-model="statusFilter" @change="load">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="OPEN">待处理</el-radio-button>
        <el-radio-button value="FIXING">处理中</el-radio-button>
        <el-radio-button value="DONE">已完成</el-radio-button>
      </el-radio-group>
    </el-card>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="items" empty-text="暂无反馈" stripe>
        <el-table-column prop="title" label="标题" min-width="160" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="最近回复" min-width="220">
          <template #default="{ row }">{{ row.reply || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">沟通</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="提交问题反馈" width="520px" @closed="resetForm">
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="form.title" maxlength="200" show-word-limit />
        </el-form-item>
        <el-form-item label="问题描述" required>
          <el-input v-model="form.content" type="textarea" :rows="6" maxlength="5000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="detailVisible"
      :title="current ? current.title : '反馈沟通'"
      width="640px"
      @closed="onDetailClosed"
    >
      <template v-if="current">
        <p><strong>状态：</strong>{{ statusLabel(current.status) }}</p>
        <p><strong>提交时间：</strong>{{ formatTime(current.created_at) }}</p>
        <ChatThreadPanel
          :messages="messages"
          :my-user-id="auth.user?.id ?? 0"
          :loading="messagesLoading"
          :sending="sendingMessage"
          placeholder="补充说明或追问…"
          @send="sendMessage"
        />
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import { createFeedback, listFeedbackMessages, listMyFeedback, postFeedbackMessage } from '@/api/feedback'
import type { ChatMessage, FeedbackStatus, FeedbackTicket } from '@/api/types'
import ChatThreadPanel from '@/components/chat/ChatThreadPanel.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const loading = ref(false)
const saving = ref(false)
const messagesLoading = ref(false)
const sendingMessage = ref(false)
const dialogVisible = ref(false)
const detailVisible = ref(false)
const items = ref<FeedbackTicket[]>([])
const current = ref<FeedbackTicket | null>(null)
const messages = ref<ChatMessage[]>([])
const statusFilter = ref<FeedbackStatus | ''>('')
const form = reactive({ title: '', content: '' })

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

function resetForm(): void {
  form.title = ''
  form.content = ''
}

function onDetailClosed(): void {
  current.value = null
  messages.value = []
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
  detailVisible.value = true
  await loadMessages(row.id)
}

async function load(): Promise<void> {
  loading.value = true
  try {
    items.value = await listMyFeedback(statusFilter.value)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
  } finally {
    loading.value = false
  }
}

async function submit(): Promise<void> {
  if (!form.title.trim() || !form.content.trim()) {
    ElMessage.warning('请填写标题和问题描述')
    return
  }
  saving.value = true
  try {
    await createFeedback({ title: form.title.trim(), content: form.content.trim() })
    ElMessage.success('反馈已提交')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function sendMessage(payload: { body: string; mention_user_ids: number[] }): Promise<void> {
  if (!current.value) return
  sendingMessage.value = true
  try {
    const msg = await postFeedbackMessage(current.value.id, payload.body)
    messages.value = [...messages.value, msg]
    await load()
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
