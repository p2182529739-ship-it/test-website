/**
 * Monaco local AMD loader (same-origin).
 *
 * Assets live in `public/monaco/vs` (copied from monaco-editor by
 * `scripts/copy-monaco.mjs`). This avoids public CDN access so programming
 * editors work on offline / LAN-only student machines, and skips Vite
 * bundling of Monaco workers (which can OOM or break on package exports).
 */

import { loader } from '@guolao/vue-monaco-editor'

let configured = false

/** Keep aligned with package.json → monaco-editor. */
export const MONACO_VERSION = '0.58.0'

/** Same-origin path to AMD `vs` root (honours Vite `base`). */
export function monacoVsPath(): string {
  const base = import.meta.env.BASE_URL || '/'
  const normalized = base.endsWith('/') ? base : `${base}/`
  return `${normalized}monaco/vs`
}

export function ensureMonacoConfigured(): void {
  if (configured) return
  configured = true

  loader.config({
    paths: {
      vs: monacoVsPath(),
    },
  })
}
