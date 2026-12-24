import { apiRequest, apiUpload } from '../../lib/api';
import type {
  EquipmentType,
  ExerciseCategory,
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

export function createBilibiliImport(shareText: string) {
  return apiRequest<VideoImportItem>('/api/imports/bilibili', {
    method: 'POST',
    body: JSON.stringify({ shareText }),
  });
}

export function uploadVideoImport(file: File, title = '') {
  const formData = new FormData();
  formData.append('file', file);
  if (title) formData.append('title', title);
  return apiUpload<VideoImportItem>('/api/imports/upload', formData);
}

export function reanalyzeImport(importId: number) {
  return apiRequest<VideoImportItem>(`/api/imports/${importId}/analyze`, {
    method: 'POST',
  });
}

export function analyzeImportRange(
  importId: number,
  payload: {
    startSec: number | null;
    endSec: number | null;
    hintName: string;
  }
) {
  return apiRequest<{
    name: string;
    category: ExerciseCategory;
    muscleGroup: MuscleGroup;
    equipment: EquipmentType;
    metricType: MetricType;
    cues: string[];
    commonMistakes: string[];
    notes: string;
  }>(`/api/imports/${importId}/analyze-range`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function autoCropImport(importId: number) {
  return apiRequest<{ cropped: boolean; message: string; importItem: VideoImportItem }>(
    `/api/imports/${importId}/auto-crop`,
    { method: 'POST' }
  );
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
  provider?: 'gemini' | 'openai';
  apiKey?: string;
  model?: string;
  baseUrl?: string;
}) {
  return apiRequest<ImportConfigStatus>('/api/imports/config', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function testImportConfig(payload: {
  provider?: 'gemini' | 'openai';
  apiKey?: string;
  model?: string;
  baseUrl?: string;
}) {
  return apiRequest<{
    provider: string;
    model: string;
    baseUrl: string;
    latencyMs: number;
    reply: string;
  }>('/api/imports/config/test', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createDraft(
  importId: number,
  payload: {
    name: string;
    category: ExerciseCategory;
    muscleGroup: MuscleGroup;
    equipment: EquipmentType;
    metricType: MetricType;
    cues: string[];
    commonMistakes: string[];
    notes: string;
    startSec: number | null;
    endSec: number | null;
  }
) {
  return apiRequest<ExerciseDraftItem>(`/api/imports/${importId}/drafts`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateDraft(
  draftId: number,
  payload: {
    name?: string;
    category?: ExerciseCategory;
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

export function restoreDraft(draftId: number) {
  return apiRequest<ExerciseDraftItem>(`/api/imports/drafts/${draftId}/restore`, {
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
