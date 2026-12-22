<script setup lang="ts">
import {
  Check,
  CheckCircle2,
  Clock,
  ExternalLink,
  Film,
  Flame,
  Minus,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  Square,
  Trash2,
  Trophy,
  X,
} from 'lucide-vue-next';
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import WorkoutEntryEditorModal, {
  type EditorFocusField,
  type EntryEditorSavePayload,
} from '../components/WorkoutEntryEditorModal.vue';
import WorkoutTimerClock from '../components/WorkoutTimerClock.vue';
import { apiRequest } from '../lib/api';
import {
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  MUSCLE_GROUP_LABELS,
  formatDuration,
  formatLastRecord,
  formatPrSummary,
  formatSetItem,
  formatTimerClock,
  getLocalTodayDate,
  isSetBeatingPr,
} from '../lib/fitness';
import type {
  ExerciseCategory,
  ExerciseItem,
  WorkoutEntryItem,
  WorkoutSession,
  WorkoutSetItem,
} from '../types/api';

type ViewMode = 'loading' | 'active' | 'report';

const route = useRoute();
const router = useRouter();

const loading = ref(true);
const errorMessage = ref<string | null>(null);

const activeSession = ref<WorkoutSession | null>(null);
const reportSession = ref<WorkoutSession | null>(null);
const viewMode = ref<ViewMode>('loading');

// 4-phase tab in active workout
const activePhaseFilter = ref<ExerciseCategory>('warmup');
const savingNotes = ref(false);
const notesSavedHint = ref(false);

type NumericSetField = 'weightKg' | 'reps' | 'durationSec' | 'distanceM';
type EntryInputField = NumericSetField | 'targetSets';
type EntryPatch = {
  completed?: boolean;
  targetSets?: number;
  weightKg?: number | null;
  reps?: number | null;
  durationSec?: number | null;
  distanceM?: number | null;
};

// Local input drafts & serialized per-entry PATCH queue
const inputDrafts = ref<Record<string, string>>({});
const dirtyFields = new Set<string>();
const fieldDebounceTimers = new Map<string, ReturnType<typeof setTimeout>>();
const entryPendingPatches = new Map<number, EntryPatch>();
const entryInFlight = new Map<number, Promise<void>>();
const entryPatchSeq = new Map<number, number>();
let tempSetIdSeq = -1;

// Add exercise modal during active workout
const showPickerModal = ref(false);
const availableExercises = ref<ExerciseItem[]>([]);
const pickerLoading = ref(false);
const pickerSearch = ref('');
const pickerCategory = ref<'all' | ExerciseCategory>('all');

// Inline video modal
const previewVideo = ref<{ name: string; url: string } | null>(null);

// Mobile-friendly top-anchored parameter editor modal
const editingEntryId = ref<number | null>(null);
const editingEntryField = ref<EditorFocusField | null>(null);

const editingEntry = computed<WorkoutEntryItem | null>(() => {
  if (editingEntryId.value === null || !activeSession.value) return null;
  return activeSession.value.entries.find((e) => e.id === editingEntryId.value) ?? null;
});

function openEntryEditor(entry: WorkoutEntryItem, field: EditorFocusField) {
  flushEntryDrafts(entry);
  editingEntryId.value = entry.id;
  editingEntryField.value = field;
}

function closeEntryEditor() {
  editingEntryId.value = null;
  editingEntryField.value = null;
}

function handleSaveEntryEditor(payload: EntryEditorSavePayload) {
  const entry = editingEntry.value;
  if (!entry) return;
  const patch: EntryPatch = { targetSets: payload.targetSets };
  applyOptimisticSetCount(entry, payload.targetSets);
  for (const s of entry.sets) {
    if (payload.weightKg !== undefined) {
      s.weightKg = payload.weightKg;
      patch.weightKg = payload.weightKg;
    }
    if (payload.reps !== undefined) {
      s.reps = payload.reps;
      patch.reps = payload.reps;
    }
    if (payload.durationSec !== undefined) {
      s.durationSec = payload.durationSec;
      patch.durationSec = payload.durationSec;
    }
    if (payload.distanceM !== undefined) {
      s.distanceM = payload.distanceM;
      patch.distanceM = payload.distanceM;
    }
  }
  closeEntryEditor();
  queueEntryPatch(entry.id, patch);
}

function draftKey(entryId: number, field: EntryInputField): string {
  return `${entryId}:${field}`;
}

function clearAllDraftsAndTimers() {
  for (const timer of fieldDebounceTimers.values()) {
    clearTimeout(timer);
  }
  fieldDebounceTimers.clear();
  dirtyFields.clear();
  inputDrafts.value = {};
}

onUnmounted(clearAllDraftsAndTimers);

function pickInitialPhase(sess: WorkoutSession): ExerciseCategory {
  const phaseParam = route.query.phase;
  if (
    typeof phaseParam === 'string' &&
    (EXERCISE_CATEGORIES as readonly string[]).includes(phaseParam)
  ) {
    return phaseParam as ExerciseCategory;
  }
  for (const cat of EXERCISE_CATEGORIES) {
    if (sess.entries.some((e) => e.exercise.category === cat)) {
      return cat;
    }
  }
  return 'warmup';
}

