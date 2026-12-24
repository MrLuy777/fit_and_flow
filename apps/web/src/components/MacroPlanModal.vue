<script setup lang="ts">
import { Target, X } from 'lucide-vue-next';
import { computed, ref, watch } from 'vue';
import { MACRO_PLAN_PRESETS, updateDietGoals } from '../lib/diet';
import type { DietGoal } from '../types/api';

const props = defineProps<{
  open: boolean;
  goals: DietGoal | null;
  currentWeightKg: number | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'saved', goal: DietGoal): void;
}>();

const planName = ref('标准均衡方案');
const useWeightPlan = ref(true);
const proteinPerKg = ref(1.8);
const carbsPerKg = ref(3.0);
const fatPerKg = ref(0.8);

const fixedCalories = ref(2000);
const fixedProtein = ref(130);
const fixedCarbs = ref(220);
const fixedFat = ref(60);

const saving = ref(false);
const errorMessage = ref<string | null>(null);

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return;
    errorMessage.value = null;
    if (props.goals) {
      planName.value = props.goals.planName || '标准均衡方案';
      useWeightPlan.value = props.goals.useWeightPlan;
      proteinPerKg.value = props.goals.proteinPerKg;
      carbsPerKg.value = props.goals.carbsPerKg;
      fatPerKg.value = props.goals.fatPerKg;
      fixedCalories.value = props.goals.caloriesTarget;
      fixedProtein.value = props.goals.proteinGTarget;
      fixedCarbs.value = props.goals.carbsGTarget;
      fixedFat.value = props.goals.fatGTarget;
    }
  }
);

function applyPreset(preset: (typeof MACRO_PLAN_PRESETS)[number]) {
  useWeightPlan.value = true;
  planName.value = preset.name;
  proteinPerKg.value = preset.proteinPerKg;
  carbsPerKg.value = preset.carbsPerKg;
  fatPerKg.value = preset.fatPerKg;
}

const previewWeight = computed(() => props.currentWeightKg ?? 65);

const previewTotals = computed(() => {
  const w = previewWeight.value;
  const p = Math.round(w * Math.max(0, Number(proteinPerKg.value) || 0) * 10) / 10;
  const c = Math.round(w * Math.max(0, Number(carbsPerKg.value) || 0) * 10) / 10;
  const f = Math.round(w * Math.max(0, Number(fatPerKg.value) || 0) * 10) / 10;
  const kcal = Math.round(p * 4 + c * 4 + f * 9);
  return { p, c, f, kcal };
});

