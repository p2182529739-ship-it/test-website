/**
 * Admin registration review APIs.
 */

import { http } from './http'
import type { AdminProfile, AdminRegistrationStatus } from './types'

export function listAdminRegistrations(
  status: AdminRegistrationStatus | '' = 'PENDING',
): Promise<AdminProfile[]> {
  const params = status ? { status } : undefined
  return http.get('/admin/admin-registrations', { params })
}

export function approveAdminRegistration(id: number): Promise<AdminProfile> {
  return http.post(`/admin/admin-registrations/${id}/approve`)
}

export function rejectAdminRegistration(id: number, reason?: string): Promise<AdminProfile> {
  return http.post(`/admin/admin-registrations/${id}/reject`, { reason: reason || null })
}
