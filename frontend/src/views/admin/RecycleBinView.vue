/**
 * Admin recycle bin for soft-deleted questions and exams.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">回收站</h2>
        <p class="ts-page-subtitle">误删的题目与考试可在此恢复；彻底删除不可撤销</p>
      </div>
      <div class="recycle__actions">
        <el-select v-model="itemType" style="width: 140px" @change="handleSearch">
          <el-option label="全部" value="all" />
          <el-option label="题目" value="question" />
          <el-option label="考试" value="exam" />
        </el-select>
        <el-input
          v-model="keyword"
          clearable
          placeholder="搜索标题 / 题号"
          style="width: 220px"
          @keyup.enter="handleSearch"
        />
        <el-button :icon="Search" @click="handleSearch">搜索</el-button>
        <el-button :icon="Refresh" @click="loadList">刷新</el-button>
      </div>
    </div>

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <div v-if="selectedRows.length" class="recycle__batch">
        <span>已选 {{ selectedRows.length }} 项</span>
        <el-button type="success" plain :loading="batching" @click="handleBatchRestore">批量恢复</el-button>
        <el-button type="danger" plain :loading="batching" @click="handleBatchPurge">批量彻底删除</el-button>
        <el-button link @click="clearSelection">取消选择</el-button>
      </div>
      <el-empty v-if="!loading && !items.length" description="回收站为空" />
      <el-table
        v-else
        ref="tableRef"
        :data="items"
        style="width: 100%"
        row-key="rowKey"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="48" />
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag :type="row.item_type === 'question' ? 'primary' : 'warning'" effect="plain" size="small">
              {{ row.item_type === 'question' ? '题目' : '考试' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标题" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.title }}</template>
        </el-table-column>
        <el-table-column label="编号 / 状态" width="160" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.item_type === 'question' ? row.code || '—' : statusLabel(row.status) }}
          </template>
        </el-table-column>
        <el-table-column label="删除时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.deleted_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="success" :loading="actingKey === keyOf(row, 'restore')" @click="handleRestore(row)">
              恢复
            </el-button>
            <el-popconfirm
              title="彻底删除后无法恢复，确认继续？"
              confirm-button-text="彻底删除"
              cancel-button-text="取消"
              @confirm="handlePurge(row)"
            >
              <template #reference>
                <el-button link type="danger" :loading="actingKey === keyOf(row, 'purge')">彻底删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="total > 0" class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox, type TableInstance } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { mapErrorMessageFromText, toErrorMessage } from '@/api/errors'
import {
  batchPurgeRecycle,
  batchRestoreRecycle,
  listRecycleBin,
  purgeExam,
  purgeQuestion,
  restoreExam,
  restoreQuestion,
  type RecycleItem,
  type RecycleItemType,
} from '@/api/recycle'
import { usePagination } from '@/composables/usePagination'
import { formatDateTime } from '@/utils/format'

type RecycleRow = RecycleItem & { rowKey: string }

const loading = ref(false)
const items = ref<RecycleRow[]>([])
const total = ref(0)
const keyword = ref('')
const itemType = ref<RecycleItemType | 'all'>('all')
const actingKey = ref('')
const batching = ref(false)
const tableRef = ref<TableInstance>()
const selectedRows = ref<RecycleRow[]>([])
const pagination = usePagination({ pageSize: 20 })

const selectedPayload = computed(() =>
  selectedRows.value.map((row) => ({ item_type: row.item_type, id: row.id })),
)

function keyOf(row: RecycleItem, action: string): string {
  return `${row.item_type}-${row.id}-${action}`
}

function statusLabel(status: string | null | undefined): string {
  if (status === 'DRAFT') return '草稿'
  if (status === 'PUBLISHED') return '已发布'
  return status || '—'
}

function handleSelectionChange(rows: RecycleRow[]): void {
  selectedRows.value = rows
}

function clearSelection(): void {
  tableRef.value?.clearSelection()
  selectedRows.value = []
}

function summarizeBatch(result: { succeeded: number[]; failed: Array<{ id: number; detail: string }> }, okText: string): void {
  if (result.failed.length === 0) {
    ElMessage.success(`${okText} ${result.succeeded.length} 项`)
    return
  }
  if (result.succeeded.length === 0) {
    const sample = result.failed
      .slice(0, 3)
      .map((item) => `#${item.id} ${mapErrorMessageFromText(409, item.detail)}`)
      .join('；')
    ElMessage.error(`全部失败：${sample}`)
    return
  }
  ElMessage.warning(`成功 ${result.succeeded.length} 项，失败 ${result.failed.length} 项`)
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const page = await listRecycleBin({
      page: pagination.page.value,
      page_size: pagination.pageSize.value,
      item_type: itemType.value,
      keyword: keyword.value.trim() || undefined,
    })
    items.value = page.items.map((item) => ({
      ...item,
      rowKey: `${item.item_type}-${item.id}`,
    }))
    total.value = page.total
    pagination.setTotal(page.total)
    clearSelection()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.reset()
  void loadList()
}

function handlePageChange(page: number): void {
  pagination.page.value = page
  void loadList()
}

async function handleRestore(row: RecycleItem): Promise<void> {
  actingKey.value = keyOf(row, 'restore')
  try {
    if (row.item_type === 'question') {
      await restoreQuestion(row.id)
    } else {
      await restoreExam(row.id)
    }
    ElMessage.success('已恢复')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    actingKey.value = ''
  }
}

async function handlePurge(row: RecycleItem): Promise<void> {
  actingKey.value = keyOf(row, 'purge')
  try {
    if (row.item_type === 'question') {
      await purgeQuestion(row.id)
    } else {
      await purgeExam(row.id)
    }
    ElMessage.success('已彻底删除')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    actingKey.value = ''
  }
}

async function handleBatchRestore(): Promise<void> {
  const itemsPayload = selectedPayload.value
  if (!itemsPayload.length) return
  try {
    await ElMessageBox.confirm(`确认恢复选中的 ${itemsPayload.length} 项？`, '批量恢复', {
      confirmButtonText: '恢复',
      cancelButtonText: '取消',
      type: 'info',
    })
  } catch {
    return
  }
  batching.value = true
  try {
    const result = await batchRestoreRecycle(itemsPayload)
    summarizeBatch(result, '已恢复')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    batching.value = false
  }
}

async function handleBatchPurge(): Promise<void> {
  const itemsPayload = selectedPayload.value
  if (!itemsPayload.length) return
  try {
    await ElMessageBox.confirm(
      `彻底删除选中的 ${itemsPayload.length} 项后无法恢复，确认继续？`,
      '批量彻底删除',
      { confirmButtonText: '彻底删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  batching.value = true
  try {
    const result = await batchPurgeRecycle(itemsPayload)
    summarizeBatch(result, '已彻底删除')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    batching.value = false
  }
}

onMounted(loadList)
</script>

<style scoped lang="scss">
.recycle__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.recycle__batch {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 14px;
  color: var(--ts-text-muted, #666);
}
</style>