async function loadState() {
  loading.value = true;
  errorMessage.value = null;
  clearAllDraftsAndTimers();
  try {
    const sessionIdParam = route.query.sessionId;
    if (sessionIdParam) {
      const sid = Number(sessionIdParam);
      if (!Number.isNaN(sid) && sid > 0) {
        const loaded = await apiRequest<WorkoutSession>(`/api/workouts/sessions/${sid}`);
        if (loaded.status === 'in_progress') {
          activeSession.value = loaded;
          reportSession.value = null;
          activePhaseFilter.value = pickInitialPhase(loaded);
          viewMode.value = 'active';
        } else {
          activeSession.value = null;
          reportSession.value = loaded;
          viewMode.value = 'report';
        }
        return;
      }
    }

    const active = await apiRequest<WorkoutSession | null>('/api/workouts/active');
    const startPlanIdParam = route.query.startPlanId;

    if (startPlanIdParam && !active) {
      const pid = Number(startPlanIdParam);
      router.replace({ path: '/workout', query: {} });
      if (!Number.isNaN(pid) && pid > 0) {
        await startSessionWithPlan(pid);
        return;
      }
    } else if (startPlanIdParam) {
      router.replace({ path: '/workout', query: {} });
    }

    if (active) {
      activeSession.value = active;
      reportSession.value = null;
      activePhaseFilter.value = pickInitialPhase(active);
      viewMode.value = 'active';
    } else {
      router.replace('/training');
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练状态失败';
  } finally {
    loading.value = false;
  }
}

onMounted(loadState);
watch(
  () => route.query.sessionId,
  (nextVal, prevVal) => {
    if (nextVal !== prevVal && route.path === '/workout') {
      loadState();
    }
  }
);

async function startSessionWithPlan(planId: number) {
  errorMessage.value = null;
  clearAllDraftsAndTimers();
  const created = await apiRequest<WorkoutSession>('/api/workouts/sessions/start', {
    method: 'POST',
    body: JSON.stringify({
      planId,
      sessionDate: getLocalTodayDate(),
    }),
  });
  activeSession.value = created;
  reportSession.value = null;
  activePhaseFilter.value = pickInitialPhase(created);
  viewMode.value = 'active';
}

async function handleFinishWorkout() {
  if (!activeSession.value?.id) return;
  errorMessage.value = null;
  try {
    await flushAllPendingPatches();
    const finished = await apiRequest<WorkoutSession>(
      `/api/workouts/sessions/${activeSession.value.id}/finish`,
      { method: 'POST' }
    );
    clearAllDraftsAndTimers();
    activeSession.value = null;
    reportSession.value = finished;
    viewMode.value = 'report';
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '结束训练失败';
  }
}

async function handleResumeWorkout() {
  if (!reportSession.value?.id) return;
  errorMessage.value = null;
  try {
    clearAllDraftsAndTimers();
    const resumed = await apiRequest<WorkoutSession>(
      `/api/workouts/sessions/${reportSession.value.id}/resume`,
      { method: 'POST' }
    );
    activeSession.value = resumed;
    reportSession.value = null;
    activePhaseFilter.value = pickInitialPhase(resumed);
    viewMode.value = 'active';
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '继续训练失败';
  }
}

async function handleDiscardActiveWorkout() {
  if (!activeSession.value?.id) return;
  if (!window.confirm('确认放弃本次训练并删除当前记录吗？')) return;
  try {
    clearAllDraftsAndTimers();
    await apiRequest(`/api/workouts/sessions/${activeSession.value.id}`, {
      method: 'DELETE',
    });
    activeSession.value = null;
    router.push('/training');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除训练记录失败';
  }
}

function isEntryCompleted(entry: WorkoutEntryItem): boolean {
  return entry.sets.length > 0 && entry.sets.every((s) => s.completed);
}

function entryHasPr(entry: WorkoutEntryItem): boolean {
  return entry.sets.some(
    (s) => s.completed && isSetBeatingPr(entry.exercise.metricType, s, entry.baselinePr)
  );
}

function primarySet(entry: WorkoutEntryItem): WorkoutSetItem | null {
  return entry.sets[0] ?? null;
}

function replaceEntryInSession(sess: WorkoutSession, updated: WorkoutEntryItem) {
  const idx = sess.entries.findIndex((e) => e.id === updated.id);
  if (idx !== -1) {
    sess.entries[idx] = updated;
  }
}

function getFieldInputValue(entry: WorkoutEntryItem, field: EntryInputField): string {
  const key = draftKey(entry.id, field);
  if (Object.prototype.hasOwnProperty.call(inputDrafts.value, key)) {
    return inputDrafts.value[key];
  }
  if (field === 'targetSets') {
    return String(entry.sets.length);
  }
  return String(primarySet(entry)?.[field] ?? 0);
}

function cancelFieldDebounce(key: string) {
  const timer = fieldDebounceTimers.get(key);
  if (timer !== undefined) {
    clearTimeout(timer);
    fieldDebounceTimers.delete(key);
  }
}

function queueEntryPatch(entryId: number, patch: EntryPatch): Promise<void> {
  if (!activeSession.value) return Promise.resolve();
  const nextSeq = (entryPatchSeq.get(entryId) ?? 0) + 1;
  entryPatchSeq.set(entryId, nextSeq);

  const merged = { ...(entryPendingPatches.get(entryId) ?? {}), ...patch };
  entryPendingPatches.set(entryId, merged);

  const existing = entryInFlight.get(entryId);
  if (existing) {
    return existing;
  }

  const run = (async () => {
    try {
      while (entryPendingPatches.has(entryId)) {
        const nextPatch = entryPendingPatches.get(entryId)!;
        entryPendingPatches.delete(entryId);
        const seqBefore = entryPatchSeq.get(entryId) ?? 0;

        try {
          const updated = await apiRequest<WorkoutEntryItem>(`/api/workouts/entries/${entryId}`, {
            method: 'PATCH',
            body: JSON.stringify(nextPatch),
          });
          if (
            activeSession.value &&
            (entryPatchSeq.get(entryId) ?? 0) === seqBefore &&
            !entryPendingPatches.has(entryId)
          ) {
            replaceEntryInSession(activeSession.value, updated);
          }
        } catch (err) {
          errorMessage.value = err instanceof Error ? err.message : '更新动作参数失败';
        }
      }
    } finally {
      entryInFlight.delete(entryId);
    }
  })();

  entryInFlight.set(entryId, run);
  return run;
}

function applyOptimisticSetCount(entry: WorkoutEntryItem, targetSets: number) {
  const clamped = Math.max(1, Math.min(30, Math.round(targetSets)));
  const currLen = entry.sets.length;
  if (clamped > currLen) {
    const template = entry.sets[currLen - 1] ?? null;
    const allDone = currLen > 0 && entry.sets.every((s) => s.completed);
    const baseOrder = template ? template.setOrder : 0;
    for (let i = 1; i <= clamped - currLen; i += 1) {
      entry.sets.push({
        id: tempSetIdSeq--,
        entryId: entry.id,
        setOrder: baseOrder + i,
        weightKg: template?.weightKg ?? null,
        reps: template?.reps ?? null,
        durationSec: template?.durationSec ?? null,
        distanceM: template?.distanceM ?? null,
        completed: allDone,
      });
    }
  } else if (clamped < currLen) {
    entry.sets.splice(clamped);
  }
}

function normalizeNumericValue(field: NumericSetField, raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === '') return 0;
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed) || parsed < 0) return null;
  if (field === 'reps' || field === 'durationSec') {
    return Math.round(parsed);
  }
  return parsed;
}

function onFieldFocus(entry: WorkoutEntryItem, field: EntryInputField) {
  const key = draftKey(entry.id, field);
  if (!Object.prototype.hasOwnProperty.call(inputDrafts.value, key)) {
    inputDrafts.value[key] = getFieldInputValue(entry, field);
  }
}

