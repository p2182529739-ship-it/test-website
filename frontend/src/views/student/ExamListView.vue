/**
 * Published exam list for students.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">考试</h2>
        <p class="ts-page-subtitle">{{ store.total }} 场</p>
      </div>
      <div class="exam-list__toolbar">
        <el-button v-if="auth.isStudent" type="primary" @click="goEntry">输入考试码</el-button>
        <el-input
          v-model="keyword"
          placeholder="搜索考试标题或说明"
          clearable
          style="width: 240px"
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
      </div>
    </div>

    <el-alert v-if="store.error" :title="store.error" type="error" show-icon :closable="false" />

    <el-card v-loading="store.loading" shadow="never">
      <TsEmptyState
        v-if="!store.loading && store.items.length === 0"
        title="暂无已发布的考试"
        description="若老师已发考试码，可直接输入进入。"
        :action-label="auth.isStudent ? '输入考试码' : undefined"
        @action="goEntry"
      />

      <el-row v-else :gutter="16">
        <el-col v-for="exam in store.items" :key="exam.id" :xs="24" :sm="12" :lg="8">
          <el-card shadow="hover" class="exam-list__card" @click="goDetail(exam.id)">
            <h3 class="exam-list__title">{{ exam.title }}</h3>
            <p class="exam-list__description">{{ truncate(exam.description || '暂无说明', 80) }}</p>

            <div class="exam-list__meta">
              <span><el-icon><Clock /></el-icon> {{ exam.duration_minutes }} 分钟</span>
              <span v-if="exam.starts_at || exam.ends_at">
                <el-icon><Calendar /></el-icon>
                {{ exam.starts_at ? formatDateTime(exam.starts_at) : '—' }}
                ～
                {{ exam.ends_at ? formatDateTime(exam.ends_at) : '—' }}
              </span>
              <span v-else><el-icon><Calendar /></el-icon> {{ formatDateTime(exam.created_at) }}</span>
            </div>

            <template #footer>
              <el-button type="primary" size="small" @click.stop="goDetail(exam.id)">
                查看详情
              </el-button>
            </template>
          </el-card>
        </el-col>
      </el-row>

      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="store.total"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { Calendar, Clock, Search } from '@element-plus/icons-vue'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import { usePagination } from '@/composables/usePagination'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { useExamStore } from '@/stores/exam'
import { formatDateTime, truncate } from '@/utils/format'

const store = useExamStore()
const auth = useAuthStore()
const router = useRouter()
const pagination = usePagination({ pageSize: 12 })

const keyword = ref('')

function goEntry(): void {
  void router.push(RoutePaths.examEntry)
}

async function loadList(): Promise<void> {
  await store.fetchList({
    page: pagination.page.value,
    page_size: pagination.pageSize.value,
    keyword: keyword.value.trim() || undefined,
  })
  pagination.setTotal(store.total)
}

function handleSearch(): void {
  pagination.reset()
  void loadList()
}

function handlePageChange(page: number): void {
  pagination.page.value = page
  void loadList()
}

function goDetail(id: number): void {
  void router.push(RoutePaths.examDetail(id))
}

onMounted(loadList)
</script>

<style scoped lang="scss">
.exam-list {
  &__toolbar {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  &__card {
    margin-bottom: var(--ts-space-lg);
    cursor: pointer;
    height: calc(100% - var(--ts-space-lg));
    border-radius: 12px;

    &:active {
      transform: scale(0.99);
    }
  }

  &__title {
    margin: 0 0 var(--ts-space-sm);
    font-size: 16px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  &__description {
    margin: 0 0 var(--ts-space-md);
    min-height: 40px;
    font-size: 13px;
    line-height: 1.6;
    color: var(--ts-text-secondary);
  }

  &__meta {
    display: flex;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;
    font-family: var(--ts-font-mono);
    font-size: 12px;
    color: var(--ts-text-secondary);

    span {
      display: inline-flex;
      align-items: center;
      gap: var(--ts-space-xs);
    }
  }
}
</style>
