<script setup lang="ts">
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  Award,
  Check,
  CheckCircle2,
  ClipboardList,
  Crop,
  Edit3,
  Film,
  History,
  Minus,
  Plus,
  Scissors,
  StickyNote,
  Trash2,
  Upload,
  X,
} from 'lucide-vue-next';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import ExerciseFormModal from '../components/ExerciseFormModal.vue';
import { apiRequest, apiUpload } from '../lib/api';
import {
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_LABELS,
  MUSCLE_GROUP_LABELS,
  formatDistance,
  formatDuration,
  formatPrSummary,
  formatSessionVolume,
  formatSetItem,
} from '../lib/fitness';
import type { ExerciseItem, WorkoutPlan } from '../types/api';

const route = useRoute();
const router = useRouter();

const exercise = ref<ExerciseItem | null>(null);
const loading = ref(true);
const errorMessage = ref<string | null>(null);

const showEditModal = ref(false);
const notesDraft = ref('');
const savingNotes = ref(false);
const notesSavedHint = ref(false);
const uploadingVideo = ref(false);
const croppingVideo = ref(false);
const cropNotice = ref<string | null>(null);
const showTrimBar = ref(false);
const trimStartSec = ref<number>(0);
const trimEndSec = ref<number | null>(null);
const trimmingVideo = ref(false);
const detailVideoRef = ref<HTMLVideoElement | null>(null);
const currentDetailTime = ref(0);

const showPlanPickerModal = ref(false);
const plans = ref<WorkoutPlan[]>([]);
const plansLoading = ref(false);
const planModalError = ref<string | null>(null);
const selectedTargetSets = ref(3);
const addingToPlanId = ref<number | null>(null);
const newPlanName = ref('');
const creatingPlanAndAdding = ref(false);
const addedPlanNotice = ref<{ planId: number; planName: string } | null>(null);

const exerciseId = computed(() => Number(route.params.id));

const backTarget = computed(() => {
  const from = typeof route.query.from === 'string' ? route.query.from : '';
  const sessionId =
    typeof route.query.sessionId === 'string' && route.query.sessionId
      ? route.query.sessionId
      : undefined;
  const phase =
    typeof route.query.phase === 'string' && route.query.phase ? route.query.phase : undefined;

  if (from === 'workout') {
    const query: Record<string, string> = {};
    if (sessionId) query.sessionId = sessionId;
    if (phase) query.phase = phase;
    return {
      label: '返回当前训练',
      isWorkout: true,
      to: { path: '/workout', query },
    };
  }
  if (from === 'workout-report' && sessionId) {
    return {
      label: '返回训练报告',
      isWorkout: false,
      to: { path: '/workout', query: { sessionId } },
    };
  }
  return {
    label: '返回动作库',
    isWorkout: false,
    to: '/exercises',
  };
});

async function fetchDetail() {
  if (!Number.isFinite(exerciseId.value) || exerciseId.value <= 0) {
    errorMessage.value = '无效的动作 ID';
    loading.value = false;
    return;
  }

  loading.value = true;
  errorMessage.value = null;
  try {
    const data = await apiRequest<ExerciseItem>(`/api/exercises/${exerciseId.value}`);
    exercise.value = data;
    notesDraft.value = data.notes;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载动作详情失败';
  } finally {
    loading.value = false;
  }
}

onMounted(fetchDetail);
watch(exerciseId, fetchDetail);

const cumulativeSummaryText = computed(() => {
  const ex = exercise.value;
  if (!ex?.historySummary) return '0';
  const sum = ex.historySummary;
  switch (ex.metricType) {
    case 'weighted_reps':
      return `${sum.cumulativeVolumeKg.toLocaleString()} kg`;
    case 'bodyweight_reps':
      return sum.cumulativeVolumeKg > 0
        ? `${sum.cumulativeReps} 次 / ${sum.cumulativeVolumeKg.toLocaleString()} kg`
        : `${sum.cumulativeReps} 次`;
    case 'duration':
      return formatDuration(sum.cumulativeDurationSec);
    case 'distance_duration':
      return `${formatDistance(sum.cumulativeDistanceM)} / ${formatDuration(sum.cumulativeDurationSec)}`;
  }
});