function onPrimaryNumberInput(
  entry: WorkoutEntryItem,
  field: NumericSetField,
  rawValue: string
) {
  const key = draftKey(entry.id, field);
  inputDrafts.value[key] = rawValue;
  dirtyFields.add(key);
  cancelFieldDebounce(key);

  const trimmed = rawValue.trim();
  if (trimmed === '' || trimmed.endsWith('.')) {
    return;
  }

  const parsed = normalizeNumericValue(field, trimmed);
  if (parsed === null) return;

  for (const s of entry.sets) {
    s[field] = parsed;
  }

  fieldDebounceTimers.set(
    key,
    setTimeout(() => {
      fieldDebounceTimers.delete(key);
      if (!dirtyFields.has(key)) return;
      dirtyFields.delete(key);
      queueEntryPatch(entry.id, { [field]: parsed });
    }, 400)
  );
}

function onPrimaryNumberCommit(entry: WorkoutEntryItem, field: NumericSetField) {
  const key = draftKey(entry.id, field);
  cancelFieldDebounce(key);

  const hasDraft = Object.prototype.hasOwnProperty.call(inputDrafts.value, key);
  const raw = hasDraft ? inputDrafts.value[key] : getFieldInputValue(entry, field);
  const wasDirty = dirtyFields.has(key);
  dirtyFields.delete(key);
  delete inputDrafts.value[key];

  if (!wasDirty && !hasDraft) return;

  const parsed = normalizeNumericValue(field, raw);
  if (parsed === null) return;

  const currentVal = primarySet(entry)?.[field] ?? 0;
  for (const s of entry.sets) {
    s[field] = parsed;
  }
  if (wasDirty || parsed !== currentVal) {
    queueEntryPatch(entry.id, { [field]: parsed });
  }
}

function onTargetSetsInput(entry: WorkoutEntryItem, rawValue: string) {
  const key = draftKey(entry.id, 'targetSets');
  inputDrafts.value[key] = rawValue;
  dirtyFields.add(key);
  cancelFieldDebounce(key);

  const trimmed = rawValue.trim();
  if (!/^\d+$/.test(trimmed)) return;

  const parsed = Number(trimmed);
  if (parsed < 1 || parsed > 30) return;

  fieldDebounceTimers.set(
    key,
    setTimeout(() => {
      fieldDebounceTimers.delete(key);
      if (!dirtyFields.has(key)) return;
      dirtyFields.delete(key);
      applyOptimisticSetCount(entry, parsed);
      queueEntryPatch(entry.id, { targetSets: parsed });
    }, 400)
  );
}

function onTargetSetsCommit(entry: WorkoutEntryItem) {
  const key = draftKey(entry.id, 'targetSets');
  cancelFieldDebounce(key);

  const hasDraft = Object.prototype.hasOwnProperty.call(inputDrafts.value, key);
  const raw = hasDraft ? inputDrafts.value[key] : String(entry.sets.length);
  const wasDirty = dirtyFields.has(key);
  dirtyFields.delete(key);
  delete inputDrafts.value[key];

  const trimmed = raw.trim();
  if (trimmed === '') return;

  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed)) return;

  const clamped = Math.max(1, Math.min(30, Math.round(parsed)));
  if (wasDirty || clamped !== entry.sets.length) {
    applyOptimisticSetCount(entry, clamped);
    queueEntryPatch(entry.id, { targetSets: clamped });
  }
}

function onStepTargetSets(entry: WorkoutEntryItem, nextSets: number) {
  const clamped = Math.max(1, Math.min(30, Math.round(nextSets)));
  if (Number.isNaN(clamped) || clamped === entry.sets.length) return;
  const key = draftKey(entry.id, 'targetSets');
  cancelFieldDebounce(key);
  dirtyFields.delete(key);
  delete inputDrafts.value[key];
  applyOptimisticSetCount(entry, clamped);
  queueEntryPatch(entry.id, { targetSets: clamped });
}

function flushEntryDrafts(entry: WorkoutEntryItem) {
  const numericFields: NumericSetField[] = ['weightKg', 'reps', 'durationSec', 'distanceM'];
  for (const field of numericFields) {
    const key = draftKey(entry.id, field);
    if (dirtyFields.has(key)) {
      onPrimaryNumberCommit(entry, field);
    }
  }
  const setsKey = draftKey(entry.id, 'targetSets');
  if (dirtyFields.has(setsKey)) {
    onTargetSetsCommit(entry);
  }
}

async function flushAllPendingPatches() {
  if (activeSession.value) {
    for (const entry of activeSession.value.entries) {
      flushEntryDrafts(entry);
    }
  }
  while (entryInFlight.size > 0) {
    await Promise.all(Array.from(entryInFlight.values()));
  }
}

async function toggleEntryCompleted(entry: WorkoutEntryItem) {
  if (!activeSession.value) return;
  flushEntryDrafts(entry);
  const nextCompleted = !isEntryCompleted(entry);
  for (const s of entry.sets) {
    s.completed = nextCompleted;
  }
  await queueEntryPatch(entry.id, { completed: nextCompleted });
}

async function handleDeleteEntry(entryId: number) {
  if (!activeSession.value) return;
  const fields: EntryInputField[] = ['weightKg', 'reps', 'durationSec', 'distanceM', 'targetSets'];
  for (const field of fields) {
    const key = draftKey(entryId, field);
    cancelFieldDebounce(key);
    dirtyFields.delete(key);
    delete inputDrafts.value[key];
  }
  entryPendingPatches.delete(entryId);
  try {
    await apiRequest(`/api/workouts/entries/${entryId}`, { method: 'DELETE' });
    activeSession.value.entries = activeSession.value.entries.filter((e) => e.id !== entryId);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '移除动作失败';
  }
}

function entriesByPhase(sess: WorkoutSession | null, category: ExerciseCategory): WorkoutEntryItem[] {
  if (!sess) return [];
  return sess.entries.filter((e) => e.exercise.category === category);
}

const visiblePhases = computed<ExerciseCategory[]>(() => [activePhaseFilter.value]);

function phaseStats(sess: WorkoutSession | null, category: ExerciseCategory) {
  const list = entriesByPhase(sess, category);
  let completedEntries = 0;
  let completedSets = 0;
  let totalSets = 0;
  let volumeKg = 0;
  let durationSec = 0;

  for (const e of list) {
    if (isEntryCompleted(e)) completedEntries += 1;
    for (const s of e.sets) {
      totalSets += 1;
      if (s.completed) {
        completedSets += 1;
        volumeKg += (s.weightKg ?? 0) * (s.reps ?? 0);
        durationSec += s.durationSec ?? 0;
      }
    }
  }
  return {
    totalEntries: list.length,
    completedEntries,
    completedSets,
    totalSets,
    volumeKg: Math.round(volumeKg * 10) / 10,
    durationSec,
    allDone: list.length > 0 && completedEntries === list.length,
  };
}

