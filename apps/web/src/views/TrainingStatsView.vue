<script setup lang="ts">
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  Flame,
  Trophy,
} from 'lucide-vue-next';
import { computed, onMounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import WeightTrendChart from '../components/WeightTrendChart.vue';
import { apiRequest } from '../lib/api';
import { deleteBodyWeight, listBodyWeights } from '../lib/diet';
import { formatDuration, formatTimerClock, getLocalTodayDate } from '../lib/fitness';
import type {
  BodyWeightHistory,
  BodyWeightItem,
  WeightRange,
  WorkoutSessionSummary,
} from '../types/api';

interface CalendarDayCell {
  dateStr: string;
  dayNum: number;
  inCurrentMonth: boolean;
  isToday: boolean;
  sessions: WorkoutSessionSummary[];
}

const todayStr = getLocalTodayDate();
const now = new Date();
const currentYear = ref(now.getFullYear());
const currentMonth = ref(now.getMonth() + 1); // 1..12
const selectedDate = ref(todayStr);

const loading = ref(true);
const errorMessage = ref<string | null>(null);
const monthSessions = ref<WorkoutSessionSummary[]>([]);

const weightRange = ref<WeightRange>('30d');
const weightHistory = ref<BodyWeightHistory | null>(null);
const loadingWeights = ref(false);

const monthKey = computed(
  () => `${currentYear.value}-${String(currentMonth.value).padStart(2, '0')}`
);

const monthLabel = computed(() => `${currentYear.value}年 ${currentMonth.value}月`);

async function fetchMonthSessions() {
  loading.value = true;
  errorMessage.value = null;
  try {
    monthSessions.value = await apiRequest<WorkoutSessionSummary[]>(
      `/api/workouts/sessions?month=${monthKey.value}`
    );
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载训练统计失败';
  } finally {
    loading.value = false;
  }
}

async function loadWeights() {
  loadingWeights.value = true;
  try {
    weightHistory.value = await listBodyWeights(weightRange.value);
  } catch {
    // keep training stats usable if weight query fails
  } finally {
    loadingWeights.value = false;
  }
}

async function handleDeleteWeight(item: BodyWeightItem) {
  try {
    await deleteBodyWeight(item.id);
    await loadWeights();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除体重记录失败';
  }
}

onMounted(() => {
  fetchMonthSessions();
  loadWeights();
});
watch(monthKey, fetchMonthSessions);
watch(weightRange, loadWeights);

function prevMonth() {
  if (currentMonth.value === 1) {
    currentYear.value -= 1;
    currentMonth.value = 12;
  } else {
    currentMonth.value -= 1;
  }
  selectedDate.value = `${monthKey.value}-01`;
}

function nextMonth() {
  if (currentMonth.value === 12) {
    currentYear.value += 1;
    currentMonth.value = 1;
  } else {
    currentMonth.value += 1;
  }
  selectedDate.value = `${monthKey.value}-01`;
}

function jumpToToday() {
  const d = new Date();
  currentYear.value = d.getFullYear();
  currentMonth.value = d.getMonth() + 1;
  selectedDate.value = getLocalTodayDate();
}

const sessionsByDate = computed(() => {
  const map = new Map<string, WorkoutSessionSummary[]>();
  for (const s of monthSessions.value) {
    const list = map.get(s.sessionDate) ?? [];
    list.push(s);
    map.set(s.sessionDate, list);
  }
  return map;
});

function toDateStr(y: number, m: number, d: number): string {
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

const calendarCells = computed<CalendarDayCell[]>(() => {
  const y = currentYear.value;
  const m = currentMonth.value;
  const firstDay = new Date(y, m - 1, 1);
  // Monday-first: Mon=0 .. Sun=6
  const startOffset = (firstDay.getDay() + 6) % 7;
  const daysInMonth = new Date(y, m, 0).getDate();
  const prevMonthDays = new Date(y, m - 1, 0).getDate();

  const cells: CalendarDayCell[] = [];

  // Leading days from previous month
  for (let i = startOffset - 1; i >= 0; i--) {
    const dayNum = prevMonthDays - i;
    const py = m === 1 ? y - 1 : y;
    const pm = m === 1 ? 12 : m - 1;
    const dateStr = toDateStr(py, pm, dayNum);
    cells.push({
      dateStr,
      dayNum,
      inCurrentMonth: false,
      isToday: dateStr === todayStr,
      sessions: [],
    });
  }

  // Current month days
  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = toDateStr(y, m, d);
    cells.push({
      dateStr,
      dayNum: d,
      inCurrentMonth: true,
      isToday: dateStr === todayStr,
      sessions: sessionsByDate.value.get(dateStr) ?? [],
    });
  }

  // Trailing days to complete last week row
  const remainder = cells.length % 7;
  if (remainder > 0) {
    const trailing = 7 - remainder;
    for (let d = 1; d <= trailing; d++) {
      const ny = m === 12 ? y + 1 : y;
      const nm = m === 12 ? 1 : m + 1;
      const dateStr = toDateStr(ny, nm, d);
      cells.push({
        dateStr,
        dayNum: d,
        inCurrentMonth: false,
        isToday: dateStr === todayStr,
        sessions: [],
      });
    }
  }

  return cells;
});

const monthStats = computed(() => {
  const completed = monthSessions.value.filter((s) => s.status === 'completed');
  const activeDays = new Set(completed.map((s) => s.sessionDate));
  let totalDurationSec = 0;
  let totalVolumeKg = 0;
  let totalCompletedSets = 0;

  for (const s of completed) {
    totalDurationSec += s.durationSec;
    totalVolumeKg += s.totalVolumeKg;
    totalCompletedSets += s.completedSets;
  }

  return {
    sessionCount: completed.length,
    dayCount: activeDays.size,
    totalDurationSec,
    totalVolumeKg: Math.round(totalVolumeKg * 10) / 10,
    totalCompletedSets,
  };
});

const selectedDaySessions = computed(
  () => sessionsByDate.value.get(selectedDate.value) ?? []
);

function selectCell(cell: CalendarDayCell) {
  if (!cell.inCurrentMonth) return;
  selectedDate.value = cell.dateStr;
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">训练统计</h1>
        <p class="text-sm text-slate-500 mt-1">
          按日历查看每月执行的训练计划与打卡记录，点击任意日期查看训练报告。
        </p>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <!-- Monthly Summary Bento -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>本月完成训练</span>
          <CalendarDays class="w-4 h-4 text-emerald-600" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1 tabular-nums">
          {{ monthStats.sessionCount }}
          <span class="text-xs font-normal text-slate-400">次</span>
        </div>
        <div class="text-[11px] text-slate-400 mt-0.5">打卡 {{ monthStats.dayCount }} 天</div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>累计训练时长</span>
          <Clock class="w-4 h-4 text-sky-600" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1 tabular-nums">
          {{ formatDuration(monthStats.totalDurationSec) }}
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>本月总容量</span>
          <Flame class="w-4 h-4 text-orange-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1 tabular-nums">
          {{ monthStats.totalVolumeKg.toLocaleString() }}
          <span class="text-xs font-normal text-slate-400">kg</span>
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>完成组数</span>
          <Trophy class="w-4 h-4 text-amber-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1 tabular-nums">
          {{ monthStats.totalCompletedSets }}
          <span class="text-xs font-normal text-slate-400">组</span>
        </div>
      </div>
    </div>

    <!-- Calendar Card -->
    <div class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden shadow-2xs">
      <!-- Calendar Controls -->
      <div
        class="px-4 sm:px-5 py-3.5 border-b border-slate-100 bg-slate-50/50 flex items-center justify-between gap-3"
      >
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="prevMonth"
            aria-label="上个月"
            class="p-1.5 rounded-lg bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-50 transition"
          >
            <ChevronLeft class="w-4 h-4" />
          </button>
          <h2 class="font-bold text-base sm:text-lg text-slate-900 min-w-[7rem] text-center">
            {{ monthLabel }}
          </h2>
          <button
            type="button"
            @click="nextMonth"
            aria-label="下个月"
            class="p-1.5 rounded-lg bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-50 transition"
          >
            <ChevronRight class="w-4 h-4" />
          </button>
        </div>

        <button
          type="button"
          @click="jumpToToday"
          class="px-3 py-1.5 rounded-xl bg-white border border-slate-200/80 text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          回到本月
        </button>
      </div>

      <!-- Weekday Headers -->
      <div class="grid grid-cols-7 border-b border-slate-100 bg-slate-50/30">
        <div
          v-for="wd in ['一', '二', '三', '四', '五', '六', '日']"
          :key="wd"
          class="py-2 text-center text-xs font-semibold text-slate-400"
        >
          {{ wd }}
        </div>
      </div>

      <!-- Calendar Days Grid -->
      <div v-if="loading" class="p-10 text-center text-xs text-slate-400">
        正在加载月度日历...
      </div>

      <div v-else class="grid grid-cols-7 divide-x divide-y divide-slate-100">
        <button
          v-for="cell in calendarCells"
          :key="cell.dateStr"
          type="button"
          :disabled="!cell.inCurrentMonth"
          @click="selectCell(cell)"
          class="min-h-[4.75rem] sm:min-h-[6.25rem] p-1.5 sm:p-2 text-left flex flex-col justify-between transition relative"
          :class="
            !cell.inCurrentMonth
              ? 'bg-slate-50/60 text-slate-300 cursor-default'
              : cell.dateStr === selectedDate
                ? 'bg-emerald-50/75 ring-2 ring-inset ring-emerald-500'
                : cell.sessions.length > 0
                  ? 'bg-emerald-50/25 hover:bg-emerald-50/50'
                  : 'bg-white hover:bg-slate-50/80'
          "
        >
          <div class="flex items-center justify-between gap-1">
            <span
              class="w-6 h-6 rounded-full flex items-center justify-center text-xs font-semibold tabular-nums"
              :class="
                cell.isToday && cell.inCurrentMonth
                  ? 'bg-emerald-600 text-white'
                  : cell.inCurrentMonth
                    ? 'text-slate-700'
                    : 'text-slate-300'
              "
            >
              {{ cell.dayNum }}
            </span>

            <span
              v-if="cell.sessions.some((s) => s.status === 'completed')"
              class="w-4 h-4 rounded-full bg-emerald-100 text-emerald-700 hidden sm:flex items-center justify-center"
            >
              <Check class="w-2.5 h-2.5" />
            </span>
          </div>

          <!-- Plan Badges inside Day Cell -->
          <div v-if="cell.inCurrentMonth && cell.sessions.length > 0" class="space-y-1 mt-1">
            <div
              v-for="sess in cell.sessions.slice(0, 2)"
              :key="sess.id"
              class="px-1.5 py-0.5 rounded-md text-[10px] sm:text-[11px] font-medium truncate"
              :class="
                sess.status === 'in_progress'
                  ? 'bg-sky-100 text-sky-800'
                  : 'bg-emerald-100 text-emerald-800'
              "
            >
              <span class="hidden sm:inline">{{ sess.title }}</span>
              <span class="sm:hidden">已练</span>
            </div>
            <div
              v-if="cell.sessions.length > 2"
              class="text-[10px] text-emerald-700 font-semibold px-1"
            >
              +{{ cell.sessions.length - 2 }} 场
            </div>
          </div>
        </button>
      </div>
    </div>

    <!-- Selected Day Details -->
    <div class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
      <div
        class="px-4 sm:px-5 py-3.5 border-b border-slate-100 bg-slate-50/50 flex items-center justify-between"
      >
        <h3 class="font-semibold text-sm text-slate-900">
          {{ selectedDate }} 训练记录
        </h3>
        <span class="text-xs text-slate-400">
          共 {{ selectedDaySessions.length }} 场
        </span>
      </div>

      <div
        v-if="selectedDaySessions.length === 0"
        class="p-8 text-center space-y-2.5"
      >
        <p class="text-xs sm:text-sm text-slate-400">{{ selectedDate }} 暂无训练打卡记录</p>
        <RouterLink
          to="/training"
          class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-emerald-50 text-emerald-700 text-xs font-medium hover:bg-emerald-100 transition"
        >
          前往训练计划开练 →
        </RouterLink>
      </div>

      <div v-else class="divide-y divide-slate-100">
        <div
          v-for="sess in selectedDaySessions"
          :key="sess.id"
          class="px-4 sm:px-5 py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
        >
          <div class="space-y-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span
                class="text-[11px] px-2 py-0.5 rounded-full font-semibold"
                :class="
                  sess.status === 'in_progress'
                    ? 'bg-sky-50 text-sky-700'
                    : 'bg-emerald-50 text-emerald-700'
                "
              >
                {{ sess.status === 'in_progress' ? '进行中' : '已完成' }}
              </span>
              <span class="font-bold text-sm sm:text-base text-slate-900 truncate">
                {{ sess.title }}
              </span>
            </div>

            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span class="inline-flex items-center gap-1 tabular-nums">
                <Clock class="w-3.5 h-3.5 text-emerald-600" />
                用时 {{ formatTimerClock(sess.durationSec) }}（{{ formatDuration(sess.durationSec) }}）
              </span>
              <span>完成动作 {{ sess.completedEntryCount }}/{{ sess.entryCount }}</span>
              <span>完成组数 {{ sess.completedSets }}/{{ sess.totalSets }}</span>
              <span>容量 {{ sess.totalVolumeKg.toLocaleString() }} kg</span>
            </div>
          </div>

          <RouterLink
            :to="`/workout?sessionId=${sess.id}`"
            class="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold transition shrink-0"
            :class="
              sess.status === 'in_progress'
                ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                : 'bg-slate-900 text-white hover:bg-slate-800'
            "
          >
            <span>{{ sess.status === 'in_progress' ? '回到训练中' : '查看训练报告' }}</span>
            <ExternalLink class="w-3.5 h-3.5" />
          </RouterLink>
        </div>
      </div>
    </div>

    <!-- Full Body Weight History Chart -->
    <WeightTrendChart
      :history="weightHistory"
      :active-range="weightRange"
      :loading="loadingWeights"
      @change-range="weightRange = $event"
      @delete-weight="handleDeleteWeight"
    />
  </div>
</template>
