/**
 * Session storage helpers for the access token.
 *
 * `sessionStorage` (not `localStorage`) is deliberate: the token dies with
 * the tab, limiting the blast radius of an XSS leak. See
 * BACKEND_REMEDIATION_PLAN B7 for the planned HttpOnly cookie migration.
 */

const TOKEN_KEY = 'ts_access_token'

export const storage = {
  getToken(): string | null {
    try {
      return sessionStorage.getItem(TOKEN_KEY)
    } catch {
      // Storage can be unavailable in private browsing modes.
      return null
    }
  },

  setToken(token: string): void {
    try {
      sessionStorage.setItem(TOKEN_KEY, token)
    } catch {
      /* ignore: the in-memory store still works for this session */
    }
  },

  clearToken(): void {
    try {
      sessionStorage.removeItem(TOKEN_KEY)
    } catch {
      /* ignore */
    }
  },
}

/* ------------------------------------------------------------------ */
/* Local draft storage (answer drafts, exam filters)                   */
/* ------------------------------------------------------------------ */

const DRAFT_PREFIX = 'ts_draft_'

export const draftStorage = {
  key(attemptId: number): string {
    return `${DRAFT_PREFIX}${attemptId}`
  },

  read<T>(attemptId: number): T | null {
    try {
      const raw = localStorage.getItem(this.key(attemptId))
      return raw ? (JSON.parse(raw) as T) : null
    } catch {
      return null
    }
  },

  write<T>(attemptId: number, value: T): void {
    try {
      localStorage.setItem(this.key(attemptId), JSON.stringify(value))
    } catch {
      /* ignore: quota errors must not break the exam flow */
    }
  },

  clear(attemptId: number): void {
    try {
      localStorage.removeItem(this.key(attemptId))
    } catch {
      /* ignore */
    }
  },
}
