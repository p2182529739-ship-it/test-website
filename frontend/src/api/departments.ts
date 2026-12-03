/**
 * Department listing and supervisory CRUD.
 */

import { http } from './http'
import type { Department, DepartmentInput, DepartmentUpdateInput } from './types'

/** Public active departments for registration dropdown. */
export function listPublicDepartments(): Promise<Department[]> {
  return http.get('/departments')
}

export function listAdminDepartments(): Promise<Department[]> {
  return http.get('/admin/departments')
}

export function createDepartment(payload: DepartmentInput): Promise<Department> {
  return http.post('/admin/departments', payload)
}

export function updateDepartment(id: number, payload: DepartmentUpdateInput): Promise<Department> {
  return http.patch(`/admin/departments/${id}`, payload)
}

export function deleteDepartment(id: number): Promise<void> {
  return http.delete(`/admin/departments/${id}`)
}
