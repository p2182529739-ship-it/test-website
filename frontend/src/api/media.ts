/**
 * Question stem images.
 *
 * Binaries live in the database. Content embeds opaque `asset://{key}` refs;
 * the browser loads pixels through an authenticated API call (not a bare
 * same-origin URL assumption).
 */

import { http } from './http'

export interface MediaUploadResult {
  id: number
  storage_key: string
  /** Opaque portable reference to embed in question content. */
  ref: string
  original_name: string
  content_type: string
  size_bytes: number
}

export function uploadMedia(file: File, questionId?: number): Promise<MediaUploadResult> {
  const body = new FormData()
  body.append('file', file)
  const params = questionId != null ? { question_id: questionId } : undefined
  return http.post('/admin/media/upload', body, {
    params,
    timeout: 60000,
  })
}

/** Resolve an asset:// or /api/media/ reference to a storage key. */
export function mediaStorageKey(src: string): string | null {
  const trimmed = src.trim()
  if (trimmed.startsWith('asset://')) {
    return trimmed.slice('asset://'.length)
  }
  const apiMatch = trimmed.match(/\/api\/media\/([^/?#]+)/)
  if (apiMatch?.[1]) return apiMatch[1]
  const bare = trimmed.match(/^img_[a-f0-9]+(?:\.[a-z]+)?$/i)
  if (bare) return bare[0]
  return null
}

/** Fetch image bytes with the JWT and return an object URL. Caller must revoke. */
export async function fetchMediaObjectUrl(storageKey: string): Promise<string> {
  const blob: Blob = await http.get(`/media/${storageKey}`, {
    responseType: 'blob',
    timeout: 60000,
  })
  return URL.createObjectURL(blob)
}
