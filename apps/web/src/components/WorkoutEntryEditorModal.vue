<script setup lang="ts">
import { Check, Minus, Plus, X } from 'lucide-vue-next';
import { computed, nextTick, ref, watch } from 'vue';
import { formatLastRecord, formatSetItem } from '../lib/fitness';
import type { WorkoutEntryItem } from '../types/api';

export type EditorFocusField = 'weightKg' | 'reps' | 'durationSec' | 'distanceM' | 'targetSets';

export interface EntryEditorSavePayload {
  weightKg?: number;
  reps?: number;
  durationSec?: number;
  distanceM?: number;
  targetSets: number;
}

const props = defineProps<{
  entry: WorkoutEntryItem | null;
  initialField: EditorFocusField | null;
}>();

const emit = defineEmits<{
  close: [];
  save: [payload: EntryEditorSavePayload];
}>();

const weightStr = ref('0');
const repsStr = ref('0');
const durationStr = ref('0');
const distanceStr = ref('0');
const setsStr = ref('1');

const weightInputRef = ref<HTMLInputElement | null>(null);
const repsInputRef = ref<HTMLInputElement | null>(null);
const durationInputRef = ref<HTMLInputElement | null>(null);
const distanceInputRef = ref<HTMLInputElement | null>(null);
const setsInputRef = ref<HTMLInputElement | null>(null);

const metricType = computed(() => props.entry?.exercise.metricType ?? 'weighted_reps');

const parsedWeight = computed(() => parseNonNegFloat(weightStr.value, 0));
const parsedReps = computed(() => parseNonNegInt(repsStr.value, 0));
const parsedDuration = computed(() => parseNonNegInt(durationStr.value, 0));
const parsedDistance = computed(() => parseNonNegFloat(distanceStr.value, 0));
const parsedSets = computed(() => Math.max(1, Math.min(30, parseNonNegInt(setsStr.value, 1))));

const livePreviewText = computed(() => {
  if (!props.entry) return '';
  const summary = formatSetItem(metricType.value, {
    weightKg: parsedWeight.value,
    reps: parsedReps.value,
    durationSec: parsedDuration.value,
    distanceM: parsedDistance.value,
  });
  return `${summary} × ${parsedSets.value}组`;
});

const lastRecordText = computed(() => {
  if (!props.entry) return null;
  return formatLastRecord(props.entry.exercise.metricType, props.entry.lastRecord);
});

function parseNonNegFloat(raw: string, fallback: number): number {
  const trimmed = raw.trim();
  if (trimmed === '') return fallback;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 0) return fallback;
  return Math.round(n * 100) / 100;
}

function parseNonNegInt(raw: string, fallback: number): number {
  const trimmed = raw.trim();
  if (trimmed === '') return fallback;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 0) return fallback;
  return Math.round(n);
}

function formatNumber(n: number): string {
  return String(Math.round(n * 100) / 100);
}

function stepWeight(delta: number) {
  const next = Math.max(0, parsedWeight.value + delta);
  weightStr.value = formatNumber(next);
}

function stepReps(delta: number) {
  const next = Math.max(0, parsedReps.value + delta);
  repsStr.value = String(next);
}

function stepDuration(delta: number) {
  const next = Math.max(0, parsedDuration.value + delta);
  durationStr.value = String(next);
}

function stepDistance(delta: number) {
  const next = Math.max(0, parsedDistance.value + delta);
  distanceStr.value = formatNumber(next);
}

function stepSets(delta: number) {
  const next = Math.max(1, Math.min(30, parsedSets.value + delta));
  setsStr.value = String(next);
}

