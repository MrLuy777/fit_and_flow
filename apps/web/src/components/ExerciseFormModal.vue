<script setup lang="ts">
import { Film, Trash2, Upload, X } from 'lucide-vue-next';
import { ref, watch } from 'vue';
import { apiRequest, apiUpload } from '../lib/api';
import {
  EQUIPMENT_OPTIONS,
  EXERCISE_CATEGORIES,
  EXERCISE_CATEGORY_LABELS,
  METRIC_TYPE_LABELS,
  MUSCLE_GROUPS,
  MUSCLE_GROUP_LABELS,
} from '../lib/fitness';
import type {
  EquipmentType,
  ExerciseCategory,
  ExerciseItem,
  MetricType,
  MuscleGroup,
} from '../types/api';

const props = defineProps<{
  open: boolean;
  exercise?: ExerciseItem | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'saved', exercise: ExerciseItem): void;
}>();

const name = ref('');
const category = ref<ExerciseCategory>('strength');
const muscleGroup = ref<MuscleGroup>('chest');
const equipment = ref<EquipmentType>('杠铃');
const metricType = ref<MetricType>('weighted_reps');
const cuesText = ref('');
const mistakesText = ref('');
const notes = ref('');
const selectedFile = ref<File | null>(null);
const removeExistingVideo = ref(false);
const submitting = ref(false);
const errorMessage = ref<string | null>(null);

watch(
  () => [props.open, props.exercise] as const,
  ([isOpen, ex]) => {
    if (!isOpen) return;
    errorMessage.value = null;
    selectedFile.value = null;
    removeExistingVideo.value = false;

    if (ex) {
      name.value = ex.name;
      category.value = ex.category;
      muscleGroup.value = ex.muscleGroup;
      equipment.value = ex.equipment;
      metricType.value = ex.metricType;
      cuesText.value = ex.cues.join('\n');
      mistakesText.value = ex.commonMistakes.join('\n');
      notes.value = ex.notes;
    } else {
      name.value = '';
      category.value = 'strength';
      muscleGroup.value = 'chest';
      equipment.value = '杠铃';
      metricType.value = 'weighted_reps';
      cuesText.value = '';
      mistakesText.value = '';
      notes.value = '';
    }
  },
  { immediate: true }
);

function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0] ?? null;
  if (file) {
    selectedFile.value = file;
    removeExistingVideo.value = false;
  }
}

