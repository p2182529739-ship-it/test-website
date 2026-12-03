/**
 * Question bank browser: filters, list and pagination.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">题库</h2>
        <p class="ts-page-subtitle">共 {{ store.total }} 道题目</p>
      </div>
    </div>

    <el-card shadow="never">
      <div class="ts-toolbar">
        <el-input
          v-model="keyword"
          placeholder="搜索标题、题干或题号"
          clearable
          style="width: 260px"
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />

        <el-select
          v-model="selectedType"
          placeholder="全部题型"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option
            v-for="type in QUESTION_TYPES"
            :key="type"
            :label="questionTypeLabel(type)"
            :value="type"
          />
        </el-select>

        <el-select
          v-model="selectedDifficulty"
          placeholder="全部难度"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option
            v-for="level in DIFFICULTIES"
            :key="level"
            :label="difficultyLabel(level)"
            :value="level"
          />
        </el-select>

        <el-select
          v-model="selectedTagId"
          placeholder="全部标签"
          clearable
          style="width: 160px"
          @change="handleSearch"
        >
          <el-option v-for="tag in tags" :key="tag.id" :label="tag.name" :value="tag.id" />
        </el-select>

        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button :icon="Refresh" @click="handleReset">重置</el-button>
      </div>
    </el-card>

    <el-alert v-if="store.error" :title="store.error" type="error" show-icon :closable="false" />

    <el-card v-loading="store.loading" shadow="never">
      <el-empty v-if="store.isEmpty" description="没有符合条件的题目" />
      <el-table v-else :data="store.items" style="width: 100%">
        <el-table-column prop="question_code" label="题号" width="140" />
        <el-table-column prop="title" label="标题" min-width="240" show-overflow-tooltip />
        <el-table-column label="题型" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="questionTypeTag(row.type)" effect="plain" size="small">
              {{ questionTypeLabel(row.type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="难度" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="difficultyTag(row.difficulty)" size="small" effect="light">
              {{ difficultyLabel(row.difficulty) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标签" min-width="160">
          <template #default="{ row }">
            <el-tag
              v-for="tag in row.tags"
              :key="tag.id"
              size="small"
              type="info"
              effect="plain"
              class="question-bank__tag"
            >
              {{ tag.name }}
            </el-tag>
            <span v-if="!row.tags?.length" class="question-bank__muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="goDetail(row.id)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="ts-pagination">
        <el-pagination
          layout="total, sizes, prev, pager, next"
          :total="store.total"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          :page-sizes="pagination.pageSizes"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { Refresh, Search } from '@element-plus/icons-vue'
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { listTags } from '@/api/tags'
import type { Difficulty, QuestionType, Tag } from '@/api/types'
import { usePagination } from '@/composables/usePagination'
import { RoutePaths } from '@/router/routes'
import { useQuestionBankStore } from '@/stores/questionBank'
import { DIFFICULTIES, QUESTION_TYPES, difficultyLabel, difficultyTag, questionTypeLabel, questionTypeTag } from '@/utils/questionType'

const store = useQuestionBankStore()
const router = useRouter()
const pagination = usePagination({ pageSize: 20 })

const tags = ref<Tag[]>([])
const keyword = ref('')
const selectedType = ref<QuestionType | ''>('')
const selectedDifficulty = ref<Difficulty | ''>('')
const selectedTagId = ref<number | null>(null)

async function loadList(): Promise<void> {
  await store.fetchList({ page: pagination.page.value, page_size: pagination.pageSize.value })
  pagination.setTotal(store.total)
}

function handleSearch(): void {
  store.setFilter('type', selectedType.value)
  store.setFilter('difficulty', selectedDifficulty.value)
  store.setFilter('tag_id', selectedTagId.value)
  store.setFilter('keyword', keyword.value)

  pagination.reset()
  void loadList()
}

function handleReset(): void {
  keyword.value = ''
  selectedType.value = ''
  selectedDifficulty.value = ''
  selectedTagId.value = null
  store.resetFilters()
  pagination.reset()
  void loadList()
}

function handlePageChange(page: number): void {
  pagination.page.value = page
  void loadList()
}

function handleSizeChange(size: number): void {
  pagination.setPageSize(size)
  void loadList()
}

function goDetail(id: number): void {
  void router.push(RoutePaths.questionDetail(id))
}

// Keep the controls in sync when the store's filters are reset elsewhere.
watch(
  () => store.filters,
  (value) => {
    keyword.value = value.keyword
    selectedType.value = value.type
    selectedDifficulty.value = value.difficulty
    selectedTagId.value = value.tag_id
  },
  { deep: true },
)

onMounted(async () => {
  try {
    tags.value = await listTags()
  } catch {
    // A tag failure must not block the question list.
    tags.value = []
  }
  await loadList()
})
</script>

<style scoped lang="scss">
.question-bank {
  &__tag {
    margin-right: var(--ts-space-xs);
  }

  &__muted {
    color: var(--ts-text-secondary);
  }
}
</style>
