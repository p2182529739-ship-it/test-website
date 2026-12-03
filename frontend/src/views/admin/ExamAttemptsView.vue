/**
 * Admin grading book: every attempt submitted for one exam.
 * Without this page an admin can only open an attempt by guessing its id.
 */

<template>
  <div v-loading="loading" class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">考试作答 — {{ examTitle }}</h2>
        <p class="ts-page-subtitle">共 {{ total }} 份作答</p>
      </div>
      <div class="attempts__actions">
        <el-button :loading="exporting" @click="handleExport">导出成绩</el-button>
        <el-button type="primary" @click="goGrading">人工阅卷</el-button>
        <el-button :icon="Back" @click="goBack">返回考试管理</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-card shadow="never" class="ts-toolbar-card">
      <div class="ts-toolbar">
        <el-radio-group v-model="status" class="ts-segmented" @change="handleSearch">
          <el-radio-button label="">全部</el-radio-button>
          <el-radio-button label="IN_PROGRESS">进行中</el-radio-button>
          <el-radio-button label="SUBMITTED">已交卷</el-radio-button>
          <el-radio-button label="TIMED_OUT">超时交卷</el-radio-button>
        </el-radio-group>
      </div>
    </el-card>

    <el-card v-loading="loading" shadow="never" class="ts-table-card">
      <TsEmptyState
        v-if="!loading && items.length === 0"
        title="暂无作答"
        description="学生入场作答后，记录会出现在这里。"
      />
      <el-table v-else :data="items" style="width: 100%">
        <el-table-column prop="id" label="作答编号" width="100" />
        <el-table-column prop="username" label="学生" min-width="140" />
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <TsStatusPill :label="statusLabel(row.status)" :tone="statusTone(row.status)" />
          </template>
        </el-table-column>
        <el-table-column label="得分" width="130" align="center">
          <template #default="{ row }">
            <span v-if="row.status === 'IN_PROGRESS'">—</span>
            <span v-else>{{ row.total_score ?? '待评测' }} / {{ row.max_score }}</span>
          </template>
        </el-table-column>
        <el-table-column label="切屏" width="80" align="center">
          <template #default="{ row }">{{ row.focus_leave_count ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="交卷时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.submitted_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="260" align="center" fixed="right">
          <template #default="{ row }">
            <el-button link type="info" @click="openBehavior(row)">行为</el-button>
            <el-button
              v-if="row.status !== 'IN_PROGRESS'"
              link
              type="primary"
              @click="goResult(row.id)"
            >
              查看试卷
            </el-button>
            <template v-else>
              <span class="attempts__pending">进行中</span>
              <el-button
                link
                type="danger"
                :loading="forcingId === row.id"
                @click="handleForceSubmit(row)"
              >
                强制交卷
              </el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>

      <div class="ts-pagination">
        <el-pagination
          layout="total, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>

    <el-drawer
      v-model="behaviorOpen"
      :title="behaviorTitle"
      size="420px"
      destroy-on-close
    >
      <div v-loading="behaviorLoading">
        <TsTimeline :items="behaviorTimeline" empty-text="暂无切屏或强交记录" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { Back } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { forceSubmitAttempt, listAttemptBehaviorEvents, listExamAttempts } from '@/api/attempts'
