export type ApiSuccess<T> = {
  ok: true;
  data: T;
};

export type ApiError = {
  ok: false;
  error: {
    code: string;
    message: string;
  };
};

export type ApiResponse<T> = ApiSuccess<T> | ApiError;

export interface SystemInfo {
  name: string;
  version: string;
  backend: string;
  port: number;
  lanUrls: string[];
  uptimeSeconds: number;
  dbPath: string;
}

export type TaskCategory = 'daily' | 'fitness' | 'diet' | 'other';

export interface TaskItem {
  id: number;
  userId: number;
  title: string;
  category: TaskCategory;
  completed: boolean;
  dueDate: string | null;
  createdAt: string;
  updatedAt: string;
}

export type MuscleGroup =
  | 'chest'
  | 'back'
  | 'legs'
  | 'shoulders'
  | 'arms'
  | 'core'
  | 'full_body'
  | 'cardio';

export type EquipmentType =
  | '杠铃'
  | '哑铃'
  | '器械'
  | '龙门架'
  | '自重'
  | '壶铃'
  | '弹力带'
  | '有氧器械'
  | '其他';

export type ExerciseCategory =
  | 'warmup'
  | 'activation'
  | 'strength'
  | 'stretch';

export type MetricType =
  | 'weighted_reps'
  | 'bodyweight_reps'
  | 'duration'
  | 'distance_duration';

export interface ExercisePr {
  weightKg: number | null;
  reps: number | null;
  durationSec: number | null;
  distanceM: number | null;
  estimated1Rm: number | null;
  date: string;
}

export interface ExerciseHistorySet {
  id: number;
  setOrder: number;
  weightKg: number | null;
  reps: number | null;
  durationSec: number | null;
  distanceM: number | null;
}

export interface ExerciseHistorySession {
  sessionId: number;
  sessionDate: string;
  sessionTitle: string;
  setCount: number;
  totalVolumeKg: number;
  totalReps: number;
  totalDurationSec: number;
  totalDistanceM: number;
  sets: ExerciseHistorySet[];
}

export interface ExerciseHistorySummary {
  totalSessions: number;
  totalSets: number;
  cumulativeVolumeKg: number;
  cumulativeReps: number;
  cumulativeDurationSec: number;
  cumulativeDistanceM: number;
}

export interface ExerciseItem {
  id: number;
  userId: number;
  name: string;
  category: ExerciseCategory;
  muscleGroup: MuscleGroup;
  equipment: EquipmentType;
  metricType: MetricType;
  cues: string[];
  commonMistakes: string[];
  notes: string;
  videoUrl: string | null;
  hasVideo: boolean;
  isArchived: boolean;
  pr: ExercisePr | null;
  totalSessions: number;
  lastUsedDate: string | null;
  createdAt: string;
  updatedAt: string;
  historySummary?: ExerciseHistorySummary;
  history?: ExerciseHistorySession[];
}

export interface WorkoutSetItem {
  id: number;
  entryId: number;
  setOrder: number;
  weightKg: number | null;
  reps: number | null;
  durationSec: number | null;
  distanceM: number | null;
  completed: boolean;
}

export interface WorkoutEntryExerciseSummary {
  id: number;
  name: string;
  category: ExerciseCategory;
  muscleGroup: MuscleGroup;
  equipment: EquipmentType;
  metricType: MetricType;
  hasVideo: boolean;
  videoUrl: string | null;
  isArchived: boolean;
}

export interface LastExerciseRecord {
  weightKg: number | null;
  reps: number | null;
  durationSec: number | null;
  distanceM: number | null;
  sessionDate: string;
}

export interface WorkoutEntryItem {
  id: number;
  exerciseId: number;
  sortOrder: number;
  exercise: WorkoutEntryExerciseSummary;
  lastRecord: LastExerciseRecord | null;
  baselinePr: ExercisePr | null;
  currentPr: ExercisePr | null;
  sets: WorkoutSetItem[];
}

export type WorkoutSessionStatus = 'in_progress' | 'completed';

export interface WorkoutSession {
  id: number | null;
  sessionDate: string;
  title: string;
  notes: string;
  planId: number | null;
  status: WorkoutSessionStatus;
  startedAt: string | null;
  endedAt: string | null;
  activeStartedAt: number | null;
  accumulatedSec: number;
  durationSec: number;
  elapsedSec: number;
  serverNowEpoch: number;
  entries: WorkoutEntryItem[];
}

export interface WorkoutSessionSummary {
  id: number;
  sessionDate: string;
  title: string;
  planId: number | null;
  status: WorkoutSessionStatus;
  startedAt: string | null;
  endedAt: string | null;
  durationSec: number;
  entryCount: number;
  completedEntryCount: number;
  totalSets: number;
  completedSets: number;
  totalVolumeKg: number;
}

export interface WorkoutPlanItem {
  id: number;
  planId: number;
  exerciseId: number;
  sortOrder: number;
  targetSets: number;
  targetWeightKg: number | null;
  targetReps: number | null;
  targetDurationSec: number | null;
  targetDistanceM: number | null;
  notes: string;
  lastRecord: LastExerciseRecord | null;
  exercise: WorkoutEntryExerciseSummary;
}

export interface WorkoutPlan {
  id: number;
  name: string;
  description: string;
  sortOrder: number;
  itemCount: number;
  categoryCounts: Record<ExerciseCategory, number>;
  items: WorkoutPlanItem[];
  createdAt: string;
  updatedAt: string;
}

export type VideoImportSourceType = 'bilibili_url' | 'upload';
export type VideoImportStatus =
  | 'pending'
  | 'downloading'
  | 'transcribing'
  | 'analyzing'
  | 'needs_ai_config'
  | 'analysis_failed'
  | 'ready_for_review'
  | 'completed'
  | 'failed';

export type DraftReviewStatus = 'pending' | 'approved' | 'rejected';

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

export interface ProgressLogEntry {
  time: string;
  stage: string;
  message: string;
}

export interface ExerciseDraftItem {
  id: number;
  importId: number;
  sortOrder: number;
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
  clipUrl: string | null;
  matchedExerciseId: number | null;
  reviewStatus: DraftReviewStatus;
  approvedExerciseId: number | null;
  createdAt: string;
  updatedAt: string;
}

export interface VideoImportItem {
  id: number;
  userId: number;
  sourceType: VideoImportSourceType;
  sourceUrl: string;
  resolvedUrl: string | null;
  title: string;
  author: string;
  status: VideoImportStatus;
  errorMessage: string;
  videoUrl: string | null;
  thumbnailUrl: string | null;
  durationSec: number | null;
  width: number | null;
  height: number | null;
  fileSizeBytes: number | null;
  progressMessage: string;
  progressLogs: ProgressLogEntry[];
  transcript: TranscriptSegment[];
  drafts: ExerciseDraftItem[];
  createdAt: string;
  updatedAt: string;
}

export interface ImportConfigStatus {
  hasAiKey: boolean;
  provider: 'gemini' | 'openai';
  model: string;
  baseUrl: string;
}

