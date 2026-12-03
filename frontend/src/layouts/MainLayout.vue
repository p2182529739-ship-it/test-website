/**
 * Main application layout: header, collapsible sidebar and content.
 */

<template>
  <div class="main-layout" :class="{ 'is-sidebar-collapsed': sidebarCollapsed }">
    <header class="main-layout__header">
      <a
        class="main-layout__brand"
        href="#"
        title="返回工作台"
        @click.prevent="goHome"
      >
        <el-icon class="main-layout__logo"><Reading /></el-icon>
        <span v-show="!sidebarCollapsed" class="main-layout__title">Test WebSite</span>
      </a>

      <div class="main-layout__header-right">
        <el-tag v-if="auth.isAdmin" type="warning" effect="plain" size="small">管理</el-tag>
        <el-tag v-else type="info" effect="plain" size="small">学生</el-tag>

        <AnnouncementCenter />

        <el-tooltip
          :content="ui.magnifierEnabled ? '关闭 HUD' : '开启 HUD'"
          placement="bottom"
        >
          <button
            type="button"
            class="hud-toggle"
            :data-on="ui.magnifierEnabled"
            :aria-pressed="ui.magnifierEnabled"
            @click="ui.toggleMagnifier"
          >
            <span class="hud-toggle__dot" />
            <span class="hud-toggle__text">HUD</span>
          </button>
        </el-tooltip>

        <el-dropdown trigger="click" @command="handleCommand">
          <span class="main-layout__user">
            <el-icon><User /></el-icon>
            <span v-show="!sidebarCollapsed">{{ auth.displayName }}</span>
            <el-icon class="main-layout__caret"><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-if="auth.isStudent" command="profile">个人资料</el-dropdown-item>
              <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>

    <div class="main-layout__body">
      <aside class="main-layout__sidebar">
        <el-menu
          :default-active="activeMenu"
          :collapse="sidebarCollapsed"
          :collapse-transition="false"
          router
          class="main-layout__menu"
        >
          <template v-if="auth.isStudent">
            <div v-show="!sidebarCollapsed" class="main-layout__section">学生端</div>
            <el-menu-item index="/">
              <el-icon><HomeFilled /></el-icon>
              <template #title>首页</template>
            </el-menu-item>
            <el-menu-item index="/learning-materials">
              <el-icon><FolderOpened /></el-icon>
              <template #title>学习资料</template>
            </el-menu-item>
            <el-menu-item index="/exams">
              <el-icon><Document /></el-icon>
              <template #title>我的考试</template>
            </el-menu-item>
            <el-menu-item index="/exam/entry">
              <el-icon><Key /></el-icon>
              <template #title>考试码入场</template>
            </el-menu-item>
            <el-menu-item index="/my-attempts">
              <el-icon><Tickets /></el-icon>
              <template #title>成绩查询</template>
            </el-menu-item>
            <el-menu-item index="/homeworks">
              <el-icon><EditPen /></el-icon>
              <template #title>我的作业</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">练习</div>
            <el-menu-item index="/practice">
              <el-icon><EditPen /></el-icon>
              <template #title>刷题中心</template>
            </el-menu-item>
            <el-menu-item index="/practice/questions">
              <el-icon><Notebook /></el-icon>
              <template #title>题库练习</template>
            </el-menu-item>
            <el-menu-item index="/practice/wrong">
              <el-icon><PriceTag /></el-icon>
              <template #title>错题本</template>
            </el-menu-item>
            <el-menu-item index="/practice/sets">
              <el-icon><List /></el-icon>
              <template #title>题单</template>
            </el-menu-item>
            <el-menu-item index="/practice/progress">
              <el-icon><TrendCharts /></el-icon>
              <template #title>我的进展</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">其他</div>
            <el-menu-item index="/questions">
              <el-icon><Collection /></el-icon>
              <template #title>题库浏览</template>
            </el-menu-item>
            <el-menu-item index="/profile">
              <el-icon><UserFilled /></el-icon>
              <template #title>个人中心</template>
            </el-menu-item>
            <el-menu-item index="/messages">
              <el-icon><ChatLineRound /></el-icon>
              <template #title>消息</template>
            </el-menu-item>
            <el-menu-item index="/feedback">
              <el-icon><ChatDotRound /></el-icon>
              <template #title>反馈</template>
            </el-menu-item>
          </template>

          <template v-if="auth.isAdmin">
            <div v-show="!sidebarCollapsed" class="main-layout__section">首页</div>
            <el-menu-item index="/">
              <el-icon><HomeFilled /></el-icon>
              <template #title>工作台</template>
            </el-menu-item>
            <el-menu-item index="/admin">
              <el-icon><DataBoard /></el-icon>
              <template #title>数据概览</template>
            </el-menu-item>
            <el-menu-item index="/admin/grades">
              <el-icon><TrendCharts /></el-icon>
              <template #title>成绩管理</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">考试管理</div>
            <el-menu-item index="/admin/exams">
              <el-icon><Tickets /></el-icon>
              <template #title>考试列表</template>
            </el-menu-item>
            <el-menu-item index="/admin/homeworks">
              <el-icon><EditPen /></el-icon>
              <template #title>作业管理</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">教学管理</div>
            <el-menu-item index="/admin/learning-materials">
              <el-icon><Notebook /></el-icon>
              <template #title>学习资料</template>
            </el-menu-item>
            <el-menu-item index="/admin/stages">
              <el-icon><Collection /></el-icon>
              <template #title>学习阶段</template>
            </el-menu-item>
            <el-menu-item index="/admin/tags">
              <el-icon><PriceTag /></el-icon>
              <template #title>知识点</template>
            </el-menu-item>
            <el-menu-item index="/admin/categories">
              <el-icon><Menu /></el-icon>
              <template #title>考试分类</template>
            </el-menu-item>
            <el-menu-item index="/admin/classes">
              <el-icon><School /></el-icon>
              <template #title>班级管理</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">用户管理</div>
            <el-menu-item index="/admin/students">
              <el-icon><UserFilled /></el-icon>
              <template #title>学生管理</template>
            </el-menu-item>
            <el-menu-item index="/admin/roster">
              <el-icon><FolderOpened /></el-icon>
              <template #title>花名册管理</template>
            </el-menu-item>
            <el-menu-item index="/admin/student-registrations">
              <el-icon><Checked /></el-icon>
              <template #title>学生注册审核</template>
            </el-menu-item>
            <el-menu-item v-if="auth.isSupervisory" index="/admin/admins">
              <el-icon><Avatar /></el-icon>
              <template #title>教师账号</template>
            </el-menu-item>
            <el-menu-item v-if="auth.isSupervisory" index="/admin/admin-registrations">
              <el-icon><Checked /></el-icon>
              <template #title>管理员审核</template>
            </el-menu-item>
            <el-menu-item v-if="auth.isSupervisory" index="/admin/departments">
              <el-icon><OfficeBuilding /></el-icon>
              <template #title>部门权限</template>
            </el-menu-item>
            <el-menu-item index="/admin/class-changes">
              <el-icon><Switch /></el-icon>
              <template #title>改班申请</template>
            </el-menu-item>
            <el-menu-item index="/messages">
              <el-icon><ChatLineRound /></el-icon>
              <template #title>消息</template>
            </el-menu-item>
            <el-menu-item index="/feedback">
              <el-icon><ChatDotRound /></el-icon>
              <template #title>提交反馈</template>
            </el-menu-item>
            <el-menu-item v-if="auth.isSupervisory" index="/admin/feedback">
              <el-icon><ChatLineRound /></el-icon>
              <template #title>反馈处理</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">题库管理</div>
            <el-menu-item index="/admin/questions">
              <el-icon><EditPen /></el-icon>
              <template #title>题目列表</template>
            </el-menu-item>
            <el-menu-item index="/admin/questions/import/reviews">
              <el-icon><Checked /></el-icon>
              <template #title>导入审核</template>
            </el-menu-item>
            <el-menu-item index="/admin/questions/import/batches">
              <el-icon><Tickets /></el-icon>
              <template #title>导入批次</template>
            </el-menu-item>
            <el-menu-item index="/admin/import/word">
              <el-icon><Document /></el-icon>
              <template #title>Word 导入</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">试卷管理</div>
            <el-menu-item index="/admin/paper-templates">
              <el-icon><Notebook /></el-icon>
              <template #title>组卷模板</template>
            </el-menu-item>
            <el-menu-item index="/admin/practice/sets">
              <el-icon><List /></el-icon>
              <template #title>练习题单</template>
            </el-menu-item>
            <el-menu-item index="/admin/exams?runtime=DRAFT">
              <el-icon><Tickets /></el-icon>
              <template #title>草稿试卷</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">阅卷与成绩</div>
            <el-menu-item index="/admin/grading">
              <el-icon><EditPen /></el-icon>
              <template #title>待阅 / 成绩</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">数据分析</div>
            <el-menu-item index="/admin/analytics">
              <el-icon><DataBoard /></el-icon>
              <template #title>考试与知识点</template>
            </el-menu-item>

            <div v-show="!sidebarCollapsed" class="main-layout__section">系统管理</div>
            <el-menu-item index="/admin/announcements">
              <el-icon><Bell /></el-icon>
              <template #title>通知管理</template>
            </el-menu-item>
            <el-menu-item index="/admin/recycle-bin">
              <el-icon><Delete /></el-icon>
              <template #title>回收站</template>
            </el-menu-item>
            <el-menu-item index="/admin/system">
              <el-icon><OfficeBuilding /></el-icon>
              <template #title>系统说明</template>
            </el-menu-item>
          </template>
        </el-menu>

        <button
          type="button"
          class="main-layout__collapse"
          :aria-label="sidebarCollapsed ? '展开菜单' : '收起菜单'"
          :title="sidebarCollapsed ? '展开' : '收起'"
          @click="toggleSidebar"
        >
          <el-icon>
            <DArrowRight v-if="sidebarCollapsed" />
            <DArrowLeft v-else />
          </el-icon>
          <span v-show="!sidebarCollapsed">收起</span>
        </button>
      </aside>

      <main class="main-layout__content">
        <router-view v-slot="{ Component }">
          <transition name="fade-slide" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  ArrowDown,
  Avatar,
  Bell,
  ChatDotRound,
  ChatLineRound,
  Checked,
  Collection,
  DArrowLeft,
  DArrowRight,
  DataBoard,
  Delete,
  Document,
  EditPen,
  FolderOpened,
  HomeFilled,
  Key,
  List,
  Menu,
  Notebook,
  OfficeBuilding,
  PriceTag,
  Reading,
  School,
  Switch,
  Tickets,
  TrendCharts,
  User,
  UserFilled,
} from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AnnouncementCenter from '@/components/AnnouncementCenter.vue'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const sidebarCollapsed = computed(() => ui.sidebarCollapsed)