watch(
  () => props.entry,
  async (entry) => {
    if (!entry) return;
    const first = entry.sets[0] ?? null;
    weightStr.value = String(first?.weightKg ?? 0);
    repsStr.value = String(first?.reps ?? 0);
    durationStr.value = String(first?.durationSec ?? 0);
    distanceStr.value = String(first?.distanceM ?? 0);
    setsStr.value = String(Math.max(1, entry.sets.length));

    await nextTick();
    const targetRef =
      props.initialField === 'weightKg'
        ? weightInputRef.value
        : props.initialField === 'reps'
          ? repsInputRef.value
          : props.initialField === 'durationSec'
            ? durationInputRef.value
            : props.initialField === 'distanceM'
              ? distanceInputRef.value
              : props.initialField === 'targetSets'
                ? setsInputRef.value
                : null;
    if (targetRef) {
      targetRef.focus();
    }
  },
  { immediate: true }
);

function handleSave() {
  if (!props.entry) return;
  const payload: EntryEditorSavePayload = {
    targetSets: parsedSets.value,
  };
  if (metricType.value === 'weighted_reps' || metricType.value === 'bodyweight_reps') {
    payload.weightKg = parsedWeight.value;
    payload.reps = parsedReps.value;
  } else if (metricType.value === 'duration') {
    payload.durationSec = parsedDuration.value;
  } else {
    payload.distanceM = parsedDistance.value;
    payload.durationSec = parsedDuration.value;
  }
  emit('save', payload);
}
</script>

