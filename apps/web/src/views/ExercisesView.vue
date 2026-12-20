<script setup lang="ts">
import {
  Award,
  ChevronRight,
  Dumbbell,
  Film,
  Plus,
  Search,
} from 'lucide-vue-next';
import { onMounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import ExerciseFormModal from '../components/ExerciseFormModal.vue';
import { apiRequest } from '../lib/api';
import {
  EQUIPMENT_OPTIONS,
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_BADGE_CLASSES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_SHORT_LABELS,
  MUSCLE_GROUPS,
  MUSCLE_GROUP_LABELS,
  formatPrSummary,
} from '../lib/fitness';
import type { EquipmentType, ExerciseCategory, ExerciseItem, MuscleGroup } from '../types/api';

const exercises = ref<ExerciseItem[]>([]);
const loading = ref(true);
const errorMessage = ref<string | null>(null);

const searchQuery = ref('');
const categoryFilter = ref<'all' | ExerciseCategory>('all');
const muscleFilter = ref<'all' | MuscleGroup>('all');
const equipmentFilter = ref<'all' | EquipmentType>('all');
const showCreateModal = ref(false);

let searchTimer: ReturnType<typeof setTimeout> | null = null;

async function fetchExercises() {
  loading.value = true;
  errorMessage.value = null;
  try {
    const params = new URLSearchParams();
    if (searchQuery.value.trim()) params.set('q', searchQuery.value.trim());
    if (categoryFilter.value !== 'all') params.set('category', categoryFilter.value);
    if (muscleFilter.value !== 'all') params.set('muscleGroup', muscleFilter.value);
    if (equipmentFilter.value !== 'all') params.set('equipment', equipmentFilter.value);
    const qs = params.toString();
    exercises.value = await apiRequest<ExerciseItem[]>(`/api/exercises${qs ? `?${qs}` : ''}`);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载动作库失败';
  } finally {
    loading.value = false;
  }
}

onMounted(fetchExercises);

watch([categoryFilter, muscleFilter, equipmentFilter], () => {
  fetchExercises();
});

watch(searchQuery, () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    fetchExercises();
  }, 220);
});

function handleCreated() {
  fetchExercises();
}
</script>

