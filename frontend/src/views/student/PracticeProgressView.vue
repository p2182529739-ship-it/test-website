/**
 * Practice progress: streak, heat, tag accuracy, daily challenge.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">我的进展</h2>
        <p class="ts-page-subtitle">练习数据与每日一题（独立于正式考试成绩）</p>
      </div>
      <div>
        <el-button @click="router.push(RoutePaths.practice)">刷题中心</el-button>
        <el-button @click="router.push(RoutePaths.practiceSets)">题单</el-button>
      </div>
    </div>

    <el-row :gutter="16" v-loading="loading">
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="never"><div class="stat">已通过 <strong>{{ summary?.solved_count ?? 0 }}</strong></div></el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="never"><div class="stat">做过 <strong>{{ summary?.attempted_count ?? 0 }}</strong></div></el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="never"><div class="stat">连续 <strong>{{ summary?.streak_days ?? 0 }}</strong> 天</div></el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="never"><div class="stat">错题 <strong>{{ summary?.wrong_active_count ?? 0 }}</strong></div></el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="block">
      <template #header>每日一题</template>
      <template v-if="daily?.question_id">
        <p>
          <strong>{{ daily.title }}</strong>
          <span class="muted"> · {{ daily.question_code }}</span>
        </p>
        <div class="daily-actions">
          <el-button type="primary" @click="goDaily">去练习</el-button>
          <el-button
            :disabled="daily.completed"
            :loading="completing"
            @click="markComplete"
          >
            {{ daily.completed ? '今日已勾选' : '勾选今日已练' }}
          </el-button>
        </div>
      </template>
      <el-empty v-else description="今日暂未配置每日一题" :image-size="72" />
    </el-card>

    <el-card shadow="never" class="block">
      <template #header>近 30 日提交热力</template>
      <div class="heat">
        <div
          v-for="day in summary?.heat || []"
          :key="day.date"
          class="heat__cell"
          :title="`${day.date}: ${day.count}`"
          :style="{ opacity: heatOpacity(day.count) }"
        />
      </div>
    </el-card>

    <el-card shadow="never" class="block">
      <template #header>知识点正确率</template>
      <el-empty v-if="!(summary?.tag_accuracy?.length)" description="暂无数据" :image-size="64" />
      <el-table v-else :data="summary?.tag_accuracy" size="small">
        <el-table-column prop="tag_name" label="标签" min-width="140" />
        <el-table-column prop="attempt_count" label="做过" width="90" />
        <el-table-column prop="correct_count" label="通过" width="90" />
        <el-table-column label="正确率" width="100">
          <template #default="{ row }">
            {{ row.accuracy == null ? '—' : `${Math.round(row.accuracy * 100)}%` }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import {
  completePracticeDaily,
  getPracticeDaily,
  getPracticeProgressSummary,
} from '@/api/practice'
import type { PracticeDailyChallenge, PracticeProgressSummary } from '@/api/types'
import { RoutePaths } from '@/router/routes'

const router = useRouter()
const loading = ref(false)
const completing = ref(false)
const summary = ref<PracticeProgressSummary | null>(null)
const daily = ref<PracticeDailyChallenge | null>(null)

function heatOpacity(count: number): number {
  if (count <= 0) return 0.12
  if (count === 1) return 0.35
  if (count === 2) return 0.55
  if (count <= 4) return 0.75
  return 1
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const [s, d] = await Promise.all([getPracticeProgressSummary(), getPracticeDaily()])
    summary.value = s
    daily.value = d
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function goDaily(): void {
  if (daily.value?.question_id) {
    void router.push(RoutePaths.practiceQuestion(daily.value.question_id))
  }
}

async function markComplete(): Promise<void> {
  completing.value = true
  try {
    daily.value = await completePracticeDaily()
    summary.value = await getPracticeProgressSummary()
    ElMessage.success('已勾选今日已练')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    completing.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.stat {
  font-size: 14px;
  color: var(--el-text-color-regular);
}

.stat strong {
  font-size: 22px;
  margin-left: 6px;
  color: var(--el-text-color-primary);
}

.block {
  margin-top: 16px;
}

.daily-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.muted {
  color: var(--el-text-color-secondary);
}

.heat {
  display: grid;
  grid-template-columns: repeat(15, minmax(0, 1fr));
  gap: 6px;
}

.heat__cell {
  aspect-ratio: 1;
  border-radius: 3px;
  background: var(--el-color-primary);
}
</style>
