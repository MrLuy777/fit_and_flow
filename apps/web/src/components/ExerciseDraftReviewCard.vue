<script setup lang="ts">
import {
  AlertTriangle,
  Check,
  Edit3,
  ExternalLink,
  Save,
  Scissors,
  X,
} from 'lucide-vue-next';
import { ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import {
  EQUIPMENT_OPTIONS,
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_LABELS,
  METRIC_TYPE_SHORT_LABELS,
  MUSCLE_GROUPS,
  MUSCLE_GROUP_LABELS,
} from '../lib/fitness';
import { approveDraft, rejectDraft, updateDraft } from '../modules/ai-import/api';
import type {
  EquipmentType,
  ExerciseCategory,
  ExerciseDraftItem,
  MetricType,
  MuscleGroup,
} from '../types/api';

const props = defineProps<{
  draft: ExerciseDraftItem;
  sourceVideoUrl?: string | null;
  sourceDuration?: number | null;
}>();

const emit = defineEmits<{
  (e: 'updated', draft: ExerciseDraftItem): void;
  (e: 'error', msg: string): void;
}>();

const editing = ref(false);
const busy = ref(false);
const sourceVideoRef = ref<HTMLVideoElement | null>(null);
const currentSourceTime = ref(0);

const name = ref('');
const category = ref<ExerciseCategory>('strength');
const muscleGroup = ref<MuscleGroup>('chest');
const equipment = ref<EquipmentType>('哑铃');
const metricType = ref<MetricType>('weighted_reps');
const cuesText = ref('');
const mistakesText = ref('');
const notes = ref('');
const startSec = ref<number | null>(null);
const endSec = ref<number | null>(null);

function syncForm(d: ExerciseDraftItem) {
  name.value = d.name;
  category.value = d.category;
  muscleGroup.value = d.muscleGroup;
  equipment.value = d.equipment;
  metricType.value = d.metricType;
  cuesText.value = d.cues.join('\n');
  mistakesText.value = d.commonMistakes.join('\n');
  notes.value = d.notes;
  startSec.value = d.startSec;
  endSec.value = d.endSec;
}

watch(
  () => props.draft,
  (d) => syncForm(d),
  { immediate: true }
);

function seekSourceTo(sec: number | null) {
  const el = sourceVideoRef.value;
  if (!el) return;
  const target = Math.max(0, sec ?? 0);
  el.currentTime = target;
  currentSourceTime.value = target;
}

function onSourceLoaded() {
  seekSourceTo(startSec.value);
}

function onSourceTimeUpdate() {
  if (sourceVideoRef.value) {
    currentSourceTime.value = Number(sourceVideoRef.value.currentTime.toFixed(1));
  }
}

function setStartFromPlayer() {
  const t = Number((sourceVideoRef.value?.currentTime ?? currentSourceTime.value).toFixed(1));
  startSec.value = t;
}

function setEndFromPlayer() {
  const t = Number((sourceVideoRef.value?.currentTime ?? currentSourceTime.value).toFixed(1));
  endSec.value = t;
}

function stepTime(which: 'start' | 'end', delta: number) {
  if (which === 'start') {
    const next = Math.max(0, Number(((startSec.value ?? 0) + delta).toFixed(1)));
    startSec.value = next;
    seekSourceTo(next);
  } else {
    const base = endSec.value ?? props.sourceDuration ?? 10;
    const next = Math.max(0.5, Number((base + delta).toFixed(1)));
    endSec.value = next;
    seekSourceTo(next);
  }
}

async function handleSaveEdit() {
  busy.value = true;
  try {
    const updated = await updateDraft(props.draft.id, {
      name: name.value.trim(),
      category: category.value,
      muscleGroup: muscleGroup.value,
      equipment: equipment.value,
      metricType: metricType.value,
      cues: cuesText.value
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
      commonMistakes: mistakesText.value
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
      notes: notes.value.trim(),
      startSec: startSec.value,
      endSec: endSec.value,
    });
    emit('updated', updated);
    editing.value = false;
  } catch (err) {
    emit('error', err instanceof Error ? err.message : '更新草稿失败');
  } finally {
    busy.value = false;
  }
}

async function handleApprove() {
  busy.value = true;
  try {
    const res = await approveDraft(props.draft.id);
    emit('updated', res.draft);
  } catch (err) {
    emit('error', err instanceof Error ? err.message : '入库失败');
  } finally {
    busy.value = false;
  }
}

async function handleReject() {
  busy.value = true;
  try {
    const updated = await rejectDraft(props.draft.id);
    emit('updated', updated);
  } catch (err) {
    emit('error', err instanceof Error ? err.message : '操作失败');
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div
    class="rounded-2xl border p-4 space-y-3 transition"
    :class="
      draft.reviewStatus === 'approved'
        ? 'bg-emerald-50/40 border-emerald-200'
        : draft.reviewStatus === 'rejected'
          ? 'bg-slate-50/70 border-slate-200 opacity-65'
          : 'bg-white border-slate-200/90'
    "
  >
    <!-- Header -->
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div class="space-y-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <span class="text-xs font-semibold text-slate-400">#{{ draft.sortOrder }}</span>
          <h4 class="font-semibold text-sm sm:text-base text-slate-900">
            {{ draft.name }}
          </h4>
          <span
            class="text-[11px] px-2 py-0.5 rounded-md font-medium"
            :class="EXERCISE_CATEGORY_BADGE_CLASSES[draft.category]"
          >
            {{ EXERCISE_CATEGORY_LABELS[draft.category] }}
          </span>
          <span class="text-[11px] px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium">
            {{ MUSCLE_GROUP_LABELS[draft.muscleGroup] }}
          </span>
          <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
            {{ draft.equipment }}
          </span>
          <span class="text-[11px] px-2 py-0.5 rounded-md bg-sky-50 text-sky-700">
            {{ METRIC_TYPE_SHORT_LABELS[draft.metricType] }}
          </span>
          <span
            v-if="draft.startSec !== null || draft.endSec !== null"
            class="text-[11px] px-2 py-0.5 rounded-md bg-violet-50 text-violet-700"
          >
            {{ draft.startSec ?? 0 }}s - {{ draft.endSec ?? '末' }}s
          </span>
        </div>

        <div
          v-if="draft.matchedExerciseId && draft.reviewStatus === 'pending'"
          class="inline-flex items-center gap-1 text-[11px] text-amber-700 bg-amber-50 px-2 py-0.5 rounded-md"
        >
          <AlertTriangle class="w-3 h-3" />
          <span>动作库同类别下已有同名动作，可先编辑改名/改分类或忽略以免重复</span>
        </div>
      </div>

      <!-- Review Status & Actions -->
      <div class="flex items-center gap-1.5 shrink-0">
        <template v-if="draft.reviewStatus === 'approved'">
          <RouterLink
            v-if="draft.approvedExerciseId"
            :to="`/exercises/${draft.approvedExerciseId}`"
            class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
          >
            <Check class="w-3.5 h-3.5" />
            <span>已入库 · 查看</span>
            <ExternalLink class="w-3 h-3" />
          </RouterLink>
        </template>

        <template v-else-if="draft.reviewStatus === 'rejected'">
          <span class="text-xs px-2.5 py-1 rounded-lg bg-slate-200/70 text-slate-500 font-medium">
            已忽略
          </span>
        </template>

        <template v-else>
          <button
            type="button"
            :disabled="busy"
            @click="editing = !editing"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Edit3 class="w-3.5 h-3.5" />
            <span>{{ editing ? '收起' : '编辑 / 微调时间' }}</span>
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="handleReject"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50"
          >
            <X class="w-3.5 h-3.5" />
            <span>忽略</span>
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="handleApprove"
            class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50"
          >
            <Check class="w-3.5 h-3.5" />
            <span>通过并入库</span>
          </button>
        </template>
      </div>
    </div>

    <!-- Auto-sliced Clip Preview (shown when not editing) -->
    <div v-if="!editing && draft.clipUrl" class="flex justify-center rounded-xl bg-slate-100/80 p-1.5">
      <video
        :key="draft.clipUrl + draft.updatedAt"
        :src="draft.clipUrl"
        controls
        playsinline
        preload="metadata"
        class="w-full max-h-[65vh] sm:max-h-[540px] rounded-lg bg-black shadow-xs"
      ></video>
    </div>

    <!-- Read-only Details when not editing -->
    <div v-if="!editing" class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
      <div v-if="draft.cues.length > 0" class="bg-slate-50/80 rounded-xl p-2.5 space-y-1">
        <div class="font-medium text-slate-700">动作要点</div>
        <ul class="list-disc list-inside text-slate-600 space-y-0.5">
          <li v-for="(c, i) in draft.cues" :key="i">{{ c }}</li>
        </ul>
      </div>
      <div v-if="draft.commonMistakes.length > 0" class="bg-amber-50/50 rounded-xl p-2.5 space-y-1">
        <div class="font-medium text-amber-800">常见错误</div>
        <ul class="list-disc list-inside text-amber-700 space-y-0.5">
          <li v-for="(m, i) in draft.commonMistakes" :key="i">{{ m }}</li>
        </ul>
      </div>
    </div>

    <!-- Inline Editor with Interactive Source Video Time Scrubber -->
    <div v-else class="bg-slate-50 rounded-xl p-3.5 space-y-3.5 border border-slate-200/80">
      <!-- Source Video Scrubber for Precise Start/End Picking -->
      <div v-if="sourceVideoUrl" class="rounded-xl bg-white border border-slate-200/80 p-3 space-y-2.5">
        <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span class="inline-flex items-center gap-1.5 font-semibold text-slate-800">
            <Scissors class="w-3.5 h-3.5 text-emerald-600" />
            <span>原视频时间定位（拖动进度条后点击「设为开始 / 结束」）</span>
          </span>
          <span class="font-mono text-violet-700 font-semibold">
            当前：{{ currentSourceTime.toFixed(1) }}s
          </span>
        </div>

        <div class="flex justify-center rounded-xl bg-slate-100/80 p-1.5">
          <video
            ref="sourceVideoRef"
            :src="sourceVideoUrl"
            controls
            playsinline
            preload="metadata"
            @loadedmetadata="onSourceLoaded"
            @timeupdate="onSourceTimeUpdate"
            class="w-full max-h-[65vh] sm:max-h-[560px] rounded-lg bg-black shadow-xs"
          ></video>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <button
            type="button"
            @click="setStartFromPlayer"
            class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
          >
            设为开始 ({{ currentSourceTime.toFixed(1) }}s)
          </button>
          <button
            type="button"
            @click="setEndFromPlayer"
            class="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
          >
            设为结束 ({{ currentSourceTime.toFixed(1) }}s)
          </button>
          <button
            type="button"
            @click="seekSourceTo(startSec)"
            class="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-50"
          >
            跳到开始
          </button>
          <button
            type="button"
            @click="seekSourceTo(endSec)"
            class="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-50"
          >
            跳到结束
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">动作名称</label>
          <input
            v-model="name"
            type="text"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
          />
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">类别</label>
          <select
            v-model="category"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
          >
            <option v-for="cat in EXERCISE_CATEGORIES" :key="cat" :value="cat">
              {{ EXERCISE_CATEGORY_LABELS[cat] }}
            </option>
          </select>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">度量方式</label>
          <select
            v-model="metricType"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
          >
            <option v-for="(label, k) in METRIC_TYPE_LABELS" :key="k" :value="k">
              {{ label }}
            </option>
          </select>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">主肌群</label>
          <select
            v-model="muscleGroup"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
          >
            <option v-for="g in MUSCLE_GROUPS" :key="g" :value="g">
              {{ MUSCLE_GROUP_LABELS[g] }}
            </option>
          </select>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">器械</label>
          <select
            v-model="equipment"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
          >
            <option v-for="eq in EQUIPMENT_OPTIONS" :key="eq" :value="eq">{{ eq }}</option>
          </select>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">开始(秒)</label>
          <div class="flex items-center gap-1">
            <button
              type="button"
              @click="stepTime('start', -1)"
              class="px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-100"
            >
              -1
            </button>
            <input
              v-model.number="startSec"
              type="number"
              step="0.5"
              min="0"
              class="w-full px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
            />
            <button
              type="button"
              @click="stepTime('start', 1)"
              class="px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-100"
            >
              +1
            </button>
          </div>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">结束(秒)</label>
          <div class="flex items-center gap-1">
            <button
              type="button"
              @click="stepTime('end', -1)"
              class="px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-100"
            >
              -1
            </button>
            <input
              v-model.number="endSec"
              type="number"
              step="0.5"
              min="0.5"
              class="w-full px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
            />
            <button
              type="button"
              @click="stepTime('end', 1)"
              class="px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 hover:bg-slate-100"
            >
              +1
            </button>
          </div>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">动作要点（每行一条）</label>
          <textarea
            v-model="cuesText"
            rows="2"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
          ></textarea>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-600 mb-1">常见错误（每行一条）</label>
          <textarea
            v-model="mistakesText"
            rows="2"
            class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
          ></textarea>
        </div>
      </div>

      <div>
        <label class="block text-[11px] font-medium text-slate-600 mb-1">备注</label>
        <input
          v-model="notes"
          type="text"
          class="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
        />
      </div>

      <div class="flex justify-end gap-2">
        <button
          type="button"
          @click="syncForm(draft); editing = false"
          class="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600"
        >
          取消
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="handleSaveEdit"
          class="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-50"
        >
          <Save class="w-3.5 h-3.5" />
          <span>{{ busy ? '正在重新切片...' : '保存修改并重新切片' }}</span>
        </button>
      </div>
    </div>
  </div>
</template>
