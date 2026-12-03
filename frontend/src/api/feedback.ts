/**
 * Feedback ticket APIs for users and supervisory admins.
 */

import { http } from './http'
import type { ChatMessage, FeedbackStatus, FeedbackTicket } from './types'

export function createFeedback(payload: {
  title: string
  content: string
}): Promise<FeedbackTicket> {
  return http.post('/feedback', payload)
}

export function listMyFeedback(status?: FeedbackStatus | ''): Promise<FeedbackTicket[]> {
  const params = status ? { status } : undefined
  return http.get('/feedback/mine', { params })
}

export function listAdminFeedback(status?: FeedbackStatus | ''): Promise<FeedbackTicket[]> {
  const params = status ? { status } : undefined
  return http.get('/admin/feedback', { params })
}

export function updateFeedbackStatus(
  id: number,
  status: FeedbackStatus,
): Promise<FeedbackTicket> {
  return http.patch(`/admin/feedback/${id}/status`, { status })
}

export function replyFeedback(
  id: number,
  payload: { reply: string; status?: FeedbackStatus },
): Promise<FeedbackTicket> {
  return http.post(`/admin/feedback/${id}/reply`, {
    reply: payload.reply,
    status: payload.status ?? 'DONE',
  })
}

export function listFeedbackMessages(
  ticketId: number,
  params?: { after_id?: number; limit?: number },
): Promise<ChatMessage[]> {
  return http.get(`/feedback/${ticketId}/messages`, { params })
}

export function postFeedbackMessage(ticketId: number, body: string): Promise<ChatMessage> {
  return http.post(`/feedback/${ticketId}/messages`, { body })
}
