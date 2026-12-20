<script setup lang="ts">
import { Check, Flame, Plus, Sparkles, Trash2, Trophy, X } from 'lucide-vue-next';
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';
import {
  MUSCLE_GROUP_LABELS,
  useFitnessStore,
  WORKOUT_TEMPLATES,
} from '../stores/fitness';

const {
  state,
  exerciseMap,
  isSetPr,
  addExerciseToWorkout,
  applyTemplate,
  addSet,
  removeSet,
} = useFitnessStore();

const showPickerModal = ref(false);

const stats = computed(() => {
  let completedSets = 0;
  let totalSets = 0;
  let totalVolume = 0;
  let newPrCount = 0;

  for (const log of state.workoutLogs) {
    const ex = exerciseMap.value.get(log.exerciseId);
    let logHasPr = false;
    for (const s of log.sets) {
      totalSets += 1;
      if (s.completed) {
        completedSets += 1;
        totalVolume += s.weight * s.reps;
        if (isSetPr(ex, s.weight, s.reps)) {
          logHasPr = true;
        }
      }
    }
    if (logHasPr) newPrCount += 1;
  }

  return { completedSets, totalSets, totalVolume, newPrCount };
});
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <div class="flex items-center gap-2">
          <h1 class="text-2xl font-bold tracking-tight text-slate-900">训练计划</h1>
          <span
            class="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200/80 font-medium"
          >
            交互原型
          </span>
        </div>
        <p class="text-sm text-slate-500 mt-1">
          套用训练模板或自由编排今日动作，记录组数、重量与 PR 突破。
        </p>
      </div>

      <RouterLink
        to="/exercises"
        class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition self-start"
      >
        去动作库挑选
      </RouterLink>
    </div>

    <!-- Templates -->
    <div class="space-y-2">
      <div class="flex items-center gap-1.5 text-xs font-medium text-slate-500">
        <Sparkles class="w-3.5 h-3.5 text-emerald-600" />
        <span>快速套用训练模板</span>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <button
          v-for="tpl in WORKOUT_TEMPLATES"
          :key="tpl.id"
          type="button"
          @click="applyTemplate(tpl)"
          class="text-left bg-white rounded-2xl border border-slate-200/80 p-3.5 hover:border-emerald-400 hover:bg-emerald-50/30 transition"
        >
          <div class="font-semibold text-sm text-slate-900">{{ tpl.name }}</div>
          <div class="text-xs text-slate-500 mt-0.5 truncate">{{ tpl.description }}</div>
        </button>
      </div>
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
          <span>训练容量</span>
          <Flame class="w-4 h-4 text-orange-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-slate-900 mt-1">
          {{ stats.totalVolume.toLocaleString() }}
          <span class="text-xs font-normal text-slate-400">kg</span>
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-4">
        <div class="flex items-center justify-between text-xs text-slate-400">
          <span>今日新 PR</span>
          <Trophy class="w-4 h-4 text-amber-500" />
        </div>
        <div class="text-xl sm:text-2xl font-bold text-amber-600 mt-1">
          {{ stats.newPrCount }}
          <span class="text-xs font-normal text-slate-400">项</span>
        </div>
      </div>
    </div>

    <!-- Workout Exercise Cards -->
    <div class="space-y-4">
      <div
        v-if="state.workoutLogs.length === 0"
        class="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center space-y-3"
      >
        <p class="text-sm text-slate-500">今日还没有添加训练动作</p>
        <button
          type="button"
          @click="showPickerModal = true"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700"
        >
          <Plus class="w-4 h-4" />
          从动作库添加
        </button>
      </div>

      <template v-else>
        <div
          v-for="log in state.workoutLogs"
          :key="log.id"
          class="bg-white rounded-2xl border border-slate-200/80 overflow-hidden"
        >
          <template v-if="exerciseMap.get(log.exerciseId)">
            <div
              class="px-4 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-slate-50/50"
            >
              <div class="flex items-center gap-2 min-w-0">
                <span
                  class="px-2 py-0.5 rounded-md text-[11px] font-medium bg-emerald-50 text-emerald-700"
                >
                  {{ MUSCLE_GROUP_LABELS[exerciseMap.get(log.exerciseId)!.muscleGroup] }}
                </span>
                <h2 class="font-semibold text-sm sm:text-base text-slate-900 truncate">
                  {{ exerciseMap.get(log.exerciseId)!.name }}
                </h2>
              </div>

              <span
                v-if="exerciseMap.get(log.exerciseId)!.prWeight > 0"
                class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200/70 text-xs font-medium"
              >
                <Trophy class="w-3 h-3" />
                PR: {{ exerciseMap.get(log.exerciseId)!.prWeight }}kg ×
                {{ exerciseMap.get(log.exerciseId)!.prReps }}
              </span>
            </div>

            <div class="p-3 sm:p-4 space-y-2">
              <div class="grid grid-cols-12 gap-2 text-[11px] font-medium text-slate-400 px-2">
                <div class="col-span-2">组数</div>
                <div class="col-span-4">重量 (kg)</div>
                <div class="col-span-3">次数</div>
                <div class="col-span-3 text-right">操作</div>
              </div>

              <div
                v-for="(s, idx) in log.sets"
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
                    v-if="isSetPr(exerciseMap.get(log.exerciseId), s.weight, s.reps)"
                    class="hidden sm:inline-flex items-center px-1.5 py-0.5 rounded bg-amber-100 text-amber-700 text-[10px] font-bold"
                  >
                    PR!
                  </span>
                </div>

                <div class="col-span-4">
                  <input
                    v-model.number="s.weight"
                    type="number"
                    step="2.5"
                    min="0"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>

                <div class="col-span-3">
                  <input
                    v-model.number="s.reps"
                    type="number"
                    min="1"
                    class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200/80 bg-white text-sm font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
                  />
                </div>

                <div class="col-span-3 flex items-center justify-end gap-1.5">
                  <span
                    v-if="isSetPr(exerciseMap.get(log.exerciseId), s.weight, s.reps)"
                    class="sm:hidden inline-flex items-center px-1 py-0.5 rounded bg-amber-100 text-amber-700 text-[10px] font-bold"
                  >
                    PR
                  </span>
                  <button
                    type="button"
                    @click="s.completed = !s.completed"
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
                    @click="removeSet(log.id, s.id)"
                    aria-label="删除组"
                    class="w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                  >
                    <Trash2 class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <button
                type="button"
                @click="addSet(log.id)"
                class="w-full mt-1 py-2 rounded-xl border border-dashed border-slate-200 text-xs font-medium text-slate-500 hover:text-emerald-700 hover:border-emerald-300 hover:bg-emerald-50/40 transition flex items-center justify-center gap-1"
              >
                <Plus class="w-3.5 h-3.5" />
                添加一组
              </button>
            </div>
          </template>
        </div>
      </template>

      <button
        type="button"
        @click="showPickerModal = true"
        class="w-full py-3 rounded-2xl bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition flex items-center justify-center gap-2"
      >
        <Plus class="w-4 h-4" />
        添加今日训练动作
      </button>
    </div>

    <!-- Picker Modal -->
    <div
      v-if="showPickerModal"
      class="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div
        class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl max-h-[80vh] flex flex-col shadow-xl"
      >
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h3 class="font-semibold text-slate-900">选择训练动作</h3>
          <button
            type="button"
            @click="showPickerModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
        <div class="p-4 overflow-y-auto divide-y divide-slate-100">
          <button
            v-for="ex in state.exercises"
            :key="ex.id"
            type="button"
            @click="
              addExerciseToWorkout(ex.id);
              showPickerModal = false;
            "
            class="w-full py-3 px-2 flex items-center justify-between text-left hover:bg-slate-50 rounded-xl transition"
          >
            <div>
              <div class="font-medium text-sm text-slate-900">{{ ex.name }}</div>
              <div class="text-xs text-slate-500 mt-0.5">
                {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }} · {{ ex.equipment }}
              </div>
            </div>
            <Plus class="w-4 h-4 text-emerald-600" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
