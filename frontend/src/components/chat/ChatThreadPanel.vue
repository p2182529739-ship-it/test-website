/**
 * Shared message thread + composer for feedback and chat.
 * Typing `@` opens a mention picker: 所有人 first, then people.
 */

<template>
  <div class="chat-thread">
    <div ref="scrollerRef" v-loading="loading" class="chat-thread__list">
      <div v-if="!loading && messages.length === 0" class="chat-thread__empty">暂无消息</div>
      <div
        v-for="msg in messages"
        :key="msg.id"
        class="chat-thread__bubble"
        :class="{
          'is-mine': msg.sender_id === myUserId,
          'has-mention-all': msg.mention_all,
        }"
      >
        <div class="chat-thread__meta">
          <span>{{ msg.sender_display_name || msg.sender_username }}</span>
          <span>{{ formatTime(msg.created_at) }}</span>
        </div>
        <p class="chat-thread__body" v-html="formatBodyHtml(msg.body)" />
      </div>
    </div>

    <div class="chat-thread__composer">
      <div v-if="mentionOpen && mentionOptions.length > 0" class="mention-panel" role="listbox">
        <button
          v-for="(opt, index) in mentionOptions"
          :key="opt.key"
          type="button"
          class="mention-panel__item"
          :class="{ 'is-active': index === mentionIndex }"
          role="option"
          :aria-selected="index === mentionIndex"
          @mousedown.prevent="applyMention(opt)"
        >
          <span class="mention-panel__label">{{ opt.label }}</span>
          <span v-if="opt.hint" class="mention-panel__hint">{{ opt.hint }}</span>
        </button>
      </div>

      <el-input
        v-model="draft"
        type="textarea"
        :rows="3"
        maxlength="5000"
        show-word-limit
        :placeholder="composerPlaceholder"
        @keydown="onKeydown"
        @input="onDraftInput"
      />
      <div class="chat-thread__actions">
        <span class="muted">
          <template v-if="mentionTargets.length">输入 @ 选择提醒对象 · </template>
          Ctrl + Enter 发送
        </span>
        <el-button type="primary" :loading="sending" :disabled="!draft.trim()" @click="submit">
          发送
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import type { ChatMessage } from '@/api/types'

export interface MentionTarget {
  user_id: number
  display_name: string
  username?: string
  role_label?: string
}

type MentionOption =
  | { key: 'all'; kind: 'all'; label: string; hint: string; insert: string }
  | {
      key: string
      kind: 'user'
      label: string
      hint: string
      insert: string
      userId: number
    }

const props = withDefaults(
  defineProps<{
    messages: ChatMessage[]
    myUserId: number
    loading?: boolean
    sending?: boolean
    placeholder?: string
    /** Show「所有人」as the first mention option. */
    allowMentionAll?: boolean
    /** People that can be @-mentioned (usually other participants). */
    mentionTargets?: MentionTarget[]
  }>(),
  {
    loading: false,
    sending: false,
    placeholder: '输入消息…',
    allowMentionAll: false,
    mentionTargets: () => [],
  },
)

const emit = defineEmits<{
  send: [payload: { body: string; mention_user_ids: number[] }]
}>()

const draft = ref('')
const scrollerRef = ref<HTMLElement | null>(null)
const mentionOpen = ref(false)
const mentionQuery = ref('')
const mentionStart = ref(-1)
const mentionIndex = ref(0)
/** user_id -> display name inserted via picker (kept until draft no longer contains @name). */
const selectedMentions = ref<Map<number, string>>(new Map())

const composerPlaceholder = computed(() => {
  if (props.allowMentionAll || props.mentionTargets.length) {
    return props.placeholder.includes('@')
      ? props.placeholder
      : `${props.placeholder}（输入 @ 提醒成员）`
  }
  return props.placeholder
})

const mentionOptions = computed((): MentionOption[] => {
  const q = mentionQuery.value.trim().toLowerCase()
  const options: MentionOption[] = []
  if (props.allowMentionAll) {
    const allLabel = '所有人'
    if (!q || allLabel.includes(q) || 'all'.includes(q)) {
      options.push({
        key: 'all',
        kind: 'all',
        label: '@所有人',
        hint: '提醒会话内所有人',
        insert: '@所有人',
      })
    }
  }
  for (const target of props.mentionTargets) {
    if (target.user_id === props.myUserId) continue
    const name = target.display_name || target.username || String(target.user_id)
    const hay = `${name} ${target.username || ''} ${target.role_label || ''}`.toLowerCase()
    if (q && !hay.includes(q)) continue
    options.push({
      key: `u-${target.user_id}`,
      kind: 'user',
      label: `@${name}`,
      hint: [target.role_label, target.username].filter(Boolean).join(' · '),
      insert: `@${name}`,
      userId: target.user_id,
    })
  }
  return options.slice(0, 12)
})

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function formatBodyHtml(body: string): string {
  const escaped = escapeHtml(body)
  const names = props.mentionTargets
    .map((t) => t.display_name || t.username || '')
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
    .map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const people = names.length ? `|${names.join('|')}` : ''
  const pattern = new RegExp(`@(?:所有人|all${people})(?![A-Za-z0-9_])`, 'gi')
  return escaped.replace(pattern, (match) => `<span class="chat-mention">${match}</span>`)
}

