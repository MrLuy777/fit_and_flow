<script setup lang="ts">
import { X } from 'lucide-vue-next';
import { ref, watch } from 'vue';
import {
  BASIS_TYPE_LABELS,
  createFood,
  FOOD_CATEGORIES,
  FOOD_CATEGORY_LABELS,
  TRAFFIC_LIGHT_META,
  TRAFFIC_LIGHTS,
  updateFood,
} from '../lib/diet';
import type { BasisType, FoodCategory, FoodItem, TrafficLight } from '../types/api';

const props = defineProps<{
  open: boolean;
  food?: FoodItem | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'saved', food: FoodItem): void;
}>();

const name = ref('');
const brand = ref('');
const category = ref<FoodCategory>('other');
const trafficLight = ref<TrafficLight>('yellow');
const basisType = ref<BasisType>('per_100g');
const basisAmount = ref<number>(100);
const basisUnit = ref('g');
const servingSize = ref<string>('');
const servingUnit = ref('份');
const energyKj = ref<string>('');
const calories = ref<number>(0);
const proteinG = ref<number>(0);
const fatG = ref<number>(0);
const carbsG = ref<number>(0);
const fiberG = ref<string>('');
const sugarG = ref<string>('');
const sodiumMg = ref<string>('');
const notes = ref('');

const saving = ref(false);
const errorMessage = ref<string | null>(null);

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return;
    errorMessage.value = null;
    if (props.food) {
      name.value = props.food.name;
      brand.value = props.food.brand;
      category.value = props.food.category;
      trafficLight.value = props.food.trafficLight || 'yellow';
      basisType.value = props.food.basisType;
      basisAmount.value = props.food.basisAmount;
      basisUnit.value = props.food.basisUnit;
      servingSize.value = props.food.servingSize != null ? String(props.food.servingSize) : '';
      servingUnit.value = props.food.servingUnit || '份';
      energyKj.value = props.food.energyKj != null ? String(props.food.energyKj) : '';
      calories.value = props.food.calories;
      proteinG.value = props.food.proteinG;
      fatG.value = props.food.fatG;
      carbsG.value = props.food.carbsG;
      fiberG.value = props.food.fiberG != null ? String(props.food.fiberG) : '';
      sugarG.value = props.food.sugarG != null ? String(props.food.sugarG) : '';
      sodiumMg.value = props.food.sodiumMg != null ? String(props.food.sodiumMg) : '';
      notes.value = props.food.notes || '';
    } else {
      name.value = '';
      brand.value = '';
      category.value = 'other';
      trafficLight.value = 'yellow';
      basisType.value = 'per_100g';
      basisAmount.value = 100;
      basisUnit.value = 'g';
      servingSize.value = '';
      servingUnit.value = '份';
      energyKj.value = '';
      calories.value = 0;
      proteinG.value = 0;
      fatG.value = 0;
      carbsG.value = 0;
      fiberG.value = '';
      sugarG.value = '';
      sodiumMg.value = '';
      notes.value = '';
    }
  }
);

function handleBasisTypeChange() {
  if (basisType.value === 'per_100g') {
    basisAmount.value = 100;
    basisUnit.value = 'g';
  } else if (basisType.value === 'per_100ml') {
    basisAmount.value = 100;
    basisUnit.value = 'ml';
  } else {
    basisAmount.value = 1;
    basisUnit.value = '份';
  }
}

function convertKjToKcal() {
  const kj = Number(energyKj.value);
  if (Number.isFinite(kj) && kj >= 0) {
    calories.value = Math.round((kj / 4.184) * 10) / 10;
  }
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  return Number.isFinite(num) && num >= 0 ? num : null;
}