import { toErrorMessage } from '@/api/errors'
import { createScoreExport, downloadScoreExport, getExam } from '@/api/exams'
import type { AttemptBehaviorEvent, AttemptStatus, AttemptSummary } from '@/api/types'
import TsEmptyState from '@/components/ui/TsEmptyState.vue'
import TsStatusPill from '@/components/ui/TsStatusPill.vue'
import TsTimeline, { type TimelineItem } from '@/components/ui/TsTimeline.vue'
import { RoutePaths } from '@/router/routes'
import { formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const examId = Number(route.params.id)
const examTitle = ref(`#${route.params.id}`)
const items = ref<AttemptSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const status = ref<AttemptStatus | ''>('')
const loading = ref(false)
const exporting = ref(false)
const forcingId = ref<number | null>(null)
const error = ref('')
const behaviorOpen = ref(false)
const behaviorLoading = ref(false)
const behaviorEvents = ref<AttemptBehaviorEvent[]>([])
const behaviorTitle = ref('行为时间线')

const behaviorTimeline = computed<TimelineItem[]>(() =>
  behaviorEvents.value.map((event) => ({
    id: event.id,
    title: behaviorEventTitle(event.event_type),
    detail: behaviorEventDetail(event),
    time: formatDateTime(event.created_at),
    tone: behaviorEventTone(event.event_type),
  })),
)

function statusLabel(value: AttemptStatus): string {
  switch (value) {
    case 'IN_PROGRESS':
      return '进行中'
    case 'SUBMITTED':
      return '已交卷'
    case 'TIMED_OUT':
      return '超时交卷'
    default:
      return value
  }
}

function statusTone(value: AttemptStatus): 'warning' | 'success' | 'info' | 'danger' | 'neutral' {
  switch (value) {
    case 'IN_PROGRESS':
      return 'warning'
    case 'SUBMITTED':
      return 'success'
    case 'TIMED_OUT':
      return 'danger'
    default:
      return 'neutral'
  }
}

function behaviorEventTitle(type: string): string {
  if (type === 'FOCUS_LEAVE') return '切屏'
  if (type === 'FORCE_SUBMIT') return '强制交卷'
  return type
}

function behaviorEventTone(type: string): TimelineItem['tone'] {
  if (type === 'FORCE_SUBMIT') return 'danger'
  if (type === 'FOCUS_LEAVE') return 'warning'
  return 'neutral'
}

function behaviorEventDetail(event: AttemptBehaviorEvent): string {
  const payload = event.payload || {}
  if (event.event_type === 'FOCUS_LEAVE' && payload.focus_leave_count != null) {
    return `累计切屏 ${String(payload.focus_leave_count)} 次`
  }
  if (event.event_type === 'FORCE_SUBMIT') {
    const reason = payload.reason != null ? String(payload.reason) : '未知原因'
    const limit = payload.limit != null ? `，上限 ${String(payload.limit)}` : ''
    return `${reason}${limit}`
  }
  return JSON.stringify(payload)
}

async function openBehavior(row: AttemptSummary): Promise<void> {
  behaviorTitle.value = `行为 · ${row.username || row.user_id} (#${row.id})`
  behaviorOpen.value = true
  behaviorLoading.value = true
  behaviorEvents.value = []
  try {
    const res = await listAttemptBehaviorEvents(row.id)
    behaviorEvents.value = res.items ?? []
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    behaviorLoading.value = false
  }
}

async function loadList(): Promise<void> {
  if (!Number.isInteger(examId) || examId <= 0) {
    error.value = '考试编号无效'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const result = await listExamAttempts(examId, {
      status: status.value,
      page: page.value,
      page_size: pageSize.value,
    })
    items.value = result.items
    total.value = result.total
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  void loadList()
}

function handlePageChange(next: number): void {
  page.value = next
  void loadList()
}

function goResult(id: number): void {
  void router.push(RoutePaths.attemptResult(id))
}

function goGrading(): void {
  void router.push(RoutePaths.adminExamGrading(examId))
}

async function handleForceSubmit(row: AttemptSummary): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确认强制收卷「${row.username || row.user_id}」？将按超时交卷处理并自动判分。`,
      '强制交卷',
      { confirmButtonText: '强制交卷', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  forcingId.value = row.id
  try {
    await forceSubmitAttempt(row.id)
    ElMessage.success('已强制交卷')
    await loadList()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    forcingId.value = null
  }
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    const job = await createScoreExport(examId, { format: 'xlsx' })
    const blob = await downloadScoreExport(job.id)
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = job.file_name
    anchor.click()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${job.row_count} 条成绩`)
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    exporting.value = false
  }
}

function goBack(): void {
  void router.push(RoutePaths.adminExams)
}

onMounted(async () => {
  try {
    const exam = await getExam(examId)
    examTitle.value = exam.title
  } catch {
    /* keep fallback title */
  }
  await loadList()
})
</script>

<style scoped lang="scss">
.attempts__pending {
  font-size: 13px;
  color: var(--ts-text-secondary);
}

.attempts__actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
