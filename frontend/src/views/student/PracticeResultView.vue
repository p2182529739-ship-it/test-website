/**
 * Practice result summary with per-question review.
 */

<template>
  <div v-loading="loading" class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">练习结果</h2>
        <p class="ts-page-subtitle">
          {{ session?.tag_path || '全部题库' }} ·
          {{ formatDateTime(session?.finished_at || session?.started_at) }}
        </p>
      </div>
      <div class="practice-result__actions">
        <el-button @click="goCenter">再练一次</el-button>
        <el-button @click="goWrongBook">错题集</el-button>
        <el-button type="primary" @click="goHistory">练习记录</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-if="session">
      <div class="practice-result__stats">
        <div>
          <p class="ts-mono">正确率</p>
          <strong>{{ accuracyLabel }}</strong>
        </div>
        <div>
          <p class="ts-mono">正确</p>
          <strong>{{ session.correct_count }}</strong>
        </div>
        <div>
          <p class="ts-mono">错误</p>
          <strong>{{ session.wrong_count }}</strong>
        </div>
        <div>
          <p class="ts-mono">未作答</p>
          <strong>{{ session.unanswered_count }}</strong>
        </div>
        <div>
          <p class="ts-mono">用时</p>
          <strong>{{ formatDuration(session.duration_seconds ?? 0) }}</strong>
        </div>
      </div>

      <el-card shadow="never">
        <el-table :data="session.questions" style="width: 100%">
          <el-table-column prop="position" label="#" width="60" align="center" />
          <el-table-column prop="title" label="题目" min-width="220" show-overflow-tooltip />
          <el-table-column label="题型" width="110" align="center">
            <template #default="{ row }">{{ questionTypeLabel(row.type) }}</template>
          </el-table-column>
          <el-table-column label="结果" width="100" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.is_correct === true" type="success" size="small">正确</el-tag>
              <el-tag v-else-if="row.is_correct === false" type="danger" size="small">错误</el-tag>
              <el-tag v-else-if="row.is_submitted" type="info" size="small">待评测</el-tag>
              <el-tag v-else type="info" size="small">未作答</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="我的答案" min-width="140">
            <template #default="{ row }">{{ formatAnswer(row.type, row.answer) }}</template>
          </el-table-column>
          <el-table-column label="正确答案" min-width="140">
            <template #default="{ row }">
              <template v-if="row.type === 'PROGRAMMING'">—</template>
              <template v-else>{{ formatAnswer(row.type, row.correct_answer) }}</template>
            </template>
          </el-table-column>
          <el-table-column label="评测 / 解析" min-width="220">
            <template #default="{ row }">
              <JudgeDetailPanel v-if="row.judge_detail" :detail="row.judge_detail" />
              <span v-else>{{ row.explanation || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { getPracticeSession } from '@/api/practice'
import type { PracticeSessionDetail } from '@/api/types'
import JudgeDetailPanel from '@/components/attempt/JudgeDetailPanel.vue'
import { RoutePaths } from '@/router/routes'
import { formatAnswer, formatDateTime, formatDuration } from '@/utils/format'
import { questionTypeLabel } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()

const session = ref<PracticeSessionDetail | null>(null)
const loading = ref(false)
const error = ref('')

const accuracyLabel = computed(() => {
  if (!session.value || session.value.accuracy == null) return '—'
  return `${Math.round(session.value.accuracy * 100)}%`
})

function goCenter(): void {
  void router.push(RoutePaths.practice)
}

function goHistory(): void {
  void router.push(RoutePaths.practiceHistory)
}

function goWrongBook(): void {
  void router.push(RoutePaths.practiceWrong)
}

onMounted(async () => {
  const sessionId = Number(route.params.id)
  loading.value = true
  try {
    session.value = await getPracticeSession(sessionId)
    if (session.value.status !== 'FINISHED') {
      await router.replace(RoutePaths.practiceSession(sessionId))
    }
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped lang="scss">
.practice-result {
  &__actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  &__stats {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 16px;

    > div {
      padding: 14px 16px;
      border: 1px solid var(--ts-border-color);
      border-radius: 8px;
    }

    p {
      margin: 0 0 6px;
      font-size: 12px;
      color: var(--ts-text-muted);
    }

    strong {
      font-size: 22px;
      font-weight: 600;
    }
  }
}

@media (max-width: 800px) {
  .practice-result__stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