function goHome(): void {
  void router.push(RoutePaths.home)
}

function toggleSidebar(): void {
  ui.toggleSidebar()
}

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/admin/questions/import/batches')) return '/admin/questions/import/batches'
  if (path.startsWith('/admin/questions/import/reviews')) return '/admin/questions/import/reviews'
  if (path.startsWith('/admin/questions/import/confirm')) return '/admin/questions'
  if (path.startsWith('/admin/questions')) return '/admin/questions'
  if (path.startsWith('/admin/import/word')) return '/admin/import/word'
  if (path.startsWith('/admin/tags')) return '/admin/tags'
  if (path.startsWith('/admin/learning-materials')) return '/admin/learning-materials'
  if (path.startsWith('/admin/stages')) return '/admin/stages'
  if (path.startsWith('/admin/categories')) return '/admin/categories'
  if (path.startsWith('/admin/class-changes')) return '/admin/class-changes'
  if (path.startsWith('/admin/feedback')) return '/admin/feedback'
  if (path.startsWith('/admin/announcements')) return '/admin/announcements'
  if (path.startsWith('/messages')) return '/messages'
  if (path.startsWith('/admin/students')) return '/admin/students'
  if (path.startsWith('/admin/roster')) return '/admin/roster'
  if (path.startsWith('/admin/student-registrations')) return '/admin/student-registrations'
  if (path.startsWith('/admin/classes')) return '/admin/classes'
  if (path.startsWith('/admin/admin-registrations')) return '/admin/admin-registrations'
  if (path.startsWith('/admin/admins')) return '/admin/admins'
  if (path.startsWith('/admin/departments')) return '/admin/departments'
  if (path.startsWith('/admin/paper-templates')) return '/admin/paper-templates'
  if (path.startsWith('/admin/practice')) return '/admin/practice/sets'
  if (path.startsWith('/admin/analytics')) return '/admin/analytics'
  if (path.startsWith('/admin/grading')) return '/admin/grading'
  if (path.startsWith('/admin/system')) return '/admin/system'
  if (path.startsWith('/admin/recycle-bin')) return '/admin/recycle-bin'
  if (path.startsWith('/admin/exams')) {
    if (route.query.runtime === 'DRAFT') return '/admin/exams?runtime=DRAFT'
    return '/admin/exams'
  }
  if (path === '/admin') return '/admin'
  if (path.startsWith('/admin/')) return '/admin'
  if (path === '/') return '/'
  if (path.startsWith('/learning-materials')) return '/learning-materials'
  if (path.startsWith('/exam/entry')) return '/exam/entry'
  if (path.startsWith('/my-attempts')) return '/my-attempts'
  if (path.startsWith('/attempts')) return '/my-attempts'
  if (path.startsWith('/profile')) return '/profile'
  if (path.startsWith('/feedback')) return '/feedback'
  if (path.startsWith('/practice/wrong')) return '/practice/wrong'
  if (path.startsWith('/practice/sets')) return '/practice/sets'
  if (path.startsWith('/practice/progress')) return '/practice/progress'
  if (path.startsWith('/practice/questions')) return '/practice/questions'
  if (path.startsWith('/practice')) return '/practice'
  if (path.startsWith('/questions')) return '/questions'
  if (path.startsWith('/exams')) return '/exams'
  return '/'
})