function computeSessionMetrics(sess: WorkoutSession | null) {
  if (!sess) {
    return {
      totalEntries: 0,
      completedEntries: 0,
      totalSets: 0,
      completedSets: 0,
      totalVolumeKg: 0,
      newPrCount: 0,
    };
  }
  let completedEntries = 0;
  let totalSets = 0;
  let completedSets = 0;
  let totalVolumeKg = 0;
  let newPrCount = 0;

  for (const e of sess.entries) {
    if (isEntryCompleted(e)) completedEntries += 1;
    if (entryHasPr(e)) newPrCount += 1;
    for (const s of e.sets) {
      totalSets += 1;
      if (s.completed) {
        completedSets += 1;
        totalVolumeKg += (s.weightKg ?? 0) * (s.reps ?? 0);
      }
    }
  }

  return {
    totalEntries: sess.entries.length,
    completedEntries,
    totalSets,
    completedSets,
    totalVolumeKg: Math.round(totalVolumeKg * 10) / 10,
    newPrCount,
  };
}

const activeMetrics = computed(() => computeSessionMetrics(activeSession.value));
const reportMetrics = computed(() => computeSessionMetrics(reportSession.value));

async function openPicker(defaultCategory: 'all' | ExerciseCategory = 'all') {
  pickerCategory.value = defaultCategory;
  pickerSearch.value = '';
  showPickerModal.value = true;
  if (availableExercises.value.length === 0) {
    pickerLoading.value = true;
    try {
      availableExercises.value = await apiRequest<ExerciseItem[]>('/api/exercises');
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : '加载动作库失败';
    } finally {
      pickerLoading.value = false;
    }
  }
}

const filteredPickerExercises = computed(() => {
  const q = pickerSearch.value.trim().toLowerCase();
  return availableExercises.value.filter((ex) => {
    if (pickerCategory.value !== 'all' && ex.category !== pickerCategory.value) {
      return false;
    }
    if (!q) return true;
    return (
      ex.name.toLowerCase().includes(q) ||
      ex.equipment.toLowerCase().includes(q) ||
      EXERCISE_CATEGORY_LABELS[ex.category].includes(q) ||
      MUSCLE_GROUP_LABELS[ex.muscleGroup].includes(q)
    );
  });
});

async function handleAddExerciseToActive(ex: ExerciseItem) {
  if (!activeSession.value?.id) return;
  const targetSets = ex.category === 'strength' ? 3 : ex.category === 'activation' ? 2 : 1;
  try {
    const updated = await apiRequest<WorkoutSession>('/api/workouts/entries', {
      method: 'POST',
      body: JSON.stringify({
        exerciseId: ex.id,
        sessionId: activeSession.value.id,
        targetSets,
      }),
    });
    activeSession.value = updated;
    activePhaseFilter.value = ex.category;
    showPickerModal.value = false;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '添加动作失败';
  }
}

