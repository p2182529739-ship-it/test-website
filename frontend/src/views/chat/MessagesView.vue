/**
 * Org chat: DMs + groups. Right-click a conversation for pin / mute / delete.
 */

<template>
  <div class="ts-page messages-page" @click="closeCtxMenu">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">消息</h2>
        <p class="ts-page-desc">
          右键会话可置顶、免打扰或删除；可发起单聊与群聊。问题反馈请走「问题反馈」。
        </p>
      </div>
      <div class="messages-page__actions">
        <el-button @click="openDirectPicker">发起单聊</el-button>
        <el-button type="primary" @click="openGroupPicker">发起群聊</el-button>
      </div>
    </header>

    <div class="messages-layout">
      <el-card shadow="never" class="messages-layout__list">
        <div v-loading="listLoading">
          <button
            v-for="row in conversations"
            :key="row.id"
            type="button"
            class="conv-item"
            :class="{
              'is-active': row.id === activeId,
              'is-pinned': row.pinned,
              'is-muted': row.muted,
            }"
            @click="selectConversation(row.id)"
            @contextmenu.prevent="openCtxMenu($event, row)"
          >
            <div class="conv-item__title">
              <span class="conv-item__name">
                <span v-if="row.pinned" class="conv-item__tag">置顶</span>
                <span v-if="row.kind === 'GROUP'" class="conv-item__tag is-group">群</span>
                {{ row.title }}
              </span>
              <span class="conv-item__badges">
                <span v-if="row.muted" class="conv-item__mute" title="免打扰（@所有人仍会提醒）">
                  免打扰
                </span>
                <el-badge v-if="row.unread_count > 0" :value="row.unread_count" />
              </span>
            </div>
            <div class="conv-item__preview">{{ row.last_message_preview || '暂无消息' }}</div>
          </button>
          <div v-if="!listLoading && conversations.length === 0" class="empty">暂无会话</div>
        </div>
      </el-card>

      <el-card shadow="never" class="messages-layout__thread">
        <template v-if="activeId">
          <div v-if="activeConversation" class="thread-head">
            <strong>{{ activeConversation.title }}</strong>
            <span class="muted">
              {{ activeConversation.kind === 'GROUP' ? '群聊' : '单聊' }}
              · {{ activeConversation.participants.length }} 人
              <template v-if="activeConversation.muted"> · 免打扰</template>
            </span>
          </div>
          <ChatThreadPanel
            :messages="messages"
            :my-user-id="auth.user?.id ?? 0"
            :loading="messagesLoading"
            :sending="sending"
            :allow-mention-all="Boolean(activeConversation)"
            :mention-targets="mentionTargets"
            @send="sendMessage"
          />
        </template>
        <div v-else class="empty">选择左侧会话，或发起新会话（右键会话可管理）</div>
      </el-card>
    </div>

    <Teleport to="body">
      <ul
        v-if="ctxMenu.visible && ctxMenu.row"
        class="chat-ctx-menu"
        :style="{ left: `${ctxMenu.x}px`, top: `${ctxMenu.y}px` }"
        @click.stop
        @contextmenu.prevent
      >
        <li>
          <button type="button" @click="runCtxCommand(ctxMenu.row.pinned ? 'unpin' : 'pin')">
            {{ ctxMenu.row.pinned ? '取消置顶' : '置顶' }}
          </button>
        </li>
        <li>
          <button type="button" @click="runCtxCommand(ctxMenu.row.muted ? 'unmute' : 'mute')">
            {{ ctxMenu.row.muted ? '关闭免打扰' : '消息免打扰' }}
          </button>
        </li>
        <li class="is-divider" />
        <li>
          <button type="button" class="is-danger" @click="runCtxCommand('delete')">删除…</button>
        </li>
      </ul>
    </Teleport>

    <el-dialog v-model="directVisible" title="发起单聊" width="480px">
      <el-input
        v-model="contactQuery"
        placeholder="搜索姓名或账号"
        clearable
        style="margin-bottom: 12px"
      />
      <div v-loading="contactsLoading" class="contact-list">
        <button
          v-for="c in filteredContacts"
          :key="c.user_id"
          type="button"
          class="contact-item"
          @click="startDirect(c.user_id)"
        >
          <strong>{{ c.display_name }}</strong>
          <span class="muted">
            {{ c.role_label }}
            <template v-if="c.class_name"> · {{ c.class_name }}</template>
            · {{ c.username }}
          </span>
        </button>
        <div v-if="!contactsLoading && filteredContacts.length === 0" class="empty">没有可联系的人</div>
      </div>
    </el-dialog>

    <el-dialog v-model="groupVisible" title="发起群聊" width="560px" @closed="resetGroupForm">
      <el-form label-position="top">
        <el-form-item label="群聊名称" required>
          <el-input
            v-model="groupSubject"
            maxlength="200"
            show-word-limit
            placeholder="例如：期末复习组"
          />
        </el-form-item>
        <el-form-item label="选择成员" required>
          <div class="group-toolbar">
            <el-select
              v-model="groupClassFilter"
              clearable
              placeholder="按班级筛选"
              style="width: 200px"
            >
              <el-option label="全部" value="all" />
              <el-option label="无班级 / 管理员" value="none" />
              <el-option
                v-for="opt in classFilterOptions"
                :key="opt.id"
                :label="opt.name"
                :value="String(opt.id)"
              />
            </el-select>
            <el-input
              v-model="groupQuery"
              placeholder="搜索姓名或账号"
              clearable
              style="flex: 1"
            />
          </div>
          <div class="group-toolbar group-toolbar--actions">
            <el-button size="small" :disabled="filteredGroupContacts.length === 0" @click="selectVisibleMembers">
              全选当前筛选（{{ filteredGroupContacts.length }}）
            </el-button>
            <el-button
              size="small"
              :disabled="!canSelectWholeClass"
              @click="selectWholeClass"
            >
              加入整班
            </el-button>
            <el-button size="small" link :disabled="groupMemberIds.length === 0" @click="groupMemberIds = []">
              清空已选
            </el-button>
          </div>
          <div v-loading="contactsLoading" class="group-pick">
            <el-checkbox-group v-model="groupMemberIds">
              <el-checkbox
                v-for="c in filteredGroupContacts"
                :key="c.user_id"
                :label="c.user_id"
                class="group-pick__row"
              >
                {{ c.display_name }}
                <span class="muted">
                  {{ c.role_label }}
                  <template v-if="c.class_name"> · {{ c.class_name }}</template>
                  · {{ c.username }}
                </span>
              </el-checkbox>
            </el-checkbox-group>
            <div v-if="!contactsLoading && filteredGroupContacts.length === 0" class="empty">
              没有可选联系人
            </div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="groupVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="groupCreating"
          :disabled="!groupSubject.trim() || groupMemberIds.length < 1"
          @click="createGroup"
        >
          创建（已选 {{ groupMemberIds.length }} 人）
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteVisible" title="删除会话" width="440px">
      <p class="delete-dialog__lead">会话「{{ deleteTarget?.title }}」——请选择处理方式：</p>
      <ul class="delete-dialog__tips">
        <li>
          <strong>仅不显示</strong>：只从你的列表移除，对方仍可见；对方再发消息或你重新发起会出现。
        </li>
        <li>
          <strong>删除全部消息</strong>：清空双方聊天记录（不可恢复），并同时从你的列表移除。
        </li>
      </ul>
      <template #footer>
        <el-button @click="deleteVisible = false">取消</el-button>
        <el-button :loading="deleting" @click="confirmDelete('hide')">仅不显示</el-button>
        <el-button type="danger" :loading="deleting" @click="confirmDelete('clear_messages')">
          删除全部消息
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'

