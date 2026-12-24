<script setup lang="ts">
import {
  Calendar,
  ChevronLeft,
  ChevronRight,
  Flame,
  Plus,
  Scale,
  SlidersHorizontal,
  Trash2,
} from 'lucide-vue-next';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import MacroPlanModal from '../components/MacroPlanModal.vue';
import WeightTrendChart from '../components/WeightTrendChart.vue';
import {
  deleteDietLog,
  getDietSummary,
  getTodayIsoDate,
  listBodyWeights,
  MEAL_TYPE_LABELS,
  MEAL_TYPES,
  shiftIsoDate,
  updateDietLog,
  upsertBodyWeight,
} from '../lib/diet';
import type {
  BodyWeightHistory,
  DietDailySummary,
  DietLogItem,
  MealType,
} from '../types/api';

const selectedDate = ref(getTodayIsoDate());
const summary = ref<DietDailySummary | null>(null);
const loading = ref(true);
const errorMessage = ref<string | null>(null);

// Weight tracking state (15-day compact chart on main view)
const weightHistory15d = ref<BodyWeightHistory | null>(null);
const loadingWeights = ref(false);
const weightInput = ref<string>('');
const weightDate = ref<string>(getTodayIsoDate());
const savingWeight = ref(false);
const weightNotice = ref<string | null>(null);

// Active meal tab (unified single box)
const activeMeal = ref<MealType>('breakfast');

// Macro plan modal
const showPlanModal = ref(false);

async function loadSummary() {
  loading.value = true;
  try {
    summary.value = await getDietSummary(selectedDate.value);
    if (!weightInput.value && summary.value.currentWeight) {
      weightInput.value = String(summary.value.currentWeight.weightKg);
    }
    errorMessage.value = null;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载饮食记录失败';
  } finally {
    loading.value = false;
  }
}

async function loadWeights() {
  loadingWeights.value = true;
  try {
    weightHistory15d.value = await listBodyWeights('15d');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载体重历史失败';
  } finally {
    loadingWeights.value = false;
  }
}

async function loadAll() {
  await Promise.all([loadSummary(), loadWeights()]);
}

onMounted(loadAll);
watch(selectedDate, loadSummary);

async function handleSaveWeight() {
  const val = Number(weightInput.value);
  if (!Number.isFinite(val) || val <= 10 || val > 500) {
    errorMessage.value = '请输入有效体重（10 ~ 500 kg）';
    return;
  }
  savingWeight.value = true;
  errorMessage.value = null;
  weightNotice.value = null;
  try {
    const saved = await upsertBodyWeight({
      weightKg: val,
      logDate: weightDate.value || getTodayIsoDate(),
    });
    weightInput.value = String(saved.weightKg);
    weightNotice.value = `已记录 ${saved.logDate} 体重：${saved.weightKg} kg`;
    await loadAll();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '记录体重失败';
  } finally {
    savingWeight.value = false;
  }
}

async function handleDeleteLog(log: DietLogItem) {
  try {
    await deleteDietLog(log.id);
    await loadSummary();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除失败';
  }
}

async function handleQuickScaleAmount(log: DietLogItem, factor: number) {
  const nextAmount = Math.max(0.1, Math.round(log.amount * factor * 10) / 10);
  try {
    await updateDietLog(log.id, { amount: nextAmount });
    await loadSummary();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '更新数量失败';
  }
}

const logsByMeal = computed(() => {
  const map: Record<MealType, DietLogItem[]> = {
    breakfast: [],
    lunch: [],
    dinner: [],
    snack: [],
  };
  for (const log of summary.value?.logs || []) {
    if (map[log.mealType]) {
      map[log.mealType].push(log);
    }
  }
  return map;
});

function mealCalories(meal: MealType): number {
  return Math.round(logsByMeal.value[meal].reduce((acc, item) => acc + item.calories, 0));
}

function pct(val: number, target: number): number {
  if (!target || target <= 0) return 0;
  return Math.min(100, Math.round((val / target) * 100));
}

