/**
 * Learning materials: admin upload + student list/download.
 */

import { http } from './http'

export interface LearningMaterial {
  id: number
  title: string
  description: string | null
  original_name: string
  content_type: string
  size_bytes: number
  is_published: boolean
  created_by: number
  created_at: string
  updated_at: string
}

export interface LearningMaterialPage {
  items: LearningMaterial[]
  total: number
  page: number
  page_size: number
}

export function listAdminMaterials(params?: {
  page?: number
  page_size?: number
  keyword?: string
}): Promise<LearningMaterialPage> {
  return http.get('/admin/learning-materials', { params })
}

export function listPublishedMaterials(params?: {
  page?: number
  page_size?: number
}): Promise<LearningMaterialPage> {
  return http.get('/learning-materials', { params })
}

export function uploadMaterial(form: FormData): Promise<LearningMaterial> {
  return http.post('/admin/learning-materials', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  })
}

export function patchMaterial(
  id: number,
  payload: { title?: string; description?: string | null; is_published?: boolean },
): Promise<LearningMaterial> {
  return http.patch(`/admin/learning-materials/${id}`, payload)
}

export function deleteMaterial(id: number): Promise<void> {
  return http.delete(`/admin/learning-materials/${id}`)
}

export function downloadMaterialBlob(id: number): Promise<Blob> {
  return http.get(`/learning-materials/${id}/download`, { responseType: 'blob' })
}
