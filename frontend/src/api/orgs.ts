/**
 * Organization classes and student roster.
 */

import { http } from './http'
import type { ClassRoom, ClassStaffOption, OrgStudent } from './types'

export interface StudentCreateInput {
  password: string
  real_name: string
  phone: string
  id_card: string
  class_id: number
  school_name?: string | null
  major_name?: string | null
  is_active?: boolean
}

export interface StudentUpdateInput {
  real_name?: string
  phone?: string
  id_card?: string
  class_id?: number
  school_name?: string | null
  major_name?: string | null
  password?: string
  is_active?: boolean
}

export function listClasses(): Promise<ClassRoom[]> {
  return http.get('/classes')
}

export function listClassStaffOptions(): Promise<ClassStaffOption[]> {
  return http.get('/classes/staff-options')
}

export function createClass(payload: {
  name: string
  academic_user_ids?: number[]
  instructor_user_ids?: number[]
}): Promise<ClassRoom> {
  return http.post('/classes', payload)
}

export function updateClass(
  classId: number,
  payload: {
    name?: string
    academic_user_ids?: number[]
    instructor_user_ids?: number[]
  },
): Promise<ClassRoom> {
  return http.patch(`/classes/${classId}`, payload)
}

export function deleteClass(classId: number): Promise<void> {
  return http.delete(`/classes/${classId}`)
}

export function listClassMembers(classId: number): Promise<OrgStudent[]> {
  return http.get(`/classes/${classId}/members`)
}

export function addClassMembers(classId: number, userIds: number[]): Promise<{ added: number }> {
  return http.post(`/classes/${classId}/members`, { user_ids: userIds })
}

export function removeClassMember(classId: number, userId: number): Promise<void> {
  return http.delete(`/classes/${classId}/members/${userId}`)
}

export interface OrgStudentPage {
  items: OrgStudent[]
  total: number
  page: number
  page_size: number
}

export function listOrgStudents(params?: {
  keyword?: string
  classId?: number | null
  page?: number
  pageSize?: number
}): Promise<OrgStudentPage> {
  const query: Record<string, string | number> = {}
  if (params?.keyword?.trim()) query.keyword = params.keyword.trim()
  if (params?.classId != null && params.classId > 0) query.class_id = params.classId
  if (params?.page != null) query.page = params.page
  if (params?.pageSize != null) query.page_size = params.pageSize
  return http.get('/students', { params: query })
}

export function createOrgStudent(payload: StudentCreateInput): Promise<OrgStudent> {
  return http.post('/students', payload)
}

export function updateOrgStudent(userId: number, payload: StudentUpdateInput): Promise<OrgStudent> {
  return http.patch(`/students/${userId}`, payload)
}

/** Permanently delete a student account (any org admin). */
export function deleteOrgStudent(userId: number): Promise<void> {
  return http.delete(`/students/${userId}`)
}