import {
  createGroupConversation,
  listChatContacts,
  listChatConversations,
  listChatMessages,
  markChatRead,
  openDirectConversation,
  removeChatConversation,
  sendChatMessage,
  updateChatConversationPrefs,
} from '@/api/chat'
import { toErrorMessage } from '@/api/errors'
import type { ChatContact, ChatConversation, ChatMessage } from '@/api/types'
import ChatThreadPanel from '@/components/chat/ChatThreadPanel.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const listLoading = ref(false)
const messagesLoading = ref(false)
const contactsLoading = ref(false)
const sending = ref(false)
const deleting = ref(false)
const groupCreating = ref(false)
const conversations = ref<ChatConversation[]>([])
const messages = ref<ChatMessage[]>([])
const contacts = ref<ChatContact[]>([])
const activeId = ref<number | null>(null)
const directVisible = ref(false)
const groupVisible = ref(false)
const deleteVisible = ref(false)
const deleteTarget = ref<ChatConversation | null>(null)
const contactQuery = ref('')
const groupQuery = ref('')
const groupSubject = ref('')
const groupMemberIds = ref<number[]>([])
/** 'all' | 'none' | class id string */
const groupClassFilter = ref<string>('all')

const ctxMenu = reactive<{
  visible: boolean
  x: number
  y: number
  row: ChatConversation | null
}>({
  visible: false,
  x: 0,
  y: 0,
  row: null,
})

const filteredContacts = computed(() => filterContacts(contactQuery.value, 'all'))
const filteredGroupContacts = computed(() =>
  filterContacts(groupQuery.value, groupClassFilter.value),
)
const activeConversation = computed(
  () => conversations.value.find((row) => row.id === activeId.value) ?? null,
)

