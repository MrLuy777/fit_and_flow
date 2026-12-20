<script setup lang="ts">
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Clock,
  ExternalLink,
  Film,
  Flame,
  History,
  Minus,
  Play,
  Plus,
  RotateCcw,
  Search,
  Square,
  Trash2,
  Trophy,
  X,
} from 'lucide-vue-next';
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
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
  WorkoutPlan,
  WorkoutSession,
  WorkoutSessionSummary,
  WorkoutSetItem,
} from '../types/api';

type ViewMode = 'idle' | 'active' | 'report';

const route = useRoute();
const router = useRouter();

const loading = ref(true);
const errorMessage = ref<string | null>(null);
const plans = ref<WorkoutPlan[]>([]);
const recentSessions = ref<WorkoutSessionSummary[]>([]);

const activeSession = ref<WorkoutSession | null>(null);
const reportSession = ref<WorkoutSession | null>(null);
const viewMode = ref<ViewMode>('idle');

// Phase filter in active workout
const activePhaseFilter = ref<'all' | ExerciseCategory>('all');
// Expanded per-set breakdown map
const expandedEntryIds = ref<Record<number, boolean>>({});
// Notes saving indicator
const savingNotes = ref(false);
const notesSavedHint = ref(false);

// Live timer state
const liveElapsedSec = ref(0);
let timerHandle: ReturnType<typeof setInterval> | null = null;
let serverOffsetMs = 0;

// Add exercise modal during active workout
const showPickerModal = ref(false);
const availableExercises = ref<ExerciseItem[]>([]);
const pickerLoading = ref(false);
const pickerSearch = ref('');
const pickerCategory = ref<'all' | ExerciseCategory>('all');

// Inline video modal
const previewVideo = ref<{ name: string; url: string } | null>(null);

function syncClockOffset(sess: WorkoutSession) {
  if (sess.serverNowEpoch) {
    serverOffsetMs = Date.now() - sess.serverNowEpoch * 1000;
  } else {
    serverOffsetMs = 0;
  }
  updateLiveElapsed();
}

function updateLiveElapsed() {
  const sess = activeSession.value;
  if (!sess) {
    liveElapsedSec.value = 0;
    return;
  }
  if (sess.status === 'in_progress' && sess.activeStartedAt !== null) {
    const adjustedNowSec = (Date.now() - serverOffsetMs) / 1000;
    const segment = Math.max(0, Math.floor(adjustedNowSec - sess.activeStartedAt));
    liveElapsedSec.value = (sess.accumulatedSec || 0) + segment;
  } else {
    liveElapsedSec.value = sess.durationSec || sess.elapsedSec || 0;
  }
}

function startTimerLoop() {
  stopTimerLoop();
  updateLiveElapsed();
  timerHandle = setInterval(updateLiveElapsed, 1000);
}

function stopTimerLoop() {
  if (timerHandle !== null) {
    clearInterval(timerHandle);
    timerHandle = null;
  }
}

onUnmounted(stopTimerLoop);