<template>
  <div
    v-if="entry"
    @click="emit('close')"
    class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-start sm:items-center justify-center pt-3 px-3 sm:p-4"
  >
    <form
      @click.stop
      @submit.prevent="handleSave"
      class="bg-white w-full max-w-md rounded-2xl shadow-2xl border border-slate-200/80 overflow-hidden"
    >
      <!-- Compact Header (always visible above mobile keyboard) -->
      <div class="px-4 py-3 border-b border-slate-100 flex items-center justify-between gap-2">
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <h3 class="font-bold text-sm sm:text-base text-slate-900 truncate">
              {{ entry.exercise.name }}
            </h3>
            <span
              class="text-xs font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md shrink-0 tabular-nums"
            >
              {{ livePreviewText }}
            </span>
          </div>
          <div v-if="lastRecordText" class="text-[11px] text-slate-400 mt-0.5 truncate">
            上次记录：{{ lastRecordText }}
          </div>
        </div>

        <button
          type="button"
          @click="emit('close')"
          aria-label="关闭"
          class="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 shrink-0"
        >
          <X class="w-4 h-4" />
        </button>
      </div>

      <!-- Compact Body -->
      <div class="px-4 py-3 space-y-3">
        <!-- weighted_reps / bodyweight_reps -->
        <template v-if="metricType === 'weighted_reps' || metricType === 'bodyweight_reps'">
          <div>
            <label class="block text-xs font-medium text-slate-500 mb-1.5">
              {{ metricType === 'weighted_reps' ? '重量 (kg)' : '附加负重 (kg)' }}
            </label>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                @click="stepWeight(-5)"
                class="px-2 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200 text-xs font-semibold text-slate-700 shrink-0 tabular-nums"
              >
                -5
              </button>
              <button
                type="button"
                @click="stepWeight(-2.5)"
                class="px-2 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200 text-xs font-semibold text-slate-700 shrink-0 tabular-nums"
              >
                -2.5
              </button>
              <input
                ref="weightInputRef"
                v-model="weightStr"
                type="text"
                inputmode="decimal"
                autocomplete="off"
                placeholder="0"
                class="flex-1 min-w-0 px-2 py-2 rounded-xl border border-slate-300 bg-white text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none focus:ring-2 focus:ring-emerald-500/35 focus:border-emerald-500"
              />
              <button
                type="button"
                @click="stepWeight(2.5)"
                class="px-2 py-2.5 rounded-xl bg-emerald-50 active:bg-emerald-100 text-xs font-semibold text-emerald-700 shrink-0 tabular-nums"
              >
                +2.5
              </button>
              <button
                type="button"
                @click="stepWeight(5)"
                class="px-2 py-2.5 rounded-xl bg-emerald-50 active:bg-emerald-100 text-xs font-semibold text-emerald-700 shrink-0 tabular-nums"
              >
                +5
              </button>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-2.5">
            <div>
              <label class="block text-xs font-medium text-slate-500 mb-1.5">次数 (次)</label>
              <div class="flex items-center rounded-xl border border-slate-300 bg-white overflow-hidden">
                <button
                  type="button"
                  @click="stepReps(-1)"
                  class="px-3 py-2.5 text-slate-600 active:bg-slate-100"
                >
                  <Minus class="w-4 h-4" />
                </button>
                <input
                  ref="repsInputRef"
                  v-model="repsStr"
                  type="text"
                  inputmode="numeric"
                  autocomplete="off"
                  placeholder="0"
                  class="flex-1 min-w-0 py-2 text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none"
                />
                <button
                  type="button"
                  @click="stepReps(1)"
                  class="px-3 py-2.5 text-emerald-700 active:bg-emerald-50"
                >
                  <Plus class="w-4 h-4" />
                </button>
              </div>
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-500 mb-1.5">组数 (组)</label>
              <div class="flex items-center rounded-xl border border-slate-300 bg-white overflow-hidden">
                <button
                  type="button"
                  :disabled="parsedSets <= 1"
                  @click="stepSets(-1)"
                  class="px-3 py-2.5 text-slate-600 active:bg-slate-100 disabled:opacity-35"
                >
                  <Minus class="w-4 h-4" />
                </button>
                <input
                  ref="setsInputRef"
                  v-model="setsStr"
                  type="text"
                  inputmode="numeric"
                  autocomplete="off"
                  placeholder="1"
                  class="flex-1 min-w-0 py-2 text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none"
                />
                <button
                  type="button"
                  :disabled="parsedSets >= 30"
                  @click="stepSets(1)"
                  class="px-3 py-2.5 text-emerald-700 active:bg-emerald-50 disabled:opacity-35"
                >
                  <Plus class="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        </template>

        <!-- duration -->
        <template v-else-if="metricType === 'duration'">
          <div>
            <label class="block text-xs font-medium text-slate-500 mb-1.5">时长 (秒)</label>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                @click="stepDuration(-30)"
                class="px-2 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200 text-xs font-semibold text-slate-700 shrink-0 tabular-nums"
              >
                -30
              </button>
              <button
                type="button"
                @click="stepDuration(-10)"
                class="px-2 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200 text-xs font-semibold text-slate-700 shrink-0 tabular-nums"
              >
                -10
              </button>
              <input
                ref="durationInputRef"
                v-model="durationStr"
                type="text"
                inputmode="numeric"
                autocomplete="off"
                placeholder="0"
                class="flex-1 min-w-0 px-2 py-2 rounded-xl border border-slate-300 bg-white text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none focus:ring-2 focus:ring-emerald-500/35 focus:border-emerald-500"
              />
              <button
                type="button"
                @click="stepDuration(10)"
                class="px-2 py-2.5 rounded-xl bg-emerald-50 active:bg-emerald-100 text-xs font-semibold text-emerald-700 shrink-0 tabular-nums"
              >
                +10
              </button>
              <button
                type="button"
                @click="stepDuration(30)"
                class="px-2 py-2.5 rounded-xl bg-emerald-50 active:bg-emerald-100 text-xs font-semibold text-emerald-700 shrink-0 tabular-nums"
              >
                +30
              </button>
            </div>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-500 mb-1.5">组数 (组)</label>
            <div class="flex items-center rounded-xl border border-slate-300 bg-white overflow-hidden">
              <button
                type="button"
                :disabled="parsedSets <= 1"
                @click="stepSets(-1)"
                class="px-4 py-2.5 text-slate-600 active:bg-slate-100 disabled:opacity-35"
              >
                <Minus class="w-4 h-4" />
              </button>
              <input
                ref="setsInputRef"
                v-model="setsStr"
                type="text"
                inputmode="numeric"
                autocomplete="off"
                placeholder="1"
                class="flex-1 min-w-0 py-2 text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none"
              />
              <button
                type="button"
                :disabled="parsedSets >= 30"
                @click="stepSets(1)"
                class="px-4 py-2.5 text-emerald-700 active:bg-emerald-50 disabled:opacity-35"
              >
                <Plus class="w-4 h-4" />
              </button>
            </div>
          </div>
        </template>

        <!-- distance_duration -->
        <template v-else>
          <div>
            <label class="block text-xs font-medium text-slate-500 mb-1.5">距离 (米)</label>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                @click="stepDistance(-100)"
                class="px-2.5 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200 text-xs font-semibold text-slate-700 shrink-0 tabular-nums"
              >
                -100
              </button>
              <input
                ref="distanceInputRef"
                v-model="distanceStr"
                type="text"
                inputmode="decimal"
                autocomplete="off"
                placeholder="0"
                class="flex-1 min-w-0 px-2 py-2 rounded-xl border border-slate-300 bg-white text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none focus:ring-2 focus:ring-emerald-500/35 focus:border-emerald-500"
              />
              <button
                type="button"
                @click="stepDistance(100)"
                class="px-2.5 py-2.5 rounded-xl bg-emerald-50 active:bg-emerald-100 text-xs font-semibold text-emerald-700 shrink-0 tabular-nums"
              >
                +100
              </button>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-2.5">
            <div>
              <label class="block text-xs font-medium text-slate-500 mb-1.5">时长 (秒)</label>
              <div class="flex items-center rounded-xl border border-slate-300 bg-white overflow-hidden">
                <button
                  type="button"
                  @click="stepDuration(-30)"
                  class="px-2.5 py-2.5 text-slate-600 active:bg-slate-100 text-xs font-semibold"
                >
                  -30
                </button>
                <input
                  ref="durationInputRef"
                  v-model="durationStr"
                  type="text"
                  inputmode="numeric"
                  autocomplete="off"
                  placeholder="0"
                  class="flex-1 min-w-0 py-2 text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none"
                />
                <button
                  type="button"
                  @click="stepDuration(30)"
                  class="px-2.5 py-2.5 text-emerald-700 active:bg-emerald-50 text-xs font-semibold"
                >
                  +30
                </button>
              </div>
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-500 mb-1.5">组数 (组)</label>
              <div class="flex items-center rounded-xl border border-slate-300 bg-white overflow-hidden">
                <button
                  type="button"
                  :disabled="parsedSets <= 1"
                  @click="stepSets(-1)"
                  class="px-3 py-2.5 text-slate-600 active:bg-slate-100 disabled:opacity-35"
                >
                  <Minus class="w-4 h-4" />
                </button>
                <input
                  ref="setsInputRef"
                  v-model="setsStr"
                  type="text"
                  inputmode="numeric"
                  autocomplete="off"
                  placeholder="1"
                  class="flex-1 min-w-0 py-2 text-center text-lg font-bold text-slate-900 tabular-nums focus:outline-none"
                />
                <button
                  type="button"
                  :disabled="parsedSets >= 30"
                  @click="stepSets(1)"
                  class="px-3 py-2.5 text-emerald-700 active:bg-emerald-50 disabled:opacity-35"
                >
                  <Plus class="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- Footer -->
      <div class="px-4 py-2.5 bg-slate-50 border-t border-slate-100 flex items-center justify-end gap-2">
        <button
          type="button"
          @click="emit('close')"
          class="px-4 py-2 rounded-xl bg-white border border-slate-200 text-xs sm:text-sm font-medium text-slate-600 hover:bg-slate-100"
        >
          取消
        </button>
        <button
          type="submit"
          class="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-semibold hover:bg-emerald-700 active:bg-emerald-800 transition"
        >
          <Check class="w-4 h-4" />
          确认保存
        </button>
      </div>
    </form>
  </div>
</template>
