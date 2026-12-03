/**
 * Admin review queue for duplicate import candidates.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">导入重复审核</h2>
        <p class="ts-page-subtitle">内容指纹完全相同的题目需审核后才能入库</p>
      </div>
      <div class="review__actions">
        <el-select v-model="status" style="width: 140px" @change="loadReviews">
          <el-option label="待审核" value="PENDING" />
          <el-option label="已通过" value="APPROVED" />
          <el-option label="已拒绝" value="REJECTED" />
        </el-select>
        <el-button :icon="Refresh" @click="loadReviews">刷新</el-button>
        <el-button @click="goQuestions">返回题库</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && !items.length" description="当前没有审核记录" />
      <el-table v-else :data="items" style="width: 100%">
        <el-table-column label="来源" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="题号" width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.payload?.question_code || '—' }}</template>
        </el-table-column>
        <el-table-column label="标题" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.payload?.title || '—' }}</template>
        </el-table-column>
        <el-table-column label="题型" width="110">
          <template #default="{ row }">
            {{ row.payload?.type ? questionTypeLabel(row.payload.type) : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="重复参照" width="140">
          <template #default="{ row }">
            {{ row.duplicate_of_id ? `#${row.duplicate_of_id}` : '批次内/待审' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag
              :type="row.status === 'PENDING' ? 'warning' : row.status === 'APPROVED' ? 'success' : 'info'"
              effect="plain"
              size="small"
            >
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">查看</el-button>
            <template v-if="row.status === 'PENDING'">
              <el-button link type="success" :loading="actingId === row.id" @click="approve(row)">
                通过入库
              </el-button>
              <el-button link type="danger" :loading="actingId === row.id" @click="reject(row)">
                拒绝
              </el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer v-model="drawerVisible" title="重复题目详情" size="min(640px, 94vw)">
      <div v-if="active" class="review__detail">
        <p><strong>来源：</strong>{{ active.source_name || '—' }}</p>
        <p><strong>题号：</strong>{{ active.payload?.question_code }}</p>
        <p><strong>题型：</strong>{{ active.payload?.type ? questionTypeLabel(active.payload.type) : '—' }}</p>
        <p><strong>标题：</strong>{{ active.payload?.title }}</p>
        <p><strong>题干：</strong></p>
        <pre class="review__content">{{ active.payload?.content }}</pre>
        <p>
          <strong>答案：</strong>
          {{
            active.payload?.type
              ? formatAnswer(active.payload.type, active.payload.answer as never)
              : String(active.payload?.answer ?? '—')
          }}
        </p>
        <p v-if="active.review_note"><strong>备注：</strong>{{ active.review_note }}</p>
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
  approveImportReview,
  listImportReviews,
  rejectImportReview,
  type ImportReviewItem,
} from '@/api/tags'
import { RoutePaths } from '@/router/routes'
import { formatAnswer, formatDateTime } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const router = useRouter()
const status = ref('PENDING')
const items = ref<ImportReviewItem[]>([])
const loading = ref(false)
const error = ref('')
const actingId = ref<number | null>(null)
const drawerVisible = ref(false)
const active = ref<ImportReviewItem | null>(null)

function statusLabel(value: string): string {
  return { PENDING: '待审核', APPROVED: '已通过', REJECTED: '已拒绝' }[value] || value
}

async function loadReviews(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const result = await listImportReviews(status.value)
    items.value = result.items
  } catch (err) {
    error.value = toErrorMessage(err)
    items.value = []
  } finally {
    loading.value = false
  }
}

function openDetail(row: ImportReviewItem): void {
  active.value = row
  drawerVisible.value = true
}

async function approve(row: ImportReviewItem): Promise<void> {
  try {
    await ElMessageBox.confirm('确认将该重复题正式写入题库？', '通过审核', {
      type: 'warning',
      confirmButtonText: '通过入库',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await approveImportReview(row.id)
    ElMessage.success('已入库')
    await loadReviews()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    actingId.value = null
  }
}

async function reject(row: ImportReviewItem): Promise<void> {
  try {
    await ElMessageBox.confirm('确认拒绝该重复题？不会写入题库。', '拒绝审核', {
      type: 'warning',
      confirmButtonText: '拒绝',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  actingId.value = row.id
  try {
    await rejectImportReview(row.id)
    ElMessage.success('已拒绝')
    await loadReviews()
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
  void loadReviews()
})
</script>

<style scoped lang="scss">
.review__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.review__detail {
  display: grid;
  gap: 10px;
  line-height: 1.6;
}

.review__content {
  margin: 0;
  padding: 12px;
  white-space: pre-wrap;
  word-break: break-word;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  max-height: 360px;
  overflow: auto;
}
</style>
