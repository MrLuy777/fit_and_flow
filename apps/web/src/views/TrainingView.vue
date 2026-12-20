<script setup lang="ts">
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  ExternalLink,
  Film,
  Pencil,
  Play,
  Plus,
  Trash2,
} from 'lucide-vue-next';
import { onMounted, reactive, ref } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import { apiRequest } from '../lib/api';
import {
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  formatLastRecord,
  formatPlanItemSummary,
} from '../lib/fitness';
import type { WorkoutPlan, WorkoutSession } from '../types/api';

const router = useRouter();
const plans = ref<WorkoutPlan[]>([]);
const activeSession = ref<WorkoutSession | null>(null);
const loading = ref(true);
const errorMessage = ref<string | null>(null);
const expandedPlanIds = reactive<Record<number, boolean>>({});

function togglePlanExpanded(planId: number) {
  expandedPlanIds[planId] = !expandedPlanIds[planId];
}

async function fetchPlans() {
  loading.value = true;
  errorMessage.value = null;
  try {
    const [planList, active] = await Promise.all([
      apiRequest<WorkoutPlan[]>('/api/plans'),
      apiRequest<WorkoutSession | null>('/api/workouts/active'),
    ]);
    plans.value = planList;
    activeSession.value = active;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练计划失败';
  } finally {
    loading.value = false;
  }
}

onMounted(fetchPlans);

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
  if (activeSession.value) {
    if (
      activeSession.value.planId !== planId &&
      !window.confirm(
        `当前已有进行中的训练「${activeSession.value.title}」，点击确定先回到当前训练。`
      )
    ) {
      return;
    }
    router.push('/workout');
    return;
  }
  router.push({ path: '/workout', query: { startPlanId: String(planId) } });
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">训练计划</h1>
        <p class="text-sm text-slate-500 mt-1">
          以卡片方式管理你的训练计划与动作顺序，点击「编辑」进入详情页编排动作。
        </p>
      </div>

      <div class="flex items-center gap-2 self-start">
        <RouterLink
          to="/exercises"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          管理动作库
        </RouterLink>
        <RouterLink
          to="/training/new"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition"
        >
          <Plus class="w-4 h-4" />
          新建计划
        </RouterLink>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <!-- Active Workout Resume Banner -->
    <RouterLink
      v-if="activeSession"
      to="/workout"
      class="block rounded-2xl bg-emerald-600 text-white px-4 sm:px-5 py-3.5 shadow-xs hover:bg-emerald-700 transition"
    >
      <div class="flex items-center justify-between gap-3">
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="w-2.5 h-2.5 rounded-full bg-white animate-pulse shrink-0"></span>
          <div class="min-w-0">
            <div class="text-xs text-emerald-100 font-medium">当前有正在进行的训练</div>
            <div class="font-bold text-sm sm:text-base truncate">{{ activeSession.title }}</div>
          </div>
        </div>
        <span class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-white/15 text-xs sm:text-sm font-semibold shrink-0">
          <Play class="w-3.5 h-3.5" />
          回到训练中
        </span>
      </div>
    </RouterLink>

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
      <RouterLink
        to="/training/new"
        class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition"
      >
        <Plus class="w-4 h-4" />
        创建第一个训练计划
      </RouterLink>
    </div>

    <!-- Plan Cards Stack (with explicit order) -->
    <div v-else class="space-y-4">
      <div
        v-for="(plan, planIdx) in plans"
        :key="plan.id"
        class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden shadow-2xs"
      >
        <!-- Card Header (click to expand/collapse) -->
        <div
          @click="togglePlanExpanded(plan.id)"
          role="button"
          tabindex="0"
          @keydown.enter.self="togglePlanExpanded(plan.id)"
          @keydown.space.self.prevent="togglePlanExpanded(plan.id)"
          class="px-4 sm:px-5 py-4 bg-slate-50/50 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 cursor-pointer select-none hover:bg-slate-100/50 transition"
          :class="expandedPlanIds[plan.id] ? 'border-b border-slate-100' : ''"
        >
          <div class="min-w-0 space-y-1.5 flex-1">
            <div class="flex items-center gap-2 flex-wrap">
              <span
                class="inline-flex items-center justify-center px-2 py-0.5 rounded-lg bg-slate-900 text-white text-xs font-semibold tabular-nums"
              >
                #{{ planIdx + 1 }}
              </span>
              <h2
                class="font-bold text-base sm:text-lg text-slate-900 truncate inline-flex items-center gap-1.5"
              >
                <span>{{ plan.name }}</span>
                <ChevronUp
                  v-if="expandedPlanIds[plan.id]"
                  class="w-4 h-4 text-emerald-600 shrink-0"
                />
                <ChevronDown
                  v-else
                  class="w-4 h-4 text-slate-400 shrink-0"
                />
              </h2>
              <span class="text-xs text-slate-400">共 {{ plan.itemCount }} 个动作</span>
            </div>
            <p v-if="plan.description" class="text-xs text-slate-500">
              {{ plan.description }}
            </p>
            <div class="flex flex-wrap items-center gap-1.5 pt-0.5">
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
                暂未添加动作，点击「编辑」前往详情页编排动作
              </span>
            </div>
          </div>

          <div
            class="flex items-center gap-1.5 self-start sm:self-center shrink-0"
            @click.stop
          >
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
            <RouterLink
              :to="`/training/${plan.id}`"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
            >
              <Pencil class="w-3.5 h-3.5" />
              编辑
            </RouterLink>
            <button
              type="button"
              @click="handleDeletePlan(plan)"
              title="删除计划"
              class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
            >
              <Trash2 class="w-4 h-4" />
            </button>
            <button
              type="button"
              @click="handleStartPlan(plan.id)"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 transition"
            >
              <Play class="w-3.5 h-3.5" />
              开始
            </button>
          </div>
        </div>

        <!-- Expandable Ordered Exercises List (collapsed by default) -->
        <div
          v-if="expandedPlanIds[plan.id]"
          class="bg-white"
        >
          <div
            v-if="plan.items.length === 0"
            class="px-4 sm:px-5 py-5 text-center text-xs text-slate-400"
          >
            暂无动作，点击右上角「编辑」添加动作并设置目标参数
          </div>
          <div v-else class="px-4 sm:px-5 divide-y divide-slate-100">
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
                  {{ formatPlanItemSummary(item.exercise.metricType, item) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
