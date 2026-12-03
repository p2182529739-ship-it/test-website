/**
 * Org announcements: admin publish/delete; shared inbox for students and admins.
 */

import { http } from './http'

export interface Announcement {
  id: number
  org_id: number
  title: string
  content: string
  created_by: number
  created_by_name: string | null
  created_at: string
  is_read?: boolean | null
}

export function listAdminAnnouncements(): Promise<Announcement[]> {
  return http.get('/admin/announcements')
}

export function createAnnouncement(payload: {
  title: string
  content: string
}): Promise<Announcement> {
  return http.post('/admin/announcements', payload)
}

export function deleteAnnouncement(id: number): Promise<void> {
  return http.delete(`/admin/announcements/${id}`)
}

/** Inbox for the current student or admin (includes read state). */
export function listMyAnnouncements(params?: {
  unread_only?: boolean
  limit?: number
}): Promise<Announcement[]> {
  return http.get('/me/announcements', { params })
}

export function fetchAnnouncementUnreadCount(): Promise<{ unread_count: number }> {
  return http.get('/me/announcements/unread-count')
}

export function markAnnouncementRead(id: number): Promise<Announcement> {
  return http.post(`/me/announcements/${id}/read`)
}
