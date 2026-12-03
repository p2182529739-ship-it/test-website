/**
 * Admin analytics: exam aggregates + knowledge / class / bands / wrong / absent.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">数据分析</h2>
        <p class="ts-page-subtitle">
          及格线按卷面满分的 {{ Math.round((summary?.pass_threshold_ratio ?? 0.6) * 100) }}% 估算
        </p>
      </div>
      <el-button :loading="loading" @click="reload">刷新</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="ts-mb" />

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <el-empty v-if="!loading && !(summary?.items.length)" description="暂无已发布考试数据" />
      <el-table
        v-else
        :data="summary?.items ?? []"
        highlight-current-row
        style="width: 100%"
        @current-change="handleSelectExam"
      >
        <el-table-column prop="title" label="考试" min-width="200" show-overflow-tooltip />
        <el-table-column prop="participant_count" label="名单人数" width="100" align="center" />
        <el-table-column prop="submitted_count" label="交卷" width="90" align="center" />
        <el-table-column label="平均分" width="100" align="center">
          <template #default="{ row }">{{ row.average_score ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="及格率" width="100" align="center">
          <template #default="{ row }">
            {{ row.pass_rate == null ? '—' : `${row.pass_rate}%` }}
          </template>
        </el-table-column>
        <el-table-column label="成绩" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.scores_published ? 'success' : 'info'" size="small" effect="plain">
              {{ row.scores_published ? '已公布' : '待公布' }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <div v-if="selectedExamId" class="analytics__detail">
      <el-card v-loading="detailLoading" shadow="never" class="ts-table-card">
        <template #header>
          <span>分数段 · {{ selectedTitle }}</span>
        </template>
        <p class="analytics__meta">
          已评分 {{ scoreBands?.scored_count ?? 0 }} 人 · 未考试
          {{ scoreBands?.absent_count ?? 0 }} 人
        </p>
        <el-empty
          v-if="!detailLoading && !(scoreBands?.bands.length)"
          description="暂无分数数据"
        />
        <el-table v-else :data="scoreBands?.bands ?? []" size="small" style="width: 100%">
          <el-table-column prop="label" label="分数段" min-width="120" />
          <el-table-column prop="count" label="人数" width="90" align="center" />
        </el-table>
      </el-card>

      <el-card v-loading="detailLoading" shadow="never" class="ts-table-card">
        <template #header>
          <span>班级对比 · {{ selectedTitle }}</span>
        </template>
        <el-empty v-if="!detailLoading && !classes.length" description="暂无班级交卷数据" />
        <el-table v-else :data="classes" size="small" style="width: 100%">
          <el-table-column prop="class_name" label="班级" min-width="120" />
          <el-table-column label="名单" width="70" align="center">
            <template #default="{ row }">{{ row.participant_count ?? '—' }}</template>
          </el-table-column>
          <el-table-column prop="submitted_count" label="交卷" width="70" align="center" />
          <el-table-column label="未考试" width="80" align="center">
            <template #default="{ row }">{{ row.absent_count ?? 0 }}</template>
          </el-table-column>
          <el-table-column label="交卷率" width="80" align="center">
            <template #default="{ row }">
              {{ row.submit_rate == null ? '—' : `${row.submit_rate}%` }}
            </template>
          </el-table-column>
          <el-table-column label="平均分" width="80" align="center">
            <template #default="{ row }">{{ row.average_score ?? '—' }}</template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card v-loading="detailLoading" shadow="never" class="ts-table-card">
        <template #header>
          <span>知识点正确率 · {{ selectedTitle }}</span>
        </template>
        <el-empty v-if="!detailLoading && !knowledge.length" description="暂无作答或题目未标注知识点" />
        <el-table v-else :data="knowledge" size="small" style="width: 100%">
          <el-table-column prop="full_path" label="知识点" min-width="180" show-overflow-tooltip />
          <el-table-column prop="answered" label="作答" width="70" align="center" />
          <el-table-column prop="correct" label="正确" width="70" align="center" />
          <el-table-column label="正确率" width="80" align="center">
            <template #default="{ row }">
              {{ row.accuracy == null ? '—' : `${row.accuracy}%` }}
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card v-loading="detailLoading" shadow="never" class="ts-table-card">
        <template #header>
          <span>高频错题 · {{ selectedTitle }}</span>
        </template>
        <el-empty v-if="!detailLoading && !wrongQuestions.length" description="暂无错题统计" />
        <el-table v-else :data="wrongQuestions" size="small" style="width: 100%">
          <el-table-column prop="position" label="#" width="50" align="center" />
          <el-table-column prop="title" label="题目" min-width="160" show-overflow-tooltip />
          <el-table-column prop="answered" label="作答" width="70" align="center" />
          <el-table-column prop="wrong" label="错" width="60" align="center" />
          <el-table-column label="错误率" width="80" align="center">
            <template #default="{ row }">{{ row.wrong_rate }}%</template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card v-loading="detailLoading" shadow="never" class="ts-table-card analytics__absent">
        <template #header>
          <div class="analytics__absent-head">
            <span>未考试名单 · {{ selectedTitle }}（{{ absentTotal }} 人）</span>
            <el-button
              size="small"
              :disabled="absentTotal === 0"
              :loading="exportingAbsent"
              @click="exportAbsent"
            >
              导出 CSV
            </el-button>
          </div>
        </template>
        <el-empty v-if="!detailLoading && !absentRows.length" description="暂无未考试学生" />
        <el-table v-else :data="absentRows" size="small" style="width: 100%" max-height="280">
          <el-table-column prop="student_no" label="学号" min-width="110" />
          <el-table-column prop="student_name" label="姓名" min-width="90" />
          <el-table-column label="班级" min-width="120">
            <template #default="{ row }">{{ row.class_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="备注" width="90" align="center">
            <template #default="{ row }">{{ row.remark || '未考试' }}</template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import {
  downloadExamAbsentCsv,
  fetchAnalyticsSummary,
  fetchExamAbsent,
  fetchExamClassAverages,
  fetchExamKnowledge,
  fetchExamScoreBands,
  fetchExamWrongQuestions,
  type AbsentStudentRow,
  type AnalyticsSummary,
  type ClassAverageStat,
  type ExamScoreBands,
  type KnowledgeTagStat,
  type WrongQuestionStat,
} from '@/api/analytics'
import { toErrorMessage } from '@/api/errors'

const loading = ref(false)
const detailLoading = ref(false)
const exportingAbsent = ref(false)
const error = ref('')
const summary = ref<AnalyticsSummary | null>(null)
const selectedExamId = ref<number | null>(null)
const selectedTitle = ref('')
const knowledge = ref<KnowledgeTagStat[]>([])
const classes = ref<ClassAverageStat[]>([])
const scoreBands = ref<ExamScoreBands | null>(null)
const wrongQuestions = ref<WrongQuestionStat[]>([])
const absentRows = ref<AbsentStudentRow[]>([])
const absentTotal = ref(0)

async function reload(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    summary.value = await fetchAnalyticsSummary()
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function handleSelectExam(row: { exam_id: number; title: string } | null): Promise<void> {
  if (!row) return
  selectedExamId.value = row.exam_id
  selectedTitle.value = row.title
  detailLoading.value = true
  try {
    const [knowledgeStats, classStats, bands, wrong, absent] = await Promise.all([
      fetchExamKnowledge(row.exam_id),
      fetchExamClassAverages(row.exam_id),
      fetchExamScoreBands(row.exam_id),
      fetchExamWrongQuestions(row.exam_id),
      fetchExamAbsent(row.exam_id),
    ])
    knowledge.value = knowledgeStats.tags
    classes.value = classStats.classes
    scoreBands.value = bands
    wrongQuestions.value = wrong.items
    absentRows.value = absent.items
    absentTotal.value = absent.total
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    detailLoading.value = false
  }
}

async function exportAbsent(): Promise<void> {
  if (!selectedExamId.value) return
  exportingAbsent.value = true
  try {
    const blob = await downloadExamAbsentCsv(selectedExamId.value)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `exam_${selectedExamId.value}_absent.csv`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('未考试名单已导出')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    exportingAbsent.value = false
  }
}

onMounted(() => {
  void reload()
})
</script>

<style scoped lang="scss">
.ts-mb {
  margin-bottom: var(--ts-space-md);
}

.analytics__detail {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 16px;
}

.analytics__absent {
  grid-column: 1 / -1;
}

.analytics__absent-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.analytics__meta {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

@media (max-width: 960px) {
  .analytics__detail {
    grid-template-columns: 1fr;
  }
}
</style>
