/**
 * Home workspace: greeting + rich shortcut navigation by role.
 */

<template>
  <div class="ts-page home-view">
    <section class="home-view__status">
      <div>
        <p class="ts-mono home-view__eyebrow">工作台</p>
        <h2 class="ts-page-title">你好，{{ auth.displayName }}</h2>
        <p class="home-view__role">{{ auth.isAdmin ? '管理员' : '学生' }}</p>
      </div>
    </section>

    <section class="home-view__nav">
      <h3 class="home-view__nav-title">快捷入口</h3>
      <div class="home-view__nav-grid">
        <button
          v-for="item in primaryNav"
          :key="item.path"
          type="button"
          class="home-view__nav-item"
          @click="go(item.path)"
        >
          <span class="home-view__nav-icon" :data-tone="item.tone">
            <el-icon :size="20"><component :is="item.icon" /></el-icon>
          </span>
          <span class="home-view__nav-label">{{ item.label }}</span>
          <span class="home-view__nav-hint">{{ item.hint }}</span>
        </button>
      </div>
    </section>

    <section v-if="secondaryNav.length" class="home-view__nav">
      <h3 class="home-view__nav-title">更多</h3>
      <div class="home-view__nav-grid home-view__nav-grid--compact">
        <button
          v-for="item in secondaryNav"
          :key="item.path"
          type="button"
          class="home-view__nav-item home-view__nav-item--compact"
          @click="go(item.path)"
        >
          <span class="home-view__nav-icon" :data-tone="item.tone">
            <el-icon :size="18"><component :is="item.icon" /></el-icon>
          </span>
          <span class="home-view__nav-label">{{ item.label }}</span>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import type { Component } from 'vue'
import {
  ChatDotRound,
  Checked,
  Collection,
  DataBoard,
  Document,
  EditPen,
  FolderOpened,
  Key,
  Notebook,
  PriceTag,
  School,
  Tickets,
  TrendCharts,
  User,
  UserFilled,
} from '@element-plus/icons-vue'
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'

interface NavItem {
  label: string
  hint?: string
  path: string
  icon: Component
  tone: 'blue' | 'ink' | 'warm' | 'teal'
}

const auth = useAuthStore()
const router = useRouter()

const studentPrimary: NavItem[] = [
  {
    label: '学习资料',
    hint: '课件与资料下载',
    path: RoutePaths.learningMaterials,
    icon: FolderOpened,
    tone: 'warm',
  },
  {
    label: '练习',
    hint: '刷题 / 试卷 / 错题 / 题单',
    path: RoutePaths.practice,
    icon: EditPen,
    tone: 'blue',
  },
  { label: '考试', hint: '已发布试卷', path: RoutePaths.exams, icon: Document, tone: 'ink' },
  { label: '成绩', hint: '交卷与成绩查询', path: RoutePaths.myAttempts, icon: Tickets, tone: 'teal' },
]

const studentSecondary: NavItem[] = [
  { label: '考试码', path: RoutePaths.examEntry, icon: Key, tone: 'ink' },
  { label: '题库浏览', path: RoutePaths.questions, icon: Collection, tone: 'teal' },
  { label: '个人资料', path: RoutePaths.profile, icon: User, tone: 'ink' },
  { label: '反馈', path: RoutePaths.feedback, icon: ChatDotRound, tone: 'warm' },
]

const adminPrimary: NavItem[] = [
  { label: '概览', hint: '管理入口', path: RoutePaths.adminDashboard, icon: DataBoard, tone: 'blue' },
  { label: '成绩', hint: '筛查与导出', path: RoutePaths.adminGrades, icon: TrendCharts, tone: 'warm' },
  { label: '题目', hint: '题库维护', path: RoutePaths.adminQuestions, icon: EditPen, tone: 'ink' },
  { label: '考试', hint: '组卷发布', path: RoutePaths.adminExams, icon: Tickets, tone: 'teal' },
  { label: '组卷', hint: '模板抽题', path: RoutePaths.adminPaperTemplates, icon: Notebook, tone: 'warm' },
]