async function handleSubmit() {
  const cleanName = name.value.trim();
  if (!cleanName) {
    errorMessage.value = '请填写食物名称';
    return;
  }
  saving.value = true;
  errorMessage.value = null;

  try {
    const payload = {
      name: cleanName,
      brand: brand.value.trim(),
      category: category.value,
      trafficLight: trafficLight.value,
      basisType: basisType.value,
      basisAmount: Math.max(0.01, Number(basisAmount.value) || 100),
      basisUnit: basisUnit.value.trim() || 'g',
      servingSize: parseOptionalNumber(servingSize.value),
      servingUnit: servingUnit.value.trim() || '份',
      energyKj: parseOptionalNumber(energyKj.value),
      calories: Math.max(0, Number(calories.value) || 0),
      proteinG: Math.max(0, Number(proteinG.value) || 0),
      fatG: Math.max(0, Number(fatG.value) || 0),
      carbsG: Math.max(0, Number(carbsG.value) || 0),
      fiberG: parseOptionalNumber(fiberG.value),
      sugarG: parseOptionalNumber(sugarG.value),
      sodiumMg: parseOptionalNumber(sodiumMg.value),
      notes: notes.value.trim(),
    };

    const saved = props.food
      ? await updateFood(props.food.id, payload)
      : await createFood(payload);
    emit('saved', saved);
    emit('close');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存食品失败';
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
      @submit.prevent="handleSubmit"
      class="bg-white w-full sm:max-w-xl max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-4 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <h2 class="text-base font-semibold text-slate-900">
          {{ food ? '编辑食品营养信息' : '手动录入食品' }}
        </h2>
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

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="sm:col-span-2">
          <label class="block text-xs text-slate-500 mb-1">食物名称 *</label>
          <input
            v-model="name"
            type="text"
            required
            placeholder="例如：低脂纯牛奶 / 全麦吐司"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">分类</label>
          <select
            v-model="category"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
          >
            <option v-for="cat in FOOD_CATEGORIES" :key="cat" :value="cat">
              {{ FOOD_CATEGORY_LABELS[cat] }}
            </option>
          </select>
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-500 mb-1.5">红黄绿灯评级</label>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="tl in TRAFFIC_LIGHTS"
            :key="tl"
            type="button"
            @click="trafficLight = tl"
            class="flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium border transition"
            :class="
              trafficLight === tl
                ? TRAFFIC_LIGHT_META[tl].badgeClass + ' ring-2 ring-offset-1 ring-slate-900/15'
                : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
            "
          >
            <span class="w-2.5 h-2.5 rounded-full" :class="TRAFFIC_LIGHT_META[tl].dotClass"></span>
            <span>{{ TRAFFIC_LIGHT_META[tl].label }}</span>
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label class="block text-xs text-slate-500 mb-1">品牌（可选）</label>
          <input
            v-model="brand"
            type="text"
            placeholder="例如：伊利 / 瑞幸"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">成分表基准</label>
          <select
            v-model="basisType"
            @change="handleBasisTypeChange"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
          >
            <option v-for="(label, key) in BASIS_TYPE_LABELS" :key="key" :value="key">
              {{ label }}
            </option>
          </select>
        </div>
        <div class="grid grid-cols-2 gap-2">
          <div>
            <label class="block text-xs text-slate-500 mb-1">基准数值</label>
            <input
              v-model.number="basisAmount"
              type="number"
              step="0.1"
              min="0.1"
              class="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">单位</label>
            <input
              v-model="basisUnit"
              type="text"
              placeholder="g / ml / 份"
              class="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-xs text-slate-500">能量 (kJ)</label>
            <button
              v-if="energyKj"
              type="button"
              @click="convertKjToKcal"
              class="text-[11px] text-emerald-600 hover:underline"
            >
              换算kcal
            </button>
          </div>
          <input
            v-model="energyKj"
            type="number"
            step="0.1"
            min="0"
            placeholder="选填"
            @input="convertKjToKcal"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">热量 (kcal)</label>
          <input
            v-model.number="calories"
            type="number"
            step="0.1"
            min="0"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">蛋白质 (g)</label>
          <input
            v-model.number="proteinG"
            type="number"
            step="0.1"
            min="0"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">脂肪 (g)</label>
          <input
            v-model.number="fatG"
            type="number"
            step="0.1"
            min="0"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">碳水 (g)</label>
          <input
            v-model.number="carbsG"
            type="number"
            step="0.1"
            min="0"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">膳食纤维 (g)</label>
          <input
            v-model="fiberG"
            type="number"
            step="0.1"
            min="0"
            placeholder="选填"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">糖 (g)</label>
          <input
            v-model="sugarG"
            type="number"
            step="0.1"
            min="0"
            placeholder="选填"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">钠 (mg)</label>
          <input
            v-model="sodiumMg"
            type="number"
            step="0.1"
            min="0"
            placeholder="选填"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="block text-xs text-slate-500 mb-1">单份规格（选填，方便按份记录）</label>
          <input
            v-model="servingSize"
            type="number"
            step="0.1"
            min="0.1"
            placeholder="例如：250"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
        <div>
          <label class="block text-xs text-slate-500 mb-1">单份单位</label>
          <input
            v-model="servingUnit"
            type="text"
            placeholder="份 / 瓶 / 袋"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-500 mb-1">备注（可选）</label>
        <input
          v-model="notes"
          type="text"
          placeholder="配料特点、购买渠道或口感备注"
          class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
        />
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
          :disabled="saving"
          class="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45"
        >
          {{ saving ? '保存中...' : '保存食品' }}
        </button>
      </div>
    </form>
  </div>
</template>