async function handleSave() {
  saving.value = true;
  errorMessage.value = null;
  try {
    const saved = await updateDietGoals({
      planName: planName.value.trim() || '自定义方案',
      useWeightPlan: useWeightPlan.value,
      proteinPerKg: Math.max(0, Number(proteinPerKg.value) || 0),
      carbsPerKg: Math.max(0, Number(carbsPerKg.value) || 0),
      fatPerKg: Math.max(0, Number(fatPerKg.value) || 0),
      caloriesTarget: Math.max(100, Number(fixedCalories.value) || 2000),
      proteinGTarget: Math.max(0, Number(fixedProtein.value) || 0),
      carbsGTarget: Math.max(0, Number(fixedCarbs.value) || 0),
      fatGTarget: Math.max(0, Number(fixedFat.value) || 0),
    });
    emit('saved', saved);
    emit('close');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存方案失败';
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
  >
    <form
      @submit.prevent="handleSave"
      class="bg-white w-full sm:max-w-lg max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-4 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2 font-semibold text-slate-900">
          <Target class="w-4 h-4 text-emerald-600" />
          <span>定制饮食营养方案</span>
        </div>
        <button
          type="button"
          @click="emit('close')"
          class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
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

      <!-- Mode switch -->
      <div class="grid grid-cols-2 gap-1.5 bg-slate-100 p-1 rounded-xl">
        <button
          type="button"
          @click="useWeightPlan = true"
          class="py-1.5 rounded-lg text-xs font-medium transition"
          :class="
            useWeightPlan
              ? 'bg-white text-emerald-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          按每 kg 体重定制（推荐）
        </button>
        <button
          type="button"
          @click="useWeightPlan = false"
          class="py-1.5 rounded-lg text-xs font-medium transition"
          :class="
            !useWeightPlan
              ? 'bg-white text-emerald-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          固定每日总数值
        </button>
      </div>

      <template v-if="useWeightPlan">
        <!-- Presets -->
        <div class="space-y-1.5">
          <div class="text-xs text-slate-500">常用方案预设</div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <button
              v-for="preset in MACRO_PLAN_PRESETS"
              :key="preset.name"
              type="button"
              @click="applyPreset(preset)"
              class="text-left p-2.5 rounded-xl border transition"
              :class="
                planName === preset.name &&
                proteinPerKg === preset.proteinPerKg &&
                carbsPerKg === preset.carbsPerKg &&
                fatPerKg === preset.fatPerKg
                  ? 'border-emerald-500 bg-emerald-50/70'
                  : 'border-slate-200 hover:bg-slate-50'
              "
            >
              <div class="text-xs font-semibold text-slate-800">{{ preset.name }}</div>
              <div class="text-[11px] text-slate-500 mt-0.5">
                P {{ preset.proteinPerKg }} · C {{ preset.carbsPerKg }} · F {{ preset.fatPerKg }}
              </div>
              <div class="text-[10px] text-slate-400 mt-0.5">{{ preset.hint }}</div>
            </button>
          </div>
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">方案名称</label>
          <input
            v-model="planName"
            type="text"
            placeholder="例如：工作日减脂 / 高碳训练日"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>

        <div class="grid grid-cols-3 gap-3">
          <div>
            <label class="block text-xs text-slate-500 mb-1">蛋白质 (g/kg)</label>
            <input
              v-model.number="proteinPerKg"
              type="number"
              min="0"
              max="20"
              step="0.1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">碳水 (g/kg)</label>
            <input
              v-model.number="carbsPerKg"
              type="number"
              min="0"
              max="30"
              step="0.1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">脂肪 (g/kg)</label>
            <input
              v-model.number="fatPerKg"
              type="number"
              min="0"
              max="10"
              step="0.1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
        </div>

        <!-- Live calculation preview -->
        <div class="rounded-xl bg-emerald-50/70 border border-emerald-200/80 p-3.5 space-y-2">
          <div class="flex items-center justify-between text-xs">
            <span class="text-emerald-800 font-medium">
              {{
                currentWeightKg != null
                  ? `按当前体重 ${currentWeightKg} kg 自动折算总目标`
                  : `尚未录入体重（按 ${previewWeight} kg 预览，录入体重后自动更新）`
              }}
            </span>
            <span class="font-bold text-emerald-700">{{ previewTotals.kcal }} kcal</span>
          </div>
          <div class="grid grid-cols-3 gap-2 text-center bg-white/90 rounded-lg p-2">
            <div>
              <div class="text-[10px] text-slate-400">蛋白质</div>
              <div class="text-xs font-bold text-emerald-700">{{ previewTotals.p }} g</div>
            </div>
            <div>
              <div class="text-[10px] text-slate-400">碳水化合物</div>
              <div class="text-xs font-bold text-amber-600">{{ previewTotals.c }} g</div>
            </div>
            <div>
              <div class="text-[10px] text-slate-400">脂肪</div>
              <div class="text-xs font-bold text-rose-600">{{ previewTotals.f }} g</div>
            </div>
          </div>
          <p class="text-[11px] text-emerald-700/80">
            热量按标准公式自动计算：蛋白×4 + 碳水×4 + 脂肪×9
          </p>
        </div>
      </template>

      <template v-else>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs text-slate-500 mb-1">每日热量目标 (kcal)</label>
            <input
              v-model.number="fixedCalories"
              type="number"
              min="100"
              step="10"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">蛋白质目标 (g)</label>
            <input
              v-model.number="fixedProtein"
              type="number"
              min="0"
              step="1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">碳水化合物目标 (g)</label>
            <input
              v-model.number="fixedCarbs"
              type="number"
              min="0"
              step="1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">脂肪目标 (g)</label>
            <input
              v-model.number="fixedFat"
              type="number"
              min="0"
              step="1"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
        </div>
      </template>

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
          :disabled="saving"
          class="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45"
        >
          {{ saving ? '保存中...' : '应用方案' }}
        </button>
      </div>
    </form>
  </div>
</template>