const adminSecondaryBase: NavItem[] = [
  { label: '标签', path: RoutePaths.adminTags, icon: PriceTag, tone: 'ink' },
  { label: '班级', path: RoutePaths.adminClasses, icon: School, tone: 'blue' },
  { label: '学生', path: RoutePaths.adminStudents, icon: UserFilled, tone: 'teal' },
  { label: '花名册管理', path: RoutePaths.adminRoster, icon: FolderOpened, tone: 'warm' },
  { label: '学生审核', path: RoutePaths.adminStudentRegistrations, icon: Checked, tone: 'warm' },
  { label: '提交反馈', path: RoutePaths.feedback, icon: ChatDotRound, tone: 'ink' },
  { label: '消息', path: RoutePaths.messages, icon: ChatDotRound, tone: 'blue' },
  { label: '浏览题库', path: RoutePaths.questions, icon: Collection, tone: 'blue' },
]

const primaryNav = computed(() => (auth.isAdmin ? adminPrimary : studentPrimary))
const secondaryNav = computed(() => {
  if (!auth.isAdmin) {
    return [
      ...studentSecondary,
      { label: '消息', path: RoutePaths.messages, icon: ChatDotRound, tone: 'blue' },
    ]
  }
  const rows = [...adminSecondaryBase]
  if (auth.isSupervisory) {
    rows.splice(3, 0, {
      label: '审核',
      path: RoutePaths.adminRegistrations,
      icon: Checked,
      tone: 'warm',
    })
    rows.splice(4, 0, {
      label: '反馈处理',
      path: RoutePaths.adminFeedback,
      icon: ChatDotRound,
      tone: 'warm',
    })
  }
  return rows
})

function go(path: string): void {
  void router.push(path)
}
</script>

<style scoped lang="scss">
.home-view {
  gap: 28px;

  &__status {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--ts-border-color);
  }

  &__eyebrow {
    margin: 0 0 6px;
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__role {
    margin: 6px 0 0;
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__nav-title {
    margin: 0 0 12px;
    font-size: 13px;
    font-weight: 600;
    color: var(--ts-text-secondary);
  }

  &__nav-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;

    &--compact {
      grid-template-columns: repeat(5, minmax(0, 1fr));
    }
  }

  &__nav-item {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
    min-height: 118px;
    padding: 16px;
    border: 1px solid var(--ts-border-color);
    border-radius: var(--ts-radius-card);
    background: var(--ts-bg-card);
    box-shadow: 0 1px 2px rgb(17 24 39 / 4%), 0 6px 16px rgb(17 24 39 / 4%);
    text-align: left;
    cursor: pointer;
    transition:
      border-color var(--ts-duration-fast) ease,
      background-color var(--ts-duration-fast) ease,
      box-shadow var(--ts-duration-base) var(--ts-ease-out),
      transform var(--ts-duration-base) var(--ts-ease-out);

    &:hover {
      border-color: var(--ts-hover-border);
      background: var(--ts-bg-card);
      box-shadow: var(--ts-hover-shadow);
      transform: translateY(-2px);
    }

    &:active {
      transform: translateY(0);
      box-shadow: 0 1px 2px rgb(17 24 39 / 4%);
    }

    &--compact {
      min-height: 88px;
      padding: 12px 14px;
      gap: 8px;
      border-radius: 12px;
      box-shadow: 0 1px 2px rgb(17 24 39 / 4%), 0 4px 12px rgb(17 24 39 / 3%);
    }
  }

  &__nav-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 36px;
    height: 36px;
    border-radius: 10px;

    &[data-tone='blue'] {
      color: #1d4ed8;
      background: rgb(29 78 216 / 10%);
    }

    &[data-tone='ink'] {
      color: #334155;
      background: rgb(51 65 85 / 10%);
    }

    &[data-tone='warm'] {
      color: #b45309;
      background: rgb(180 83 9 / 10%);
    }

    &[data-tone='teal'] {
      color: #0f766e;
      background: rgb(15 118 110 / 10%);
    }
  }

  &__nav-label {
    font-size: 15px;
    font-weight: 600;
    color: var(--ts-text-primary);
  }

  &__nav-hint {
    margin-top: auto;
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__nav-item--compact &__nav-label {
    font-size: 13px;
    font-weight: 500;
  }
}

@media (max-width: 960px) {
  .home-view__nav-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));

    &--compact {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
}
</style>
