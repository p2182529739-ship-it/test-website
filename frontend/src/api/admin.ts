/**
 * Admin overview / todos / live monitor metrics.
 */

import { http } from './http'

export interface AdminOverviewTodos {
  pending_registrations: number
  pending_student_registrations: number
  pending_class_changes: number
  pending_grading_exams: number
  ongoing_exams: number
  unpublished_scores: number
}

export interface AdminOverview {
  message: string
  username: string
  is_supervisory: boolean
  department_name: string | null
  todos: AdminOverviewTodos
}

export interface MonitorMetrics {
  generated_at: string
  online_window_seconds: number
  online_students: number
  registered_students: number
  roster_students: number
  questions: number
  exams: number
  exams_published: number
  exams_draft: number
  ongoing_exams: number
  classes: number
  in_progress_attempts: number
}

export function fetchAdminOverview(): Promise<AdminOverview> {
  return http.get('/admin/overview')
}

export function fetchMonitorMetrics(): Promise<MonitorMetrics> {
  return http.get('/admin/monitor/metrics')
}
