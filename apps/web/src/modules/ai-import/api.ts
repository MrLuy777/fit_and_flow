import { apiRequest } from '../../lib/api';
import type {
  EquipmentType,
  ExerciseDraftItem,
  ExerciseItem,
  ImportConfigStatus,
  MetricType,
  MuscleGroup,
  VideoImportItem,
} from '../../types/api';

export function listImports() {
  return apiRequest<VideoImportItem[]>('/api/imports');
}

export function createDouyinImport(shareText: string) {
  return apiRequest<VideoImportItem>('/api/imports/douyin', {
    method: 'POST',
    body: JSON.stringify({ shareText }),
  });
}

export function reanalyzeImport(importId: number) {
  return apiRequest<VideoImportItem>(`/api/imports/${importId}/analyze`, {
    method: 'POST',
  });
}

export function deleteImport(importId: number) {
  return apiRequest<{ deleted: boolean; id: number }>(`/api/imports/${importId}`, {
    method: 'DELETE',
  });
}

export function getImportConfig() {
  return apiRequest<ImportConfigStatus>('/api/imports/config');
}

export function updateImportConfig(payload: {
  cookiesText?: string;
  provider?: 'gemini' | 'openai';
  apiKey?: string;
  model?: string;
  baseUrl?: string;
  asrModel?: 'small' | 'medium' | 'large-v3-turbo';
}) {
  return apiRequest<ImportConfigStatus>('/api/imports/config', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function updateDraft(
  draftId: number,
  payload: {
    name?: string;
    muscleGroup?: MuscleGroup;
    equipment?: EquipmentType;
    metricType?: MetricType;
    cues?: string[];
    commonMistakes?: string[];
    notes?: string;
    startSec?: number | null;
    endSec?: number | null;
  }
) {
  return apiRequest<ExerciseDraftItem>(`/api/imports/drafts/${draftId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function approveDraft(draftId: number) {
  return apiRequest<{ draft: ExerciseDraftItem; exercise: ExerciseItem }>(
    `/api/imports/drafts/${draftId}/approve`,
    { method: 'POST' }
  );
}

export function rejectDraft(draftId: number) {
  return apiRequest<ExerciseDraftItem>(`/api/imports/drafts/${draftId}/reject`, {
    method: 'POST',
  });
}

export function approveAllDrafts(importId: number) {
  return apiRequest<{
    importItem: VideoImportItem;
    createdCount: number;
    exercises: ExerciseItem[];
  }>(`/api/imports/${importId}/approve-all`, {
    method: 'POST',
  });
}
