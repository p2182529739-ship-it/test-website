/**
 * Student profile and class-change APIs.
 */

import { http } from './http'
import type { ClassChangeRequest, PublicClassOption, StudentProfile } from './types'

export function listPublicClasses(): Promise<PublicClassOption[]> {
  return http.get('/public/classes')
}

export function fetchStudentProfile(): Promise<StudentProfile> {
  return http.get('/student/profile')
}

export function updateStudentProfile(payload: {
  real_name?: string
  phone?: string
}): Promise<StudentProfile> {
  return http.patch('/student/profile', payload)
}

export function requestClassChange(toClassId: number): Promise<ClassChangeRequest> {
  return http.post('/student/class-change-requests', { to_class_id: toClassId })
}

export function listClassChangeRequests(
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | '' = 'PENDING',
): Promise<ClassChangeRequest[]> {
  const params = status ? { status } : undefined
  return http.get('/admin/class-change-requests', { params })
}

export function approveClassChange(id: number): Promise<ClassChangeRequest> {
  return http.post(`/admin/class-change-requests/${id}/approve`)
}

export function rejectClassChange(id: number, reason?: string): Promise<ClassChangeRequest> {
  return http.post(`/admin/class-change-requests/${id}/reject`, { reason: reason || null })
}
