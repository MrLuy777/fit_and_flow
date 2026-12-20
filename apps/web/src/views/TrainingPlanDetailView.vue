<script setup lang="ts">
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Check,
  ExternalLink,
  Film,
  Minus,
  Play,
  Plus,
  Save,
  Search,
  Trash2,
} from 'lucide-vue-next';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import { apiRequest } from '../lib/api';
import {
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_SHORT_LABELS,
  MUSCLE_GROUPS,
  MUSCLE_GROUP_LABELS,
  defaultPlanTargets,
  formatLastRecord,
} from '../lib/fitness';
import type {
  ExerciseCategory,
  ExerciseItem,
  LastExerciseRecord,
  MuscleGroup,
  WorkoutPlan,
} from '../types/api';

interface DraftPlanItem {
  localKey: string;
  exercise: {
    id: number;
    name: string;
    category: ExerciseCategory;
    muscleGroup: ExerciseItem['muscleGroup'];
    equipment: ExerciseItem['equipment'];
    metricType: ExerciseItem['metricType'];
    hasVideo: boolean;
  };
  targetSets: number;
  targetWeightKg: number | null;
  targetReps: number | null;
  targetDurationSec: number | null;
  targetDistanceM: number | null;
  notes: string;
  lastRecord: LastExerciseRecord | null;
}

const route = useRoute();
const router = useRouter();

const isNewMode = computed(
  () => route.name === 'training-plan-new' || route.params.id === 'new'
);
const planId = computed(() => (isNewMode.value ? null : Number(route.params.id)));

const loading = ref(true);
const saving = ref(false);
const errorMessage = ref<string | null>(null);
const saveNotice = ref<string | null>(null);

const planName = ref('');
const planDescription = ref('');
const activePhase = ref<ExerciseCategory>('warmup');

const phaseItems = reactive<Record<ExerciseCategory, DraftPlanItem[]>>({
  warmup: [],
  activation: [],
  strength: [],
  stretch: [],
});

const phaseSearch = reactive<Record<ExerciseCategory, string>>({
  warmup: '',
  activation: '',
  strength: '',
  stretch: '',
});

const phaseMuscleFilter = reactive<Record<ExerciseCategory, 'all' | MuscleGroup>>({
  warmup: 'all',
  activation: 'all',
  strength: 'all',
  stretch: 'all',
});

const exercises = ref<ExerciseItem[]>([]);
const exercisesLoading = ref(true);

let localSeq = 0;

function defaultSetsForCategory(category: ExerciseCategory): number {
  if (category === 'strength') return 3;
  if (category === 'activation') return 2;
  return 1;
}

function clearPhaseItems() {
  for (const cat of EXERCISE_CATEGORIES) {
    phaseItems[cat] = [];
  }
}

