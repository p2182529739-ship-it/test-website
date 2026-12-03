/**
 * Admin learning-material manager: upload files students see on the home page.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">学习资料</h2>
        <p class="ts-page-subtitle">上传后对学生首页可见（可设为未发布）</p>
      </div>
      <el-button type="primary" @click="openUpload">上传资料</el-button>
    </header>

    <el-card shadow="never" class="ts-toolbar-card">
      <div class="materials__filters">
        <el-input
          v-model="keyword"
          clearable
          placeholder="搜索标题或文件名"
          style="max-width: 280px"
          @keyup.enter="search"
          @clear="search"
        />
        <el-button type="primary" :loading="loading" @click="search">查询</el-button>
      </div>
    </el-card>

    <el-card v-loading="loading" shadow="never" class="ts-table-card" style="margin-top: 16px">
      <el-table :data="items" stripe empty-text="暂无学习资料">
        <el-table-column prop="title" label="标题" min-width="160" />
        <el-table-column prop="original_name" label="文件" min-width="160" />
        <el-table-column label="大小" width="100" align="center">
          <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_published ? 'success' : 'info'" size="small">
              {{ row.is_published ? '已发布' : '未发布' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上传时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="download(row)">下载</el-button>
            <el-button link type="primary" @click="togglePublish(row)">
              {{ row.is_published ? '下架' : '发布' }}
            </el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePage"
        />
      </div>
    </el-card>

    <el-dialog v-model="uploadVisible" title="上传学习资料" width="480px" @closed="resetUpload">
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="form.title" maxlength="200" show-word-limit />
        </el-form-item>
        <el-form-item label="说明">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="文件" required>
          <input type="file" @change="onFileChange" />
          <p v-if="form.fileName" class="materials__file">已选：{{ form.fileName }}</p>
        </el-form-item>
        <el-form-item label="立即对学生可见">
          <el-switch v-model="form.is_published" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitUpload">上传</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  deleteMaterial,
  downloadMaterialBlob,
  listAdminMaterials,
  patchMaterial,
  uploadMaterial,
  type LearningMaterial,
} from '@/api/materials'
import { formatDateTime } from '@/utils/format'

const loading = ref(false)
const saving = ref(false)
const items = ref<LearningMaterial[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const keyword = ref('')
const uploadVisible = ref(false)

const form = reactive({
  title: '',
  description: '',
  is_published: true,
  file: null as File | null,
  fileName: '',
})

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listAdminMaterials({
      page: page.value,
      page_size: pageSize,
      keyword: keyword.value.trim() || undefined,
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

function search(): void {
  page.value = 1
  void load()
}

function handlePage(next: number): void {
  page.value = next
  void load()
}

function openUpload(): void {
  resetUpload()
  uploadVisible.value = true
}

function resetUpload(): void {
  form.title = ''
  form.description = ''
  form.is_published = true
  form.file = null
  form.fileName = ''
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  form.file = file
  form.fileName = file?.name ?? ''
  if (file && !form.title.trim()) {
    form.title = file.name.replace(/\.[^.]+$/, '')
  }
}

async function submitUpload(): Promise<void> {
  if (!form.title.trim() || !form.file) {
    ElMessage.warning('请填写标题并选择文件')
    return
  }
  saving.value = true
  try {
    const body = new FormData()
    body.append('title', form.title.trim())
    if (form.description.trim()) body.append('description', form.description.trim())
    body.append('is_published', String(form.is_published))
    body.append('file', form.file)
    await uploadMaterial(body)
    ElMessage.success('资料已上传')
    uploadVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function togglePublish(row: LearningMaterial): Promise<void> {
  try {
    await patchMaterial(row.id, { is_published: !row.is_published })
    ElMessage.success(row.is_published ? '已下架' : '已发布')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function download(row: LearningMaterial): Promise<void> {
  try {
    const blob = await downloadMaterialBlob(row.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = row.original_name
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function remove(row: LearningMaterial): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除「${row.title}」？`, '删除资料', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteMaterial(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.materials__filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.materials__file {
  margin: 8px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
</style>
