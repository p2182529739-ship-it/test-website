/**
 * Supervisory admin account management.
 */

import { http } from './http'
import type { AdminCreateInput, AdminProfile } from './types'

export function listAdmins(): Promise<AdminProfile[]> {
  return http.get('/admin/admins')
}

export function createAdminAccount(payload: AdminCreateInput): Promise<AdminProfile> {
  return http.post('/admin/admins', payload)
}

export function updateAdminPrivilege(id: number, isActive: boolean): Promise<AdminProfile> {
  return http.patch(`/admin/admins/${id}/privilege`, { is_active: isActive })
}
