/**
 * Permission helpers for role-aware UI.
 */

import { computed } from 'vue'

import type { UserRole } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

export function usePermission() {
  const auth = useAuthStore()

  const isAdmin = computed(() => auth.isAdmin)
  const isStudent = computed(() => auth.isStudent)

  /** True when the current user holds one of the given roles. */
  function can(roles: UserRole[]): boolean {
    return auth.role !== null && roles.includes(auth.role)
  }

  /** True when the current user does not hold any of the given roles. */
  function cannot(roles: UserRole[]): boolean {
    return !can(roles)
  }

  return { isAdmin, isStudent, can, cannot }
}