<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">动作库</h1>
        <p class="text-sm text-slate-500 mt-1">
          自定义动作档案、教学视频与 PR 追踪，点击任意动作查看详情。
        </p>
      </div>

      <button
        type="button"
        @click="showCreateModal = true"
        class="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition self-start"
      >
        <Plus class="w-4 h-4" />
        新增动作
      </button>
    </div>

    <!-- Top Search & Classification Filters -->
    <div class="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-4 space-y-3">
      <div class="flex flex-col sm:flex-row gap-2.5">
        <div class="relative flex-1">
          <Search class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索动作名称、器械或个人备注..."
            class="w-full pl-9 pr-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:outline-none focus:bg-white focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
          />
        </div>

        <select
          v-model="equipmentFilter"
          aria-label="按器械筛选"
          class="px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
        >
          <option value="all">全部器械</option>
          <option v-for="eq in EQUIPMENT_OPTIONS" :key="eq" :value="eq">
            {{ eq }}
          </option>
        </select>
      </div>

      <!-- Category Filter Pills -->
      <div class="flex gap-2 overflow-x-auto pb-0.5">
        <button
          type="button"
          @click="categoryFilter = 'all'"
          class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
          :class="
            categoryFilter === 'all'
              ? 'bg-emerald-600 text-white'
              : 'bg-slate-100/80 text-slate-600 hover:bg-slate-200/70'
          "
        >
          全部类别
        </button>
        <button
          v-for="cat in EXERCISE_CATEGORIES"
          :key="cat"
          type="button"
          @click="categoryFilter = cat"
          class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
          :class="
            categoryFilter === cat
              ? 'bg-emerald-600 text-white'
              : 'bg-slate-100/80 text-slate-600 hover:bg-slate-200/70'
          "
        >
          {{ EXERCISE_CATEGORY_LABELS[cat] }}
        </button>
      </div>

      <!-- Primary Muscle Filter Pills -->
      <div class="flex gap-2 overflow-x-auto pb-0.5">
        <button
          type="button"
          @click="muscleFilter = 'all'"
          class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
          :class="
            muscleFilter === 'all'
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100/80 text-slate-600 hover:bg-slate-200/70'
          "
        >
          全部肌群
        </button>
        <button
          v-for="group in MUSCLE_GROUPS"
          :key="group"
          type="button"
          @click="muscleFilter = group"
          class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
          :class="
            muscleFilter === group
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100/80 text-slate-600 hover:bg-slate-200/70'
          "
        >
          {{ MUSCLE_GROUP_LABELS[group] }}
        </button>
      </div>
    </div>

    <!-- Error Banner -->
    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <!-- Single-column List (1 Card Per Row) -->
    <div
      v-if="loading"
      class="bg-white rounded-2xl border border-slate-200/80 p-8 text-center text-sm text-slate-400"
    >
      正在加载动作库...
    </div>

    <div
      v-else-if="exercises.length === 0"
      class="bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center space-y-3"
    >
      <div
        class="w-11 h-11 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto"
      >
        <Dumbbell class="w-5 h-5" />
      </div>
      <div>
        <p class="text-sm font-medium text-slate-700">
          {{
            searchQuery || categoryFilter !== 'all' || muscleFilter !== 'all' || equipmentFilter !== 'all'
              ? '未找到匹配的动作'
              : '动作库还是空的'
          }}
        </p>
        <p class="text-xs text-slate-400 mt-1">
          {{
            searchQuery || categoryFilter !== 'all' || muscleFilter !== 'all' || equipmentFilter !== 'all'
              ? '试试更换搜索关键词或筛选分类'
              : '点击右上角「新增动作」，建立你的专属动作档案。'
          }}
        </p>
      </div>
      <button
        v-if="!searchQuery && categoryFilter === 'all' && muscleFilter === 'all' && equipmentFilter === 'all'"
        type="button"
        @click="showCreateModal = true"
        class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition"
      >
        <Plus class="w-4 h-4" />
        创建第一个动作
      </button>
    </div>

    <div v-else class="flex flex-col gap-3">
      <RouterLink
        v-for="ex in exercises"
        :key="ex.id"
        :to="`/exercises/${ex.id}`"
        class="group block w-full bg-white rounded-2xl border border-slate-200/80 px-4 py-4 hover:border-emerald-300 hover:shadow-xs transition-all"
      >
        <div class="flex items-center justify-between gap-3">
          <div class="min-w-0 space-y-1.5">
            <div class="flex items-center gap-2 flex-wrap">
              <h3
                class="font-semibold text-base text-slate-900 group-hover:text-emerald-700 transition-colors truncate"
              >
                {{ ex.name }}
              </h3>
              <span
                class="text-[11px] px-2 py-0.5 rounded-md font-medium"
                :class="EXERCISE_CATEGORY_BADGE_CLASSES[ex.category]"
              >
                {{ EXERCISE_CATEGORY_LABELS[ex.category] }}
              </span>
              <span
                class="text-[11px] px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium"
              >
                {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }}
              </span>
              <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                {{ ex.equipment }}
              </span>
              <span class="text-[11px] px-2 py-0.5 rounded-md bg-sky-50 text-sky-700">
                {{ METRIC_TYPE_SHORT_LABELS[ex.metricType] }}
              </span>
              <span
                v-if="ex.hasVideo"
                class="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md bg-violet-50 text-violet-700"
              >
                <Film class="w-3 h-3" />
                视频
              </span>
            </div>

            <div class="flex items-center gap-4 text-xs text-slate-500 flex-wrap">
              <span class="inline-flex items-center gap-1">
                <Award
                  class="w-3.5 h-3.5"
                  :class="ex.pr ? 'text-amber-500' : 'text-slate-300'"
                />
                <span :class="ex.pr ? 'font-medium text-amber-700' : 'text-slate-400'">
                  PR: {{ formatPrSummary(ex.metricType, ex.pr) }}
                </span>
              </span>
              <span v-if="ex.totalSessions > 0" class="text-slate-400">
                已练 {{ ex.totalSessions }} 次
              </span>
              <span v-if="ex.notes" class="text-slate-400 truncate max-w-md">
                备注：{{ ex.notes }}
              </span>
            </div>
          </div>

          <ChevronRight
            class="w-5 h-5 text-slate-300 group-hover:text-emerald-600 shrink-0 transition"
          />
        </div>
      </RouterLink>
    </div>

    <ExerciseFormModal
      :open="showCreateModal"
      @close="showCreateModal = false"
      @saved="handleCreated"
    />
  </div>
</template>
