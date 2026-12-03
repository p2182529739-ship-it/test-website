/**
 * Student roster management and registration review APIs.
 */

import { http } from './http'
import type {
  RosterBatch,
  RosterImportResult,
  RosterPage,
  RosterStudent,
  StudentRegistration,
  StudentRegistrationStatus,
} from './types'

export interface RosterListParams {
  keyword?: string
  class_name?: string
  claimed?: boolean
  page?: number
  page_size?: number
}

export interface RosterStudentInput {
  real_name: string
  id_card: string
  phone?: string | null
  school_name?: string | null
  major_name?: string | null
  class_name: string
  student_no?: string | null
  external_ref?: string | null
}

export function listRoster(params?: RosterListParams): Promise<RosterPage> {
  return http.get('/admin/roster', { params })
}

export function listRosterClassNames(): Promise<string[]> {
  return http.get('/admin/roster/class-names')
}

export function createRosterStudent(payload: RosterStudentInput): Promise<RosterStudent> {
  return http.post('/admin/roster', payload)
}

export function updateRosterStudent(
  id: number,
  payload: Partial<RosterStudentInput>,
): Promise<RosterStudent> {
  return http.patch(`/admin/roster/${id}`, payload)
}

export function deleteRosterStudent(id: number): Promise<{ ok: boolean }> {
  return http.delete(`/admin/roster/${id}`)
}

export function listRosterBatches(): Promise<RosterBatch[]> {
  return http.get('/admin/roster/batches')
}

export function downloadRosterTemplate(): Promise<Blob> {
  return http.get('/admin/roster/template', { responseType: 'blob' })
}

export function importRoster(file: File): Promise<RosterImportResult> {
  const form = new FormData()
  form.append('file', file)
  return http.post('/admin/roster/import', form)
}

export function listStudentRegistrations(
  status: StudentRegistrationStatus | '' = 'PENDING',
): Promise<StudentRegistration[]> {
  const params = status ? { status } : undefined
  return http.get('/admin/student-registrations', { params })
}

export function approveStudentRegistration(id: number): Promise<StudentRegistration> {
  return http.post(`/admin/student-registrations/${id}/approve`)
}

export function rejectStudentRegistration(
  id: number,
  reason?: string,
): Promise<StudentRegistration> {
  return http.post(`/admin/student-registrations/${id}/reject`, { reason: reason || null })
}