async function handleSubmit() {
  const trimmedName = name.value.trim();
  if (!trimmedName) {
    errorMessage.value = '请输入动作名称';
    return;
  }

  const cues = cuesText.value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);
  const commonMistakes = mistakesText.value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);

  submitting.value = true;
  errorMessage.value = null;

  try {
    let saved: ExerciseItem;

    if (props.exercise) {
      saved = await apiRequest<ExerciseItem>(`/api/exercises/${props.exercise.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: trimmedName,
          category: category.value,
          muscleGroup: muscleGroup.value,
          equipment: equipment.value,
          metricType: metricType.value,
          cues,
          commonMistakes,
          notes: notes.value.trim(),
        }),
      });

      if (removeExistingVideo.value && !selectedFile.value && saved.hasVideo) {
        saved = await apiRequest<ExerciseItem>(`/api/exercises/${saved.id}/video`, {
          method: 'DELETE',
        });
      }
    } else {
      saved = await apiRequest<ExerciseItem>('/api/exercises', {
        method: 'POST',
        body: JSON.stringify({
          name: trimmedName,
          category: category.value,
          muscleGroup: muscleGroup.value,
          equipment: equipment.value,
          metricType: metricType.value,
          cues,
          commonMistakes,
          notes: notes.value.trim(),
        }),
      });
    }

    if (selectedFile.value) {
      const formData = new FormData();
      formData.append('file', selectedFile.value);
      saved = await apiUpload<ExerciseItem>(`/api/exercises/${saved.id}/video`, formData);
    }

    emit('saved', saved);
    emit('close');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存失败，请重试';
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
  >
    <form
      @submit.prevent="handleSubmit"
      class="bg-white w-full sm:max-w-xl max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-4 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <h3 class="font-semibold text-base text-slate-900">
          {{ exercise ? '编辑动作' : '新增自定义动作' }}
        </h3>
        <button
          type="button"
          @click="emit('close')"
          class="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div
        v-if="errorMessage"
        class="px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs"
      >
        {{ errorMessage }}
      </div>

      <div class="space-y-3.5">
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">动作名称 *</label>
          <input
            v-model="name"
            type="text"
            required
            placeholder="例如：杠铃平板卧推"
            class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
          />
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">分类</label>
            <select
              v-model="category"
              class="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option v-for="cat in EXERCISE_CATEGORIES" :key="cat" :value="cat">
                {{ EXERCISE_CATEGORY_LABELS[cat] }}
              </option>
            </select>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">主肌群</label>
            <select
              v-model="muscleGroup"
              class="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option v-for="group in MUSCLE_GROUPS" :key="group" :value="group">
                {{ MUSCLE_GROUP_LABELS[group] }}
              </option>
            </select>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">器械</label>
            <select
              v-model="equipment"
              class="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option v-for="eq in EQUIPMENT_OPTIONS" :key="eq" :value="eq">
                {{ eq }}
              </option>
            </select>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">度量方式</label>
            <select
              v-model="metricType"
              class="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option v-for="(label, key) in METRIC_TYPE_LABELS" :key="key" :value="key">
                {{ label }}
              </option>
            </select>
          </div>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">
            动作要点（每行一条）
          </label>
          <textarea
            v-model="cuesText"
            rows="3"
            placeholder="肩胛骨后缩下沉，保持上背紧贴卧推凳&#10;小臂全程垂直地面"
            class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
          ></textarea>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">
            常见错误（每行一条）
          </label>
          <textarea
            v-model="mistakesText"
            rows="2"
            placeholder="手肘过度外展导致肩关节压力过大&#10;臀部离开凳面借力"
            class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
          ></textarea>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">个人备注</label>
          <textarea
            v-model="notes"
            rows="2"
            placeholder="记录握距、凳背角度、热身重量等个人习惯..."
            class="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
          ></textarea>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1.5">
            动作视频（本地上传，支持 mp4 / mov / webm）
          </label>

          <div
            v-if="exercise?.hasVideo && !removeExistingVideo && !selectedFile"
            class="mb-2 flex items-center justify-between px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200/80 text-xs text-emerald-800"
          >
            <span class="flex items-center gap-1.5">
              <Film class="w-4 h-4 text-emerald-600" />
              <span>已关联本地视频（选择新文件将自动替换）</span>
            </span>
            <button
              type="button"
              @click="removeExistingVideo = true"
              class="inline-flex items-center gap-1 text-rose-600 hover:text-rose-700 font-medium"
            >
              <Trash2 class="w-3.5 h-3.5" />
              移除
            </button>
          </div>

          <label
            class="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 hover:bg-slate-100/70 cursor-pointer text-xs sm:text-sm text-slate-600 transition"
          >
            <Upload class="w-4 h-4 text-emerald-600 shrink-0" />
            <span class="truncate">
              {{ selectedFile ? `已选择：${selectedFile.name}` : '点击选择本地视频文件（最大 200MB）' }}
            </span>
            <input
              type="file"
              accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm,.m4v"
              class="hidden"
              @change="handleFileChange"
            />
          </label>
        </div>
      </div>

      <div class="flex justify-end gap-2 pt-2 border-t border-slate-100">
        <button
          type="button"
          @click="emit('close')"
          class="px-4 py-2 rounded-xl border border-slate-200 text-sm text-slate-600 hover:bg-slate-50"
        >
          取消
        </button>
        <button
          type="submit"
          :disabled="submitting"
          class="px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
        >
          {{ submitting ? '保存中...' : '保存动作' }}
        </button>
      </div>
    </form>
  </div>
</template>
