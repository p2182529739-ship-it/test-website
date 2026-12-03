/**
 * Student learning-materials list (opened from home shortcuts).
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">学习资料</h2>
        <p class="ts-page-subtitle">老师发布的课件与资料，点击下载</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </header>

    <el-card v-loading="loading" shadow="never">
      <el-empty v-if="!loading && items.length === 0" description="暂无学习资料" />
      <ul v-else class="materials-list">
        <li v-for="item in items" :key="item.id" class="materials-list__item">
          <div class="materials-list__main">
            <strong>{{ item.title }}</strong>
            <p v-if="item.description">{{ item.description }}</p>
            <span class="materials-list__meta">
              {{ item.original_name }} · {{ formatSize(item.size_bytes) }} ·
              {{ formatDateTime(item.created_at) }}
            </span>
          </div>
          <el-button type="primary" @click="download(item)">下载</el-button>
        </li>
      </ul>

      <div v-if="total > pageSize" class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePage"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  downloadMaterialBlob,
  listPublishedMaterials,
  type LearningMaterial,
} from '@/api/materials'
import { formatDateTime } from '@/utils/format'

const loading = ref(false)
const items = ref<LearningMaterial[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listPublishedMaterials({
      page: page.value,
      page_size: pageSize,
    })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function handlePage(next: number): void {
  page.value = next
  void load()
}

async function download(item: LearningMaterial): Promise<void> {
  try {
    const blob = await downloadMaterialBlob(item.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = item.original_name
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.materials-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.materials-list__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 4px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.materials-list__item:last-child {
  border-bottom: none;
}

.materials-list__main {
  min-width: 0;
}

.materials-list__main strong {
  display: block;
  font-size: 15px;
}

.materials-list__main p {
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  line-height: 1.5;
}

.materials-list__meta {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}
</style>
