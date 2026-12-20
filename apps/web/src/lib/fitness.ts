import type {
  EquipmentType,
  ExerciseCategory,
  ExerciseHistorySession,
  ExerciseHistorySet,
  ExercisePr,
  LastExerciseRecord,
  MetricType,
  MuscleGroup,
  WorkoutSetItem,
} from '../types/api';

export const EXERCISE_CATEGORY_LABELS: Record<ExerciseCategory, string> = {
  warmup: '热身',
  activation: '激活',
  strength: '力量',
  stretch: '拉伸',
};

export const EXERCISE_CATEGORIES: ExerciseCategory[] = [
  'warmup',
  'activation',
  'strength',
  'stretch',
];

export const EXERCISE_CATEGORY_BADGE_CLASSES: Record<ExerciseCategory, string> = {
  warmup: 'bg-amber-50 text-amber-700',
  activation: 'bg-cyan-50 text-cyan-700',
  strength: 'bg-indigo-50 text-indigo-700',
  stretch: 'bg-rose-50 text-rose-700',
};

export const MUSCLE_GROUP_LABELS: Record<MuscleGroup, string> = {
  chest: '胸部',
  back: '背部',
  legs: '腿部',
  shoulders: '肩部',
  arms: '手臂',
  core: '核心',
  full_body: '全身',
  cardio: '心肺有氧',
};

export const MUSCLE_GROUPS: MuscleGroup[] = [
  'chest',
  'back',
  'legs',
  'shoulders',
  'arms',
  'core',
  'full_body',
  'cardio',
];

export const EQUIPMENT_OPTIONS: EquipmentType[] = [
  '杠铃',
  '哑铃',
  '器械',
  '龙门架',
  '自重',
  '壶铃',
  '弹力带',
  '有氧器械',
  '其他',
];

export const METRIC_TYPE_LABELS: Record<MetricType, string> = {
  weighted_reps: '负重 × 次数',
  bodyweight_reps: '自重 / 附加负重 × 次数',
  duration: '计时（秒）',
  distance_duration: '距离 + 时长',
};

export const METRIC_TYPE_SHORT_LABELS: Record<MetricType, string> = {
  weighted_reps: '负重×次数',
  bodyweight_reps: '自重×次数',
  duration: '计时',
  distance_duration: '距离+时长',
};

export function formatDuration(seconds: number | null | undefined): string {
  const sec = Math.max(0, Math.round(seconds ?? 0));
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  if (mins === 0) return `${rem}秒`;
  if (rem === 0) return `${mins}分`;
  return `${mins}分${rem}秒`;
}

export function formatDistance(meters: number | null | undefined): string {
  const m = Math.max(0, meters ?? 0);
  if (m >= 1000) {
    return `${(m / 1000).toFixed(2).replace(/\.?0+$/, '')} km`;
  }
  return `${Math.round(m)} m`;
}

export function formatPrSummary(metricType: MetricType, pr: ExercisePr | null): string {
  if (!pr) return '暂无 PR';
  switch (metricType) {
    case 'weighted_reps':
      return `${pr.weightKg ?? 0}kg × ${pr.reps ?? 0}`;
    case 'bodyweight_reps':
      return pr.weightKg && pr.weightKg > 0
        ? `+${pr.weightKg}kg × ${pr.reps ?? 0}`
        : `自重 × ${pr.reps ?? 0}`;
    case 'duration':
      return formatDuration(pr.durationSec);
    case 'distance_duration': {
      const dist = formatDistance(pr.distanceM);
      return pr.durationSec ? `${dist} / ${formatDuration(pr.durationSec)}` : dist;
    }
  }
}

export function formatSetItem(
  metricType: MetricType,
  s: Pick<ExerciseHistorySet | WorkoutSetItem, 'weightKg' | 'reps' | 'durationSec' | 'distanceM'>
): string {
  switch (metricType) {
    case 'weighted_reps':
      return `${s.weightKg ?? 0}kg × ${s.reps ?? 0}`;
    case 'bodyweight_reps':
      return s.weightKg && s.weightKg > 0
        ? `+${s.weightKg}kg × ${s.reps ?? 0}`
        : `自重 × ${s.reps ?? 0}`;
    case 'duration':
      return formatDuration(s.durationSec);
    case 'distance_duration':
      return `${formatDistance(s.distanceM)} · ${formatDuration(s.durationSec)}`;
  }
}

