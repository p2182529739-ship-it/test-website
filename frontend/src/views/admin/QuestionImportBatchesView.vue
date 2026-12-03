/**
 * Import batch history: status, counts, error file download.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">导入批次</h2>
        <p class="ts-page-subtitle">查看 Excel / ZIP / 文档导入历史，下载校验错误</p>
      </div>
      <div class="batches__actions">
        <el-select v-model="status" clearable placeholder="全部状态" style="width: 160px" @change="loadBatches">
          <el-option label="待确认" value="PENDING_CONFIRM" />
          <el-option label="已完成" value="COMPLETED" />
          <el-option label="失败" value="FAILED" />
          <el-option label="已取消" value="CANCELLED" />
        </el-select>
        <el-button :icon="Refresh" @click="loadBatches">刷新</el-button>
        <el-button @click="goQuestions">返回题库</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && !items.length" description="暂无导入批次" />
      <el-table v-else :data="items" style="width: 100%">
        <el-table-column label="批次" width="90">
          <template #default="{ row }">#{{ row.id }}</template>
        </el-table-column>
        <el-table-column label="文件" min-width="180" show-overflow-tooltip prop="source_name" />
        <el-table-column label="类型" width="90" prop="source_kind" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" effect="plain" size="small">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="有效/错误/重复" width="140">
          <template #default="{ row }">
            {{ row.valid_count }} / {{ row.error_count }} / {{ row.duplicate_count }}
          </template>
        </el-table-column>
        <el-table-column label="入库/审核" width="110">
          <template #default="{ row }">
            {{ row.created_count }} / {{ row.queued_count }}
          </template>
        </el-table-column>
        <el-table-column label="时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
            <el-button
              link
              type="warning"
              :disabled="row.error_count <= 0"
              :loading="downloadingId === row.id"
              @click="downloadErrors(row)"
            >
              错误文件
            </el-button>
            <el-button
              v-if="row.status === 'PENDING_CONFIRM'"
              link
              type="danger"
              :loading="actingId === row.id"
              @click="cancel(row)"
            >
              取消
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer v-model="drawerVisible" title="批次详情" size="min(560px, 94vw)">
      <div v-if="active" class="batches__detail">
        <p><strong>文件：</strong>{{ active.source_name }}</p>
        <p><strong>状态：</strong>{{ statusLabel(active.status) }}</p>
        <p><strong>总计：</strong>{{ active.total_count }}（有效 {{ active.valid_count }}）</p>
        <p><strong>错误：</strong>{{ active.error_count }}　重复：{{ active.duplicate_count }}</p>
        <p><strong>入库：</strong>{{ active.created_count }}　审核队列：{{ active.queued_count }}</p>
        <p><strong>创建：</strong>{{ formatDateTime(active.created_at) }}</p>
        <p><strong>确认：</strong>{{ formatDateTime(active.confirmed_at) }}</p>
        <div v-if="active.errors?.length">
          <strong>错误预览（最多 200 条）</strong>
          <pre class="batches__errors">{{ active.errors.join('\n') }}</pre>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  cancelImportBatch,
  downloadImportBatchErrors,
  getImportBatch,
  listImportBatches,
  type ImportBatchItem,
} from '@/api/tags'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const status = ref<string | undefined>(undefined)
const items = ref<ImportBatchItem[]>([])
const loading = ref(false)
const error = ref('')
const actingId = ref<number | null>(null)
const downloadingId = ref<number | null>(null)
const drawerVisible = ref(false)
const active = ref<ImportBatchItem | null>(null)

function statusLabel(value: string): string {
  return (
    {
      PENDING_CONFIRM: '待确认',
      COMPLETED: '已完成',
      FAILED: '失败',
      CANCELLED: '已取消',
    }[value] || value
  )
}

function statusTag(value: string): 'warning' | 'success' | 'danger' | 'info' {
  if (value === 'PENDING_CONFIRM') return 'warning'
  if (value === 'COMPLETED') return 'success'
  if (value === 'FAILED') return 'danger'
  return 'info'
}

async function loadBatches(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const result = await listImportBatches(status.value || undefined)
    items.value = result.items
  } catch (err) {
    error.value = toErrorMessage(err)
    items.value = []
  } finally {
    loading.value = false
  }
}

async function openDetail(row: ImportBatchItem): Promise<void> {
  try {
    active.value = await getImportBatch(row.id)
    drawerVisible.value = true
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function downloadErrors(row: ImportBatchItem): Promise<void> {
  downloadingId.value = row.id
  try {
    const blob = await downloadImportBatchErrors(row.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `import-batch-${row.id}-errors.xlsx`
    link.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    downloadingId.value = null
  }
}

async function cancel(row: ImportBatchItem): Promise<void> {
  try {
    await ElMessageBox.confirm('取消后该批次不可再确认入库。确定吗？', '取消导入批次', {
      type: 'warning',
      confirmButtonText: '取消批次',
      cancelButtonText: '返回',
    })
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await cancelImportBatch(row.id)
    ElMessage.success('批次已取消')
    await loadBatches()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    actingId.value = null
  }
}

function goQuestions(): void {
  void router.push(RoutePaths.adminQuestions)
}

onMounted(() => {
  void loadBatches()
})
</script>

<style scoped lang="scss">
.batches__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.batches__detail {
  display: grid;
  gap: 10px;
  line-height: 1.6;
}

.batches__errors {
  margin: 8px 0 0;
  padding: 12px;
  white-space: pre-wrap;
  word-break: break-word;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  max-height: 360px;
  overflow: auto;
}
</style>