async function handleCommand(command: string): Promise<void> {
  if (command === 'profile') {
    await router.push(RoutePaths.profile)
    return
  }
  if (command !== 'logout') return

  try {
    await ElMessageBox.confirm('确定退出登录？', '退出', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  auth.logout()
  await router.replace(RoutePaths.login)
}
</script>

<style scoped lang="scss">
.main-layout {
  display: flex;
  flex-direction: column;
  min-height: 100vh;

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    height: var(--ts-header-height);
    padding: 0 var(--ts-space-xl);
    background: var(--ts-bg-header);
    border-bottom: 1px solid rgb(255 255 255 / 60%);
    box-shadow: 0 1px 12px rgb(15 23 42 / 6%);
    /* Avoid backdrop-filter here: with sticky it becomes a containing block and
       traps Element Plus overlays (drawer/dialog) into the 60px header strip. */
    position: sticky;
    top: 0;
    z-index: 20;
  }

  &__brand {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    color: inherit;
    text-decoration: none;
    cursor: pointer;
    border-radius: 8px;
    outline: none;

    &:hover .main-layout__title {
      color: var(--ts-accent);
    }

    &:focus-visible {
      box-shadow: 0 0 0 2px color-mix(in srgb, var(--ts-accent) 45%, transparent);
    }
  }

  &__logo {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    font-size: 18px;
    color: #fff;
    background: var(--ts-accent);
    border-radius: 8px;
  }

  &__title {
    font-family: var(--ts-font-mono);
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }

  &__header-right {
    display: flex;
    align-items: center;
    gap: var(--ts-space-md);
    flex-shrink: 0;
    min-width: 0;
  }

  &__user {
    display: flex;
    align-items: center;
    gap: var(--ts-space-xs);
    padding: 6px 12px;
    border-radius: var(--ts-radius-pill);
    background: rgb(255 255 255 / 60%);
    border: 1px solid rgb(255 255 255 / 70%);
    cursor: pointer;
    color: var(--ts-text-regular);
    outline: none;
    transition:
      background-color var(--ts-duration-fast) ease,
      border-color var(--ts-duration-fast) ease,
      color var(--ts-duration-fast) ease;

    &:hover {
      background: rgb(255 255 255 / 90%);
      border-color: var(--ts-hover-border);
      color: var(--ts-text-primary);
    }

    &:active {
      transform: scale(0.98);
    }
  }

  &__caret {
    font-size: 12px;
  }

  &__body {
    display: flex;
    flex: 1;
    min-height: 0;
    gap: var(--ts-space-lg);
    padding: var(--ts-space-lg) var(--ts-space-xl) var(--ts-space-xl);
    max-width: 1440px;
    width: 100%;
    margin: 0 auto;
  }

  &__sidebar {
    width: var(--ts-sidebar-width);
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    background: var(--ts-bg-card);
    border: 1px solid var(--ts-glass-border);
    border-radius: 18px;
    box-shadow: var(--ts-glass-shadow);
    backdrop-filter: blur(var(--ts-glass-blur)) saturate(var(--ts-glass-saturate));
    -webkit-backdrop-filter: blur(var(--ts-glass-blur)) saturate(var(--ts-glass-saturate));
    overflow: hidden;
    padding: 8px 0 0;
    height: fit-content;
    position: sticky;
    top: calc(var(--ts-header-height) + var(--ts-space-lg));
    max-height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) * 2);
    transition: width var(--ts-duration-base) var(--ts-ease-out);
  }

  &__menu {
    border-right: none;
    background: transparent;
    flex: 1;
    overflow-y: auto;
    min-height: 0;

    :deep(.el-menu-item) {
      height: 40px;
      line-height: 40px;
      margin: 2px 8px;
      border-radius: 10px;
    }
  }

  &__section {
    margin: 14px 16px 6px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: var(--ts-text-muted);
    text-transform: uppercase;
  }

  &__collapse {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    width: calc(100% - 16px);
    margin: 8px;
    padding: 8px 10px;
    border: 1px solid rgb(15 23 42 / 8%);
    border-radius: 10px;
    background: rgb(15 23 42 / 3%);
    color: var(--ts-text-secondary);
    font-size: 13px;
    cursor: pointer;
    flex-shrink: 0;
    transition:
      background-color var(--ts-duration-fast) ease,
      color var(--ts-duration-fast) ease,
      border-color var(--ts-duration-fast) ease;

    &:hover {
      background: var(--ts-bg-hover);
      border-color: var(--ts-hover-border);
      color: var(--ts-text-primary);
    }
  }

  &__content {
    flex: 1;
    min-width: 0;
    overflow-y: visible;
  }

  &.is-sidebar-collapsed {
    .main-layout__sidebar {
      width: var(--ts-sidebar-collapsed-width);
    }

    .main-layout__collapse {
      width: calc(100% - 12px);
      margin: 8px 6px;
      padding: 8px 0;
    }
  }
}

.fade-slide-enter-active,
.fade-slide-leave-active {
  transition: opacity 0.16s ease;
}

.fade-slide-enter-from,
.fade-slide-leave-to {
  opacity: 0;
}

.hud-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  font-family: var(--ts-font-mono);
  font-size: 12px;
  letter-spacing: 0.04em;
  color: var(--ts-text-secondary);
  background: rgb(255 255 255 / 55%);
  border: 1px solid rgb(15 23 42 / 10%);
  border-radius: var(--ts-radius-pill);
  cursor: pointer;
  transition:
    background-color var(--ts-duration-fast) ease,
    border-color var(--ts-duration-fast) ease,
    color var(--ts-duration-fast) ease;

  &:hover {
    border-color: var(--ts-hover-border);
    color: var(--ts-text-primary);
  }
}

.hud-toggle__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: rgb(15 23 42 / 22%);
  transition: background-color var(--ts-duration-fast) ease;
}

.hud-toggle[data-on='true'] {
  color: var(--ts-text-primary);
  border-color: rgb(0 194 255 / 45%);
}

.hud-toggle[data-on='true'] .hud-toggle__dot {
  background: var(--ts-hud);
}
</style>
