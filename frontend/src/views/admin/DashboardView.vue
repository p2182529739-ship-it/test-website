/**
 * Admin overview: live monitor metrics + lifecycle todos.
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">数据概览</h2>
        <p class="ts-page-subtitle">
          {{ overview?.department_name ? `${overview.department_name} · ` : '' }}{{ overview?.username || '' }}
          <span v-if="metrics" class="dashboard__live"> · 监测 {{ lastPolledLabel }}</span>
        </p>
      </div>
      <el-button :loading="loading" @click="reloadAll">刷新</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="dashboard__alert" />

    <section class="admin-dashboard__section">
      <div class="admin-dashboard__section-head">
        <h3 class="admin-dashboard__section-title">实时监测</h3>
        <p class="admin-dashboard__section-hint">
          在线按近 {{ onlineWindowMinutes }} 分钟心跳统计，约每 {{ pollSeconds }} 秒自动刷新
        </p>
      </div>
      <div class="admin-dashboard__grid admin-dashboard__grid--monitor">
        <div
          v-for="card in monitorCards"
          :key="card.key"
          class="admin-dashboard__metric"
          :class="{ 'admin-dashboard__metric--accent': card.accent }"
        >
          <p class="admin-dashboard__meta">{{ card.label }}</p>
          <p class="ts-mono admin-dashboard__value">{{ card.value }}</p>
          <p v-if="card.hint" class="admin-dashboard__hint">{{ card.hint }}</p>
        </div>
      </div>
    </section>

    <section class="admin-dashboard__section">
      <div class="admin-dashboard__section-head">
        <h3 class="admin-dashboard__section-title">待办</h3>
      </div>
      <div class="admin-dashboard__grid">
        <el-card
          v-for="card in todoCards"
          :key="card.key"
          shadow="never"
          class="admin-dashboard__card"
          @click="card.go()"
        >
          <p class="ts-mono admin-dashboard__meta">{{ card.label }}</p>
          <h3 class="ts-mono">{{ card.count }}</h3>
          <p>{{ card.hint }}</p>
        </el-card>
      </div>
    </section>

    <div class="admin-dashboard__grid admin-dashboard__grid--links">
      <el-card shadow="never" class="admin-dashboard__card" @click="goQuestions">
        <p class="ts-mono admin-dashboard__meta">题库</p>
        <h3>题目管理</h3>
      </el-card>
      <el-card shadow="never" class="admin-dashboard__card" @click="goExams">
        <p class="ts-mono admin-dashboard__meta">考试</p>
        <h3>考试列表</h3>
      </el-card>
      <el-card shadow="never" class="admin-dashboard__card" @click="goAnalytics">
        <p class="ts-mono admin-dashboard__meta">分析</p>
        <h3>成绩与知识点</h3>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  fetchAdminOverview,
  fetchMonitorMetrics,
  type AdminOverview,
  type MonitorMetrics,
} from '@/api/admin'
import { toErrorMessage } from '@/api/errors'
import { RoutePaths } from '@/router/routes'

const POLL_MS = 15_000

const router = useRouter()
const loading = ref(false)
const error = ref('')
const overview = ref<AdminOverview | null>(null)
const metrics = ref<MonitorMetrics | null>(null)
const lastPolledAt = ref<Date | null>(null)

let pollTimer: ReturnType<typeof setInterval> | null = null

const todos = computed(() => overview.value?.todos)

const pollSeconds = Math.round(POLL_MS / 1000)
const onlineWindowMinutes = computed(() =>
  Math.max(1, Math.round((metrics.value?.online_window_seconds ?? 300) / 60)),
)

const lastPolledLabel = computed(() => {
  if (!lastPolledAt.value) return '—'
  return lastPolledAt.value.toLocaleTimeString('zh-CN', { hour12: false })
})

const monitorCards = computed(() => {
  const m = metrics.value
  return [
    {
      key: 'online',
      label: '在线学生',
      value: m?.online_students ?? '—',
      hint: `近 ${onlineWindowMinutes.value} 分钟有心跳`,
      accent: true,
    },
    {
      key: 'registered',
      label: '注册学生',
      value: m?.registered_students ?? '—',
      hint: '已通过审核',
      accent: false,
    },
    {
      key: 'roster',
      label: '花名册',
      value: m?.roster_students ?? '—',
      hint: '组织内花名册人数',
      accent: false,
    },
    {
      key: 'questions',
      label: '题目数',
      value: m?.questions ?? '—',
      hint: '未删除题目',
      accent: false,
    },
    {
      key: 'exams',
      label: '考试数',
      value: m?.exams ?? '—',
      hint: m
        ? `已发布 ${m.exams_published} · 草稿 ${m.exams_draft}`
        : undefined,
      accent: false,
    },
    {
      key: 'ongoing',
      label: '进行中考试',
      value: m?.ongoing_exams ?? '—',
      hint: '当前时间窗内',
      accent: false,
    },
    {
      key: 'attempts',
      label: '作答中',
      value: m?.in_progress_attempts ?? '—',
      hint: '未交卷场次',
      accent: false,
    },
    {
      key: 'classes',
      label: '班级数',
      value: m?.classes ?? '—',
      hint: undefined,
      accent: false,
    },
  ]
})

const todoCards = computed(() => {
  const t = todos.value
  const cards = [
    {
      key: 'ongoing',
      label: '进行中考试',
      count: t?.ongoing_exams ?? 0,
      hint: '当前时间窗内可作答',
      go: () => void router.push({ path: RoutePaths.adminExams, query: { runtime: 'ONGOING' } }),
    },
    {
      key: 'grading',
      label: '待阅卷考试',
      count: t?.pending_grading_exams ?? 0,
      hint: '仍有未评分主观/编程题',
      go: () => void router.push(RoutePaths.adminGradingQueue),
    },
    {
      key: 'scores',
      label: '待公布成绩',
      count: t?.unpublished_scores ?? 0,
      hint: '已结束且未对学生公布',
      go: () => void router.push({ path: RoutePaths.adminExams, query: { runtime: 'ENDED' } }),
    },
    {
      key: 'student-reg',
      label: '学生注册',
      count: t?.pending_student_registrations ?? 0,
      hint: '待加入花名册的学生注册',
      go: () => void router.push(RoutePaths.adminStudentRegistrations),
    },
    {
      key: 'class',
      label: '改班申请',
      count: t?.pending_class_changes ?? 0,
      hint: '待审核的班级变更',
      go: () => void router.push(RoutePaths.adminClassChanges),
    },
  ]
  if (overview.value?.is_supervisory) {
    cards.unshift({
      key: 'reg',
      label: '管理员审核',
      count: t?.pending_registrations ?? 0,
      hint: '待批准的管理员注册',
      go: () => void router.push(RoutePaths.adminRegistrations),
    })
  }
  return cards
})

async function loadOverview(): Promise<void> {
  overview.value = await fetchAdminOverview()
}

async function loadMetrics(): Promise<void> {
  metrics.value = await fetchMonitorMetrics()
  lastPolledAt.value = new Date()
}

async function reloadAll(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    await Promise.all([loadOverview(), loadMetrics()])
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function pollMetricsQuietly(): Promise<void> {
  try {
    await loadMetrics()
  } catch {
    // Keep last good snapshot; manual refresh surfaces errors.
  }
}

function goQuestions(): void {
  void router.push(RoutePaths.adminQuestions)
}

function goExams(): void {
  void router.push(RoutePaths.adminExams)
}

function goAnalytics(): void {
  void router.push(RoutePaths.adminAnalytics)
}

onMounted(() => {
  void reloadAll()
  pollTimer = setInterval(() => {
    void pollMetricsQuietly()
  }, POLL_MS)
})

onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
})
</script>

<style scoped lang="scss">
.dashboard__alert {
  margin-bottom: 16px;
}

.dashboard__live {
  color: var(--ts-text-muted);
  font-size: 13px;
}

.admin-dashboard {
  &__section {
    margin-bottom: 24px;
  }

  &__section-head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 8px 16px;
    margin-bottom: 12px;
  }

  &__section-title {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  &__section-hint {
    margin: 0;
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 16px;
    margin-bottom: 16px;

    &--monitor {
      grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
      gap: 12px;
    }

    &--links {
      grid-template-columns: repeat(3, 1fr);
    }
  }

  &__metric {
    padding: 14px 16px;
    border: 1px solid var(--ts-border);
    border-radius: var(--ts-radius-md, 8px);
    background: var(--ts-bg-elevated, var(--ts-bg-page));

    &--accent {
      border-color: color-mix(in srgb, var(--ts-color-primary) 45%, var(--ts-border));
      background: color-mix(in srgb, var(--ts-color-primary) 8%, var(--ts-bg-page));
    }
  }

  &__value {
    margin: 0 0 4px;
    font-size: 26px;
    font-weight: 600;
    letter-spacing: -0.03em;
    line-height: 1.2;
  }

  &__hint {
    margin: 0;
    font-size: 12px;
    line-height: 1.4;
    color: var(--ts-text-muted);
  }

  &__card {
    cursor: pointer;

    h3 {
      margin: 0 0 8px;
      font-size: 22px;
      font-weight: 600;
      letter-spacing: -0.02em;
    }

    p {
      margin: 0;
      font-size: 13px;
      line-height: 1.6;
      color: var(--ts-text-secondary);
    }
  }

  &__meta {
    margin: 0 0 8px;
    font-size: 12px;
    color: var(--ts-text-muted);
  }
}

@media (max-width: 860px) {
  .admin-dashboard__grid--links {
    grid-template-columns: 1fr;
  }
}
</style>
