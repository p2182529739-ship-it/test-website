/**
 * Admin homework list + create entry.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">作业管理</h2>
        <p class="ts-page-subtitle">独立作业实体：班级授权、截止与多次提交</p>
      </div>
      <el-button type="primary" @click="showCreate = true">新建作业</el-button>
    </div>

    <el-card v-loading="loading" shadow="never">
      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无作业"
        description="创建作业后可选题、指派班级并设置截止时间。"
        action-label="新建作业"
        @action="showCreate = true"
      />
      <el-table v-else :data="items" @row-click="goEdit">
        <el-table-column prop="title" label="标题" min-width="180" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <TsStatusPill :label="statusLabel(row.status)" :tone="statusTone(row.status)" />
          </template>
        </el-table-column>
        <el-table-column label="题目" width="80" align="center">
          <template #default="{ row }">{{ row.question_count }}</template>
        </el-table-column>
        <el-table-column label="班级" min-width="160">
          <template #default="{ row }">{{ row.class_names?.join('、') || '—' }}</template>
        </el-table-column>
        <el-table-column label="截止" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.due_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="goEdit(row)">编辑</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="onPage"
        />
      </div>
    </el-card>

    <el-dialog v-model="showCreate" title="新建作业" width="480px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="createTitle" maxlength="255" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDesc" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { createHomework, listAdminHomeworks } from '@/api/homeworks'
import type { HomeworkStatus, HomeworkSummary } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const creating = ref(false)
const showCreate = ref(false)
const createTitle = ref('')
const createDesc = ref('')
const items = ref<HomeworkSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)

function statusLabel(status: HomeworkStatus): string {
  if (status === 'DRAFT') return '草稿'
  if (status === 'PUBLISHED') return '已发布'
  return '已关闭'
}

function statusTone(status: HomeworkStatus): 'neutral' | 'success' | 'warning' | 'danger' {
  if (status === 'DRAFT') return 'neutral'
  if (status === 'PUBLISHED') return 'success'
  return 'danger'
}

function goEdit(row: HomeworkSummary): void {
  void router.push(RoutePaths.adminHomeworkEdit(row.id))
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await listAdminHomeworks({ page: page.value, page_size: pageSize.value })
    items.value = res.items
    total.value = res.total
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function onPage(p: number): void {
  page.value = p
  void load()
}

async function handleCreate(): Promise<void> {
  if (!createTitle.value.trim()) {
    ElMessage.warning('请填写标题')
    return
  }
  creating.value = true
  try {
    const row = await createHomework({
      title: createTitle.value.trim(),
      description: createDesc.value.trim() || null,
    })
    showCreate.value = false
    await router.push(RoutePaths.adminHomeworkEdit(row.id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    creating.value = false
  }
}

onMounted(() => {
  void load()
})
</script>