const remainingCalories = computed(() => {
  if (!summary.value) return 0;
  return Math.round((summary.value.goals.caloriesTarget - summary.value.totals.calories) * 10) / 10;
});

const maxTrendCalories = computed(() => {
  const vals = (summary.value?.weeklyTrend || []).map((d) => d.calories);
  const target = summary.value?.goals.caloriesTarget || 2000;
  return Math.max(target, ...vals, 500);
});

const isToday = computed(() => selectedDate.value === getTodayIsoDate());
</script>

<template>
  <div class="space-y-6">
    <!-- Header & Date Navigation -->
    <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">饮食营养</h1>
        <p class="text-sm text-slate-500 mt-1">
          日常体重与饮食记录入口：按当前体重与定制营养方案自动核算每日热量与宏量目标。
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <div class="inline-flex items-center bg-white border border-slate-200/80 rounded-xl p-1">
          <button
            type="button"
            @click="selectedDate = shiftIsoDate(selectedDate, -1)"
            class="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
            title="前一天"
          >
            <ChevronLeft class="w-4 h-4" />
          </button>
          <div class="flex items-center gap-1.5 px-2">
            <Calendar class="w-3.5 h-3.5 text-slate-400" />
            <input
              v-model="selectedDate"
              type="date"
              class="text-xs sm:text-sm font-medium text-slate-700 bg-transparent focus:outline-none"
            />
          </div>
          <button
            type="button"
            @click="selectedDate = shiftIsoDate(selectedDate, 1)"
            class="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
            title="后一天"
          >
            <ChevronRight class="w-4 h-4" />
          </button>
          <button
            v-if="!isToday"
            type="button"
            @click="selectedDate = getTodayIsoDate()"
            class="ml-1 px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-medium hover:bg-emerald-100"
          >
            今天
          </button>
        </div>

        <button
          type="button"
          @click="showPlanModal = true"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <SlidersHorizontal class="w-3.5 h-3.5 text-slate-500" />
          <span>定制方案</span>
        </button>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <div v-if="loading && !summary" class="bg-white rounded-2xl border border-slate-200/80 p-10 text-center text-sm text-slate-400">
      加载中...
    </div>

    <template v-else-if="summary">
      <!-- Row 1: Current Weight + 15-day Weight Trend right beside it -->
      <section class="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <!-- Weight Card -->
        <div class="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 p-5 flex flex-col justify-between gap-4">
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
                <Scale class="w-4 h-4 text-emerald-600" />
                <span>当前体重</span>
              </div>
              <div v-if="summary.currentWeight" class="mt-2 flex items-baseline gap-2">
                <span class="text-3xl font-bold tracking-tight text-slate-900">
                  {{ summary.currentWeight.weightKg }}
                </span>
                <span class="text-sm font-medium text-slate-400">kg</span>
                <span
                  v-if="summary.currentWeight.deltaKg != null"
                  class="text-xs font-medium px-2 py-0.5 rounded-full"
                  :class="
                    summary.currentWeight.deltaKg < 0
                      ? 'bg-emerald-50 text-emerald-700'
                      : summary.currentWeight.deltaKg > 0
                        ? 'bg-amber-50 text-amber-700'
                        : 'bg-slate-100 text-slate-600'
                  "
                >
                  较上次 {{ summary.currentWeight.deltaKg > 0 ? '+' : '' }}{{ summary.currentWeight.deltaKg }} kg
                </span>
              </div>
              <div v-else class="mt-2 text-sm text-slate-500">
                尚未录入体重，请先在下方记录当前体重
              </div>
            </div>

            <span v-if="summary.currentWeight" class="text-[11px] text-slate-400 shrink-0">
              最近：{{ summary.currentWeight.logDate }}
            </span>
          </div>

          <form @submit.prevent="handleSaveWeight" class="space-y-2 pt-2 border-t border-slate-100">
            <div class="text-xs font-medium text-slate-600">录入新体重</div>
            <div class="flex flex-col sm:flex-row gap-2">
              <div class="relative flex-1">
                <input
                  v-model="weightInput"
                  type="number"
                  step="0.1"
                  min="10"
                  max="500"
                  placeholder="体重 (kg)"
                  class="w-full px-3 py-2 pr-9 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
                <span class="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-400">
                  kg
                </span>
              </div>
              <input
                v-model="weightDate"
                type="date"
                class="px-2.5 py-2 rounded-xl border border-slate-200/80 text-xs text-slate-600 bg-white"
              />
              <button
                type="submit"
                :disabled="savingWeight"
                class="px-3.5 py-2 rounded-xl bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-45 shrink-0"
              >
                {{ savingWeight ? '保存中...' : '录入' }}
              </button>
            </div>
            <p v-if="weightNotice" class="text-[11px] text-emerald-700">
              {{ weightNotice }}
            </p>
          </form>
        </div>

        <!-- 15-day Weight Trend right next to Current Weight -->
        <div class="lg:col-span-7 flex">
          <WeightTrendChart
            class="w-full"
            compact
            title="近 15 天体重变化"
            :history="weightHistory15d"
            active-range="15d"
            :loading="loadingWeights"
          />
        </div>
      </section>

      <!-- Row 2: Daily Intake / Plan Targets (Full Row) -->
      <section class="bg-white rounded-2xl border border-slate-200/80 p-5 flex flex-col justify-between gap-4">
        <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
          <div>
            <div class="flex flex-wrap items-center gap-2">
              <span class="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
                <Flame class="w-4 h-4 text-orange-500" />
                <span>今日摄入 / 方案总目标</span>
              </span>
              <button
                type="button"
                @click="showPlanModal = true"
                class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-medium hover:bg-emerald-100 transition"
              >
                {{ summary.goals.planName }}
                <template v-if="summary.goals.useWeightPlan">
                  · P {{ summary.goals.proteinPerKg }} / C {{ summary.goals.carbsPerKg }} / F {{ summary.goals.fatPerKg }} g/kg
                </template>
              </button>
            </div>

            <div class="mt-2 flex items-baseline gap-2">
              <span class="text-3xl font-bold tracking-tight text-slate-900">
                {{ Math.round(summary.totals.calories) }}
              </span>
              <span class="text-sm text-slate-400">
                / {{ Math.round(summary.goals.caloriesTarget) }} kcal
              </span>
            </div>
          </div>

          <div class="flex flex-col sm:items-end gap-1">
            <span
              class="inline-block text-xs font-medium px-2.5 py-1 rounded-full"
              :class="
                remainingCalories >= 0
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-rose-50 text-rose-700'
              "
            >
              {{
                remainingCalories >= 0
                  ? `还可摄入 ${Math.round(remainingCalories)} kcal`
                  : `超出 ${Math.round(Math.abs(remainingCalories))} kcal`
              }}
            </span>
            <span
              v-if="summary.goals.useWeightPlan && summary.goals.basedOnWeightKg"
              class="text-[11px] text-slate-400"
            >
              按 {{ summary.goals.basedOnWeightKg }} kg 自动核算
            </span>
            <span
              v-else-if="summary.goals.useWeightPlan && !summary.goals.basedOnWeightKg"
              class="text-[11px] text-amber-600"
            >
              录入体重后将按每 kg 方案自动计算目标
            </span>
          </div>
        </div>

        <!-- Total calorie progress bar -->
        <div class="space-y-1.5">
          <div class="h-2.5 rounded-full bg-slate-100 overflow-hidden">
            <div
              class="h-full rounded-full transition-all duration-300"
              :class="
                summary.totals.calories > summary.goals.caloriesTarget
                  ? 'bg-rose-500'
                  : 'bg-emerald-500'
              "
              :style="{ width: `${pct(summary.totals.calories, summary.goals.caloriesTarget)}%` }"
            ></div>
          </div>
          <div class="flex items-center justify-between text-[11px] text-slate-400">
            <span>热量进度 {{ pct(summary.totals.calories, summary.goals.caloriesTarget) }}%</span>
            <span>
              膳食纤维 {{ summary.totals.fiberG }}g · 钠 {{ Math.round(summary.totals.sodiumMg) }}mg
            </span>
          </div>
        </div>

        <!-- 3 Macro eaten / target blocks -->
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div class="rounded-xl bg-slate-50/80 border border-slate-200/70 p-3 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-medium text-slate-600">蛋白质</span>
              <span class="text-[11px] text-slate-400">
                {{ pct(summary.totals.proteinG, summary.goals.proteinGTarget) }}%
              </span>
            </div>
            <div class="flex items-baseline gap-1">
              <span class="text-lg font-bold text-emerald-700">{{ summary.totals.proteinG }}</span>
              <span class="text-xs text-slate-400">/ {{ summary.goals.proteinGTarget }} g</span>
            </div>
            <div class="h-1.5 rounded-full bg-emerald-100 overflow-hidden">
              <div
                class="h-full rounded-full bg-emerald-500 transition-all"
                :style="{ width: `${pct(summary.totals.proteinG, summary.goals.proteinGTarget)}%` }"
              ></div>
            </div>
          </div>

          <div class="rounded-xl bg-slate-50/80 border border-slate-200/70 p-3 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-medium text-slate-600">碳水化合物</span>
              <span class="text-[11px] text-slate-400">
                {{ pct(summary.totals.carbsG, summary.goals.carbsGTarget) }}%
              </span>
            </div>
            <div class="flex items-baseline gap-1">
              <span class="text-lg font-bold text-amber-600">{{ summary.totals.carbsG }}</span>
              <span class="text-xs text-slate-400">/ {{ summary.goals.carbsGTarget }} g</span>
            </div>
            <div class="h-1.5 rounded-full bg-amber-100 overflow-hidden">
              <div
                class="h-full rounded-full bg-amber-500 transition-all"
                :style="{ width: `${pct(summary.totals.carbsG, summary.goals.carbsGTarget)}%` }"
              ></div>
            </div>
          </div>

          <div class="rounded-xl bg-slate-50/80 border border-slate-200/70 p-3 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-medium text-slate-600">脂肪</span>
              <span class="text-[11px] text-slate-400">
                {{ pct(summary.totals.fatG, summary.goals.fatGTarget) }}%
              </span>
            </div>
            <div class="flex items-baseline gap-1">
              <span class="text-lg font-bold text-rose-600">{{ summary.totals.fatG }}</span>
              <span class="text-xs text-slate-400">/ {{ summary.goals.fatGTarget }} g</span>
            </div>
            <div class="h-1.5 rounded-full bg-rose-100 overflow-hidden">
              <div
                class="h-full rounded-full bg-rose-500 transition-all"
                :style="{ width: `${pct(summary.totals.fatG, summary.goals.fatGTarget)}%` }"
              ></div>
            </div>
          </div>
        </div>
      </section>

      <!-- Row 3: Unified Meal Display (Full Row, meal tabs top-left, 记录饮食 top-right) -->
      <section class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden flex flex-col">
        <div class="px-4 py-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-slate-50/50">
          <div class="flex items-center gap-3">
            <div class="inline-flex items-center bg-slate-200/60 p-0.5 rounded-xl">
              <button
                v-for="meal in MEAL_TYPES"
                :key="meal"
                type="button"
                @click="activeMeal = meal"
                class="px-3 py-1.5 rounded-lg text-xs font-medium transition"
                :class="
                  activeMeal === meal
                    ? 'bg-white text-emerald-700 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                "
              >
                {{ MEAL_TYPE_LABELS[meal] }}
              </button>
            </div>
            <span class="text-xs font-semibold text-slate-500">
              {{ mealCalories(activeMeal) }} kcal
            </span>
          </div>

          <RouterLink
            :to="{ path: '/diet/log', query: { date: selectedDate, meal: activeMeal } }"
            class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 transition"
          >
            <Plus class="w-3.5 h-3.5" />
            <span>记录饮食</span>
          </RouterLink>
        </div>

        <div
          v-if="logsByMeal[activeMeal].length === 0"
          class="p-8 text-center text-xs text-slate-400"
        >
          暂无{{ MEAL_TYPE_LABELS[activeMeal] }}记录
        </div>

        <div v-else class="divide-y divide-slate-100">
          <div
            v-for="log in logsByMeal[activeMeal]"
            :key="log.id"
            class="px-4 py-3 flex items-center justify-between gap-2 hover:bg-slate-50/60 transition"
          >
            <div class="min-w-0">
              <div class="text-sm font-medium text-slate-800 truncate">
                {{ log.foodName }}
                <span class="text-xs font-normal text-slate-400 ml-1">
                  {{ log.amount }}{{ log.unit }}
                </span>
              </div>
              <div class="text-[11px] text-slate-400 mt-0.5">
                蛋白 {{ log.proteinG }}g · 碳水 {{ log.carbsG }}g · 脂肪 {{ log.fatG }}g
              </div>
            </div>

            <div class="flex items-center gap-2 shrink-0">
              <div v-if="log.foodId" class="hidden sm:flex items-center gap-1">
                <button
                  type="button"
                  @click="handleQuickScaleAmount(log, 0.5)"
                  class="px-1.5 py-0.5 rounded bg-slate-100 text-[10px] text-slate-600 hover:bg-slate-200"
                  title="减半"
                >
                  ×0.5
                </button>
                <button
                  type="button"
                  @click="handleQuickScaleAmount(log, 2)"
                  class="px-1.5 py-0.5 rounded bg-slate-100 text-[10px] text-slate-600 hover:bg-slate-200"
                  title="翻倍"
                >
                  ×2
                </button>
              </div>
              <span class="text-xs font-semibold text-slate-800">
                {{ Math.round(log.calories) }} kcal
              </span>
              <button
                type="button"
                @click="handleDeleteLog(log)"
                class="p-1 rounded-lg text-slate-300 hover:text-rose-600 hover:bg-rose-50 transition"
                title="删除"
              >
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Weekly Calorie Trend -->
      <section class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-4">
        <div class="flex items-center justify-between">
          <div>
            <h2 class="font-semibold text-sm text-slate-900">近 7 天热量趋势</h2>
            <p class="text-xs text-slate-400 mt-0.5">
              每日总热量对比目标（{{ Math.round(summary.goals.caloriesTarget) }} kcal）
            </p>
          </div>
        </div>

        <div class="grid grid-cols-7 gap-2 items-end h-36 pt-4">
          <button
            v-for="day in summary.weeklyTrend"
            :key="day.date"
            type="button"
            @click="selectedDate = day.date"
            class="flex flex-col items-center gap-1.5 h-full justify-end group"
          >
            <span class="text-[10px] text-slate-500 font-medium">
              {{ day.calories > 0 ? Math.round(day.calories) : '—' }}
            </span>
            <div class="w-full max-w-[36px] flex-1 bg-slate-100 rounded-t-lg flex items-end overflow-hidden">
              <div
                class="w-full rounded-t-lg transition-all"
                :class="
                  day.date === selectedDate
                    ? 'bg-emerald-600'
                    : day.calories > summary.goals.caloriesTarget
                      ? 'bg-rose-400 group-hover:bg-rose-500'
                      : 'bg-emerald-300 group-hover:bg-emerald-400'
                "
                :style="{
                  height: `${Math.min(100, Math.round((day.calories / maxTrendCalories) * 100))}%`,
                }"
              ></div>
            </div>
            <span
              class="text-[11px]"
              :class="day.date === selectedDate ? 'font-bold text-emerald-700' : 'text-slate-400'"
            >
              {{ day.date.slice(5) }}
            </span>
          </button>
        </div>
      </section>
    </template>

    <!-- Macro Plan Modal -->
    <MacroPlanModal
      :open="showPlanModal"
      :goals="summary?.goals ?? null"
      :current-weight-kg="summary?.currentWeight?.weightKg ?? null"
      @close="showPlanModal = false"
      @saved="loadSummary"
    />
  </div>
</template>