const mentionTargets = computed(() => {
  const conv = activeConversation.value
  if (!conv) return []
  return conv.participants
    .filter((p) => p.user_id !== auth.user?.id)
    .map((p) => ({
      user_id: p.user_id,
      display_name: p.display_name,
      username: p.username,
      role_label: p.role_label,
    }))
})

const classFilterOptions = computed(() => {
  const map = new Map<number, string>()
  for (const c of contacts.value) {
    if (c.class_id && c.class_name) map.set(c.class_id, c.class_name)
  }
  return [...map.entries()]
    .map(([id, name]) => ({ id, name }))
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
})

const canSelectWholeClass = computed(() => {
  const raw = groupClassFilter.value
  if (raw === 'all' || raw === 'none') return false
  const id = Number(raw)
  return Number.isFinite(id) && contacts.value.some((c) => c.class_id === id)
})

function filterContacts(query: string, classFilter: string): ChatContact[] {
  const q = query.trim().toLowerCase()
  return contacts.value.filter((c) => {
    if (classFilter === 'none') {
      if (c.class_id) return false
    } else if (classFilter !== 'all') {
      if (c.class_id !== Number(classFilter)) return false
    }
    if (!q) return true
    return (
      c.display_name.toLowerCase().includes(q) ||
      c.username.toLowerCase().includes(q) ||
      c.role_label.toLowerCase().includes(q) ||
      (c.class_name || '').toLowerCase().includes(q)
    )
  })
}

function closeCtxMenu(): void {
  ctxMenu.visible = false
  ctxMenu.row = null
}

function openCtxMenu(event: MouseEvent, row: ChatConversation): void {
  // Single shared menu — opening another chat replaces the previous one.
  const pad = 8
  const menuWidth = 168
  const menuHeight = 140
  const x = Math.min(event.clientX, window.innerWidth - menuWidth - pad)
  const y = Math.min(event.clientY, window.innerHeight - menuHeight - pad)
  ctxMenu.x = Math.max(pad, x)
  ctxMenu.y = Math.max(pad, y)
  ctxMenu.row = row
  ctxMenu.visible = true
}

