/**
 * Admin publishes and deletes org-wide announcements.
 * Click a row to re-open the full notice (no hover tooltip).
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">通知管理</h2>
        <p class="ts-page-subtitle">发布后学生与其他管理员登录会弹最近一条未读；点击行可再次查看全文</p>
      </div>
      <el-button type="primary" @click="openCreate">发布通知</el-button>
    </header>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-table
        :data="items"
        stripe
        empty-text="暂无通知"
        class="announcements-table"
        @row-click="openPreview"
      >
        <el-table-column prop="title" label="标题" min-width="160" />
        <el-table-column label="内容" min-width="280">
          <template #default="{ row }">
            <span class="announcements-table__clip">{{ row.content }}</span>
          </template>
        </el-table-column>
        <el-table-column label="发布人" width="120">
          <template #default="{ row }">{{ row.created_by_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="发布时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" @click.stop="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="发布通知" width="520px" append-to-body @closed="resetForm">
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="form.title" maxlength="200" show-word-limit />
        </el-form-item>
        <el-form-item label="内容" required>
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="6"
            maxlength="10000"
            show-word-limit
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">发布</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="previewVisible"
      :title="previewItem?.title || '通知'"
      width="520px"
      append-to-body
    >
      <p class="announcements-preview__body">{{ previewItem?.content }}</p>
      <p class="announcements-preview__meta">
        {{ previewItem?.created_by_name || '—' }} ·
        {{ previewItem ? formatDateTime(previewItem.created_at) : '' }}
      </p>
      <template #footer>
        <el-button type="primary" @click="previewVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import {
  createAnnouncement,
  deleteAnnouncement,
  listAdminAnnouncements,
  type Announcement,
} from '@/api/announcements'
import { toErrorMessage } from '@/api/errors'
import { formatDateTime } from '@/utils/format'

const loading = ref(false)
const saving = ref(false)
const error = ref('')
const items = ref<Announcement[]>([])
const dialogVisible = ref(false)
const previewVisible = ref(false)
const previewItem = ref<Announcement | null>(null)
const form = reactive({ title: '', content: '' })

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    items.value = await listAdminAnnouncements()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  dialogVisible.value = true
}

function openPreview(row: Announcement): void {
  previewItem.value = row
  previewVisible.value = true
}

function resetForm(): void {
  form.title = ''
  form.content = ''
}

async function submit(): Promise<void> {
  const title = form.title.trim()
  const content = form.content.trim()
  if (!title || !content) {
    ElMessage.error('标题和内容不能为空')
    return
  }
  saving.value = true
  try {
    await createAnnouncement({ title, content })
    ElMessage.success('通知已发布')
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function remove(row: Announcement): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除通知「${row.title}」？`, '删除通知', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteAnnouncement(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped lang="scss">
.announcements-table {
  :deep(.el-table__row) {
    cursor: pointer;
  }

  &__clip {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    line-height: 1.5;
    color: var(--ts-text-secondary);
  }
}

.announcements-preview {
  &__body {
    margin: 0;
    white-space: pre-wrap;
    line-height: 1.7;
    color: var(--ts-text-regular);
  }

  &__meta {
    margin: 12px 0 0;
    font-size: 12px;
    color: var(--ts-text-muted);
  }
}
</style>
