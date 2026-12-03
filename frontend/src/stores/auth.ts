/**
 * Authentication state: token, current user, and session restoration.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import {
  fetchCurrentUser,
  login as loginRequest,
  register as registerRequest,
  registerAdmin as registerAdminRequest,
} from '@/api/auth'
import { ApiError } from '@/api/errors'
import type {
  AdminProfile,
  AdminRegisterInput,
  LoginInput,
  RegisterInput,
  User,
  UserRole,
} from '@/api/types'
import { storage } from '@/utils/storage'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(null)
  const user = ref<User | null>(null)
  /**
   * Tracks whether session restoration has completed. The router waits for
   * this before allowing navigation, so protected content never flashes.
   */
  const initialized = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value) && user.value !== null)
  const role = computed<UserRole | null>(() => user.value?.role ?? null)
  const isAdmin = computed(() => role.value === 'admin')
  const isStudent = computed(() => role.value === 'student')
  const isSupervisory = computed(() => Boolean(user.value?.is_supervisory))
  const displayName = computed(() => user.value?.username ?? '')

  async function login(payload: LoginInput): Promise<void> {
    const response = await loginRequest(payload)
    token.value = response.access_token
    storage.setToken(response.access_token)

    // Fetch the profile so the UI can render role-aware navigation.
    user.value = await fetchCurrentUser()
    initialized.value = true
  }

  async function register(payload: RegisterInput) {
    const created = await registerRequest(payload)
    // Registration does not return a token; the user logs in afterwards.
    return created
  }

  async function registerAdmin(payload: AdminRegisterInput): Promise<AdminProfile> {
    return registerAdminRequest(payload)
  }

  /**
   * Restores the session from `sessionStorage`.
   *
   * A stored token is only trusted after `/users/me` confirms it. Failures
   * clear the session silently — the user simply lands on the login page.
   */
  async function restoreSession(): Promise<void> {
    if (initialized.value) return

    const storedToken = storage.getToken()
    if (!storedToken) {
      initialized.value = true
      return
    }

    token.value = storedToken

    try {
      user.value = await fetchCurrentUser()
    } catch (error) {
      // Expired or revoked token — drop it and continue as a guest.
      if (error instanceof ApiError && error.isUnauthorized) {
        clear()
      } else {
        // Network failure: keep the token so a later retry can succeed.
        user.value = null
      }
    } finally {
      initialized.value = true
    }
  }

  /** Clears the in-memory state and the persisted token. */
  function clear(): void {
    token.value = null
    user.value = null
    storage.clearToken()
  }

  /** Alias used when the session expires mid-flight. */
  function logout(): void {
    clear()
  }

  return {
    token,
    user,
    initialized,
    isAuthenticated,
    role,
    isAdmin,
    isStudent,
    isSupervisory,
    displayName,
    login,
    register,
    registerAdmin,
    restoreSession,
    clear,
    logout,
  }
})
