/**
 * Global navigation guards: session restoration, authentication and role checks.
 *
 * The backend enforces authorization on every endpoint. These guards exist to
 * improve the user experience, not to provide a security boundary.
 */

import type { NavigationGuard } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

import { RoutePaths } from './routes'

export const authGuard: NavigationGuard = async (to) => {
  const auth = useAuthStore()

  // Wait for session restoration before deciding anything, otherwise protected
  // content can flash before the 401 comes back.
  if (!auth.initialized) {
    await auth.restoreSession()
  }

  const isPublic = to.meta.public === true
  const requiresAuth = to.meta.requiresAuth === true

  // Logged-in users have no reason to see the login or register page.
  if (isPublic && auth.isAuthenticated) {
    if (to.path === RoutePaths.login || to.path === RoutePaths.register) {
      return { path: RoutePaths.home }
    }
  }

  if (requiresAuth && !auth.isAuthenticated) {
    // Preserve the intended destination so the user can be sent back after
    // logging in.
    return {
      path: RoutePaths.login,
      query: to.fullPath === RoutePaths.home ? {} : { redirect: to.fullPath },
    }
  }

  const allowedRoles = to.meta.roles
  if (allowedRoles && allowedRoles.length > 0) {
    if (!auth.role || !allowedRoles.includes(auth.role)) {
      return { path: RoutePaths.forbidden }
    }
  }

  if (to.meta.requiresSupervisory === true && !auth.isSupervisory) {
    return { path: RoutePaths.forbidden }
  }

  return true
}

/** Sets the document title from the route meta. */
export const titleGuard: NavigationGuard = (to) => {
  const appTitle = import.meta.env.VITE_APP_TITLE ?? 'Test WebSite'
  document.title = to.meta.title ? `${to.meta.title} · ${appTitle}` : appTitle
  return true
}
