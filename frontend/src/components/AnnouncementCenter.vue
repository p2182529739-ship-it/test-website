/**
 * Header notification bell: history drawer + login popup for unread student notices.
 * Overlays teleport to body so they are not trapped by the sticky header filter.
 */

<template>
  <div class="announcement-center">
    <el-badge :value="unreadCount" :hidden="unreadCount === 0" :max="99">
      <button
        type="button"
        class="announcement-center__bell"
        title="通知"
        aria-label="通知"
        @click="openDrawer"
      >
        <el-icon :size="18"><Bell /></el-icon>
      </button>
    </el-badge>
  </div>

  <Teleport to="body">
    <el-drawer
      v-model="drawerVisible"
      title="通知"
      size="380px"
      direction="rtl"
      append-to-body
      teleported
    >
      <div v-if="auth.isAdmin" class="announcement-center__admin">
        <el-button type="primary" link @click="goManage">去通知管理</el-button>
      </div>
      <el-empty v-if="!loading && items.length === 0" description="暂无通知" />
      <div v-loading="loading" class="announcement-center__list">
        <button
          v-for="item in items"
          :key="item.id"
          type="button"
          class="announcement-center__item"
          :class="{ 'is-unread': item.is_read === false }"
          @click="openDetail(item)"
        >
          <div class="announcement-center__item-head">
            <strong>{{ item.title }}</strong>
            <span v-if="item.is_read === false" class="announcement-center__dot" />
          </div>
          <p class="announcement-center__snippet">{{ item.content }}</p>
          <time>{{ formatDateTime(item.created_at) }}</time>
        </button>
      </div>
    </el-drawer>

    <el-dialog
      v-model="popupVisible"
      :title="popupItem?.title || '系统通知'"
      width="480px"
      append-to-body
      teleported
      :close-on-click-modal="false"
      @closed="onPopupClosed"
    >
      <p class="announcement-center__body">{{ popupItem?.content }}</p>
      <template #footer>
        <el-button type="primary" :loading="marking" @click="acknowledgePopup">我知道了</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="detailVisible"
      :title="detailItem?.title || '通知'"
      width="480px"
      append-to-body
      teleported
    >
      <p class="announcement-center__body">{{ detailItem?.content }}</p>
      <p class="announcement-center__meta">
        {{ detailItem ? formatDateTime(detailItem.created_at) : '' }}
      </p>
    </el-dialog>
  </Teleport>
</template>

<script setup lang="ts">
import { Bell } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import {
  fetchAnnouncementUnreadCount,
  listMyAnnouncements,
  markAnnouncementRead,
  type Announcement,
} from '@/api/announcements'
import { toErrorMessage } from '@/api/errors'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/format'

const auth = useAuthStore()
const router = useRouter()

const loading = ref(false)
const marking = ref(false)
const items = ref<Announcement[]>([])
const unreadCount = ref(0)
const drawerVisible = ref(false)
const popupVisible = ref(false)
const popupItem = ref<Announcement | null>(null)
const detailVisible = ref(false)
const detailItem = ref<Announcement | null>(null)
let popupStarted = false

function canUseInbox(): boolean {
  return auth.isAuthenticated && (auth.isStudent || auth.isAdmin)
}

async function refreshUnread(): Promise<void> {
  if (!canUseInbox()) {
    unreadCount.value = 0
    return
  }
  try {
    const res = await fetchAnnouncementUnreadCount()
    unreadCount.value = res.unread_count
  } catch {
    unreadCount.value = 0
  }
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    if (!canUseInbox()) {
      items.value = []
      return
    }
    items.value = await listMyAnnouncements({ limit: 50 })
    unreadCount.value = items.value.filter((item) => item.is_read === false).length
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function openDrawer(): Promise<void> {
  drawerVisible.value = true
  await loadList()
}

function goManage(): void {
  drawerVisible.value = false
  void router.push(RoutePaths.adminAnnouncements)
}

async function openDetail(item: Announcement): Promise<void> {
  detailItem.value = item
  detailVisible.value = true
  if (item.is_read === false) {
    try {
      await markAnnouncementRead(item.id)
      item.is_read = true
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    } catch {
      // Keep drawer usable even if mark-read fails.
    }
  }
}

async function acknowledgePopup(): Promise<void> {
  if (!popupItem.value) return
  marking.value = true
  try {
    await markAnnouncementRead(popupItem.value.id)
    unreadCount.value = Math.max(0, unreadCount.value - 1)
    popupVisible.value = false
    popupItem.value = null
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    marking.value = false
  }
}

function onPopupClosed(): void {
  popupItem.value = null
}

async function maybePopupUnread(): Promise<void> {
  if (!canUseInbox() || popupStarted) return
  popupStarted = true
  try {
    // Newest first from API; login only pops the single latest unread.
    // Older notices stay in history (drawer) for new/returning users.
    const unread = await listMyAnnouncements({ unread_only: true, limit: 50 })
    unreadCount.value = unread.length
    const latest = unread[0]
    if (!latest) return
    popupItem.value = latest
    popupVisible.value = true
  } catch {
    // Presence of announcements is best-effort on enter.
  }
}

watch(
  () => [auth.isAuthenticated, auth.isStudent, auth.isAdmin] as const,
  () => {
    if (canUseInbox()) {
      void refreshUnread()
      void maybePopupUnread()
    } else {
      items.value = []
      unreadCount.value = 0
      popupStarted = false
    }
  },
)

onMounted(() => {
  if (canUseInbox()) {
    void refreshUnread()
    void maybePopupUnread()
  }
})
</script>

<style scoped lang="scss">
.announcement-center {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;

  &__bell {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border-radius: 999px;
    border: 1px solid rgb(255 255 255 / 70%);
    background: rgb(255 255 255 / 60%);
    color: var(--ts-text-regular);
    cursor: pointer;
    transition:
      background-color var(--ts-duration-fast) ease,
      border-color var(--ts-duration-fast) ease,
      color var(--ts-duration-fast) ease;

    &:hover {
      background: rgb(255 255 255 / 90%);
      border-color: var(--ts-hover-border);
      color: var(--ts-text-primary);
    }
  }
}

.announcement-center__admin {
  margin-bottom: 12px;
}

.announcement-center__list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 120px;
}

.announcement-center__item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 12px;
  border: 1px solid var(--ts-border);
  border-radius: 10px;
  background: var(--ts-bg-page);
  cursor: pointer;
  color: inherit;

  &.is-unread {
    border-color: color-mix(in srgb, var(--ts-color-primary) 40%, var(--ts-border));
    background: color-mix(in srgb, var(--ts-color-primary) 6%, var(--ts-bg-page));
  }

  time {
    display: block;
    margin-top: 6px;
    font-size: 12px;
    color: var(--ts-text-muted);
  }
}

.announcement-center__item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.announcement-center__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ts-color-primary);
  flex-shrink: 0;
}

.announcement-center__snippet {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--ts-text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.announcement-center__body {
  margin: 0;
  white-space: pre-wrap;
  line-height: 1.7;
  color: var(--ts-text-regular);
}

.announcement-center__meta {
  margin: 12px 0 0;
  font-size: 12px;
  color: var(--ts-text-muted);
}
</style>
