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
  muscleGroup: MuscleGroup;
  equipment: EquipmentType;
  metricType: MetricType;
  hasVideo: boolean;
  videoUrl: string | null;
  isArchived: boolean;
}

export interface WorkoutEntryItem {
  id: number;
  exerciseId: number;
  sortOrder: number;
  exercise: WorkoutEntryExerciseSummary;
  baselinePr: ExercisePr | null;
  currentPr: ExercisePr | null;
  sets: WorkoutSetItem[];
}

export interface WorkoutSession {
  id: number | null;
  sessionDate: string;
  title: string;
  notes: string;
  entries: WorkoutEntryItem[];
}