async function handleSaveNotes() {
  if (!exercise.value) return;
  savingNotes.value = true;
  notesSavedHint.value = false;
  try {
    const updated = await apiRequest<ExerciseItem>(`/api/exercises/${exercise.value.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ notes: notesDraft.value }),
    });
    exercise.value = updated;
    notesDraft.value = updated.notes;
    notesSavedHint.value = true;
    setTimeout(() => {
      notesSavedHint.value = false;
    }, 1800);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存备注失败';
  } finally {
    savingNotes.value = false;
  }
}

async function handleQuickVideoUpload(event: Event) {
  if (!exercise.value) return;
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;

  uploadingVideo.value = true;
  errorMessage.value = null;
  try {
    const formData = new FormData();
    formData.append('file', file);
    exercise.value = await apiUpload<ExerciseItem>(
      `/api/exercises/${exercise.value.id}/video`,
      formData
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '视频上传失败';
  } finally {
    uploadingVideo.value = false;
    input.value = '';
  }
}

async function handleDeleteVideo() {
  if (!exercise.value) return;
  try {
    exercise.value = await apiRequest<ExerciseItem>(
      `/api/exercises/${exercise.value.id}/video`,
      { method: 'DELETE' }
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '移除视频失败';
  }
}

async function handleAutoCropVideo() {
  if (!exercise.value) return;
  croppingVideo.value = true;
  cropNotice.value = null;
  errorMessage.value = null;
  try {
    const res = await apiRequest<{ cropped: boolean; message: string; exercise: ExerciseItem }>(
      `/api/exercises/${exercise.value.id}/auto-crop`,
      { method: 'POST' }
    );
    exercise.value = res.exercise;
    cropNotice.value = res.message;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '去黑边失败';
  } finally {
    croppingVideo.value = false;
  }
}

function onDetailTimeUpdate() {
  if (detailVideoRef.value) {
    currentDetailTime.value = Number(detailVideoRef.value.currentTime.toFixed(1));
  }
}

async function handleTrimExerciseVideo() {
  if (!exercise.value) return;
  trimmingVideo.value = true;
  cropNotice.value = null;
  errorMessage.value = null;
  try {
    const updated = await apiRequest<ExerciseItem>(
      `/api/exercises/${exercise.value.id}/trim`,
      {
        method: 'POST',
        body: JSON.stringify({
          startSec: trimStartSec.value,
          endSec: trimEndSec.value,
        }),
      }
    );
    exercise.value = updated;
    showTrimBar.value = false;
    trimStartSec.value = 0;
    trimEndSec.value = null;
    cropNotice.value = '视频时间段裁剪完成！';
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '裁剪视频失败';
  } finally {
    trimmingVideo.value = false;
  }
}

async function handleDeleteOrArchive() {
  if (!exercise.value) return;
  const hasHistory = (exercise.value.historySummary?.totalSets ?? 0) > 0;
  const msg = hasHistory
    ? `「${exercise.value.name}」已有历史训练记录，删除后将转为归档以保留历史容量统计，确认继续？`
    : `确认永久删除动作「${exercise.value.name}」吗？`;
  if (!window.confirm(msg)) return;

  try {
    await apiRequest(`/api/exercises/${exercise.value.id}`, { method: 'DELETE' });
    router.push(backTarget.value.to);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除失败';
  }
}

async function openAddToPlanModal() {
  if (!exercise.value) return;
  const cat = exercise.value.category;
  selectedTargetSets.value = cat === 'strength' ? 3 : cat === 'activation' ? 2 : 1;
  planModalError.value = null;
  newPlanName.value = '';
  showPlanPickerModal.value = true;
  plansLoading.value = true;
  try {
    plans.value = await apiRequest<WorkoutPlan[]>('/api/plans');
  } catch (err) {
    planModalError.value = err instanceof Error ? err.message : '加载训练计划失败';
  } finally {
    plansLoading.value = false;
  }
}

function existingSetsInPlan(plan: WorkoutPlan): number {
  if (!exercise.value) return 0;
  return plan.items
    .filter((i) => i.exerciseId === exercise.value!.id)
    .reduce((sum, i) => sum + i.targetSets, 0);
}

async function handleAddToPlan(plan: WorkoutPlan) {
  if (!exercise.value) return;
  addingToPlanId.value = plan.id;
  planModalError.value = null;
  try {
    await apiRequest<WorkoutPlan>(`/api/plans/${plan.id}/items`, {
      method: 'POST',
      body: JSON.stringify({
        exerciseId: exercise.value.id,
        targetSets: selectedTargetSets.value,
      }),
    });
    showPlanPickerModal.value = false;
    addedPlanNotice.value = { planId: plan.id, planName: plan.name };
  } catch (err) {
    planModalError.value = err instanceof Error ? err.message : '加入计划失败';
  } finally {
    addingToPlanId.value = null;
  }
}

async function handleCreatePlanAndAdd() {
  if (!exercise.value) return;
  const cleanName = newPlanName.value.trim();
  if (!cleanName) {
    planModalError.value = '请输入新计划名称';
    return;
  }
  creatingPlanAndAdding.value = true;
  planModalError.value = null;
  try {
    const created = await apiRequest<WorkoutPlan>('/api/plans', {
      method: 'POST',
      body: JSON.stringify({
        name: cleanName,
        items: [
          {
            exerciseId: exercise.value.id,
            targetSets: selectedTargetSets.value,
          },
        ],
      }),
    });
    showPlanPickerModal.value = false;
    addedPlanNotice.value = { planId: created.id, planName: created.name };
  } catch (err) {
    planModalError.value = err instanceof Error ? err.message : '创建并加入计划失败';
  } finally {
    creatingPlanAndAdding.value = false;
  }
}
</script>

<template>
  <div class="space-y-5">
    <!-- Top Navigation & Actions -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <button
        type="button"
        @click="router.push(backTarget.to)"
        class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs sm:text-sm font-medium transition"
        :class="
          backTarget.isWorkout
            ? 'bg-emerald-50 border-emerald-300 text-emerald-800 hover:bg-emerald-100'
            : 'bg-white border-slate-200/80 text-slate-700 hover:bg-slate-50'
        "
      >
        <ArrowLeft class="w-4 h-4" />
        {{ backTarget.label }}
      </button>

      <div v-if="exercise" class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          @click="showEditModal = true"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          <Edit3 class="w-4 h-4" />
          编辑
        </button>

        <button
          type="button"
          @click="handleDeleteOrArchive"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-rose-600 hover:bg-rose-50 hover:border-rose-200 transition"
        >
          <Archive v-if="(exercise.historySummary?.totalSets ?? 0) > 0" class="w-4 h-4" />
          <Trash2 v-else class="w-4 h-4" />
          {{ (exercise.historySummary?.totalSets ?? 0) > 0 ? '归档' : '删除' }}
        </button>

        <button
          v-if="!exercise.isArchived"
          type="button"
          @click="openAddToPlanModal"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition"
        >
          <Plus class="w-4 h-4" />
          加入计划
        </button>
      </div>
    </div>

    <div
      v-if="addedPlanNotice"
      class="px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex flex-wrap items-center justify-between gap-2"
    >
      <span class="inline-flex items-center gap-1.5">
        <CheckCircle2 class="w-4 h-4 text-emerald-600 shrink-0" />
        <span>
          已将「{{ exercise?.name }}」加入计划「{{ addedPlanNotice.planName }}」
        </span>
      </span>
      <RouterLink
        :to="`/training/${addedPlanNotice.planId}`"
        class="text-xs font-semibold text-emerald-700 hover:underline"
      >
        前往查看计划 →
      </RouterLink>
    </div>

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
      正在加载动作详情...
    </div>

    <template v-else-if="exercise">
      <!-- Title & Metadata -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
        <div class="flex flex-wrap items-center gap-2">
          <h1 class="text-2xl font-bold tracking-tight text-slate-900">
            {{ exercise.name }}
          </h1>
          <span
            v-if="exercise.isArchived"
            class="text-xs px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-500 font-medium"
          >
            已归档
          </span>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <span
            class="text-xs px-2.5 py-1 rounded-lg font-medium"
            :class="EXERCISE_CATEGORY_BADGE_CLASSES[exercise.category]"
          >
            类别：{{ EXERCISE_CATEGORY_LABELS[exercise.category] }}
          </span>
          <span
            class="text-xs px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 font-medium"
          >
            主肌群：{{ MUSCLE_GROUP_LABELS[exercise.muscleGroup] }}
          </span>
          <span class="text-xs px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700">
            器械：{{ exercise.equipment }}
          </span>
          <span class="text-xs px-2.5 py-1 rounded-lg bg-sky-50 text-sky-700">
            度量：{{ METRIC_TYPE_LABELS[exercise.metricType] }}
          </span>
        </div>
      </div>

      <!-- Video Player Section -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
            <Film class="w-4 h-4 text-violet-600" />
            <span>动作演示视频</span>
          </div>

          <div class="flex items-center gap-2">
            <button
              v-if="exercise.videoUrl"
              type="button"
              @click="showTrimBar = !showTrimBar"
              class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-xs font-medium text-slate-700 transition"
            >
              <Scissors class="w-3.5 h-3.5" />
              <span>{{ showTrimBar ? '收起裁剪' : '裁剪片头/片尾' }}</span>
            </button>

            <button
              v-if="exercise.videoUrl"
              type="button"
              :disabled="croppingVideo"
              @click="handleAutoCropVideo"
              class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-xs font-medium text-slate-700 disabled:opacity-50 transition"
            >
              <Crop class="w-3.5 h-3.5" />
              <span>{{ croppingVideo ? '去黑边中...' : '自动去黑边' }}</span>
            </button>

            <label
              class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-xs font-medium text-slate-700 cursor-pointer transition"
            >
              <Upload class="w-3.5 h-3.5" />
              <span>{{ uploadingVideo ? '上传中...' : exercise.videoUrl ? '替换视频' : '上传视频' }}</span>
              <input
                type="file"
                accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm,.m4v"
                class="hidden"
                :disabled="uploadingVideo"
                @change="handleQuickVideoUpload"
              />
            </label>

            <button
              v-if="exercise.videoUrl"
              type="button"
              @click="handleDeleteVideo"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium text-rose-600 hover:bg-rose-50 transition"
            >
              <Trash2 class="w-3.5 h-3.5" />
              <span>移除</span>
            </button>
          </div>
        </div>

        <div
          v-if="cropNotice"
          class="px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200/80 text-xs text-emerald-800"
        >
          {{ cropNotice }}
        </div>

        <template v-if="exercise.videoUrl">
          <div class="flex justify-center rounded-xl bg-slate-100/80 p-1.5">
            <video
              ref="detailVideoRef"
              :key="exercise.videoUrl + exercise.updatedAt"
              :src="exercise.videoUrl"
              controls
              playsinline
              preload="metadata"
              @timeupdate="onDetailTimeUpdate"
              class="w-full max-h-[70vh] sm:max-h-[640px] rounded-lg bg-black shadow-xs"
            ></video>
          </div>

          <div
            v-if="showTrimBar"
            class="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5 space-y-3 text-xs"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="font-medium text-slate-700">
                拖动上方视频进度条后点「设为起点 / 终点」即可裁掉多余片头片尾
              </span>
              <span class="font-mono text-violet-700 font-semibold">
                当前播放：{{ currentDetailTime.toFixed(1) }}s
              </span>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button
                type="button"
                @click="trimStartSec = currentDetailTime"
                class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-medium hover:bg-emerald-700"
              >
                设为起点 ({{ currentDetailTime.toFixed(1) }}s)
              </button>
              <button
                type="button"
                @click="trimEndSec = currentDetailTime"
                class="px-3 py-1.5 rounded-lg bg-slate-900 text-white font-medium hover:bg-slate-800"
              >
                设为终点 ({{ currentDetailTime.toFixed(1) }}s)
              </button>

              <div class="flex items-center gap-1.5 ml-auto">
                <span class="text-slate-500">起点(s):</span>
                <input
                  v-model.number="trimStartSec"
                  type="number"
                  step="0.5"
                  min="0"
                  class="w-20 px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs"
                />
                <span class="text-slate-500">终点(s):</span>
                <input
                  v-model.number="trimEndSec"
                  type="number"
                  step="0.5"
                  min="0.5"
                  placeholder="至片尾"
                  class="w-20 px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs"
                />
                <button
                  type="button"
                  :disabled="trimmingVideo"
                  @click="handleTrimExerciseVideo"
                  class="px-3.5 py-1.5 rounded-lg bg-emerald-600 text-white font-medium hover:bg-emerald-700 disabled:opacity-50"
                >
                  {{ trimmingVideo ? '裁剪中...' : '确认裁剪' }}
                </button>
              </div>
            </div>
          </div>
        </template>

        <label
          v-else
          class="flex flex-col items-center justify-center gap-2 py-8 px-4 rounded-xl border border-dashed border-slate-300 bg-slate-50/70 hover:bg-slate-100/70 cursor-pointer text-center transition"
        >
          <Film class="w-7 h-7 text-slate-400" />
          <div class="text-xs sm:text-sm font-medium text-slate-600">
            {{ uploadingVideo ? '正在上传视频...' : '尚未上传动作视频，点击选择本地视频文件' }}
          </div>
          <div class="text-[11px] text-slate-400">支持 mp4 / mov / webm，上传后点击即可播放</div>
          <input
            type="file"
            accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm,.m4v"
            class="hidden"
            :disabled="uploadingVideo"
            @change="handleQuickVideoUpload"
          />
        </label>
      </div>

      <!-- PR & Volume Stats -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div class="flex items-center gap-1.5 text-xs text-slate-400">
            <Award class="w-3.5 h-3.5 text-amber-500" />
            <span>个人最佳 (PR)</span>
          </div>
          <div class="text-lg font-bold text-amber-600 mt-1">
            {{ formatPrSummary(exercise.metricType, exercise.pr) }}
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5">
            <template v-if="exercise.pr">
              {{ exercise.pr.date }}
              <span v-if="exercise.pr.estimated1Rm">
                · 估1RM {{ exercise.pr.estimated1Rm }}kg
              </span>
            </template>
            <template v-else>完成一组后自动生成</template>
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div class="text-xs text-slate-400">训练场次</div>
          <div class="text-lg font-bold text-slate-900 mt-1">
            {{ exercise.historySummary?.totalSessions ?? 0 }}
            <span class="text-xs font-normal text-slate-400">次</span>
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5">
            最近：{{ exercise.lastUsedDate ?? '暂无记录' }}
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div class="text-xs text-slate-400">累计完成组数</div>
          <div class="text-lg font-bold text-slate-900 mt-1">
            {{ exercise.historySummary?.totalSets ?? 0 }}
            <span class="text-xs font-normal text-slate-400">组</span>
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5">仅统计已打卡组</div>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div class="text-xs text-slate-400">累计历史容量</div>
          <div class="text-lg font-bold text-emerald-600 mt-1 truncate">
            {{ cumulativeSummaryText }}
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5">重量 / 次数 / 时长累计</div>
        </div>
      </div>

      <!-- Cues & Common Mistakes -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
          <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
            <CheckCircle2 class="w-4 h-4 text-emerald-600" />
            <span>动作要点 ({{ exercise.cues.length }})</span>
          </div>

          <ul
            v-if="exercise.cues.length > 0"
            class="space-y-2 text-sm text-slate-700"
          >
            <li
              v-for="(cue, idx) in exercise.cues"
              :key="idx"
              class="flex items-start gap-2 leading-relaxed"
            >
              <span
                class="w-5 h-5 rounded-full bg-emerald-50 text-emerald-700 text-xs font-semibold flex items-center justify-center shrink-0 mt-0.5"
              >
                {{ idx + 1 }}
              </span>
              <span>{{ cue }}</span>
            </li>
          </ul>
          <p v-else class="text-xs text-slate-400">暂未填写动作要点，可点击右上角「编辑」补充。</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
          <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
            <AlertTriangle class="w-4 h-4 text-amber-500" />
            <span>常见错误 ({{ exercise.commonMistakes.length }})</span>
          </div>

          <ul
            v-if="exercise.commonMistakes.length > 0"
            class="space-y-2 text-sm text-slate-700"
          >
            <li
              v-for="(mistake, idx) in exercise.commonMistakes"
              :key="idx"
              class="flex items-start gap-2 leading-relaxed bg-amber-50/60 border border-amber-200/60 rounded-xl px-3 py-2"
            >
              <span class="text-amber-600 font-semibold text-xs mt-0.5">!</span>
              <span>{{ mistake }}</span>
            </li>
          </ul>
          <p v-else class="text-xs text-slate-400">暂未填写常见错误，可点击右上角「编辑」补充。</p>
        </div>
      </div>

      <!-- Personal Notes -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
            <StickyNote class="w-4 h-4 text-sky-600" />
            <span>个人备注</span>
          </div>
          <div class="flex items-center gap-2">
            <span
              v-if="notesSavedHint"
              class="inline-flex items-center gap-1 text-xs text-emerald-600 font-medium"
            >
              <Check class="w-3.5 h-3.5" />
              已保存
            </span>
            <button
              type="button"
              :disabled="savingNotes || notesDraft.trim() === exercise.notes"
              @click="handleSaveNotes"
              class="px-3.5 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-40 transition"
            >
              {{ savingNotes ? '保存中...' : '保存备注' }}
            </button>
          </div>
        </div>

        <textarea
          v-model="notesDraft"
          rows="3"
          placeholder="记录适合自己的座椅高度、握距、发力感受或进阶计划..."
          class="w-full px-3.5 py-2.5 rounded-xl bg-slate-50/60 border border-slate-200/80 text-sm text-slate-700 focus:outline-none focus:bg-white focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
        ></textarea>
      </div>

      <!-- History Volume & Sets -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-4">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
            <History class="w-4 h-4 text-emerald-600" />
            <span>历史容量与组数记录</span>
          </div>
          <span class="text-xs text-slate-400">
            共 {{ exercise.history?.length ?? 0 }} 次训练记录
          </span>
        </div>

        <div
          v-if="!exercise.history || exercise.history.length === 0"
          class="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs sm:text-sm text-slate-400"
        >
          还没有已完成的历史记录。将该动作加入训练计划并在「开始训练」中完成打卡后，容量和 PR 会自动同步到这里。
        </div>

        <div v-else class="space-y-3">
          <div
            v-for="session in exercise.history"
            :key="session.sessionId"
            class="rounded-xl border border-slate-200/80 bg-slate-50/50 p-3.5 space-y-2.5"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="font-semibold text-sm text-slate-900">
                  {{ session.sessionDate }}
                </span>
                <span class="text-xs text-slate-500">{{ session.sessionTitle }}</span>
              </div>
              <div class="flex items-center gap-3 text-xs">
                <span class="px-2 py-0.5 rounded-md bg-white border border-slate-200 text-slate-700 font-medium">
                  {{ session.setCount }} 组
                </span>
                <span class="font-semibold text-emerald-700">
                  容量：{{ formatSessionVolume(exercise.metricType, session) }}
                </span>
              </div>
            </div>

            <div class="flex flex-wrap gap-2">
              <span
                v-for="(s, idx) in session.sets"
                :key="s.id"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200/80 text-xs text-slate-700"
              >
                <span class="text-slate-400 font-medium">#{{ idx + 1 }}</span>
                <span class="font-medium">{{ formatSetItem(exercise.metricType, s) }}</span>
              </span>
            </div>
          </div>
        </div>
      </div>
    </template>

    <ExerciseFormModal
      :open="showEditModal"
      :exercise="exercise"
      @close="showEditModal = false"
      @saved="(updated) => { exercise = updated; notesDraft = updated.notes; }"
    />

    <!-- Choose Plan Modal -->
    <div
      v-if="showPlanPickerModal"
      class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div
        class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl max-h-[85vh] flex flex-col shadow-xl"
      >
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 class="font-semibold text-base text-slate-900">选择要加入的训练计划</h3>
            <p v-if="exercise" class="text-xs text-slate-500 mt-0.5">
              动作：{{ exercise.name }}（{{ EXERCISE_CATEGORY_LABELS[exercise.category] }}）
            </p>
          </div>
          <button
            type="button"
            @click="showPlanPickerModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="px-5 py-3 border-b border-slate-100 bg-slate-50/60 flex items-center justify-between">
          <span class="text-xs font-medium text-slate-600">计划组数</span>
          <div
            class="inline-flex items-center rounded-xl border border-slate-200 bg-white overflow-hidden"
          >
            <button
              type="button"
              @click="selectedTargetSets = Math.max(1, selectedTargetSets - 1)"
              class="px-2.5 py-1.5 text-slate-500 hover:bg-slate-100"
            >
              <Minus class="w-3.5 h-3.5" />
            </button>
            <span class="px-3 text-xs font-semibold text-slate-900 tabular-nums">
              {{ selectedTargetSets }} 组
            </span>
            <button
              type="button"
              @click="selectedTargetSets = Math.min(30, selectedTargetSets + 1)"
              class="px-2.5 py-1.5 text-slate-500 hover:bg-slate-100"
            >
              <Plus class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div
          v-if="planModalError"
          class="mx-5 mt-3 px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs"
        >
          {{ planModalError }}
        </div>

        <div class="p-4 overflow-y-auto divide-y divide-slate-100 flex-1">
          <div v-if="plansLoading" class="py-8 text-center text-xs text-slate-400">
            正在加载训练计划...
          </div>

          <div
            v-else-if="plans.length === 0"
            class="py-8 text-center space-y-2 text-xs text-slate-400"
          >
            <ClipboardList class="w-6 h-6 text-slate-300 mx-auto" />
            <p class="text-sm text-slate-600 font-medium">还没有训练计划</p>
            <p>可在下方直接输入名称新建计划并加入此动作。</p>
          </div>

          <button
            v-else
            v-for="(plan, idx) in plans"
            :key="plan.id"
            type="button"
            :disabled="addingToPlanId === plan.id || creatingPlanAndAdding"
            @click="handleAddToPlan(plan)"
            class="w-full py-3 px-2.5 flex items-center justify-between gap-3 text-left hover:bg-emerald-50/50 rounded-xl transition disabled:opacity-50"
          >
            <div class="min-w-0 space-y-1">
              <div class="flex items-center gap-2 flex-wrap">
                <span
                  class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[11px] font-semibold tabular-nums"
                >
                  #{{ idx + 1 }}
                </span>
                <span class="font-semibold text-sm text-slate-900 truncate">{{ plan.name }}</span>
                <span
                  v-if="existingSetsInPlan(plan) > 0"
                  class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-medium"
                >
                  已在计划中
                </span>
              </div>
              <div class="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                <span>共 {{ plan.itemCount }} 个动作</span>
                <template v-for="cat in EXERCISE_CATEGORIES" :key="cat">
                  <span
                    v-if="plan.categoryCounts[cat] > 0"
                    class="px-1.5 py-0.5 rounded text-[10px] font-medium"
                    :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
                  >
                    {{ EXERCISE_CATEGORY_LABELS[cat] }} {{ plan.categoryCounts[cat] }}
                  </span>
                </template>
              </div>
            </div>

            <span class="inline-flex items-center gap-1 text-xs font-medium text-emerald-600 shrink-0">
              <Plus class="w-4 h-4" />
              {{ addingToPlanId === plan.id ? '加入中...' : '加入' }}
            </span>
          </button>
        </div>

        <!-- Quick Create New Plan & Add -->
        <form
          @submit.prevent="handleCreatePlanAndAdd"
          class="px-4 py-3.5 border-t border-slate-100 bg-slate-50/60 flex items-center gap-2"
        >
          <input
            v-model="newPlanName"
            type="text"
            placeholder="或新建计划名称（如：练背日 A）..."
            class="flex-1 px-3 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
          />
          <button
            type="submit"
            :disabled="creatingPlanAndAdding || !newPlanName.trim()"
            class="px-3.5 py-2 rounded-xl bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-45 shrink-0"
          >
            {{ creatingPlanAndAdding ? '创建中...' : '新建并加入' }}
          </button>
        </form>
      </div>
    </div>
  </div>
</template>
