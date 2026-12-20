<script setup lang="ts">
import {
  Calendar,
  Check,
  ExternalLink,
  Film,
  Flame,
  Plus,
  Search,
  Trash2,
  Trophy,
  X,
} from 'lucide-vue-next';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import { apiRequest } from '../lib/api';
import {
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  MUSCLE_GROUP_LABELS,
  formatPrSummary,
  getLocalTodayDate,
  isSetBeatingPr,
} from '../lib/fitness';
import type { ExerciseItem, WorkoutEntryItem, WorkoutSession, WorkoutSetItem } from '../types/api';

const selectedDate = ref(getLocalTodayDate());
const session = ref<WorkoutSession>({
  id: null,
  sessionDate: selectedDate.value,
  title: '今日训练',
  notes: '',
  entries: [],
});
const loading = ref(true);
const errorMessage = ref<string | null>(null);

const showPickerModal = ref(false);
const availableExercises = ref<ExerciseItem[]>([]);
const pickerLoading = ref(false);
const pickerSearch = ref('');

async function fetchSession() {
  loading.value = true;
  errorMessage.value = null;
  try {
    session.value = await apiRequest<WorkoutSession>(
      `/api/workouts/session?date=${selectedDate.value}`
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练记录失败';
  } finally {
    loading.value = false;
  }
}

onMounted(fetchSession);
watch(selectedDate, fetchSession);

async function openPicker() {
  showPickerModal.value = true;
  pickerLoading.value = true;
  try {
    availableExercises.value = await apiRequest<ExerciseItem[]>('/api/exercises');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载动作库失败';
  } finally {
    pickerLoading.value = false;
  }
}

const filteredPickerExercises = computed(() => {
  const q = pickerSearch.value.trim().toLowerCase();
  if (!q) return availableExercises.value;
  return availableExercises.value.filter(
    (ex) =>
      ex.name.toLowerCase().includes(q) ||
      ex.equipment.toLowerCase().includes(q) ||
      EXERCISE_CATEGORY_LABELS[ex.category].includes(q) ||
      MUSCLE_GROUP_LABELS[ex.muscleGroup].includes(q)
  );
});

const stats = computed(() => {
  let completedSets = 0;
  let totalSets = 0;
  let totalVolume = 0;
  let newPrCount = 0;

  for (const entry of session.value.entries) {
    let entryHasPr = false;
    for (const s of entry.sets) {
      totalSets += 1;
      if (s.completed) {
        completedSets += 1;
        totalVolume += (s.weightKg ?? 0) * (s.reps ?? 0);
        if (isSetBeatingPr(entry.exercise.metricType, s, entry.baselinePr)) {
          entryHasPr = true;
        }
      }
    }
    if (entryHasPr) newPrCount += 1;
  }

  return {
    completedSets,
    totalSets,
    totalVolume: Math.round(totalVolume * 10) / 10,
    newPrCount,
  };
});

async function handleAddExercise(exerciseId: number) {
  try {
    session.value = await apiRequest<WorkoutSession>('/api/workouts/entries', {
      method: 'POST',
      body: JSON.stringify({
        exerciseId,
        sessionDate: selectedDate.value,
      }),
    });
    showPickerModal.value = false;
    pickerSearch.value = '';
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '添加动作失败';
  }
}

async function handleDeleteEntry(entryId: number) {
  try {
    await apiRequest(`/api/workouts/entries/${entryId}`, { method: 'DELETE' });
    session.value.entries = session.value.entries.filter((e) => e.id !== entryId);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '移除动作失败';
  }
}

async function handleAddSet(entry: WorkoutEntryItem) {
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

async function saveSet(setItem: WorkoutSetItem) {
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

async function toggleSetCompleted(setItem: WorkoutSetItem) {
  setItem.completed = !setItem.completed;
  await saveSet(setItem);
}

async function handleDeleteSet(entry: WorkoutEntryItem, setId: number) {
  try {
    const res = await apiRequest<{ deleted: boolean; entryDeleted: boolean }>(
      `/api/workouts/sets/${setId}`,
      { method: 'DELETE' }
    );
    entry.sets = entry.sets.filter((s) => s.id !== setId);
    if (res.entryDeleted || entry.sets.length === 0) {
      session.value.entries = session.value.entries.filter((e) => e.id !== entry.id);
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除组失败';
  }
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">训练计划</h1>
        <p class="text-sm text-slate-500 mt-1">
          从动作库选择动作并记录每日组数与重量，已完成组会自动联动动作库历史容量与 PR。
        </p>
      </div>

      <div class="flex items-center gap-2 self-start">
        <div
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm text-slate-700"
        >
          <Calendar class="w-4 h-4 text-emerald-600" />
          <input
            v-model="selectedDate"
            type="date"
            aria-label="选择训练日期"
            class="bg-transparent focus:outline-none text-xs sm:text-sm font-medium"
          />
        </div>

        <RouterLink
          to="/exercises"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          管理动作库
        </RouterLink>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <!-- Live Metrics -->
    <div class="grid grid-cols-3 gap-3">
      <div class="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>完成组数</span>
          <Check class="w-4 h-4 text-emerald-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1">
          {{ stats.completedSets }}
          <span class="text-sm font-normal text-slate-400">/ {{ stats.totalSets }}</span>
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>负重容量</span>
          <Flame class="w-4 h-4 text-orange-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1">
          {{ stats.totalVolume.toLocaleString() }}
          <span class="text-xs font-normal text-slate-400">kg</span>
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>当日新 PR</span>
          <Trophy class="w-4 h-4 text-amber-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-amber-600 mt-1">
          {{ stats.newPrCount }}
          <span class="text-xs font-normal text-slate-400">项</span>
        </div>
      </div>
    </div>

    <!-- Workout Exercise Cards -->
    <div v-if="loading" class="bg-white rounded-2xl border border-slate-200/80 p-8 text-center text-sm text-slate-400">
      正在加载训练记录...
    </div>

    <div v-else class="space-y-4">
      <div
        v-if="session.entries.length === 0"
        class="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center space-y-3"
      >
        <p class="text-sm text-slate-500">{{ selectedDate }} 还没有添加训练动作</p>
        <button
          type="button"
          @click="openPicker"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700"
        >
          <Plus class="w-4 h-4" />
          从动作库添加
        </button>
      </div>

      <template v-else>
        <div
          v-for="entry in session.entries"
          :key="entry.id"
          class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden"
        >
          <div
            class="px-4 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-slate-50/50"
          >
            <div class="flex items-center gap-2 min-w-0">
              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-medium"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[entry.exercise.category]"
              >
                {{ EXERCISE_CATEGORY_LABELS[entry.exercise.category] }}
              </span>
              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-medium bg-emerald-50 text-emerald-700"
              >
                {{ MUSCLE_GROUP_LABELS[entry.exercise.muscleGroup] }}
              </span>
              <RouterLink
                :to="`/exercises/${entry.exercise.id}`"
                class="inline-flex items-center gap-1 font-semibold text-sm sm:text-base text-slate-900 hover:text-emerald-700 truncate"
              >
                <span>{{ entry.exercise.name }}</span>
                <ExternalLink class="w-3.5 h-3.5 text-slate-400" />
              </RouterLink>
              <span
                v-if="entry.exercise.hasVideo"
                class="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-violet-50 text-violet-700"
              >
                <Film class="w-3 h-3" />
                视频
              </span>
            </div>

            <div class="flex items-center gap-2">
              <span
                v-if="entry.baselinePr"
                class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200/70 text-xs font-medium"
              >
                <Trophy class="w-3 h-3" />
                历史 PR: {{ formatPrSummary(entry.exercise.metricType, entry.baselinePr) }}
              </span>
              <button
                type="button"
                @click="handleDeleteEntry(entry.id)"
                aria-label="移除该动作"
                class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
              >
                <Trash2 class="w-4 h-4" />
              </button>
            </div>
          </div>

          <div class="p-3 sm:p-4 space-y-2">
            <!-- Header Row -->
            <div class="grid grid-cols-12 gap-2 text-[11px] font-medium text-slate-400 px-2">
              <div class="col-span-2">组数</div>
              <template v-if="entry.exercise.metricType === 'weighted_reps'">
                <div class="col-span-4">重量 (kg)</div>
                <div class="col-span-3">次数</div>
              </template>
              <template v-else-if="entry.exercise.metricType === 'bodyweight_reps'">
                <div class="col-span-4">附加负重 (kg)</div>
                <div class="col-span-3">次数</div>
              </template>
              <template v-else-if="entry.exercise.metricType === 'duration'">
                <div class="col-span-7">持续时长 (秒)</div>
              </template>
              <template v-else>
                <div class="col-span-4">距离 (米)</div>
                <div class="col-span-3">时长 (秒)</div>
              </template>
              <div class="col-span-3 text-right">操作</div>
            </div>

            <!-- Set Rows -->
            <div
              v-for="(s, idx) in entry.sets"
              :key="s.id"
              class="grid grid-cols-12 gap-2 items-center px-2 py-1.5 rounded-xl transition-colors"
              :class="s.completed ? 'bg-emerald-50/60' : 'bg-slate-50/70'"
            >
              <div class="col-span-2 flex items-center gap-1.5">
                <span
                  class="w-6 h-6 rounded-lg bg-white border border-slate-200/80 text-xs font-semibold text-slate-700 flex items-center justify-center"
                >
                  {{ idx + 1 }}
                </span>
                <span
                  v-if="s.completed && isSetBeatingPr(entry.exercise.metricType, s, entry.baselinePr)"
                  class="hidden sm:inline-flex items-center px-1.5 py-0.5 rounded bg-amber-100 text-amber-700 text-[10px] font-bold"
                >
                  PR!
                </span>
              </div>

              <!-- weighted_reps or bodyweight_reps -->
              <template
                v-if="
                  entry.exercise.metricType === 'weighted_reps' ||
                  entry.exercise.metricType === 'bodyweight_reps'
                "
              >
                <div class="col-span-4">
                  <input
                    v-model.number="s.weightKg"
                    @change="saveSet(s)"
                    type="number"
                    step="0.5"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>
                <div class="col-span-3">
                  <input
                    v-model.number="s.reps"
                    @change="saveSet(s)"
                    type="number"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>
              </template>

              <!-- duration -->
              <template v-else-if="entry.exercise.metricType === 'duration'">
                <div class="col-span-7">
                  <input
                    v-model.number="s.durationSec"
                    @change="saveSet(s)"
                    type="number"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>
              </template>

              <!-- distance_duration -->
              <template v-else>
                <div class="col-span-4">
                  <input
                    v-model.number="s.distanceM"
                    @change="saveSet(s)"
                    type="number"
                    step="50"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>
                <div class="col-span-3">
                  <input
                    v-model.number="s.durationSec"
                    @change="saveSet(s)"
                    type="number"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>
              </template>

              <div class="col-span-3 flex items-center justify-end gap-1.5">
                <span
                  v-if="s.completed && isSetBeatingPr(entry.exercise.metricType, s, entry.baselinePr)"
                  class="sm:hidden inline-flex items-center px-1 py-0.5 rounded bg-amber-100 text-amber-700 text-[10px] font-bold"
                >
                  PR
                </span>
                <button
                  type="button"
                  @click="toggleSetCompleted(s)"
                  aria-label="标记完成"
                  class="w-8 h-8 rounded-lg flex items-center justify-center transition"
                  :class="
                    s.completed
                      ? 'bg-emerald-600 text-white'
                      : 'bg-white border border-slate-200/80 text-slate-400 hover:border-emerald-400'
                  "
                >
                  <Check class="w-4 h-4" />
                </button>
                <button
                  type="button"
                  @click="handleDeleteSet(entry, s.id)"
                  aria-label="删除组"
                  class="w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                >
                  <Trash2 class="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <button
              type="button"
              @click="handleAddSet(entry)"
              class="w-full mt-1 py-2 rounded-xl border border-dashed border-slate-200 text-xs font-medium text-slate-500 hover:text-emerald-700 hover:border-emerald-300 hover:bg-emerald-50/40 transition flex items-center justify-center gap-1"
            >
              <Plus class="w-3.5 h-3.5" />
              添加一组
            </button>
          </div>
        </div>
      </template>

      <button
        type="button"
        @click="openPicker"
        class="w-full py-3 rounded-2xl bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition flex items-center justify-center gap-2"
      >
        <Plus class="w-4 h-4" />
        添加训练动作
      </button>
    </div>

    <!-- Picker Modal -->
    <div
      v-if="showPickerModal"
      class="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div
        class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl max-h-[82vh] flex flex-col shadow-xl"
      >
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h3 class="font-semibold text-slate-900">从动作库选择动作</h3>
          <button
            type="button"
            @click="showPickerModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="px-4 pt-3 pb-2">
          <div class="relative">
            <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              v-model="pickerSearch"
              type="text"
              placeholder="搜索动作名、肌群或器械..."
              class="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-50 border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
            />
          </div>
        </div>

        <div class="p-4 pt-1 overflow-y-auto divide-y divide-slate-100">
          <div v-if="pickerLoading" class="py-8 text-center text-xs text-slate-400">
            正在加载动作库...
          </div>

          <div
            v-else-if="availableExercises.length === 0"
            class="py-8 text-center space-y-3"
          >
            <p class="text-sm text-slate-500">动作库目前为空</p>
            <RouterLink
              to="/exercises"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
            >
              前往动作库新建动作
            </RouterLink>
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
            @click="handleAddExercise(ex.id)"
            class="w-full py-3 px-2 flex items-center justify-between text-left hover:bg-slate-50 rounded-xl transition"
          >
            <div>
              <div class="font-medium text-sm text-slate-900">{{ ex.name }}</div>
              <div class="text-xs text-slate-500 mt-0.5">
                {{ EXERCISE_CATEGORY_LABELS[ex.category] }} · {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }} · {{ ex.equipment }}
              </div>
            </div>
            <Plus class="w-4 h-4 text-emerald-600 shrink-0" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