function formatTime(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

async function scrollToBottom(): Promise<void> {
  await nextTick()
  const el = scrollerRef.value
  if (el) el.scrollTop = el.scrollHeight
}

function closeMention(): void {
  mentionOpen.value = false
  mentionQuery.value = ''
  mentionStart.value = -1
  mentionIndex.value = 0
}

function syncMentionState(text: string, caret = text.length): void {
  const before = text.slice(0, caret)
  const match = before.match(/(^|[\s\n])@([^\s@]*)$/)
  if (!match) {
    closeMention()
    return
  }
  mentionOpen.value = true
  mentionQuery.value = match[2] || ''
  mentionStart.value = before.length - (match[2]?.length || 0) - 1
  if (mentionIndex.value >= mentionOptions.value.length) {
    mentionIndex.value = Math.max(0, mentionOptions.value.length - 1)
  }
}

function onDraftInput(): void {
  // el-input @input gives the string value; caret assumed at end for textarea typing.
  syncMentionState(draft.value, draft.value.length)
  // Drop selected mentions no longer present in draft.
  for (const [userId, name] of [...selectedMentions.value.entries()]) {
    if (!draft.value.includes(`@${name}`)) {
      selectedMentions.value.delete(userId)
    }
  }
}

function applyMention(opt: MentionOption): void {
  const start = mentionStart.value
  if (start < 0) return
  const before = draft.value.slice(0, start)
  const after = draft.value.slice(start + 1 + mentionQuery.value.length)
  const insert = `${opt.insert} `
  draft.value = `${before}${insert}${after}`
  if (opt.kind === 'user') {
    selectedMentions.value.set(opt.userId, opt.insert.slice(1))
  }
  closeMention()
}

function collectMentionUserIds(body: string): number[] {
  const ids: number[] = []
  for (const [userId, name] of selectedMentions.value.entries()) {
    if (body.includes(`@${name}`)) ids.push(userId)
  }
  // Also match targets by display name even if picker map was lost (e.g. typed fully).
  const sorted = [...props.mentionTargets].sort(
    (a, b) => (b.display_name?.length || 0) - (a.display_name?.length || 0),
  )
  for (const target of sorted) {
    const name = target.display_name || target.username
    if (!name || target.user_id === props.myUserId) continue
    if (body.includes(`@${name}`) && !ids.includes(target.user_id)) {
      ids.push(target.user_id)
    }
  }
  return ids
}

function onKeydown(event: Event | KeyboardEvent): void {
  const e = event as KeyboardEvent
  if (mentionOpen.value && mentionOptions.value.length > 0) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      mentionIndex.value = (mentionIndex.value + 1) % mentionOptions.value.length
      return
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault()
      mentionIndex.value =
        (mentionIndex.value - 1 + mentionOptions.value.length) % mentionOptions.value.length
      return
    }
    if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey) {
      e.preventDefault()
      const opt = mentionOptions.value[mentionIndex.value]
      if (opt) applyMention(opt)
      return
    }
    if (e.key === 'Escape') {
      e.preventDefault()
      closeMention()
      return
    }
  }
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    submit()
  }
}

function submit(): void {
  const body = draft.value.trim()
  if (!body || props.sending) return
  closeMention()
  emit('send', {
    body,
    mention_user_ids: collectMentionUserIds(body),
  })
}

watch(
  () => props.messages.length,
  () => {
    void scrollToBottom()
  },
)

watch(
  () => props.sending,
  (busy, wasBusy) => {
    if (wasBusy && !busy) {
      draft.value = ''
      selectedMentions.value = new Map()
      closeMention()
      void scrollToBottom()
    }
  },
)

watch(mentionOptions, (opts) => {
  if (mentionOpen.value && opts.length === 0) {
    // Keep open only while still in an @ token; empty filter just shows nothing.
    mentionIndex.value = 0
  }
})

defineExpose({ clearDraft: () => { draft.value = '' } })
</script>

<style scoped>
.chat-thread {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 280px;
}

.chat-thread__list {
  flex: 1;
  max-height: 360px;
  overflow: auto;
  padding: 12px;
  background: color-mix(in srgb, var(--el-fill-color-light) 70%, transparent);
  border-radius: 8px;
}

.chat-thread__empty {
  color: var(--el-text-color-secondary);
  text-align: center;
  padding: 24px 0;
}

.chat-thread__bubble {
  max-width: 88%;
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: 10px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
}

.chat-thread__bubble.is-mine {
  margin-left: auto;
  background: color-mix(in srgb, var(--el-color-primary) 12%, var(--el-bg-color));
  border-color: color-mix(in srgb, var(--el-color-primary) 28%, var(--el-border-color-lighter));
}

.chat-thread__bubble.has-mention-all {
  border-color: color-mix(in srgb, var(--el-color-warning) 45%, var(--el-border-color-lighter));
}

.chat-thread__meta {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chat-thread__body {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.5;
}

.chat-thread__body :deep(.chat-mention) {
  color: var(--el-color-primary);
  font-weight: 600;
}

.chat-thread__composer {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0;
}

.mention-panel {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 100%;
  margin-bottom: 6px;
  max-height: 220px;
  overflow: auto;
  padding: 4px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color-overlay, #fff);
  box-shadow: var(--el-box-shadow-light);
  z-index: 5;
}

.mention-panel__item {
  display: flex;
  width: 100%;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  border: 0;
  background: transparent;
  text-align: left;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.mention-panel__item:hover,
.mention-panel__item.is-active {
  background: var(--el-fill-color-light);
}

.mention-panel__label {
  font-weight: 600;
  color: var(--el-color-primary);
}

.mention-panel__hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-thread__actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
  gap: 8px;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