async function runCtxCommand(command: string): Promise<void> {
  const row = ctxMenu.row
  closeCtxMenu()
  if (!row) return
  if (command === 'delete') {
    deleteTarget.value = row
    deleteVisible.value = true
    return
  }
  try {
    if (command === 'pin') {
      await updateChatConversationPrefs(row.id, { pinned: true })
      ElMessage.success('已置顶')
    } else if (command === 'unpin') {
      await updateChatConversationPrefs(row.id, { pinned: false })
      ElMessage.success('已取消置顶')
    } else if (command === 'mute') {
      await updateChatConversationPrefs(row.id, { muted: true })
      ElMessage.success('已开启免打扰')
    } else if (command === 'unmute') {
      await updateChatConversationPrefs(row.id, { muted: false })
      ElMessage.success('已关闭免打扰')
    }
    await loadConversations()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function loadConversations(): Promise<void> {
  listLoading.value = true
  try {
    conversations.value = await listChatConversations()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    conversations.value = []
  } finally {
    listLoading.value = false
  }
}

async function loadContacts(): Promise<void> {
  contactsLoading.value = true
  try {
    contacts.value = await listChatContacts()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    contacts.value = []
  } finally {
    contactsLoading.value = false
  }
}

async function selectConversation(id: number): Promise<void> {
  closeCtxMenu()
  activeId.value = id
  messagesLoading.value = true
  try {
    messages.value = await listChatMessages(id)
    await markChatRead(id)
    await loadConversations()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
    messages.value = []
  } finally {
    messagesLoading.value = false
  }
}

function openDirectPicker(): void {
  closeCtxMenu()
  contactQuery.value = ''
  directVisible.value = true
  void loadContacts()
}

function openGroupPicker(): void {
  closeCtxMenu()
  resetGroupForm()
  groupVisible.value = true
  void loadContacts()
}

function resetGroupForm(): void {
  groupSubject.value = ''
  groupQuery.value = ''
  groupClassFilter.value = 'all'
  groupMemberIds.value = []
}

function selectVisibleMembers(): void {
  const ids = filteredGroupContacts.value.map((c) => c.user_id)
  groupMemberIds.value = [...new Set([...groupMemberIds.value, ...ids])]
}

function selectWholeClass(): void {
  const raw = groupClassFilter.value
  if (raw === 'all' || raw === 'none') return
  const classId = Number(raw)
  const ids = contacts.value.filter((c) => c.class_id === classId).map((c) => c.user_id)
  groupMemberIds.value = [...new Set([...groupMemberIds.value, ...ids])]
  ElMessage.success(`已加入该班 ${ids.length} 人`)
}

async function startDirect(peerUserId: number): Promise<void> {
  try {
    const conv = await openDirectConversation(peerUserId)
    directVisible.value = false
    await loadConversations()
    await selectConversation(conv.id)
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  }
}

async function createGroup(): Promise<void> {
  const subject = groupSubject.value.trim()
  if (!subject || groupMemberIds.value.length < 1) return
  groupCreating.value = true
  try {
    const conv = await createGroupConversation({
      subject,
      member_user_ids: groupMemberIds.value,
    })
    groupVisible.value = false
    await loadConversations()
    await selectConversation(conv.id)
    ElMessage.success('群聊已创建')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    groupCreating.value = false
  }
}

async function sendMessage(payload: {
  body: string
  mention_user_ids: number[]
}): Promise<void> {
  if (!activeId.value) return
  sending.value = true
  try {
    const msg = await sendChatMessage(
      activeId.value,
      payload.body,
      payload.mention_user_ids,
    )
    messages.value = [...messages.value, msg]
    await loadConversations()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    sending.value = false
  }
}

async function confirmDelete(mode: 'hide' | 'clear_messages'): Promise<void> {
  const row = deleteTarget.value
  if (!row) return
  deleting.value = true
  try {
    await removeChatConversation(row.id, mode)
    deleteVisible.value = false
    if (activeId.value === row.id) {
      activeId.value = null
      messages.value = []
    }
    await loadConversations()
    ElMessage.success(mode === 'hide' ? '已从你的列表隐藏' : '已删除双方消息并移出列表')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    deleting.value = false
  }
}

function onWindowScroll(): void {
  if (ctxMenu.visible) closeCtxMenu()
}

onMounted(async () => {
  window.addEventListener('scroll', onWindowScroll, true)
  window.addEventListener('resize', closeCtxMenu)
  await Promise.all([loadConversations(), loadContacts()])
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', onWindowScroll, true)
  window.removeEventListener('resize', closeCtxMenu)
})
</script>

<style scoped>
.messages-page__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.messages-layout {
  display: grid;
  grid-template-columns: minmax(240px, 320px) 1fr;
  gap: 16px;
  min-height: 520px;
}

.messages-layout__list,
.messages-layout__thread {
  min-height: 520px;
}

.conv-item,
.contact-item {
  display: block;
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
  cursor: pointer;
  padding: 10px 8px;
  border-radius: 8px;
}

.conv-item:hover,
.contact-item:hover,
.conv-item.is-active {
  background: var(--el-fill-color-light);
}

.conv-item.is-pinned {
  background: color-mix(in srgb, var(--el-color-warning) 8%, transparent);
}

.conv-item__title {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-weight: 600;
  align-items: center;
}

.conv-item__name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conv-item__tag {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  padding: 0 5px;
  border-radius: 4px;
  color: var(--el-color-warning-dark-2);
  background: color-mix(in srgb, var(--el-color-warning) 22%, transparent);
}

.conv-item__tag.is-group {
  color: var(--el-color-primary-dark-2);
  background: color-mix(in srgb, var(--el-color-primary) 18%, transparent);
}

.conv-item__badges {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.conv-item__mute {
  font-size: 12px;
  opacity: 0.75;
}

.conv-item__preview {
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.contact-list,
.group-pick {
  max-height: 360px;
  overflow: auto;
}

.contact-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.group-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
  align-items: center;
}

.group-toolbar--actions {
  margin-bottom: 10px;
}

.group-pick__row {
  display: flex !important;
  width: 100%;
  margin-right: 0 !important;
  padding: 6px 4px;
  height: auto;
  white-space: normal;
}

.delete-dialog__lead {
  margin: 0 0 12px;
}

.delete-dialog__tips {
  margin: 0;
  padding-left: 18px;
  color: var(--el-text-color-regular);
  line-height: 1.6;
}

.empty {
  padding: 24px 8px;
  color: var(--el-text-color-secondary);
  text-align: center;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

@media (max-width: 860px) {
  .messages-layout {
    grid-template-columns: 1fr;
  }
}
</style>

<style>
/* Teleported context menu (single instance — no overlap). */
.chat-ctx-menu {
  position: fixed;
  z-index: 4000;
  margin: 0;
  padding: 6px;
  list-style: none;
  min-width: 148px;
  background: var(--el-bg-color-overlay, #fff);
  border: 1px solid var(--el-border-color-light);
  border-radius: 8px;
  box-shadow: var(--el-box-shadow-light);
}

.chat-ctx-menu li.is-divider {
  height: 1px;
  margin: 4px 0;
  background: var(--el-border-color-lighter);
}

.chat-ctx-menu button {
  display: block;
  width: 100%;
  border: 0;
  background: transparent;
  text-align: left;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.chat-ctx-menu button:hover {
  background: var(--el-fill-color-light);
}

.chat-ctx-menu button.is-danger {
  color: var(--el-color-danger);
}
</style>