async function loadInitialState() {
  loading.value = true;
  errorMessage.value = null;
  try {
    const [active, planList, historyList] = await Promise.all([
      apiRequest<WorkoutSession | null>('/api/workouts/active'),
      apiRequest<WorkoutPlan[]>('/api/plans'),
      apiRequest<WorkoutSessionSummary[]>('/api/workouts/sessions?limit=10'),
    ]);
    plans.value = planList;
    recentSessions.value = historyList;

    const startPlanIdParam = route.query.startPlanId;
    if (startPlanIdParam && !active) {
      const pid = Number(startPlanIdParam);
      router.replace({ query: {} });
      if (!Number.isNaN(pid) && pid > 0) {
        await startSessionWithPlan(pid);
        return;
      }
    } else if (startPlanIdParam) {
      router.replace({ query: {} });
    }

    if (active) {
      activeSession.value = active;
      viewMode.value = 'active';
      syncClockOffset(active);
      startTimerLoop();
    } else {
      activeSession.value = null;
      viewMode.value = 'idle';
      stopTimerLoop();
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练状态失败';
  } finally {
    loading.value = false;
  }
}

onMounted(loadInitialState);

async function startSessionWithPlan(planId: number | null) {
  errorMessage.value = null;
  try {
    const created = await apiRequest<WorkoutSession>('/api/workouts/sessions/start', {
      method: 'POST',
      body: JSON.stringify({
        planId,
        sessionDate: getLocalTodayDate(),
        title: planId === null ? '自由训练' : undefined,
      }),
    });
    activeSession.value = created;
    reportSession.value = null;
    activePhaseFilter.value = 'all';
    expandedEntryIds.value = {};
    viewMode.value = 'active';
    syncClockOffset(created);
    startTimerLoop();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '开始训练失败';
  }
}

async function handleFinishWorkout() {
  if (!activeSession.value?.id) return;
  errorMessage.value = null;
  try {
    const finished = await apiRequest<WorkoutSession>(
      `/api/workouts/sessions/${activeSession.value.id}/finish`,
      { method: 'POST' }
    );
    stopTimerLoop();
    activeSession.value = null;
    reportSession.value = finished;
    viewMode.value = 'report';
    recentSessions.value = await apiRequest<WorkoutSessionSummary[]>(
      '/api/workouts/sessions?limit=10'
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '结束训练失败';
  }
}

async function handleResumeWorkout() {
  if (!reportSession.value?.id) return;
  errorMessage.value = null;
  try {
    const resumed = await apiRequest<WorkoutSession>(
      `/api/workouts/sessions/${reportSession.value.id}/resume`,
      { method: 'POST' }
    );
    activeSession.value = resumed;
    reportSession.value = null;
    viewMode.value = 'active';
    syncClockOffset(resumed);
    startTimerLoop();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '继续训练失败';
  }
}

async function handleDiscardActiveWorkout() {
  if (!activeSession.value?.id) return;
  if (!window.confirm('确认放弃本次训练并删除当前记录吗？')) return;
  try {
    await apiRequest(`/api/workouts/sessions/${activeSession.value.id}`, {
      method: 'DELETE',
    });
    stopTimerLoop();
    activeSession.value = null;
    viewMode.value = 'idle';
    recentSessions.value = await apiRequest<WorkoutSessionSummary[]>(
      '/api/workouts/sessions?limit=10'
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除训练记录失败';
  }
}

async function openHistoryReport(sessionId: number) {
  errorMessage.value = null;
  try {
    const loaded = await apiRequest<WorkoutSession>(`/api/workouts/sessions/${sessionId}`);
    if (loaded.status === 'in_progress') {
      activeSession.value = loaded;
      viewMode.value = 'active';
      syncClockOffset(loaded);
      startTimerLoop();
    } else {
      reportSession.value = loaded;
      viewMode.value = 'report';
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练报告失败';
  }
}

async function returnToIdle() {
  reportSession.value = null;
  viewMode.value = 'idle';
  try {
    recentSessions.value = await apiRequest<WorkoutSessionSummary[]>(
      '/api/workouts/sessions?limit=10'
    );
  } catch {
    // ignore refresh error
  }
}

// Entry / Card helpers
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

function hasMixedSetValues(entry: WorkoutEntryItem): boolean {
  if (entry.sets.length <= 1) return false;
  const first = entry.sets[0];
  return entry.sets.some(
    (s) =>
      s.weightKg !== first.weightKg ||
      s.reps !== first.reps ||
      s.durationSec !== first.durationSec ||
      s.distanceM !== first.distanceM
  );
}

function replaceEntryInSession(sess: WorkoutSession, updated: WorkoutEntryItem) {
  const idx = sess.entries.findIndex((e) => e.id === updated.id);
  if (idx !== -1) {
    sess.entries[idx] = updated;
  }
}

async function toggleEntryCompleted(entry: WorkoutEntryItem) {
  if (!activeSession.value) return;
  const nextCompleted = !isEntryCompleted(entry);
  try {
    const updated = await apiRequest<WorkoutEntryItem>(`/api/workouts/entries/${entry.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ completed: nextCompleted }),
    });
    replaceEntryInSession(activeSession.value, updated);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '更新动作完成状态失败';
  }
}

async function updateEntryField(
  entry: WorkoutEntryItem,
  patch: {
    weightKg?: number | null;
    reps?: number | null;
    durationSec?: number | null;
    distanceM?: number | null;
    targetSets?: number;
  }
) {
  if (!activeSession.value) return;
  try {
    const updated = await apiRequest<WorkoutEntryItem>(`/api/workouts/entries/${entry.id}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
    replaceEntryInSession(activeSession.value, updated);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '更新动作参数失败';
  }
}

function onPrimaryNumberInput(
  entry: WorkoutEntryItem,
  field: 'weightKg' | 'reps' | 'durationSec' | 'distanceM',
  rawValue: string
) {
  const parsed = rawValue === '' ? 0 : Number(rawValue);
  if (Number.isNaN(parsed) || parsed < 0) return;
  for (const s of entry.sets) {
    s[field] = parsed;
  }
  updateEntryField(entry, { [field]: parsed });
}

function onChangeTargetSets(entry: WorkoutEntryItem, nextSets: number) {
  const clamped = Math.max(1, Math.min(30, Math.round(nextSets)));
  if (Number.isNaN(clamped)) return;
  updateEntryField(entry, { targetSets: clamped });
}

async function handleDeleteEntry(entryId: number) {
  if (!activeSession.value) return;
  try {
    await apiRequest(`/api/workouts/entries/${entryId}`, { method: 'DELETE' });
    activeSession.value.entries = activeSession.value.entries.filter((e) => e.id !== entryId);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '移除动作失败';
  }
}

// Per-set controls inside expanded panel
async function saveSingleSet(entry: WorkoutEntryItem, setItem: WorkoutSetItem) {
  if (!activeSession.value) return;
  try {
    const updated = await apiRequest<WorkoutSetItem>(`/api/workouts/sets/${setItem.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        weightKg: setItem.weightKg,
        reps: setItem.reps,
        durationSec: setItem.durationSec,
        distanceM: setItem.distanceM,
        completed: setItem.completed,
      }),
    });
    Object.assign(setItem, updated);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存组数据失败';
  }
}

async function toggleSingleSetCompleted(entry: WorkoutEntryItem, setItem: WorkoutSetItem) {
  setItem.completed = !setItem.completed;
  await saveSingleSet(entry, setItem);
}

async function handleAddSingleSet(entry: WorkoutEntryItem) {
  try {
    const created = await apiRequest<WorkoutSetItem>(
      `/api/workouts/entries/${entry.id}/sets`,
      { method: 'POST' }
    );
    entry.sets.push(created);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '添加组失败';
  }
}

async function handleDeleteSingleSet(entry: WorkoutEntryItem, setId: number) {
  if (!activeSession.value) return;
  try {
    const res = await apiRequest<{ deleted: boolean; entryDeleted: boolean }>(
      `/api/workouts/sets/${setId}`,
      { method: 'DELETE' }
    );
    entry.sets = entry.sets.filter((s) => s.id !== setId);
    if (res.entryDeleted || entry.sets.length === 0) {
      activeSession.value.entries = activeSession.value.entries.filter((e) => e.id !== entry.id);
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除组失败';
  }
}

// Phase grouping & stats
function entriesByPhase(sess: WorkoutSession | null, category: ExerciseCategory): WorkoutEntryItem[] {
  if (!sess) return [];
  return sess.entries.filter((e) => e.exercise.category === category);
}

const visiblePhases = computed<ExerciseCategory[]>(() => {
  if (activePhaseFilter.value === 'all') return EXERCISE_CATEGORIES;
  return [activePhaseFilter.value];
});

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
      prExercises: [] as WorkoutEntryItem[],
    };
  }
  let completedEntries = 0;
  let totalSets = 0;
  let completedSets = 0;
  let totalVolumeKg = 0;
  const prExercises: WorkoutEntryItem[] = [];

  for (const e of sess.entries) {
    if (isEntryCompleted(e)) completedEntries += 1;
    if (entryHasPr(e)) prExercises.push(e);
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
    newPrCount: prExercises.length,
    prExercises,
  };
}

const activeMetrics = computed(() => computeSessionMetrics(activeSession.value));
const reportMetrics = computed(() => computeSessionMetrics(reportSession.value));

// Add Exercise Picker during active workout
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
    <!-- Error Banner -->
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

    <!-- ================================================================ -->
    <!-- MODE A: IDLE / CHOOSE PLAN TO START                              -->
    <!-- ================================================================ -->
    <template v-else-if="viewMode === 'idle'">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 class="text-2xl font-bold tracking-tight text-slate-900">开始训练</h1>
          <p class="text-sm text-slate-500 mt-1">
            选择训练计划开启计时，按热身、激活、力量、拉伸分阶段打卡并生成训练报告。
          </p>
        </div>

        <div class="flex items-center gap-2 self-start">
          <RouterLink
            to="/training"
            class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
          >
            <ClipboardList class="w-4 h-4 text-emerald-600" />
            管理训练计划
          </RouterLink>
          <button
            type="button"
            @click="startSessionWithPlan(null)"
            class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 text-white text-xs sm:text-sm font-medium hover:bg-slate-800 transition"
          >
            <Play class="w-3.5 h-3.5" />
            自由训练
          </button>
        </div>
      </div>

      <!-- Plan Selector Cards -->
      <div class="space-y-3">
        <h2 class="text-sm font-semibold text-slate-700">选择训练计划</h2>

        <div
          v-if="plans.length === 0"
          class="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center space-y-3"
        >
          <p class="text-sm text-slate-600 font-medium">还没有预设训练计划</p>
          <p class="text-xs text-slate-400">
            你可以先去「训练计划」创建带顺序的计划卡片，或直接点击「自由训练」开始计时。
          </p>
          <div class="flex flex-wrap items-center justify-center gap-2.5 pt-1">
            <RouterLink
              to="/training"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition"
            >
              <Plus class="w-4 h-4" />
              去创建训练计划
            </RouterLink>
            <button
              type="button"
              @click="startSessionWithPlan(null)"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition"
            >
              <Play class="w-4 h-4" />
              直接自由训练
            </button>
          </div>
        </div>

        <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          <div
            v-for="(plan, idx) in plans"
            :key="plan.id"
            class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 flex flex-col justify-between gap-4 hover:border-emerald-300 transition shadow-2xs"
          >
            <div class="space-y-2.5">
              <div class="flex items-start justify-between gap-2">
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <span
                      class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[11px] font-semibold tabular-nums"
                    >
                      #{{ idx + 1 }}
                    </span>
                    <h3 class="font-bold text-base text-slate-900 truncate">
                      {{ plan.name }}
                    </h3>
                  </div>
                  <p v-if="plan.description" class="text-xs text-slate-500 mt-1">
                    {{ plan.description }}
                  </p>
                </div>
                <span class="text-xs text-slate-400 shrink-0">{{ plan.itemCount }} 个动作</span>
              </div>

              <!-- 4 Phase Counts -->
              <div class="flex flex-wrap gap-1.5">
                <template v-for="cat in EXERCISE_CATEGORIES" :key="cat">
                  <span
                    v-if="plan.categoryCounts[cat] > 0"
                    class="px-2 py-0.5 rounded-md text-[11px] font-medium"
                    :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
                  >
                    {{ EXERCISE_CATEGORY_LABELS[cat] }} {{ plan.categoryCounts[cat] }}
                  </span>
                </template>
              </div>

              <!-- Exercise preview -->
              <div v-if="plan.items.length > 0" class="text-xs text-slate-500 line-clamp-2">
                {{ plan.items.map((i) => `${i.exercise.name}(${i.targetSets}组)`).join(' · ') }}
              </div>
            </div>

            <button
              type="button"
              @click="startSessionWithPlan(plan.id)"
              class="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition flex items-center justify-center gap-1.5"
            >
              <Play class="w-4 h-4" />
              开始训练
            </button>
          </div>
        </div>
      </div>

      <!-- Recent Workout Reports -->
      <div v-if="recentSessions.length > 0" class="space-y-3">
        <div class="flex items-center gap-2 text-sm font-semibold text-slate-700">
          <History class="w-4 h-4 text-slate-400" />
          <span>最近训练记录</span>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 divide-y divide-slate-100">
          <button
            v-for="item in recentSessions"
            :key="item.id"
            type="button"
            @click="openHistoryReport(item.id)"
            class="w-full px-4 py-3.5 flex items-center justify-between gap-3 text-left hover:bg-slate-50 transition"
          >
            <div class="min-w-0 space-y-0.5">
              <div class="flex items-center gap-2">
                <span class="font-semibold text-sm text-slate-900 truncate">{{ item.title }}</span>
                <span class="text-xs text-slate-400">{{ item.sessionDate }}</span>
              </div>
              <div class="text-xs text-slate-500">
                完成 {{ item.completedEntryCount }}/{{ item.entryCount }} 动作 ·
                {{ item.completedSets }}/{{ item.totalSets }} 组 ·
                容量 {{ item.totalVolumeKg.toLocaleString() }} kg
              </div>
            </div>

            <div class="flex items-center gap-2 shrink-0">
              <span
                class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-medium tabular-nums"
              >
                <Clock class="w-3.5 h-3.5 text-emerald-600" />
                {{ formatDuration(item.durationSec) }}
              </span>
            </div>
          </button>
        </div>
      </div>
    </template>

    <!-- ================================================================ -->
    <!-- MODE B: ACTIVE WORKOUT WITH LIVE TIMER & 4-PHASE MANAGEMENT      -->
    <!-- ================================================================ -->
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
            <div
              class="px-3.5 py-2 rounded-xl bg-slate-900 text-white font-mono text-lg sm:text-xl font-bold tabular-nums flex items-center gap-2"
            >
              <Clock class="w-4 h-4 text-emerald-400" />
              <span>{{ formatTimerClock(liveElapsedSec) }}</span>
            </div>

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
        <div class="flex gap-2 overflow-x-auto pb-0.5 pt-1 border-t border-slate-100">
          <button
            type="button"
            @click="activePhaseFilter = 'all'"
            class="px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition"
            :class="
              activePhaseFilter === 'all'
                ? 'bg-slate-900 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
            "
          >
            全部阶段 ({{ activeMetrics.completedEntries }}/{{ activeMetrics.totalEntries }})
          </button>

          <button
            v-for="cat in EXERCISE_CATEGORIES"
            :key="cat"
            type="button"
            @click="activePhaseFilter = cat"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition"
            :class="
              activePhaseFilter === cat
                ? 'bg-emerald-600 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
            "
          >
            <span>{{ EXERCISE_CATEGORY_LABELS[cat] }}</span>
            <span class="tabular-nums opacity-85">
              {{ phaseStats(activeSession, cat).completedEntries }}/{{
                phaseStats(activeSession, cat).totalEntries
              }}
            </span>
            <Check v-if="phaseStats(activeSession, cat).allDone" class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <!-- Phase Sections: 热身 / 激活 / 力量 / 拉伸 -->
      <div class="space-y-5">
        <section
          v-for="cat in visiblePhases"
          :key="cat"
          class="space-y-3"
        >
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span
                class="px-2.5 py-1 rounded-lg text-xs font-bold"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
              >
                {{ EXERCISE_CATEGORY_LABELS[cat] }}
              </span>
              <span class="text-xs text-slate-500">
                已完成 {{ phaseStats(activeSession, cat).completedEntries }} /
                {{ phaseStats(activeSession, cat).totalEntries }} 动作
              </span>
            </div>

            <button
              type="button"
              @click="openPicker(cat)"
              class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200/80 text-xs font-medium text-slate-600 hover:text-emerald-700 hover:border-emerald-300 transition"
            >
              <Plus class="w-3.5 h-3.5" />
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

                <!-- Card Auxiliary Actions (@click.stop so they don't toggle completion) -->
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
                    :to="`/exercises/${entry.exercise.id}`"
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

              <!-- Quick Metric Inputs (Formatted per exercise.metricType) -->
              <div
                v-if="primarySet(entry)"
                @click.stop
                class="mt-3 pt-3 border-t border-slate-200/70 flex flex-wrap items-end justify-between gap-3 cursor-default"
              >
                <div class="flex flex-wrap items-end gap-2.5 flex-1">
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
                        :value="primarySet(entry)!.weightKg ?? 0"
                        @change="
                          onPrimaryNumberInput(
                            entry,
                            'weightKg',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        type="number"
                        step="0.5"
                        min="0"
                        class="w-24 sm:w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>

                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        次数 (次)
                      </span>
                      <input
                        :value="primarySet(entry)!.reps ?? 0"
                        @change="
                          onPrimaryNumberInput(
                            entry,
                            'reps',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        type="number"
                        step="1"
                        min="0"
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
                        :value="primarySet(entry)!.durationSec ?? 0"
                        @change="
                          onPrimaryNumberInput(
                            entry,
                            'durationSec',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        type="number"
                        step="5"
                        min="0"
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
                        :value="primarySet(entry)!.distanceM ?? 0"
                        @change="
                          onPrimaryNumberInput(
                            entry,
                            'distanceM',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        type="number"
                        step="50"
                        min="0"
                        class="w-24 sm:w-28 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                      />
                    </label>
                    <label class="block">
                      <span class="block text-[11px] font-medium text-slate-500 mb-1">
                        时长 (秒)
                      </span>
                      <input
                        :value="primarySet(entry)!.durationSec ?? 0"
                        @change="
                          onPrimaryNumberInput(
                            entry,
                            'durationSec',
                            ($event.target as HTMLInputElement).value
                          )
                        "
                        type="number"
                        step="5"
                        min="0"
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
                        @click="onChangeTargetSets(entry, entry.sets.length - 1)"
                        class="px-2.5 py-2 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                      >
                        <Minus class="w-3.5 h-3.5" />
                      </button>
                      <input
                        :value="entry.sets.length"
                        @change="
                          onChangeTargetSets(
                            entry,
                            Number(($event.target as HTMLInputElement).value)
                          )
                        "
                        type="number"
                        min="1"
                        max="30"
                        aria-label="组数"
                        class="w-10 text-center text-sm font-semibold text-slate-900 focus:outline-none tabular-nums"
                      />
                      <button
                        type="button"
                        @click="onChangeTargetSets(entry, entry.sets.length + 1)"
                        class="px-2.5 py-2 text-slate-500 hover:bg-slate-100"
                      >
                        <Plus class="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                <!-- Expand per-set details button -->
                <div class="flex items-center gap-2">
                  <span
                    v-if="hasMixedSetValues(entry)"
                    class="text-[11px] px-2 py-0.5 rounded bg-amber-50 text-amber-700"
                  >
                    各组参数不同
                  </span>
                  <button
                    type="button"
                    @click="expandedEntryIds[entry.id] = !expandedEntryIds[entry.id]"
                    class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200/70 text-xs font-medium text-slate-600 transition"
                  >
                    <span>每组明细 ({{ entry.sets.length }})</span>
                    <ChevronUp v-if="expandedEntryIds[entry.id]" class="w-3.5 h-3.5" />
                    <ChevronDown v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <!-- Optional Expanded Per-Set Breakdown -->
              <div
                v-if="expandedEntryIds[entry.id]"
                @click.stop
                class="mt-3 pt-3 border-t border-slate-100 space-y-2 cursor-default"
              >
                <div
                  v-for="(s, sIdx) in entry.sets"
                  :key="s.id"
                  class="grid grid-cols-12 gap-2 items-center px-2 py-1.5 rounded-xl"
                  :class="s.completed ? 'bg-emerald-50/70' : 'bg-slate-50'"
                >
                  <div class="col-span-2 flex items-center gap-1.5">
                    <span
                      class="w-6 h-6 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 flex items-center justify-center tabular-nums"
                    >
                      {{ sIdx + 1 }}
                    </span>
                  </div>

                  <template
                    v-if="
                      entry.exercise.metricType === 'weighted_reps' ||
                      entry.exercise.metricType === 'bodyweight_reps'
                    "
                  >
                    <div class="col-span-4">
                      <input
                        v-model.number="s.weightKg"
                        @change="saveSingleSet(entry, s)"
                        type="number"
                        step="0.5"
                        min="0"
                        class="w-full px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-900"
                      />
                    </div>
                    <div class="col-span-3">
                      <input
                        v-model.number="s.reps"
                        @change="saveSingleSet(entry, s)"
                        type="number"
                        min="0"
                        class="w-full px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-900"
                      />
                    </div>
                  </template>

                  <template v-else-if="entry.exercise.metricType === 'duration'">
                    <div class="col-span-7">
                      <input
                        v-model.number="s.durationSec"
                        @change="saveSingleSet(entry, s)"
                        type="number"
                        min="0"
                        class="w-full px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-900"
                      />
                    </div>
                  </template>

                  <template v-else>
                    <div class="col-span-4">
                      <input
                        v-model.number="s.distanceM"
                        @change="saveSingleSet(entry, s)"
                        type="number"
                        step="50"
                        min="0"
                        class="w-full px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-900"
                      />
                    </div>
                    <div class="col-span-3">
                      <input
                        v-model.number="s.durationSec"
                        @change="saveSingleSet(entry, s)"
                        type="number"
                        min="0"
                        class="w-full px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-900"
                      />
                    </div>
                  </template>

                  <div class="col-span-3 flex items-center justify-end gap-1">
                    <button
                      type="button"
                      @click="toggleSingleSetCompleted(entry, s)"
                      class="w-7 h-7 rounded-lg flex items-center justify-center transition"
                      :class="
                        s.completed
                          ? 'bg-emerald-600 text-white'
                          : 'bg-white border border-slate-200 text-slate-400 hover:border-emerald-400'
                      "
                    >
                      <Check class="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      @click="handleDeleteSingleSet(entry, s.id)"
                      class="w-7 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                    >
                      <Trash2 class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <button
                  type="button"
                  @click="handleAddSingleSet(entry)"
                  class="w-full py-1.5 rounded-xl border border-dashed border-slate-200 text-xs font-medium text-slate-500 hover:text-emerald-700 hover:border-emerald-300 transition flex items-center justify-center gap-1"
                >
                  <Plus class="w-3.5 h-3.5" />
                  添加一组
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>
    </template>

    <!-- ================================================================ -->
    <!-- MODE C: WORKOUT REPORT (WITH CONTINUE TRAINING BUTTON)           -->
    <!-- ================================================================ -->
    <template v-else-if="viewMode === 'report' && reportSession">
      <!-- Report Hero Card -->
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
            <button
              type="button"
              @click="returnToIdle"
              class="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-100 text-slate-700 text-sm font-medium hover:bg-slate-200/80 transition"
            >
              返回开始训练
            </button>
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
                :to="`/exercises/${entry.exercise.id}`"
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