export function formatSessionVolume(
  metricType: MetricType,
  session: ExerciseHistorySession
): string {
  switch (metricType) {
    case 'weighted_reps':
      return `${session.totalVolumeKg.toLocaleString()} kg`;
    case 'bodyweight_reps':
      return session.totalVolumeKg > 0
        ? `${session.totalReps} 次（附加 ${session.totalVolumeKg.toLocaleString()} kg）`
        : `${session.totalReps} 次`;
    case 'duration':
      return formatDuration(session.totalDurationSec);
    case 'distance_duration':
      return `${formatDistance(session.totalDistanceM)} · ${formatDuration(session.totalDurationSec)}`;
  }
}

export function isSetBeatingPr(
  metricType: MetricType,
  setItem: WorkoutSetItem,
  baselinePr: ExercisePr | null
): boolean {
  if (!baselinePr) {
    if (metricType === 'weighted_reps') {
      return (setItem.weightKg ?? 0) > 0 && (setItem.reps ?? 0) > 0;
    }
    if (metricType === 'bodyweight_reps') {
      return (setItem.reps ?? 0) > 0;
    }
    if (metricType === 'duration') {
      return (setItem.durationSec ?? 0) > 0;
    }
    return (setItem.distanceM ?? 0) > 0 || (setItem.durationSec ?? 0) > 0;
  }

  switch (metricType) {
    case 'weighted_reps': {
      const w = setItem.weightKg ?? 0;
      const r = setItem.reps ?? 0;
      const bw = baselinePr.weightKg ?? 0;
      const br = baselinePr.reps ?? 0;
      return w > 0 && r > 0 && (w > bw || (w === bw && r > br));
    }
    case 'bodyweight_reps': {
      const w = setItem.weightKg ?? 0;
      const r = setItem.reps ?? 0;
      const bw = baselinePr.weightKg ?? 0;
      const br = baselinePr.reps ?? 0;
      return r > 0 && (w > bw || (w === bw && r > br));
    }
    case 'duration':
      return (setItem.durationSec ?? 0) > (baselinePr.durationSec ?? 0);
    case 'distance_duration': {
      const d = setItem.distanceM ?? 0;
      const t = setItem.durationSec ?? 0;
      const bd = baselinePr.distanceM ?? 0;
      const bt = baselinePr.durationSec ?? 0;
      return d > bd || (d === bd && t > bt);
    }
  }
}

export function getLocalTodayDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function formatTimerClock(totalSeconds: number | null | undefined): string {
  const sec = Math.max(0, Math.floor(totalSeconds ?? 0));
  const hrs = Math.floor(sec / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  const rem = sec % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  if (hrs > 0) {
    return `${pad(hrs)}:${pad(mins)}:${pad(rem)}`;
  }
  return `${pad(mins)}:${pad(rem)}`;
}

export function formatLastRecord(
  metricType: MetricType,
  record: LastExerciseRecord | null | undefined
): string | null {
  if (!record) return null;
  return formatSetItem(metricType, record);
}

export function defaultPlanTargets(
  metricType: MetricType,
  lastRecord?: LastExerciseRecord | null
): {
  targetWeightKg: number | null;
  targetReps: number | null;
  targetDurationSec: number | null;
  targetDistanceM: number | null;
} {
  switch (metricType) {
    case 'weighted_reps':
      return {
        targetWeightKg: lastRecord?.weightKg ?? 20,
        targetReps: lastRecord?.reps ?? 10,
        targetDurationSec: null,
        targetDistanceM: null,
      };
    case 'bodyweight_reps':
      return {
        targetWeightKg: lastRecord?.weightKg ?? 0,
        targetReps: lastRecord?.reps ?? 10,
        targetDurationSec: null,
        targetDistanceM: null,
      };
    case 'duration':
      return {
        targetWeightKg: null,
        targetReps: null,
        targetDurationSec: lastRecord?.durationSec ?? 60,
        targetDistanceM: null,
      };
    case 'distance_duration':
      return {
        targetWeightKg: null,
        targetReps: null,
        targetDurationSec: lastRecord?.durationSec ?? 600,
        targetDistanceM: lastRecord?.distanceM ?? 1000,
      };
  }
}

export function formatPlanItemSummary(
  metricType: MetricType,
  item: {
    targetSets: number;
    targetWeightKg: number | null;
    targetReps: number | null;
    targetDurationSec: number | null;
    targetDistanceM: number | null;
  }
): string {
  const hasAnyTarget =
    item.targetWeightKg !== null ||
    item.targetReps !== null ||
    item.targetDurationSec !== null ||
    item.targetDistanceM !== null;
  if (!hasAnyTarget) {
    return `${item.targetSets} 组`;
  }
  const singleSetText = formatSetItem(metricType, {
    weightKg: item.targetWeightKg,
    reps: item.targetReps,
    durationSec: item.targetDurationSec,
    distanceM: item.targetDistanceM,
  });
  return `${singleSetText} × ${item.targetSets} 组`;
}
