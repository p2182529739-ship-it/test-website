/**
 * The single axios instance used by the whole application.
 *
 * Rules:
 *  - API modules must use this instance; never create a second one.
 *  - The response interceptor returns `response.data` directly, so callers
 *    receive the payload rather than the axios envelope.
 *  - Errors are normalized to `ApiError` (see `api/errors.ts`).
 */

import axios from 'axios'
import type { AxiosInstance, InternalAxiosRequestConfig } from 'axios'

import { storage } from '@/utils/storage'

import { normalizeError } from './errors'

/**
 * Dispatched when the server rejects the token (401). The HTTP layer must not
 * import the router (that would create a cycle), so the event is the only
 * sanctioned channel from the interceptor back to the app shell.
 */
export const AUTH_EXPIRED_EVENT = 'app:auth-expired'

export const DEFAULT_TIMEOUT = 15000

/** Answer saves get a shorter timeout so failures surface quickly. */
export const SAVE_TIMEOUT = 8000

export const http: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api',
  headers: {
    'Content-Type': 'application/json',
  },
})

/**
 * Enforces the request timeout with an AbortController.
 *
 * axios normally delegates the timeout to `XMLHttpRequest.timeout`, but the
 * browser implements that against the wall clock. When the client clock is
 * wrong — a VM with a drifted clock, an unsynced device — every request fails
 * immediately with a timeout instead of reaching the server. An abort timer
 * only needs the elapsed duration, so it stays correct regardless of the
 * absolute clock.
 */
const timeoutCleanups = new WeakMap<object, () => void>()

function applyTimeout(config: InternalAxiosRequestConfig): InternalAxiosRequestConfig {
  // axios defaults `timeout` to 0, which means "no timeout". A request that
  // opts out of the timeout explicitly passes 0 as well, so treat both the
  // default and an explicit opt-out the same way here: fall back to the
  // application default.
  const requested = config.timeout
  const timeout = !requested || requested <= 0 ? DEFAULT_TIMEOUT : requested

  if (typeof AbortController === 'undefined') return config

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)

  // The timer must not keep the event loop alive.
  const maybeUnref = timer as unknown as { unref?: () => void }
  if (typeof maybeUnref.unref === 'function') {
    maybeUnref.unref()
  }

  const cleanup = (): void => clearTimeout(timer)
  timeoutCleanups.set(config, cleanup)

  // Hand the abort to axios instead of letting it set XMLHttpRequest.timeout,
  // which the browser evaluates against the (possibly wrong) wall clock.
  config.timeout = 0

  // Honour a caller-supplied signal as well as our own.
  const callerSignal = config.signal as AbortSignal | undefined
  if (callerSignal) {
    if (callerSignal.aborted) {
      controller.abort()
    } else {
      callerSignal.addEventListener('abort', () => controller.abort(), { once: true })
    }
  }

  config.signal = controller.signal
  return config
}

http.interceptors.request.use((config) => {
  const token = storage.getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  // FormData must keep the browser-generated multipart boundary. A default or
  // manual `multipart/form-data` Content-Type without boundary makes FastAPI
  // see an empty upload and the import parser reports "no questions found".
  if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
    if (typeof config.headers?.set === 'function') {
      config.headers.set('Content-Type', undefined as unknown as string)
    } else if (config.headers) {
      delete (config.headers as Record<string, unknown>)['Content-Type']
      delete (config.headers as Record<string, unknown>)['content-type']
    }
  }

  // Correlate frontend logs with backend access logs.
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    config.headers['X-Request-Id'] = crypto.randomUUID()
  }

  return applyTimeout(config)
})

http.interceptors.response.use(
  (response) => {
    timeoutCleanups.get(response.config)?.()
    timeoutCleanups.delete(response.config)
    return response.data
  },
  (error: unknown) => {
    const config = (error as { config?: object })?.config
    if (config) {
      timeoutCleanups.get(config)?.()
      timeoutCleanups.delete(config)
    }

    const normalized = normalizeError(error)

    if (normalized.isUnauthorized) {
      // Let the app shell decide how to react; it owns the auth store.
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT))
      }
    }

    return Promise.reject(normalized)
  },
)