async function loadPageData() {
  loading.value = true;
  errorMessage.value = null;
  saveNotice.value = null;
  clearPhaseItems();

  try {
    const exPromise = apiRequest<ExerciseItem[]>('/api/exercises').then((list) => {
      exercises.value = list;
      exercisesLoading.value = false;
      return list;
    });

    if (isNewMode.value) {
      planName.value = '';
      planDescription.value = '';
      await exPromise;
    } else {
      const pid = planId.value;
      if (!pid || Number.isNaN(pid)) {
        errorMessage.value = '无效的训练计划 ID';
        loading.value = false;
        return;
      }
      const [plan] = await Promise.all([
        apiRequest<WorkoutPlan>(`/api/plans/${pid}`),
        exPromise,
      ]);
      planName.value = plan.name;
      planDescription.value = plan.description;
      for (const item of plan.items) {
        localSeq += 1;
        const cat = item.exercise.category;
        const fallback = defaultPlanTargets(item.exercise.metricType, item.lastRecord);
        phaseItems[cat].push({
          localKey: `item-${localSeq}`,
          exercise: {
            id: item.exercise.id,
            name: item.exercise.name,
            category: cat,
            muscleGroup: item.exercise.muscleGroup,
            equipment: item.exercise.equipment,
            metricType: item.exercise.metricType,
            hasVideo: item.exercise.hasVideo,
          },
          targetSets: item.targetSets,
          targetWeightKg: item.targetWeightKg ?? fallback.targetWeightKg,
          targetReps: item.targetReps ?? fallback.targetReps,
          targetDurationSec: item.targetDurationSec ?? fallback.targetDurationSec,
          targetDistanceM: item.targetDistanceM ?? fallback.targetDistanceM,
          notes: item.notes,
          lastRecord: item.lastRecord,
        });
      }
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练计划详情失败';
  } finally {
    loading.value = false;
    exercisesLoading.value = false;
  }
}

onMounted(loadPageData);
watch(
  () => route.fullPath,
  (newPath, oldPath) => {
    if (newPath !== oldPath && newPath.startsWith('/training/')) {
      loadPageData();
    }
  }
);

const totalItemCount = computed(() =>
  EXERCISE_CATEGORIES.reduce((sum, cat) => sum + phaseItems[cat].length, 0)
);

function exercisesInPhase(cat: ExerciseCategory): ExerciseItem[] {
  return exercises.value.filter((ex) => ex.category === cat);
}

function filteredPhaseExercises(cat: ExerciseCategory): ExerciseItem[] {
  const list = exercisesInPhase(cat);
  const muscle = phaseMuscleFilter[cat];
  const q = phaseSearch[cat].trim().toLowerCase();
  return list.filter((ex) => {
    if (muscle !== 'all' && ex.muscleGroup !== muscle) return false;
    if (!q) return true;
    return (
      ex.name.toLowerCase().includes(q) ||
      ex.equipment.toLowerCase().includes(q) ||
      MUSCLE_GROUP_LABELS[ex.muscleGroup].includes(q)
    );
  });
}

function addExerciseToPhase(cat: ExerciseCategory, ex: ExerciseItem) {
  localSeq += 1;
  const defaults = defaultPlanTargets(ex.metricType);
  phaseItems[cat].push({
    localKey: `item-${localSeq}`,
    exercise: {
      id: ex.id,
      name: ex.name,
      category: ex.category,
      muscleGroup: ex.muscleGroup,
      equipment: ex.equipment,
      metricType: ex.metricType,
      hasVideo: ex.hasVideo,
    },
    targetSets: defaultSetsForCategory(cat),
    targetWeightKg: defaults.targetWeightKg,
    targetReps: defaults.targetReps,
    targetDurationSec: defaults.targetDurationSec,
    targetDistanceM: defaults.targetDistanceM,
    notes: '',
    lastRecord: null,
  });
  saveNotice.value = null;
}

function toOptionalNum(val: number | string | null | undefined): number | null {
  if (val === null || val === undefined || val === '') return null;
  const n = Number(val);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

function removePhaseItem(cat: ExerciseCategory, idx: number) {
  phaseItems[cat].splice(idx, 1);
  saveNotice.value = null;
}

function movePhaseItem(cat: ExerciseCategory, idx: number, delta: -1 | 1) {
  const list = phaseItems[cat];
  const target = idx + delta;
  if (target < 0 || target >= list.length) return;
  const next = [...list];
  const [moved] = next.splice(idx, 1);
  next.splice(target, 0, moved);
  phaseItems[cat] = next;
  saveNotice.value = null;
}

function adjustItemSets(item: DraftPlanItem, delta: -1 | 1) {
  item.targetSets = Math.max(1, Math.min(30, item.targetSets + delta));
  saveNotice.value = null;
}

async function handleSavePlan(goBackAfter = false): Promise<WorkoutPlan | null> {
  const cleanName = planName.value.trim();
  if (!cleanName) {
    errorMessage.value = '请填写计划名称';
    return null;
  }

  saving.value = true;
  errorMessage.value = null;
  saveNotice.value = null;

  const orderedItems = EXERCISE_CATEGORIES.flatMap((cat) =>
    phaseItems[cat].map((item) => ({
      exerciseId: item.exercise.id,
      targetSets: item.targetSets,
      targetWeightKg: toOptionalNum(item.targetWeightKg),
      targetReps: toOptionalNum(item.targetReps),
      targetDurationSec: toOptionalNum(item.targetDurationSec),
      targetDistanceM: toOptionalNum(item.targetDistanceM),
      notes: item.notes,
    }))
  );

  const payload = {
    name: cleanName,
    description: planDescription.value.trim(),
    items: orderedItems,
  };

  try {
    let saved: WorkoutPlan;
    if (isNewMode.value || planId.value === null) {
      saved = await apiRequest<WorkoutPlan>('/api/plans', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      if (goBackAfter) {
        router.push('/training');
        return saved;
      }
      await router.replace(`/training/${saved.id}`);
    } else {
      saved = await apiRequest<WorkoutPlan>(`/api/plans/${planId.value}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      if (goBackAfter) {
        router.push('/training');
        return saved;
      }
    }
    saveNotice.value = '训练计划已保存';
    return saved;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存训练计划失败';
    return null;
  } finally {
    saving.value = false;
  }
}

async function handleDeletePlan() {
  if (planId.value === null) return;
  if (!window.confirm(`确认删除训练计划「${planName.value || '未命名计划'}」吗？`)) return;
  try {
    await apiRequest(`/api/plans/${planId.value}`, { method: 'DELETE' });
    router.push('/training');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除训练计划失败';
  }
}

async function handleStartThisPlan() {
  const saved = await handleSavePlan(false);
  if (!saved) return;
  router.push({ path: '/workout', query: { startPlanId: String(saved.id) } });
}
</script>

<template>
  <div class="space-y-5">
    <!-- Top Bar -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <RouterLink
        to="/training"
        class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
      >
        <ArrowLeft class="w-4 h-4" />
        返回训练计划
      </RouterLink>

      <div class="flex flex-wrap items-center gap-2">
        <button
          v-if="!isNewMode && planId !== null"
          type="button"
          @click="handleDeletePlan"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-rose-200 text-xs sm:text-sm font-medium text-rose-600 hover:bg-rose-50 transition"
        >
          <Trash2 class="w-4 h-4" />
          删除
        </button>

        <button
          type="button"
          :disabled="saving"
          @click="handleSavePlan(true)"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 transition"
        >
          保存并返回
        </button>

        <button
          type="button"
          :disabled="saving"
          @click="handleSavePlan(false)"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50 transition"
        >
          <Save class="w-4 h-4" />
          {{ saving ? '保存中...' : isNewMode ? '创建计划' : '保存修改' }}
        </button>

        <button
          v-if="totalItemCount > 0"
          type="button"
          :disabled="saving"
          @click="handleStartThisPlan"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 text-white text-xs sm:text-sm font-semibold hover:bg-slate-800 disabled:opacity-50 transition"
        >
          <Play class="w-3.5 h-3.5" />
          以此计划开练
        </button>
      </div>
    </div>

    <!-- Alerts -->
    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <div
      v-if="saveNotice"
      class="px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm flex items-center gap-2"
    >
      <Check class="w-4 h-4" />
      <span>{{ saveNotice }}</span>
    </div>

    <div
      v-if="loading"
      class="bg-white rounded-2xl border border-slate-200/80 p-10 text-center text-sm text-slate-400"
    >
      正在加载训练计划详情...
    </div>

    <template v-else>
      <!-- Plan Metadata Card -->
      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h1 class="text-lg sm:text-xl font-bold text-slate-900">
            {{ isNewMode ? '新建训练计划' : '训练计划详情' }}
          </h1>

          <div class="flex flex-wrap items-center gap-1.5">
            <span
              v-for="cat in EXERCISE_CATEGORIES"
              :key="cat"
              class="px-2.5 py-0.5 rounded-full text-[11px] font-medium"
              :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
            >
              {{ EXERCISE_CATEGORY_LABELS[cat] }} {{ phaseItems[cat].length }}
            </span>
            <span class="text-xs text-slate-400 ml-1">共 {{ totalItemCount }} 项</span>
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">
              计划名称 <span class="text-rose-500">*</span>
            </label>
            <input
              v-model="planName"
              type="text"
              placeholder="例如：推胸力量日 A、下肢训练"
              class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200/80 text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">计划说明 / 备注</label>
            <input
              v-model="planDescription"
              type="text"
              placeholder="例如：每周一/四执行，重点卧推渐进超负荷"
              class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200/80 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
            />
          </div>
        </div>
      </div>

      <!-- Phase Tabs Switcher + Active Phase Two-Column Workspace -->
      <div class="space-y-4">
        <div
          class="bg-white rounded-2xl border border-slate-200/80 p-1.5 grid grid-cols-4 gap-1.5"
          role="tablist"
          aria-label="训练阶段"
        >
          <button
            v-for="cat in EXERCISE_CATEGORIES"
            :key="cat"
            type="button"
            role="tab"
            :aria-selected="activePhase === cat"
            @click="activePhase = cat"
            class="px-3 py-2.5 rounded-xl text-xs sm:text-sm font-semibold transition flex items-center justify-center gap-1.5"
            :class="
              activePhase === cat
                ? 'bg-emerald-600 text-white shadow-2xs'
                : 'text-slate-600 hover:bg-slate-100/80'
            "
          >
            <span>{{ EXERCISE_CATEGORY_LABELS[cat] }}</span>
            <span
              class="px-1.5 py-0.5 rounded-md text-[11px] tabular-nums"
              :class="
                activePhase === cat
                  ? 'bg-white/20 text-white'
                  : 'bg-slate-100 text-slate-500'
              "
            >
              {{ phaseItems[cat].length }}
            </span>
          </button>
        </div>

        <section class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
          <!-- Active Phase Header -->
          <div
            class="px-4 sm:px-5 py-3 border-b border-slate-100 bg-slate-50/50 flex items-center justify-between gap-2"
          >
            <div class="flex items-center gap-2">
              <span
                class="px-2.5 py-0.5 rounded-lg text-xs font-bold"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[activePhase]"
              >
                {{ EXERCISE_CATEGORY_LABELS[activePhase] }}
              </span>
              <h2 class="font-semibold text-sm text-slate-900">
                {{ EXERCISE_CATEGORY_LABELS[activePhase] }}动作顺序（{{
                  phaseItems[activePhase].length
                }}
                项）
              </h2>
            </div>
            <span class="text-xs text-slate-400">
              动作库「{{ EXERCISE_CATEGORY_LABELS[activePhase] }}」共
              {{ exercisesInPhase(activePhase).length }} 项
            </span>
          </div>

          <!-- Two Columns: Left = Ordered Items in Phase, Right = Pre-filtered Exercise Picker -->
          <div
            class="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-slate-100"
          >
            <!-- Left: Ordered Plan Items for activePhase -->
            <div class="lg:col-span-7 flex flex-col">
              <div
                v-if="phaseItems[activePhase].length === 0"
                class="flex-1 p-8 flex items-center justify-center text-center text-xs text-slate-400 min-h-[14rem]"
              >
                暂未添加{{ EXERCISE_CATEGORY_LABELS[activePhase] }}动作，请从右侧动作库点击加入
              </div>

              <div v-else class="divide-y divide-slate-100">
                <div
                  v-for="(item, idx) in phaseItems[activePhase]"
                  :key="item.localKey"
                  class="px-4 py-3.5 space-y-2.5 hover:bg-slate-50/50 transition"
                >
                  <div class="flex items-start justify-between gap-2.5">
                    <div class="flex items-center gap-2.5 min-w-0 flex-1">
                      <span
                        class="w-6 h-6 rounded-lg bg-slate-100 text-xs font-bold text-slate-700 flex items-center justify-center shrink-0 tabular-nums"
                      >
                        {{ idx + 1 }}
                      </span>
                      <div class="min-w-0">
                        <div class="flex items-center gap-1.5">
                          <RouterLink
                            :to="`/exercises/${item.exercise.id}`"
                            class="font-semibold text-sm text-slate-900 hover:text-emerald-700 truncate inline-flex items-center gap-1"
                          >
                            <span class="truncate">{{ item.exercise.name }}</span>
                            <ExternalLink class="w-3 h-3 text-slate-300 shrink-0" />
                          </RouterLink>
                          <Film
                            v-if="item.exercise.hasVideo"
                            class="w-3.5 h-3.5 text-violet-500 shrink-0"
                          />
                        </div>
                        <div class="text-[11px] text-slate-400 flex flex-wrap gap-x-2">
                          <span>{{ MUSCLE_GROUP_LABELS[item.exercise.muscleGroup] }}</span>
                          <span>{{ item.exercise.equipment }}</span>
                          <span class="text-sky-700 font-medium">
                            {{ METRIC_TYPE_SHORT_LABELS[item.exercise.metricType] }}
                          </span>
                          <span
                            v-if="formatLastRecord(item.exercise.metricType, item.lastRecord)"
                            class="text-slate-500"
                          >
                            上次 {{ formatLastRecord(item.exercise.metricType, item.lastRecord) }}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div class="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        :disabled="idx === 0"
                        @click="movePhaseItem(activePhase, idx, -1)"
                        title="上移"
                        class="p-1.5 rounded-lg bg-white border border-slate-200 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                      >
                        <ArrowUp class="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        :disabled="idx === phaseItems[activePhase].length - 1"
                        @click="movePhaseItem(activePhase, idx, 1)"
                        title="下移"
                        class="p-1.5 rounded-lg bg-white border border-slate-200 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                      >
                        <ArrowDown class="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        @click="removePhaseItem(activePhase, idx)"
                        title="移除"
                        class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                      >
                        <Trash2 class="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  <!-- Metric-Matched Plan Target Inputs -->
                  <div class="pl-8 flex flex-wrap items-end gap-2.5">
                    <template
                      v-if="
                        item.exercise.metricType === 'weighted_reps' ||
                        item.exercise.metricType === 'bodyweight_reps'
                      "
                    >
                      <label class="block">
                        <span class="block text-[11px] text-slate-500 mb-0.5">
                          {{
                            item.exercise.metricType === 'weighted_reps'
                              ? '目标重量 (kg)'
                              : '附加负重 (kg)'
                          }}
                        </span>
                        <input
                          v-model.number="item.targetWeightKg"
                          type="number"
                          step="0.5"
                          min="0"
                          class="w-24 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                        />
                      </label>
                      <label class="block">
                        <span class="block text-[11px] text-slate-500 mb-0.5">目标次数</span>
                        <input
                          v-model.number="item.targetReps"
                          type="number"
                          step="1"
                          min="0"
                          class="w-20 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                        />
                      </label>
                    </template>

                    <template v-else-if="item.exercise.metricType === 'duration'">
                      <label class="block">
                        <span class="block text-[11px] text-slate-500 mb-0.5">目标时长 (秒)</span>
                        <input
                          v-model.number="item.targetDurationSec"
                          type="number"
                          step="5"
                          min="0"
                          class="w-24 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                        />
                      </label>
                    </template>

                    <template v-else>
                      <label class="block">
                        <span class="block text-[11px] text-slate-500 mb-0.5">目标距离 (米)</span>
                        <input
                          v-model.number="item.targetDistanceM"
                          type="number"
                          step="50"
                          min="0"
                          class="w-24 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                        />
                      </label>
                      <label class="block">
                        <span class="block text-[11px] text-slate-500 mb-0.5">目标时长 (秒)</span>
                        <input
                          v-model.number="item.targetDurationSec"
                          type="number"
                          step="5"
                          min="0"
                          class="w-24 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                        />
                      </label>
                    </template>

                    <div>
                      <span class="block text-[11px] text-slate-500 mb-0.5">组数</span>
                      <div
                        class="inline-flex items-center rounded-lg border border-slate-200 bg-white overflow-hidden"
                      >
                        <button
                          type="button"
                          @click="adjustItemSets(item, -1)"
                          class="px-2 py-1 text-slate-500 hover:bg-slate-100"
                        >
                          <Minus class="w-3 h-3" />
                        </button>
                        <span class="px-2 text-xs font-semibold text-slate-800 tabular-nums">
                          {{ item.targetSets }} 组
                        </span>
                        <button
                          type="button"
                          @click="adjustItemSets(item, 1)"
                          class="px-2 py-1 text-slate-500 hover:bg-slate-100"
                        >
                          <Plus class="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Right: Pre-filtered Exercise Picker for activePhase -->
            <div class="lg:col-span-5 bg-slate-50/35 flex flex-col">
              <div class="px-3.5 py-2.5 border-b border-slate-100 space-y-2">
                <div class="relative">
                  <Search
                    class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2"
                  />
                  <input
                    v-model="phaseSearch[activePhase]"
                    type="text"
                    :placeholder="`从动作库添加${EXERCISE_CATEGORY_LABELS[activePhase]}动作...`"
                    class="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-white border border-slate-200/80 text-xs focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>

                <!-- Muscle Group Filter Tags -->
                <div class="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    @click="phaseMuscleFilter[activePhase] = 'all'"
                    class="px-2 py-0.5 rounded-md text-[11px] font-medium transition"
                    :class="
                      phaseMuscleFilter[activePhase] === 'all'
                        ? 'bg-slate-900 text-white'
                        : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
                    "
                  >
                    全部部位
                  </button>
                  <button
                    v-for="group in MUSCLE_GROUPS"
                    :key="group"
                    type="button"
                    @click="phaseMuscleFilter[activePhase] = group"
                    class="px-2 py-0.5 rounded-md text-[11px] font-medium transition"
                    :class="
                      phaseMuscleFilter[activePhase] === group
                        ? 'bg-slate-900 text-white'
                        : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
                    "
                  >
                    {{ MUSCLE_GROUP_LABELS[group] }}
                  </button>
                </div>
              </div>

              <div class="max-h-96 overflow-y-auto divide-y divide-slate-100/80">
                <div v-if="exercisesLoading" class="py-8 text-center text-xs text-slate-400">
                  正在加载动作库...
                </div>
                <div
                  v-else-if="exercisesInPhase(activePhase).length === 0"
                  class="py-8 px-4 text-center text-xs text-slate-400 space-y-1.5"
                >
                  <div>动作库暂无「{{ EXERCISE_CATEGORY_LABELS[activePhase] }}」动作</div>
                  <RouterLink
                    to="/exercises"
                    class="inline-flex items-center gap-1 text-emerald-600 font-medium hover:underline"
                  >
                    前往动作库添加
                  </RouterLink>
                </div>
                <div
                  v-else-if="filteredPhaseExercises(activePhase).length === 0"
                  class="py-8 text-center text-xs text-slate-400"
                >
                  没有匹配的{{ EXERCISE_CATEGORY_LABELS[activePhase] }}动作
                </div>
                <button
                  v-else
                  v-for="ex in filteredPhaseExercises(activePhase)"
                  :key="ex.id"
                  type="button"
                  @click="addExerciseToPhase(activePhase, ex)"
                  class="w-full px-3.5 py-2.5 flex items-center justify-between text-left hover:bg-emerald-50/60 transition"
                >
                  <div class="min-w-0 pr-2">
                    <div class="text-xs sm:text-sm font-medium text-slate-900 truncate">
                      {{ ex.name }}
                    </div>
                    <div class="text-[11px] text-slate-400">
                      {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }} · {{ ex.equipment }} ·
                      {{ METRIC_TYPE_SHORT_LABELS[ex.metricType] }}
                    </div>
                  </div>
                  <span
                    class="inline-flex items-center gap-0.5 text-xs font-medium text-emerald-600 shrink-0"
                  >
                    <Plus class="w-3.5 h-3.5" />
                    加入
                  </span>
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>
