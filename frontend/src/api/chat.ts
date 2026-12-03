/**
 * Chat platform APIs (contacts, DMs, groups, prefs, messages).
 */

import { http } from './http'
import type { ChatContact, ChatConversation, ChatMessage } from './types'

export function listChatContacts(): Promise<ChatContact[]> {
  return http.get('/chat/contacts')
}

export function listChatConversations(): Promise<ChatConversation[]> {
  return http.get('/chat/conversations')
}

export function openDirectConversation(peerUserId: number): Promise<ChatConversation> {
  return http.post('/chat/conversations', { peer_user_id: peerUserId })
}

export function createGroupConversation(payload: {
  subject: string
  member_user_ids: number[]
}): Promise<ChatConversation> {
  return http.post('/chat/conversations/group', payload)
}

export function getChatConversation(id: number): Promise<ChatConversation> {
  return http.get(`/chat/conversations/${id}`)
}

export function updateChatConversationPrefs(
  conversationId: number,
  prefs: { pinned?: boolean; muted?: boolean },
): Promise<ChatConversation> {
  return http.patch(`/chat/conversations/${conversationId}/prefs`, prefs)
}

export function listChatMessages(
  conversationId: number,
  params?: { after_id?: number; limit?: number },
): Promise<ChatMessage[]> {
  return http.get(`/chat/conversations/${conversationId}/messages`, { params })
}

export function sendChatMessage(
  conversationId: number,
  body: string,
  mentionUserIds: number[] = [],
): Promise<ChatMessage> {
  return http.post(`/chat/conversations/${conversationId}/messages`, {
    body,
    mention_user_ids: mentionUserIds,
  })
}

export function markChatRead(conversationId: number): Promise<void> {
  return http.post(`/chat/conversations/${conversationId}/read`)
}

/** hide: self only. clear_messages: wipe history for everyone + hide for self. */
export function removeChatConversation(
  conversationId: number,
  mode: 'hide' | 'clear_messages' = 'hide',
): Promise<void> {
  return http.delete(`/chat/conversations/${conversationId}`, { params: { mode } })
}

/** @deprecated use removeChatConversation(id, 'hide') */
export function hideChatConversation(conversationId: number): Promise<void> {
  return removeChatConversation(conversationId, 'hide')
}
