<script setup lang="ts">
import {
  ArrowDown,
  ArrowUp,
  ClipboardList,
  ExternalLink,
  Film,
  Minus,
  Pencil,
  Play,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-vue-next';
import { computed, onMounted, ref } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import { apiRequest } from '../lib/api';
import {
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_SHORT_LABELS,
  MUSCLE_GROUP_LABELS,
  formatLastRecord,
} from '../lib/fitness';
import type { ExerciseCategory, ExerciseItem, WorkoutPlan } from '../types/api';

interface DraftPlanItem {
  localKey: string;
  exercise: ExerciseItem;
  targetSets: number;
  notes: string;
}

const router = useRouter();
const plans = ref<WorkoutPlan[]>([]);
const loading = ref(true);
const errorMessage = ref<string | null>(null);

// Modal state for Create / Edit Plan
const showPlanModal = ref(false);
const editingPlanId = ref<number | null>(null);
const planName = ref('');
const planDescription = ref('');
const draftItems = ref<DraftPlanItem[]>([]);
const savingPlan = ref(false);
const modalError = ref<string | null>(null);

// Exercise library inside modal
const exercises = ref<ExerciseItem[]>([]);
const exercisesLoaded = ref(false);
const exercisesLoading = ref(false);
const pickerSearch = ref('');
const pickerCategory = ref<'all' | ExerciseCategory>('all');

let localSeq = 0;

async function fetchPlans() {
  loading.value = true;
  errorMessage.value = null;
  try {
    plans.value = await apiRequest<WorkoutPlan[]>('/api/plans');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练计划失败';
  } finally {
    loading.value = false;
  }
}

async function ensureExercisesLoaded() {
  if (exercisesLoaded.value) return;
  exercisesLoading.value = true;
  try {
    exercises.value = await apiRequest<ExerciseItem[]>('/api/exercises');
    exercisesLoaded.value = true;
  } catch (err) {
    modalError.value = err instanceof Error ? err.message : '加载动作库失败';
  } finally {
    exercisesLoading.value = false;
  }
}

onMounted(fetchPlans);

function defaultSetsForCategory(category: ExerciseCategory): number {
  if (category === 'strength') return 3;
  if (category === 'activation') return 2;
  return 1;
}

function openCreateModal() {
  editingPlanId.value = null;
  planName.value = '';
  planDescription.value = '';
  draftItems.value = [];
  modalError.value = null;
  pickerSearch.value = '';
  pickerCategory.value = 'all';
  showPlanModal.value = true;
  ensureExercisesLoaded();
}

async function openEditModal(plan: WorkoutPlan) {
  editingPlanId.value = plan.id;
  planName.value = plan.name;
  planDescription.value = plan.description;
  modalError.value = null;
  pickerSearch.value = '';
  pickerCategory.value = 'all';
  showPlanModal.value = true;
  await ensureExercisesLoaded();

  const byId = new Map(exercises.value.map((ex) => [ex.id, ex]));
  draftItems.value = plan.items.map((item) => {
    const matched = byId.get(item.exerciseId);
    const ex: ExerciseItem = matched ?? {
      id: item.exercise.id,
      userId: 1,
      name: item.exercise.name,
      category: item.exercise.category,
      muscleGroup: item.exercise.muscleGroup,
      equipment: item.exercise.equipment,
      metricType: item.exercise.metricType,
      cues: [],
      commonMistakes: [],
      notes: '',
      videoUrl: item.exercise.videoUrl,
      hasVideo: item.exercise.hasVideo,
      isArchived: item.exercise.isArchived,
      pr: null,
      totalSessions: 0,
      lastUsedDate: null,
      createdAt: '',
      updatedAt: '',
    };
    localSeq += 1;
    return {
      localKey: `item-${localSeq}`,
      exercise: ex,
      targetSets: item.targetSets,
      notes: item.notes,
    };
  });
}

const filteredExercises = computed(() => {
  const q = pickerSearch.value.trim().toLowerCase();
  return exercises.value.filter((ex) => {
    if (pickerCategory.value !== 'all' && ex.category !== pickerCategory.value) {
      return false;
    }
    if (!q) return true;
    return (
      ex.name.toLowerCase().includes(q) ||
      ex.equipment.toLowerCase().includes(q) ||
      MUSCLE_GROUP_LABELS[ex.muscleGroup].includes(q) ||
      EXERCISE_CATEGORY_LABELS[ex.category].includes(q)
    );
  });
});

function addExerciseToDraft(ex: ExerciseItem) {
  localSeq += 1;
  draftItems.value.push({
    localKey: `item-${localSeq}`,
    exercise: ex,
    targetSets: defaultSetsForCategory(ex.category),
    notes: '',
  });
}

function removeDraftItem(idx: number) {
  draftItems.value.splice(idx, 1);
}

function moveDraftItem(idx: number, delta: -1 | 1) {
  const target = idx + delta;
  if (target < 0 || target >= draftItems.value.length) return;
  const list = [...draftItems.value];
  const [moved] = list.splice(idx, 1);
  list.splice(target, 0, moved);
  draftItems.value = list;
}

function sortDraftByPhase() {
  const orderMap: Record<ExerciseCategory, number> = {
    warmup: 0,
    activation: 1,
    strength: 2,
    stretch: 3,
  };
  draftItems.value = [...draftItems.value].sort(
    (a, b) => orderMap[a.exercise.category] - orderMap[b.exercise.category]
  );
}

function adjustDraftSets(item: DraftPlanItem, delta: -1 | 1) {
  const next = Math.max(1, Math.min(30, item.targetSets + delta));
  item.targetSets = next;
}

async function handleSavePlan() {
  const cleanName = planName.value.trim();
  if (!cleanName) {
    modalError.value = '请填写计划名称';
    return;
  }

  savingPlan.value = true;
  modalError.value = null;
  const payload = {
    name: cleanName,
    description: planDescription.value.trim(),
    items: draftItems.value.map((item) => ({
      exerciseId: item.exercise.id,
      targetSets: item.targetSets,
      notes: item.notes,
    })),
  };

  try {
    if (editingPlanId.value !== null) {
      await apiRequest<WorkoutPlan>(`/api/plans/${editingPlanId.value}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    } else {
      await apiRequest<WorkoutPlan>('/api/plans', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    }
    showPlanModal.value = false;
    await fetchPlans();
  } catch (err) {
    modalError.value = err instanceof Error ? err.message : '保存训练计划失败';
  } finally {
    savingPlan.value = false;
  }
}

async function handleMovePlan(idx: number, delta: -1 | 1) {
  const target = idx + delta;
  if (target < 0 || target >= plans.value.length) return;
  const reordered = [...plans.value];
  const [moved] = reordered.splice(idx, 1);
  reordered.splice(target, 0, moved);
  plans.value = reordered;

  try {
    plans.value = await apiRequest<WorkoutPlan[]>('/api/plans/reorder', {
      method: 'PATCH',
      body: JSON.stringify({ planIds: reordered.map((p) => p.id) }),
    });
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '调整计划顺序失败';
    await fetchPlans();
  }
}

async function handleDeletePlan(plan: WorkoutPlan) {
  if (!window.confirm(`确认删除训练计划「${plan.name}」吗？`)) return;
  try {
    await apiRequest(`/api/plans/${plan.id}`, { method: 'DELETE' });
    plans.value = plans.value.filter((p) => p.id !== plan.id);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除训练计划失败';
  }
}

function handleStartPlan(planId: number) {
  router.push({ path: '/', query: { startPlanId: String(planId) } });
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">训练计划</h1>
        <p class="text-sm text-slate-500 mt-1">
          以卡片方式管理你的训练计划与动作顺序，支持按热身、激活、力量、拉伸编排后一键开练。
        </p>
      </div>

      <div class="flex items-center gap-2 self-start">
        <RouterLink
          to="/exercises"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          管理动作库
        </RouterLink>
        <button
          type="button"
          @click="openCreateModal"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition"
        >
          <Plus class="w-4 h-4" />
          新建计划
        </button>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <div
      v-if="loading"
      class="bg-white rounded-2xl border border-slate-200/80 p-8 text-center text-sm text-slate-400"
    >
      正在加载训练计划...
    </div>

    <!-- Empty State -->
    <div
      v-else-if="plans.length === 0"
      class="bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center space-y-3"
    >
      <div
        class="w-11 h-11 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto"
      >
        <ClipboardList class="w-5 h-5" />
      </div>
      <div>
        <p class="text-sm font-medium text-slate-700">还没有训练计划卡片</p>
        <p class="text-xs text-slate-400 mt-1">
          创建你的分化训练计划（如推胸日、拉背日、下肢日），排列好动作与组数顺序。
        </p>
      </div>
      <button
        type="button"
        @click="openCreateModal"
        class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition"
      >
        <Plus class="w-4 h-4" />
        创建第一个训练计划
      </button>
    </div>

    <!-- Plan Cards Stack (with explicit order) -->
    <div v-else class="space-y-4">
      <div
        v-for="(plan, planIdx) in plans"
        :key="plan.id"
        class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden shadow-2xs"
      >
        <!-- Card Header -->
        <div
          class="px-4 sm:px-5 py-4 border-b border-slate-100 bg-slate-50/50 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
        >
          <div class="min-w-0 space-y-1">
            <div class="flex items-center gap-2 flex-wrap">
              <span
                class="inline-flex items-center justify-center px-2 py-0.5 rounded-lg bg-slate-900 text-white text-xs font-semibold tabular-nums"
              >
                #{{ planIdx + 1 }}
              </span>
              <h2 class="font-bold text-base sm:text-lg text-slate-900 truncate">
                {{ plan.name }}
              </h2>
              <span class="text-xs text-slate-400">共 {{ plan.itemCount }} 个动作</span>
            </div>
            <p v-if="plan.description" class="text-xs text-slate-500">
              {{ plan.description }}
            </p>
          </div>

          <div class="flex items-center gap-1.5 self-start sm:self-center">
            <button
              type="button"
              :disabled="planIdx === 0"
              @click="handleMovePlan(planIdx, -1)"
              title="上移计划"
              class="p-1.5 rounded-lg border border-slate-200/80 bg-white text-slate-500 hover:bg-slate-50 disabled:opacity-35 disabled:cursor-not-allowed transition"
            >
              <ArrowUp class="w-4 h-4" />
            </button>
            <button
              type="button"
              :disabled="planIdx === plans.length - 1"
              @click="handleMovePlan(planIdx, 1)"
              title="下移计划"
              class="p-1.5 rounded-lg border border-slate-200/80 bg-white text-slate-500 hover:bg-slate-50 disabled:opacity-35 disabled:cursor-not-allowed transition"
            >
              <ArrowDown class="w-4 h-4" />
            </button>
            <button
              type="button"
              @click="openEditModal(plan)"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
            >
              <Pencil class="w-3.5 h-3.5" />
              编辑
            </button>
            <button
              type="button"
              @click="handleDeletePlan(plan)"
              title="删除计划"
              class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- Category Summary Strip -->
        <div class="px-4 sm:px-5 pt-3 pb-2 flex flex-wrap items-center gap-2">
          <template v-for="cat in EXERCISE_CATEGORIES" :key="cat">
            <span
              v-if="plan.categoryCounts[cat] > 0"
              class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium"
              :class="EXERCISE_CATEGORY_BADGE_CLASSES[cat]"
            >
              {{ EXERCISE_CATEGORY_LABELS[cat] }} {{ plan.categoryCounts[cat] }}
            </span>
          </template>
          <span v-if="plan.itemCount === 0" class="text-xs text-slate-400">
            暂未添加动作，点击右上角「编辑」编排动作顺序
          </span>
        </div>

        <!-- Ordered Exercises List -->
        <div v-if="plan.items.length > 0" class="px-4 sm:px-5 pb-3 divide-y divide-slate-100">
          <div
            v-for="(item, idx) in plan.items"
            :key="item.id"
            class="py-2.5 flex items-center justify-between gap-3 text-sm"
          >
            <div class="flex items-center gap-2.5 min-w-0">
              <span
                class="w-5 h-5 rounded-md bg-slate-100 text-slate-600 text-[11px] font-semibold flex items-center justify-center shrink-0 tabular-nums"
              >
                {{ idx + 1 }}
              </span>
              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[item.exercise.category]"
              >
                {{ EXERCISE_CATEGORY_LABELS[item.exercise.category] }}
              </span>
              <RouterLink
                :to="`/exercises/${item.exercise.id}`"
                class="font-medium text-slate-900 hover:text-emerald-700 truncate inline-flex items-center gap-1"
              >
                <span class="truncate">{{ item.exercise.name }}</span>
                <ExternalLink class="w-3 h-3 text-slate-300 shrink-0" />
              </RouterLink>
              <Film
                v-if="item.exercise.hasVideo"
                class="w-3.5 h-3.5 text-violet-500 shrink-0"
              />
            </div>

            <div class="flex items-center gap-2 shrink-0 text-xs text-slate-500">
              <span
                v-if="formatLastRecord(item.exercise.metricType, item.lastRecord)"
                class="hidden sm:inline px-2 py-0.5 rounded-md bg-slate-100 text-slate-600"
              >
                上次 {{ formatLastRecord(item.exercise.metricType, item.lastRecord) }}
              </span>
              <span class="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium">
                {{ item.targetSets }} 组
              </span>
            </div>
          </div>
        </div>

        <!-- Card Footer -->
        <div
          class="px-4 sm:px-5 py-3 bg-slate-50/40 border-t border-slate-100 flex items-center justify-between gap-3"
        >
          <span class="text-xs text-slate-400">
            开练时将按 热身 → 激活 → 力量 → 拉伸 分阶段管理并自动填充上次重量
          </span>
          <button
            type="button"
            @click="handleStartPlan(plan.id)"
            class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition shrink-0"
          >
            <Play class="w-3.5 h-3.5" />
            开始此计划
          </button>
        </div>
      </div>
    </div>

    <!-- Create / Edit Plan Modal -->
    <div
      v-if="showPlanModal"
      class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div
        class="bg-white w-full sm:max-w-3xl rounded-t-2xl sm:rounded-2xl max-h-[90vh] flex flex-col shadow-xl"
      >
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h3 class="font-semibold text-base text-slate-900">
            {{ editingPlanId !== null ? '编辑训练计划' : '新建训练计划' }}
          </h3>
          <button
            type="button"
            @click="showPlanModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="p-5 overflow-y-auto space-y-5 flex-1">
          <div
            v-if="modalError"
            class="px-3.5 py-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs"
          >
            {{ modalError }}
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-medium text-slate-600 mb-1">
                计划名称 <span class="text-rose-500">*</span>
              </label>
              <input
                v-model="planName"
                type="text"
                placeholder="例如：推胸力量日 A、下肢训练"
                class="w-full px-3 py-2 rounded-xl border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
              />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-600 mb-1">计划备注（可选）</label>
              <input
                v-model="planDescription"
                type="text"
                placeholder="例如：每周一/四执行，重点卧推渐进超负荷"
                class="w-full px-3 py-2 rounded-xl border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
              />
            </div>
          </div>

          <!-- Selected Items with Ordering -->
          <div class="space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="text-xs font-semibold text-slate-700">
                已编排动作顺序（{{ draftItems.length }} 项）
              </div>
              <button
                v-if="draftItems.length > 1"
                type="button"
                @click="sortDraftByPhase"
                class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200/80 text-[11px] font-medium text-slate-700 transition"
              >
                <Sparkles class="w-3 h-3 text-emerald-600" />
                按 热身→激活→力量→拉伸 排序
              </button>
            </div>

            <div
              v-if="draftItems.length === 0"
              class="rounded-xl border border-dashed border-slate-200 p-4 text-center text-xs text-slate-400"
            >
              请从下方动作库点击添加动作到本计划中
            </div>

            <div v-else class="space-y-2">
              <div
                v-for="(item, idx) in draftItems"
                :key="item.localKey"
                class="flex flex-wrap sm:flex-nowrap items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200/70"
              >
                <div class="flex items-center gap-2 min-w-0 flex-1">
                  <span
                    class="w-5 h-5 rounded-md bg-white border border-slate-200 text-[11px] font-semibold text-slate-700 flex items-center justify-center shrink-0 tabular-nums"
                  >
                    {{ idx + 1 }}
                  </span>
                  <span
                    class="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                    :class="EXERCISE_CATEGORY_BADGE_CLASSES[item.exercise.category]"
                  >
                    {{ EXERCISE_CATEGORY_LABELS[item.exercise.category] }}
                  </span>
                  <span class="font-medium text-sm text-slate-900 truncate">
                    {{ item.exercise.name }}
                  </span>
                  <span class="text-[11px] text-slate-400 hidden sm:inline shrink-0">
                    {{ METRIC_TYPE_SHORT_LABELS[item.exercise.metricType] }}
                  </span>
                </div>

                <div class="flex items-center gap-2 shrink-0">
                  <div
                    class="inline-flex items-center rounded-lg border border-slate-200 bg-white overflow-hidden"
                  >
                    <button
                      type="button"
                      @click="adjustDraftSets(item, -1)"
                      class="px-2 py-1 text-slate-500 hover:bg-slate-100"
                    >
                      <Minus class="w-3 h-3" />
                    </button>
                    <span class="px-2 text-xs font-semibold text-slate-800 tabular-nums">
                      {{ item.targetSets }} 组
                    </span>
                    <button
                      type="button"
                      @click="adjustDraftSets(item, 1)"
                      class="px-2 py-1 text-slate-500 hover:bg-slate-100"
                    >
                      <Plus class="w-3 h-3" />
                    </button>
                  </div>

                  <button
                    type="button"
                    :disabled="idx === 0"
                    @click="moveDraftItem(idx, -1)"
                    class="p-1 rounded-lg bg-white border border-slate-200 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                  >
                    <ArrowUp class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    :disabled="idx === draftItems.length - 1"
                    @click="moveDraftItem(idx, 1)"
                    class="p-1 rounded-lg bg-white border border-slate-200 text-slate-500 hover:bg-slate-100 disabled:opacity-35"
                  >
                    <ArrowDown class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    @click="removeDraftItem(idx)"
                    class="p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                  >
                    <Trash2 class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- Exercise Library Picker -->
          <div class="space-y-2.5 pt-2 border-t border-slate-100">
            <div class="text-xs font-semibold text-slate-700">从动作库添加动作</div>

            <div class="flex flex-col sm:flex-row gap-2">
              <div class="relative flex-1">
                <Search
                  class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
                />
                <input
                  v-model="pickerSearch"
                  type="text"
                  placeholder="搜索动作名称、肌群或器械..."
                  class="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-50 border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                />
              </div>

              <div class="flex gap-1.5 overflow-x-auto pb-0.5">
                <button
                  type="button"
                  @click="pickerCategory = 'all'"
                  class="px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition"
                  :class="
                    pickerCategory === 'all'
                      ? 'bg-slate-900 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
                  "
                >
                  全部
                </button>
                <button
                  v-for="cat in EXERCISE_CATEGORIES"
                  :key="cat"
                  type="button"
                  @click="pickerCategory = cat"
                  class="px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition"
                  :class="
                    pickerCategory === cat
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
                  "
                >
                  {{ EXERCISE_CATEGORY_LABELS[cat] }}
                </button>
              </div>
            </div>

            <div
              class="max-h-56 overflow-y-auto rounded-xl border border-slate-200/80 divide-y divide-slate-100"
            >
              <div v-if="exercisesLoading" class="py-6 text-center text-xs text-slate-400">
                正在加载动作库...
              </div>
              <div
                v-else-if="exercises.length === 0"
                class="py-6 text-center text-xs text-slate-500 space-y-2"
              >
                <div>动作库暂无动作</div>
                <RouterLink
                  to="/exercises"
                  class="inline-flex items-center gap-1 text-emerald-600 font-medium hover:underline"
                >
                  前往动作库创建动作
                </RouterLink>
              </div>
              <div
                v-else-if="filteredExercises.length === 0"
                class="py-6 text-center text-xs text-slate-400"
              >
                没有匹配的动作
              </div>
              <button
                v-else
                v-for="ex in filteredExercises"
                :key="ex.id"
                type="button"
                @click="addExerciseToDraft(ex)"
                class="w-full px-3.5 py-2.5 flex items-center justify-between text-left hover:bg-emerald-50/50 transition"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <span
                    class="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                    :class="EXERCISE_CATEGORY_BADGE_CLASSES[ex.category]"
                  >
                    {{ EXERCISE_CATEGORY_LABELS[ex.category] }}
                  </span>
                  <div class="min-w-0">
                    <div class="text-sm font-medium text-slate-900 truncate">{{ ex.name }}</div>
                    <div class="text-[11px] text-slate-400">
                      {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }} · {{ ex.equipment }} ·
                      {{ METRIC_TYPE_SHORT_LABELS[ex.metricType] }}
                    </div>
                  </div>
                </div>
                <span
                  class="inline-flex items-center gap-1 text-xs font-medium text-emerald-600 shrink-0"
                >
                  <Plus class="w-3.5 h-3.5" />
                  加入
                </span>
              </button>
            </div>
          </div>
        </div>

        <div class="px-5 py-3.5 border-t border-slate-100 flex items-center justify-end gap-2">
          <button
            type="button"
            @click="showPlanModal = false"
            class="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-600 hover:bg-slate-50"
          >
            取消
          </button>
          <button
            type="button"
            :disabled="savingPlan"
            @click="handleSavePlan"
            class="px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
          >
            {{ savingPlan ? '保存中...' : '保存计划' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
