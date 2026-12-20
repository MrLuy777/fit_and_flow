<script setup lang="ts">
import { Award, ChevronDown, ChevronUp, Plus, Search, X } from 'lucide-vue-next';
import { computed, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import {
  MUSCLE_GROUP_LABELS,
  useFitnessStore,
  type EquipmentType,
  type MuscleGroup,
} from '../stores/fitness';

const router = useRouter();
const { state, addCustomExercise, addExerciseToWorkout } = useFitnessStore();

const searchQuery = ref('');
const muscleFilter = ref<'all' | MuscleGroup>('all');
const expandedCues = reactive<Record<string, boolean>>({ 'bench-press': true });

const showNewModal = ref(false);
const newName = ref('');
const newMuscle = ref<MuscleGroup>('chest');
const newEquipment = ref<EquipmentType>('哑铃');
const newTarget = ref('');
const newCuesText = ref('');

const filteredExercises = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return state.exercises.filter((ex) => {
    const matchesGroup = muscleFilter.value === 'all' || ex.muscleGroup === muscleFilter.value;
    const matchesQuery =
      !q ||
      ex.name.toLowerCase().includes(q) ||
      ex.targetMuscles.toLowerCase().includes(q) ||
      ex.equipment.toLowerCase().includes(q);
    return matchesGroup && matchesQuery;
  });
});

function handleCreate() {
  const name = newName.value.trim();
  if (!name) return;

  const cues = newCuesText.value
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);

  const created = addCustomExercise({
    name,
    muscleGroup: newMuscle.value,
    equipment: newEquipment.value,
    targetMuscles: newTarget.value.trim(),
    cues,
  });

  expandedCues[created.id] = true;
  newName.value = '';
  newTarget.value = '';
  newCuesText.value = '';
  showNewModal.value = false;
}

function handleAddToToday(exerciseId: string) {
  addExerciseToWorkout(exerciseId);
  router.push('/training');
}
</script>

<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <div class="flex items-center gap-2">
          <h1 class="text-2xl font-bold tracking-tight text-slate-900">动作库</h1>
          <span
            class="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200/80 font-medium"
          >
            交互原型
          </span>
        </div>
        <p class="text-sm text-slate-500 mt-1">
          按肌群分类管理动作要点与历史 PR，支持一键加入今日训练。
        </p>
      </div>

      <button
        type="button"
        @click="showNewModal = true"
        class="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition self-start"
      >
        <Plus class="w-4 h-4" />
        新增动作
      </button>
    </div>

    <!-- Search -->
    <div class="relative">
      <Search class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
      <input
        v-model="searchQuery"
        type="text"
        placeholder="搜索动作名称、目标肌群或器械..."
        class="w-full pl-9 pr-3.5 py-2.5 rounded-xl bg-white border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
      />
    </div>

    <!-- Muscle Filter Pills -->
    <div class="flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="group in (['all', 'chest', 'back', 'legs', 'shoulders', 'arms', 'core'] as const)"
        :key="group"
        type="button"
        @click="muscleFilter = group"
        class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
        :class="
          muscleFilter === group
            ? 'bg-slate-900 text-white'
            : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
        "
      >
        {{
          group === 'all'
            ? `全部肌群 (${state.exercises.length})`
            : MUSCLE_GROUP_LABELS[group]
        }}
      </button>
    </div>

    <!-- Grid -->
    <div
      v-if="filteredExercises.length === 0"
      class="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-400"
    >
      未找到匹配的动作
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-4">
      <div
        v-for="ex in filteredExercises"
        :key="ex.id"
        class="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col justify-between gap-3"
      >
        <div class="space-y-2.5">
          <div class="flex items-start justify-between gap-2">
            <div>
              <div class="flex items-center gap-2 flex-wrap">
                <h3 class="font-semibold text-sm sm:text-base text-slate-900">
                  {{ ex.name }}
                </h3>
                <span
                  class="text-[11px] px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium"
                >
                  {{ MUSCLE_GROUP_LABELS[ex.muscleGroup] }}
                </span>
                <span
                  class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-500"
                >
                  {{ ex.equipment }}
                </span>
              </div>
              <p class="text-xs text-slate-500 mt-1">目标肌群：{{ ex.targetMuscles }}</p>
            </div>

            <div v-if="ex.prWeight > 0" class="shrink-0 text-right">
              <div class="inline-flex items-center gap-1 text-xs font-semibold text-amber-600">
                <Award class="w-3.5 h-3.5" />
                {{ ex.prWeight }}kg × {{ ex.prReps }}
              </div>
              <div class="text-[10px] text-slate-400">{{ ex.prDate }}</div>
            </div>
          </div>

          <div class="rounded-xl bg-slate-50/80 border border-slate-100 overflow-hidden">
            <button
              type="button"
              @click="expandedCues[ex.id] = !expandedCues[ex.id]"
              class="w-full px-3 py-2 flex items-center justify-between text-xs font-medium text-slate-700 hover:bg-slate-100/70 transition"
            >
              <span>动作要点 ({{ ex.cues.length }})</span>
              <ChevronUp v-if="expandedCues[ex.id]" class="w-4 h-4 text-slate-400" />
              <ChevronDown v-else class="w-4 h-4 text-slate-400" />
            </button>

            <ul
              v-if="expandedCues[ex.id]"
              class="px-3 pb-3 pt-1 space-y-1.5 text-xs text-slate-600 list-disc list-inside"
            >
              <li v-for="(cue, idx) in ex.cues" :key="idx" class="leading-relaxed">
                {{ cue }}
              </li>
            </ul>
          </div>
        </div>

        <div class="pt-1 flex justify-end">
          <button
            type="button"
            @click="handleAddToToday(ex.id)"
            class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 transition"
          >
            <Plus class="w-3.5 h-3.5" />
            加入今日训练
          </button>
        </div>
      </div>
    </div>

    <!-- Modal: New Exercise -->
    <div
      v-if="showNewModal"
      class="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <form
        @submit.prevent="handleCreate"
        class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl p-5 space-y-4 shadow-xl"
      >
        <div class="flex items-center justify-between">
          <h3 class="font-semibold text-slate-900">新增自定义动作</h3>
          <button
            type="button"
            @click="showNewModal = false"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="space-y-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">动作名称</label>
            <input
              v-model="newName"
              type="text"
              required
              placeholder="例如：哑铃侧平举"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
            />
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-medium text-slate-600 mb-1">肌群分类</label>
              <select
                v-model="newMuscle"
                class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
              >
                <option v-for="(label, k) in MUSCLE_GROUP_LABELS" :key="k" :value="k">
                  {{ label }}
                </option>
              </select>
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 mb-1">器械类型</label>
              <select
                v-model="newEquipment"
                class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
              >
                <option
                  v-for="eq in (['杠铃', '哑铃', '器械', '龙门架', '自重'] as const)"
                  :key="eq"
                  :value="eq"
                >
                  {{ eq }}
                </option>
              </select>
            </div>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">
              目标肌群细节（可选）
            </label>
            <input
              v-model="newTarget"
              type="text"
              placeholder="例如：三角肌中束"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
            />
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">
              动作要点（每行一条）
            </label>
            <textarea
              v-model="newCuesText"
              rows="3"
              placeholder="手肘微屈，沉肩不耸肩&#10;向两侧上方抬起至略低于肩"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
            ></textarea>
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <button
            type="button"
            @click="showNewModal = false"
            class="px-4 py-2 rounded-xl border border-slate-200 text-sm text-slate-600 hover:bg-slate-50"
          >
            取消
          </button>
          <button
            type="submit"
            class="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700"
          >
            保存动作
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
