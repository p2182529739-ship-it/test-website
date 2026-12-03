/**
 * Resolve an exam via secure token link or typed exam code, then jump to detail.
 */

<template>
  <div v-loading="loading" class="ts-page exam-entry">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">进入考试</h2>
        <p class="ts-page-subtitle">
          {{ token ? '正在校验考试链接…' : '输入管理员发放的考试码' }}
        </p>
      </div>
      <el-button :icon="Back" @click="goExams">返回考试列表</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card v-if="!token" shadow="never" class="exam-entry__card">
      <TsField label="考试码" :filled="!!code" required hint="不区分大小写">
        <el-input
          v-model="code"
          maxlength="32"
          placeholder="例如 EXA1B2C3"
          @keyup.enter="handleCode"
        />
      </TsField>
      <div class="exam-entry__actions">
        <el-button type="primary" :loading="loading" @click="handleCode">校验并进入</el-button>
      </div>
    </el-card>

    <el-card v-if="entry" shadow="never" class="exam-entry__card">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="考试">{{ entry.title }}</el-descriptions-item>
        <el-descriptions-item label="入口">{{ entry.channel_name }}</el-descriptions-item>
        <el-descriptions-item label="考试码">{{ entry.exam_code }}</el-descriptions-item>
        <el-descriptions-item label="时长">{{ entry.duration_minutes }} 分钟</el-descriptions-item>
        <el-descriptions-item v-if="entry.starts_at" label="开始">
          {{ formatDateTime(entry.starts_at) }}
        </el-descriptions-item>
        <el-descriptions-item v-if="entry.ends_at" label="结束">
          {{ formatDateTime(entry.ends_at) }}
        </el-descriptions-item>
      </el-descriptions>
      <div class="exam-entry__actions">
        <el-button type="primary" @click="goDetail">前往考试详情</el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { Back } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { resolveExamByCode, resolveExamByToken } from '@/api/exams'
import type { ExamEntry } from '@/api/types'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const token = computed(() => {
  const raw = route.params.token
  return typeof raw === 'string' && raw.length > 0 ? raw : ''
})

const code = ref('')
const entry = ref<ExamEntry | null>(null)
const loading = ref(false)
const error = ref('')

async function handleToken(): Promise<void> {
  if (!token.value) return
  loading.value = true
  error.value = ''
  try {
    entry.value = await resolveExamByToken(token.value)
    ElMessage.success('链接有效，可进入考试')
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function handleCode(): Promise<void> {
  const value = code.value.trim()
  if (value.length < 4) {
    ElMessage.error('请输入有效的考试码')
    return
  }
  loading.value = true
  error.value = ''
  try {
    entry.value = await resolveExamByCode(value)
    ElMessage.success('考试码有效')
  } catch (err) {
    error.value = toErrorMessage(err)
    entry.value = null
  } finally {
    loading.value = false
  }
}

function goDetail(): void {
  if (!entry.value) return
  void router.push(RoutePaths.examDetail(entry.value.exam_id))
}

function goExams(): void {
  void router.push(RoutePaths.exams)
}

onMounted(() => {
  if (token.value) void handleToken()
})
</script>

<style scoped lang="scss">
.exam-entry {
  &__card {
    max-width: 520px;
  }

  &__actions {
    margin-top: 16px;
  }
}
</style>
