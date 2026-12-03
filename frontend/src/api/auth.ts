/**
 * Authentication and user endpoints.
 */

import { http } from './http'
import type {
  AdminProfile,
  AdminRegisterInput,
  LoginInput,
  RegisterInput,
  StudentRegisterResult,
  TokenResponse,
  User,
} from './types'

/** Registers a new student account. */
export function register(payload: RegisterInput): Promise<StudentRegisterResult> {
  return http.post('/auth/register', payload)
}

/** Registers an administrator with full profile fields. */
export function registerAdmin(payload: AdminRegisterInput): Promise<AdminProfile> {
  return http.post('/auth/register/admin', payload)
}

/** Exchanges credentials for an access token. */
export function login(payload: LoginInput): Promise<TokenResponse> {
  return http.post('/auth/login', payload)
}

/** Fetches the current authenticated user. */
export function fetchCurrentUser(): Promise<User> {
  return http.get('/users/me')
}

/** Refreshes presence (`users.last_seen_at`) while the SPA stays open. */
export function postHeartbeat(): Promise<{
  ok: boolean
  role: string
  online_window_seconds: number
}> {
  return http.post('/me/heartbeat')
}

/** Admin-only health probe for the management dashboard. */
export function fetchAdminOverview(): Promise<{
  message: string
  username: string
  is_supervisory?: boolean
  department_name?: string | null
}> {
  return http.get('/admin/overview')
}
