/**
 * Learning-stage tree API (independent from knowledge tags).
 */

import { http } from './http'
import type { LearningStage, LearningStageInput } from './types'

export function listLearningStages(): Promise<LearningStage[]> {
  return http.get('/learning-stages')
}

export function createLearningStage(payload: LearningStageInput): Promise<LearningStage> {
  return http.post('/learning-stages', payload)
}

export function updateLearningStage(
  stageId: number,
  payload: LearningStageInput,
): Promise<LearningStage> {
  return http.put(`/learning-stages/${stageId}`, payload)
}

export function deleteLearningStage(stageId: number): Promise<void> {
  return http.delete(`/learning-stages/${stageId}`)
}