async function saveReportNotes() {
  if (!reportSession.value?.id) return;
  savingNotes.value = true;
  try {
    reportSession.value = await apiRequest<WorkoutSession>(
      `/api/workouts/sessions/${reportSession.value.id}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ notes: reportSession.value.notes }),
      }
    );
    notesSavedHint.value = true;
    setTimeout(() => {
      notesSavedHint.value = false;
    }, 1500);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存训练笔记失败';
  } finally {
    savingNotes.value = false;
  }
}

function formatIsoTime(iso: string | null): string {
  if (!iso) return '--:--';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '--:--';
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

function formatEntryReportSummary(entry: WorkoutEntryItem): string {
  const doneSets = entry.sets.filter((s) => s.completed);
  if (doneSets.length === 0) return `未完成（计划 ${entry.sets.length} 组）`;
  const first = doneSets[0];
  const same = doneSets.every(
    (s) =>
      s.weightKg === first.weightKg &&
      s.reps === first.reps &&
      s.durationSec === first.durationSec &&
      s.distanceM === first.distanceM
  );
  if (same) {
    return `${formatSetItem(entry.exercise.metricType, first)} × ${doneSets.length}组`;
  }
  return doneSets.map((s) => formatSetItem(entry.exercise.metricType, s)).join(' / ');
}
</script>

<template>
  <div class="space-y-6">
    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <div
      v-if="loading"
      class="bg-white rounded-2xl border border-slate-200/80 p-10 text-center text-sm text-slate-400"
    >
      正在加载训练状态...
    </div>

    <!-- ACTIVE WORKOUT -->
    <template v-else-if="viewMode === 'active' && activeSession">
      <!-- Sticky Top Timer & Finish Bar -->
      <div
        class="sticky top-14 md:top-0 z-10 bg-white/95 backdrop-blur-md rounded-2xl border border-emerald-200/80 p-4 shadow-xs space-y-3"
      >
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <span
                class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[11px] font-semibold"
              >
                <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                计时中
              </span>
              <h1 class="font-bold text-lg sm:text-xl text-slate-900 truncate">
                {{ activeSession.title }}
              </h1>
            </div>
            <div class="text-xs text-slate-500 mt-1 flex flex-wrap items-center gap-3">
              <span>完成动作 {{ activeMetrics.completedEntries }}/{{ activeMetrics.totalEntries }}</span>
              <span>完成组数 {{ activeMetrics.completedSets }}/{{ activeMetrics.totalSets }}</span>
              <span>容量 {{ activeMetrics.totalVolumeKg.toLocaleString() }} kg</span>
              <span v-if="activeMetrics.newPrCount > 0" class="text-amber-600 font-semibold">
                新 PR {{ activeMetrics.newPrCount }} 项
              </span>
            </div>
          </div>

          <div class="flex items-center gap-2.5">
            <WorkoutTimerClock
              :status="activeSession.status"
              :active-started-at="activeSession.activeStartedAt"
              :accumulated-sec="activeSession.accumulatedSec"
              :duration-sec="activeSession.durationSec"
              :elapsed-sec="activeSession.elapsedSec"
              :server-now-epoch="activeSession.serverNowEpoch"
            />

            <button
              type="button"
              @click="handleFinishWorkout"
              class="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition"
            >
              <Square class="w-3.5 h-3.5 fill-current" />
              结束训练
            </button>

            <button
              type="button"
              @click="handleDiscardActiveWorkout"
              title="放弃本次训练"
              class="p-2 rounded-xl text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- 4-Phase Navigator Pills -->
        <div class="grid grid-cols-4 gap-2 pt-2 border-t border-slate-100">
          <button
            v-for="cat in EXERCISE_CATEGORIES"
            :key="cat"
            type="button"
            @click="activePhaseFilter = cat"
            class="inline-flex items-center justify-center gap-1.5 sm:gap-2 px-2 sm:px-4 py-2.5 rounded-xl text-sm font-bold whitespace-nowrap transition border"
            :class="
              activePhaseFilter === cat
                ? 'bg-emerald-600 text-white border-emerald-600 shadow-xs'
                : `${EXERCISE_CATEGORY_BADGE_CLASSES[cat]} border-transparent hover:brightness-95`
            "
          >
            <span>{{ EXERCISE_CATEGORY_LABELS[cat] }}</span>
            <span
              class="px-1.5 py-0.5 rounded-md text-xs tabular-nums"
              :class="
                activePhaseFilter === cat
                  ? 'bg-white/20 text-white'
                  : 'bg-white/70 text-slate-700'
              "
            >
              {{ phaseStats(activeSession, cat).completedEntries }}/{{
                phaseStats(activeSession, cat).totalEntries
              }}
            </span>
            <Check v-if="phaseStats(activeSession, cat).allDone" class="w-4 h-4 shrink-0" />
          </button>
        </div>
      </div>

      <!-- Phase Section -->
      <div class="space-y-6">
        <section v-for="cat in visiblePhases" :key="cat" class="space-y-3">
          <div
            class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200/80"
          >
            <div class="flex items-center gap-3">
              <span
                class="px-4 py-1.5 rounded-xl text-base sm:text-lg font-extrabold tracking-tight shadow-2xs"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
              >
                {{ EXERCISE_CATEGORY_LABELS[cat] }}
              </span>
              <span class="text-xs sm:text-sm font-medium text-slate-500">
                已完成
                <strong class="text-slate-800 tabular-nums">
                  {{ phaseStats(activeSession, cat).completedEntries }} /
                  {{ phaseStats(activeSession, cat).totalEntries }}
                </strong>
                动作
              </span>
            </div>

            <button
              type="button"
              @click="openPicker(cat)"
              class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:text-emerald-700 hover:border-emerald-300 transition"
            >
              <Plus class="w-4 h-4" />
              添加{{ EXERCISE_CATEGORY_LABELS[cat] }}动作
            </button>
          </div>

          <div
            v-if="entriesByPhase(activeSession, cat).length === 0"
            class="bg-white/70 rounded-2xl border border-dashed border-slate-200 px-4 py-5 text-center text-xs text-slate-400"
          >
            本阶段暂无动作，可点击右上角「添加{{ EXERCISE_CATEGORY_LABELS[cat] }}动作」补充
          </div>

          <!-- Exercise Cards (Click Card to Complete) -->
          <div v-else class="space-y-3">
            <div
              v-for="entry in entriesByPhase(activeSession, cat)"
              :key="entry.id"
              @click="toggleEntryCompleted(entry)"
              role="button"
              tabindex="0"
              @keydown.enter.self="toggleEntryCompleted(entry)"
              @keydown.space.self.prevent="toggleEntryCompleted(entry)"
              class="rounded-2xl border p-4 transition-all cursor-pointer select-none"
              :class="
                isEntryCompleted(entry)
                  ? 'bg-emerald-50/55 border-emerald-400 shadow-2xs'
                  : 'bg-white border-slate-200/80 hover:border-emerald-300'
              "
            >
              <!-- Card Top Header -->
              <div class="flex items-start justify-between gap-2">
                <div class="flex items-start gap-3 min-w-0">
                  <div
                    class="w-7 h-7 rounded-xl flex items-center justify-center shrink-0 mt-0.5 transition"
                    :class="
                      isEntryCompleted(entry)
                        ? 'bg-emerald-600 text-white'
                        : 'bg-slate-100 text-slate-400 border border-slate-200'
                    "
                  >
                    <Check class="w-4 h-4" />
                  </div>

                  <div class="min-w-0 space-y-1">
                    <div class="flex items-center gap-2 flex-wrap">
                      <span
                        class="font-bold text-base transition-colors"
                        :class="isEntryCompleted(entry) ? 'text-emerald-900' : 'text-slate-900'"
                      >
                        {{ entry.exercise.name }}
                      </span>
                      <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                        {{ entry.exercise.equipment }}
                      </span>
                      <span
                        v-if="isEntryCompleted(entry)"
                        class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-600 text-white font-semibold"
                      >
                        已完成
                      </span>
                      <span
                        v-if="entryHasPr(entry)"
                        class="inline-flex items-center gap-0.5 text-[11px] px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold"
                      >
                        <Trophy class="w-3 h-3" />
                        PR!
                      </span>
                    </div>

                    <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                      <span v-if="formatLastRecord(entry.exercise.metricType, entry.lastRecord)">
                        上次记录:
                        <strong class="font-medium text-slate-700">
                          {{ formatLastRecord(entry.exercise.metricType, entry.lastRecord) }}
                        </strong>
                      </span>
                      <span v-else class="text-slate-400">首次训练（已填入默认参考值）</span>
                      <span v-if="entry.baselinePr" class="text-amber-700">
                        历史 PR: {{ formatPrSummary(entry.exercise.metricType, entry.baselinePr) }}
                      </span>
                    </div>
                  </div>
                </div>

                <!-- Card Auxiliary Actions -->
                <div class="flex items-center gap-1 shrink-0" @click.stop>
                  <button
                    v-if="entry.exercise.hasVideo && entry.exercise.videoUrl"
                    type="button"
                    @click="
                      previewVideo = {
                        name: entry.exercise.name,
                        url: entry.exercise.videoUrl!,
                      }
                    "
                    title="播放教学视频"
                    class="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-violet-50 text-violet-700 text-[11px] font-medium hover:bg-violet-100 transition"
                  >
                    <Film class="w-3.5 h-3.5" />
                    <span class="hidden sm:inline">视频</span>
                  </button>
                  <RouterLink
                    :to="{
                      path: `/exercises/${entry.exercise.id}`,
                      query: {
                        from: 'workout',
                        sessionId: String(activeSession.id),
                        phase: activePhaseFilter,
                      },
                    }"
                    @click="flushEntryDrafts(entry)"
                    title="查看动作详情"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-emerald-700 hover:bg-slate-100 transition"
                  >
                    <ExternalLink class="w-4 h-4" />
                  </RouterLink>
                  <button
                    type="button"
                    @click="handleDeleteEntry(entry.id)"
                    title="移除该动作"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                  >
                    <Trash2 class="w-4 h-4" />
                  </button>
                </div>
              </div>

              <!-- Quick Metric Inputs (Mobile: tap to open top-anchored editor above keyboard; Desktop: inline inputs) -->
              <div
                v-if="primarySet(entry)"
                @click.stop
                class="mt-3 pt-3 border-t border-slate-200/70 cursor-default"
              >
                <!-- Mobile Tappable Parameter Bar -->
                <div class="sm:hidden flex items-stretch gap-2">
                  <template
                    v-if="
                      entry.exercise.metricType === 'weighted_reps' ||
                      entry.exercise.metricType === 'bodyweight_reps'
                    "
                  >
                    <button
                      type="button"
                      @click="openEntryEditor(entry, 'weightKg')"
                      class="flex-1 min-w-0 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left transition"
                    >
                      <span class="block text-[10px] font-medium text-slate-400">
                        {{ entry.exercise.metricType === 'weighted_reps' ? '重量' : '附加负重' }}
                      </span>
                      <span class="block text-sm font-bold text-slate-900 tabular-nums truncate">
                        {{ primarySet(entry)!.weightKg ?? 0 }}
                        <span class="text-[11px] font-normal text-slate-500">kg</span>
                      </span>
                    </button>

                    <button
                      type="button"
                      @click="openEntryEditor(entry, 'reps')"
                      class="flex-1 min-w-0 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left transition"
                    >
                      <span class="block text-[10px] font-medium text-slate-400">次数</span>
                      <span class="block text-sm font-bold text-slate-900 tabular-nums truncate">
                        {{ primarySet(entry)!.reps ?? 0 }}
                        <span class="text-[11px] font-normal text-slate-500">次</span>
                      </span>
                    </button>
                  </template>

                  <template v-else-if="entry.exercise.metricType === 'duration'">
                    <button
                      type="button"
                      @click="openEntryEditor(entry, 'durationSec')"
                      class="flex-1 min-w-0 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left transition"
                    >
                      <span class="block text-[10px] font-medium text-slate-400">时长</span>
                      <span class="block text-sm font-bold text-slate-900 tabular-nums truncate">
                        {{ primarySet(entry)!.durationSec ?? 0 }}
                        <span class="text-[11px] font-normal text-slate-500">秒</span>
                      </span>
                    </button>
                  </template>

                  <template v-else>
                    <button
                      type="button"
                      @click="openEntryEditor(entry, 'distanceM')"
                      class="flex-1 min-w-0 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left transition"
                    >
                      <span class="block text-[10px] font-medium text-slate-400">距离</span>
                      <span class="block text-sm font-bold text-slate-900 tabular-nums truncate">
                        {{ primarySet(entry)!.distanceM ?? 0 }}
                        <span class="text-[11px] font-normal text-slate-500">米</span>
                      </span>
                    </button>
                    <button
                      type="button"
                      @click="openEntryEditor(entry, 'durationSec')"
                      class="flex-1 min-w-0 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left transition"
                    >
                      <span class="block text-[10px] font-medium text-slate-400">时长</span>
                      <span class="block text-sm font-bold text-slate-900 tabular-nums truncate">
                        {{ primarySet(entry)!.durationSec ?? 0 }}
                        <span class="text-[11px] font-normal text-slate-500">秒</span>
                      </span>
                    </button>
                  </template>

                  <button
                    type="button"
                    @click="openEntryEditor(entry, 'targetSets')"
                    class="w-18 px-2.5 py-2 rounded-xl bg-slate-50 active:bg-emerald-50 border border-slate-200/90 text-left shrink-0 transition"
                  >
                    <span class="block text-[10px] font-medium text-slate-400">组数</span>
                    <span class="block text-sm font-bold text-slate-900 tabular-nums">
                      {{ entry.sets.length }}
                      <span class="text-[11px] font-normal text-slate-500">组</span>
                    </span>
                  </button>

                  <button
                    type="button"
                    @click="
                      openEntryEditor(
                        entry,
                        entry.exercise.metricType === 'duration'
                          ? 'durationSec'
                          : entry.exercise.metricType === 'distance_duration'
                            ? 'distanceM'
                            : 'weightKg'
                      )
                    "
                    aria-label="修改训练参数"
                    class="px-2.5 py-2 rounded-xl bg-emerald-50 active:bg-emerald-100 border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0 transition"
                  >
                    <Pencil class="w-4 h-4" />
                  </button>
                </div>

                <!-- Desktop Inline Inputs -->
                <div class="hidden sm:flex flex-wrap items-end gap-2.5 flex-1">
                  <!-- weighted_reps / bodyweight_reps -->
                  <template
                    v-if="
                      entry.exercise.metricType === 'weighted_reps' ||
                      entry.exercise.metricType === 'bodyweight_reps'
                    "
                  >
                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        {{
                          entry.exercise.metricType === 'weighted_reps'
                            ? '重量 (kg)'
                            : '附加负重 (kg)'
                        }}
                      </span>
                      <input
                        :value="getFieldInputValue(entry, 'weightKg')"
                        @focus="onFieldFocus(entry, 'weightKg')"
                        @input="
                          onPrimaryNumberInput(
                            entry,
                            'weightKg',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onPrimaryNumberCommit(entry, 'weightKg')"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="decimal"
                        autocomplete="off"
                        class="w-24 sm:w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>

                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        次数 (次)
                      </span>
                      <input
                        :value="getFieldInputValue(entry, 'reps')"
                        @focus="onFieldFocus(entry, 'reps')"
                        @input="
                          onPrimaryNumberInput(
                            entry,
                            'reps',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onPrimaryNumberCommit(entry, 'reps')"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="numeric"
                        autocomplete="off"
                        class="w-20 sm:w-24 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>
                  </template>

                  <!-- duration -->
                  <template v-else-if="entry.exercise.metricType === 'duration'">
                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        时长 (秒)
                      </span>
                      <input
                        :value="getFieldInputValue(entry, 'durationSec')"
                        @focus="onFieldFocus(entry, 'durationSec')"
                        @input="
                          onPrimaryNumberInput(
                            entry,
                            'durationSec',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onPrimaryNumberCommit(entry, 'durationSec')"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="numeric"
                        autocomplete="off"
                        class="w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>
                  </template>

                  <!-- distance_duration -->
                  <template v-else>
                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        距离 (米)
                      </span>
                      <input
                        :value="getFieldInputValue(entry, 'distanceM')"
                        @focus="onFieldFocus(entry, 'distanceM')"
                        @input="
                          onPrimaryNumberInput(
                            entry,
                            'distanceM',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onPrimaryNumberCommit(entry, 'distanceM')"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="decimal"
                        autocomplete="off"
                        class="w-24 sm:w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>
                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        时长 (秒)
                      </span>
                      <input
                        :value="getFieldInputValue(entry, 'durationSec')"
                        @focus="onFieldFocus(entry, 'durationSec')"
                        @input="
                          onPrimaryNumberInput(
                            entry,
                            'durationSec',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onPrimaryNumberCommit(entry, 'durationSec')"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="numeric"
                        autocomplete="off"
                        class="w-24 sm:w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>
                  </template>

                  <!-- Sets Count Stepper -->
                  <div>
                    <span class="block text-[11px] font-medium text-slate-500 mb-1">组数</span>
                    <div
                      class="inline-flex items-center rounded-xl border border-slate-200 bg-white overflow-hidden"
                    >
                      <button
                        type="button"
                        :disabled="entry.sets.length <= 1"
                        @click="onStepTargetSets(entry, entry.sets.length - 1)"
                        class="px-2.5 py-2 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                      >
                        <Minus class="w-3.5 h-3.5" />
                      </button>
                      <input
                        :value="getFieldInputValue(entry, 'targetSets')"
                        @focus="onFieldFocus(entry, 'targetSets')"
                        @input="
                          onTargetSetsInput(
                            entry,
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        @blur="onTargetSetsCommit(entry)"
                        @keydown.enter="($event.target as HTMLInputElement).blur()"
                        type="text"
                        inputmode="numeric"
                        autocomplete="off"
                        aria-label="组数"
                        class="w-10 text-center text-sm font-semibold text-slate-900 focus:outline-none tabular-nums"
                      />
                      <button
                        type="button"
                        @click="onStepTargetSets(entry, entry.sets.length + 1)"
                        class="px-2.5 py-2 text-slate-500 hover:bg-slate-100"
                      >
                        <Plus class="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </template>

    <!-- WORKOUT REPORT -->
    <template v-else-if="viewMode === 'report' && reportSession">
      <div
        class="bg-white rounded-2xl border border-emerald-200 p-5 sm:p-6 shadow-xs space-y-5"
      >
        <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div class="flex items-start gap-3.5">
            <div
              class="w-11 h-11 rounded-2xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0"
            >
              <CheckCircle2 class="w-6 h-6" />
            </div>
            <div>
              <div class="text-xs font-semibold text-emerald-700">训练报告</div>
              <h1 class="text-xl sm:text-2xl font-bold text-slate-900 mt-0.5">
                {{ reportSession.title }}
              </h1>
              <div class="text-xs text-slate-500 mt-1 flex flex-wrap items-center gap-3">
                <span>日期：{{ reportSession.sessionDate }}</span>
                <span v-if="reportSession.startedAt">
                  时段：{{ formatIsoTime(reportSession.startedAt) }} -
                  {{ formatIsoTime(reportSession.endedAt) }}
                </span>
              </div>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              @click="handleResumeWorkout"
              class="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition"
            >
              <RotateCcw class="w-4 h-4" />
              继续训练（继续计时）
            </button>
            <RouterLink
              to="/stats"
              class="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition"
            >
              查看训练统计
            </RouterLink>
            <RouterLink
              to="/training"
              class="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-100 text-slate-700 text-sm font-medium hover:bg-slate-200/80 transition"
            >
              返回训练计划
            </RouterLink>
          </div>
        </div>

        <!-- Summary Bento Stats -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div class="rounded-xl bg-slate-50 border border-slate-200/70 p-3.5">
            <div class="flex items-center justify-between text-xs text-slate-400">
              <span>总计时长</span>
              <Clock class="w-4 h-4 text-emerald-600" />
            </div>
            <div class="text-xl font-bold text-slate-900 mt-1 tabular-nums">
              {{ formatTimerClock(reportSession.durationSec) }}
            </div>
            <div class="text-[11px] text-slate-400 mt-0.5">
              {{ formatDuration(reportSession.durationSec) }}
            </div>
          </div>

          <div class="rounded-xl bg-slate-50 border border-slate-200/70 p-3.5">
            <div class="flex items-center justify-between text-xs text-slate-400">
              <span>动作完成</span>
              <Check class="w-4 h-4 text-emerald-600" />
            </div>
            <div class="text-xl font-bold text-slate-900 mt-1 tabular-nums">
              {{ reportMetrics.completedEntries }}
              <span class="text-sm font-normal text-slate-400">
                / {{ reportMetrics.totalEntries }}
              </span>
            </div>
            <div class="text-[11px] text-slate-400 mt-0.5">
              完成组数 {{ reportMetrics.completedSets }} / {{ reportMetrics.totalSets }}
            </div>
          </div>

          <div class="rounded-xl bg-slate-50 border border-slate-200/70 p-3.5">
            <div class="flex items-center justify-between text-xs text-slate-400">
              <span>总负重容量</span>
              <Flame class="w-4 h-4 text-orange-500" />
            </div>
            <div class="text-xl font-bold text-slate-900 mt-1 tabular-nums">
              {{ reportMetrics.totalVolumeKg.toLocaleString() }}
              <span class="text-xs font-normal text-slate-400">kg</span>
            </div>
          </div>

          <div class="rounded-xl bg-slate-50 border border-slate-200/70 p-3.5">
            <div class="flex items-center justify-between text-xs text-slate-400">
              <span>新 PR 突破</span>
              <Trophy class="w-4 h-4 text-amber-500" />
            </div>
            <div class="text-xl font-bold text-amber-600 mt-1 tabular-nums">
              {{ reportMetrics.newPrCount }}
              <span class="text-xs font-normal text-slate-400">项</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Phase Breakdown -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div
          v-for="cat in EXERCISE_CATEGORIES"
          :key="cat"
          class="bg-white rounded-2xl border border-slate-200/80 p-3.5 space-y-1.5"
        >
          <span
            class="inline-block px-2 py-0.5 rounded-md text-[11px] font-semibold"
            :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
          >
            {{ EXERCISE_CATEGORY_LABELS[cat] }}
          </span>
          <div class="text-base font-bold text-slate-900 tabular-nums">
            {{ phaseStats(reportSession, cat).completedEntries }} /
            {{ phaseStats(reportSession, cat).totalEntries }}
            <span class="text-xs font-normal text-slate-400">动作</span>
          </div>
          <div class="text-[11px] text-slate-500">
            完成 {{ phaseStats(reportSession, cat).completedSets }} 组
            <template v-if="phaseStats(reportSession, cat).volumeKg > 0">
              · {{ phaseStats(reportSession, cat).volumeKg.toLocaleString() }} kg
            </template>
          </div>
        </div>
      </div>

      <!-- Exercise Details List -->
      <div class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
        <div class="px-4 sm:px-5 py-3.5 border-b border-slate-100 font-semibold text-sm text-slate-800">
          动作完成明细
        </div>
        <div
          v-if="reportSession.entries.length === 0"
          class="p-6 text-center text-xs text-slate-400"
        >
          本次训练暂无动作条目
        </div>
        <div v-else class="divide-y divide-slate-100">
          <div
            v-for="entry in reportSession.entries"
            :key="entry.id"
            class="px-4 sm:px-5 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
          >
            <div class="flex items-center gap-2.5 min-w-0">
              <span
                class="w-5 h-5 rounded-full flex items-center justify-center shrink-0"
                :class="
                  isEntryCompleted(entry)
                    ? 'bg-emerald-600 text-white'
                    : 'bg-slate-100 text-slate-400'
                "
              >
                <Check class="w-3 h-3" />
              </span>
              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[entry.exercise.category]"
              >
                {{ EXERCISE_CATEGORY_LABELS[entry.exercise.category] }}
              </span>
              <RouterLink
                :to="{
                  path: `/exercises/${entry.exercise.id}`,
                  query: {
                    from: 'workout-report',
                    sessionId: String(reportSession.id),
                  },
                }"
                class="font-medium text-sm text-slate-900 hover:text-emerald-700 truncate"
              >
                {{ entry.exercise.name }}
              </RouterLink>
              <span
                v-if="entryHasPr(entry)"
                class="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold shrink-0"
              >
                <Trophy class="w-3 h-3" />
                PR!
              </span>
            </div>

            <div class="text-xs text-slate-600 font-medium pl-7 sm:pl-0">
              {{ formatEntryReportSummary(entry) }}
            </div>
          </div>
        </div>
      </div>

      <!-- Training Notes -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-2.5">
        <div class="flex items-center justify-between">
          <label class="text-sm font-semibold text-slate-800">训练笔记 / 状态总结</label>
          <span v-if="notesSavedHint" class="text-xs text-emerald-600 font-medium">已保存</span>
        </div>
        <textarea
          v-model="reportSession.notes"
          rows="3"
          placeholder="记录本次训练感受、动作发力或下次需要加重量的提示..."
          class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
        ></textarea>
        <div class="flex justify-end">
          <button
            type="button"
            :disabled="savingNotes"
            @click="saveReportNotes"
            class="px-4 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-50"
          >
            {{ savingNotes ? '保存中...' : '保存笔记' }}
          </button>
        </div>
      </div>
    </template>

    <!-- Picker Modal (Add Exercise during active workout) -->
    <div
      v-if="showPickerModal"
      class="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div
        class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl max-h-[82vh] flex flex-col shadow-xl"
      >
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h3 class="font-semibold text-slate-900">添加训练动作</h3>
          <button
            type="button"
            @click="showPickerModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="px-4 pt-3 pb-2 space-y-2">
          <div class="relative">
            <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              v-model="pickerSearch"
              type="text"
              placeholder="搜索动作名、肌群或器械..."
              class="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-50 border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
            />
          </div>

          <div class="flex gap-1.5 overflow-x-auto pb-0.5">
            <button
              type="button"
              @click="pickerCategory = 'all'"
              class="px-3 py-1 rounded-lg text-xs font-medium whitespace-nowrap"
              :class="
                pickerCategory === 'all'
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-600'
              "
            >
              全部
            </button>
            <button
              v-for="cat in EXERCISE_CATEGORIES"
              :key="cat"
              type="button"
              @click="pickerCategory = cat"
              class="px-3 py-1 rounded-lg text-xs font-medium whitespace-nowrap"
              :class="
                pickerCategory === cat
                  ? 'bg-emerald-600 text-white'
                  : 'bg-slate-100 text-slate-600'
              "
            >
              {{ EXERCISE_CATEGORY_LABELS[cat] }}
            </button>
          </div>
        </div>

        <div class="p-4 pt-1 overflow-y-auto divide-y divide-slate-100">
          <div v-if="pickerLoading" class="py-8 text-center text-xs text-slate-400">
            正在加载动作库...
          </div>
          <div
            v-else-if="filteredPickerExercises.length === 0"
            class="py-6 text-center text-xs text-slate-400"
          >
            没有匹配的动作
          </div>
          <button
            v-else
            v-for="ex in filteredPickerExercises"
            :key="ex.id"
            type="button"
            @click="handleAddExerciseToActive(ex)"
            class="w-full py-3 px-2 flex items-center justify-between text-left hover:bg-slate-50 rounded-xl transition"
          >
            <div class="flex items-center gap-2 min-w-0">
              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[ex.category]"
              >
                {{ EXERCISE_CATEGORY_LABELS[ex.category] }}
              </span>
              <div class="min-w-0">
                <div class="font-medium text-sm text-slate-900 truncate">{{ ex.name }}</div>
                <div class="text-xs text-slate-500 mt-0.5">
                  {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }} · {{ ex.equipment }}
                </div>
              </div>
            </div>
            <Plus class="w-4 h-4 text-emerald-600 shrink-0" />
          </button>
        </div>
      </div>
    </div>

    <!-- Mobile Top-Anchored Parameter Editor Modal -->
    <WorkoutEntryEditorModal
      :entry="editingEntry"
      :initial-field="editingEntryField"
      @close="closeEntryEditor"
      @save="handleSaveEntryEditor"
    />

    <!-- Inline Video Preview Modal -->
    <div
      v-if="previewVideo"
      @click="previewVideo = null"
      class="fixed inset-0 z-50 bg-slate-900/75 backdrop-blur-xs flex items-center justify-center p-4"
    >
      <div
        @click.stop
        class="bg-white w-full max-w-2xl rounded-2xl overflow-hidden shadow-2xl"
      >
        <div class="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
          <h3 class="font-semibold text-sm text-slate-900">{{ previewVideo.name }} · 动作演示</h3>
          <button
            type="button"
            @click="previewVideo = null"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
        <div class="bg-black">
          <video
            :src="previewVideo.url"
            controls
            autoplay
            playsinline
            class="w-full max-h-[70vh] mx-auto"
          ></video>
        </div>
      </div>
    </div>
  </div>
</template>
