/**
 * Student problem-set list + create; shows org sets and private sets.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">题单 / 计划</h2>
        <p class="ts-page-subtitle">按序练习课程题单或自建题单</p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.practice)">刷题中心</el-button>
        <el-button type="primary" @click="showCreate = true">新建题单</el-button>
      </div>
    </div>

    <el-card v-loading="loading" shadow="never">
      <el-empty v-if="!loading && sets.length === 0" description="暂无题单" />
      <el-table v-else :data="sets" @row-click="openSet">
        <el-table-column prop="title" label="标题" min-width="180" />
        <el-table-column label="可见性" width="100">
          <template #default="{ row }">
            {{ row.visibility === 'ORG' ? '组织' : '私有' }}
          </template>
        </el-table-column>
        <el-table-column label="进度" width="120">
          <template #default="{ row }">{{ row.solved_count }} / {{ row.item_count }}</template>
        </el-table-column>
        <el-table-column label="更新" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link @click.stop="startSet(row.id)">继续练习</el-button>
            <el-button link @click.stop="openSet(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="showCreate" title="新建题单" width="420px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="标题" required>
          <el-input v-model="createTitle" maxlength="120" show-word-limit />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDesc" type="textarea" :rows="3" maxlength="2000" />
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
import { createPracticeSet, listPracticeSets, startPracticeSet } from '@/api/practice'
import type { PracticeSetSummary } from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const creating = ref(false)
const sets = ref<PracticeSetSummary[]>([])
const showCreate = ref(false)
const createTitle = ref('')
const createDesc = ref('')

async function load(): Promise<void> {
  loading.value = true
  try {
    sets.value = await listPracticeSets()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function openSet(row: PracticeSetSummary): void {
  void router.push(RoutePaths.practiceSet(row.id))
}

async function startSet(setId: number): Promise<void> {
  try {
    const result = await startPracticeSet(setId)
    if (result.done || result.next_question_id == null) {
      ElMessage.success('本题单已全部完成')
      void router.push(RoutePaths.practiceSet(setId))
      return
    }
    void router.push(RoutePaths.practiceQuestion(result.next_question_id))
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleCreate(): Promise<void> {
  const title = createTitle.value.trim()
  if (!title) {
    ElMessage.warning('请填写标题')
    return
  }
  creating.value = true
  try {
    const created = await createPracticeSet({
      title,
      description: createDesc.value.trim() || null,
    })
    showCreate.value = false
    createTitle.value = ''
    createDesc.value = ''
    ElMessage.success('已创建')
    void router.push(RoutePaths.practiceSet(created.id))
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
