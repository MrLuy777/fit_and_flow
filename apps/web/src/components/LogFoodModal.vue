<script setup lang="ts">
import { Search, Utensils, X } from 'lucide-vue-next';
import { computed, ref, watch } from 'vue';
import {
  createDietLog,
  formatBasisLabel,
  FOOD_CATEGORY_LABELS,
  listFoods,
  MEAL_TYPE_LABELS,
  MEAL_TYPES,
  previewIntakeNutrition,
  TRAFFIC_LIGHT_META,
} from '../lib/diet';
import type { DietLogItem, FoodItem, MealType } from '../types/api';

const props = defineProps<{
  open: boolean;
  logDate: string;
  initialMealType?: MealType;
  preselectedFood?: FoodItem | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'logged', log: DietLogItem): void;
}>();

const mode = ref<'library' | 'custom'>('library');
const foods = ref<FoodItem[]>([]);
const loadingFoods = ref(false);
const searchQuery = ref('');

const selectedFood = ref<FoodItem | null>(null);
const mealType = ref<MealType>('snack');
const amount = ref<number>(100);
const unit = ref<string>('g');
const notes = ref('');

// Custom manual entry
const customName = ref('');
const customCalories = ref<number>(0);
const customProteinG = ref<number>(0);
const customFatG = ref<number>(0);
const customCarbsG = ref<number>(0);
const customAmount = ref<number>(1);
const customUnit = ref<string>('份');

const submitting = ref(false);
const errorMessage = ref<string | null>(null);

async function loadLibrary() {
  loadingFoods.value = true;
  try {
    foods.value = await listFoods();
  } catch {
    // ignore
  } finally {
    loadingFoods.value = false;
  }
}

function selectFood(food: FoodItem) {
  selectedFood.value = food;
  if (food.servingSize && food.servingSize > 0 && food.basisUnit !== '份') {
    amount.value = food.servingSize;
    unit.value = food.basisUnit;
  } else {
    amount.value = food.basisAmount;
    unit.value = food.basisUnit;
  }
}

watch(
  () => props.open,
  async (isOpen) => {
    if (!isOpen) return;
    errorMessage.value = null;
    mealType.value = props.initialMealType || 'snack';
    notes.value = '';
    searchQuery.value = '';

    if (props.preselectedFood) {
      mode.value = 'library';
      selectFood(props.preselectedFood);
      if (foods.value.length === 0) {
        await loadLibrary();
      }
    } else {
      mode.value = 'library';
      selectedFood.value = null;
      await loadLibrary();
    }
  }
);

const filteredFoods = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  if (!q) return foods.value;
  return foods.value.filter(
    (f) =>
      f.name.toLowerCase().includes(q) ||
      f.brand.toLowerCase().includes(q) ||
      FOOD_CATEGORY_LABELS[f.category].includes(q)
  );
});

const liveMacros = computed(() => {
  if (!selectedFood.value) return null;
  return previewIntakeNutrition(
    selectedFood.value,
    Math.max(0, Number(amount.value) || 0),
    unit.value
  );
});

async function handleSubmit() {
  errorMessage.value = null;
  submitting.value = true;
  try {
    if (mode.value === 'library') {
      if (!selectedFood.value) {
        errorMessage.value = '请先从食品库选择一种食物';
        submitting.value = false;
        return;
      }
      const created = await createDietLog({
        logDate: props.logDate,
        mealType: mealType.value,
        foodId: selectedFood.value.id,
        amount: Math.max(0.1, Number(amount.value) || 1),
        unit: unit.value.trim() || selectedFood.value.basisUnit,
        notes: notes.value.trim(),
      });
      emit('logged', created);
      emit('close');
    } else {
      const name = customName.value.trim();
      if (!name) {
        errorMessage.value = '请填写食物名称';
        submitting.value = false;
        return;
      }
      const created = await createDietLog({
        logDate: props.logDate,
        mealType: mealType.value,
        foodName: name,
        amount: Math.max(0.1, Number(customAmount.value) || 1),
        unit: customUnit.value.trim() || '份',
        calories: Math.max(0, Number(customCalories.value) || 0),
        proteinG: Math.max(0, Number(customProteinG.value) || 0),
        fatG: Math.max(0, Number(customFatG.value) || 0),
        carbsG: Math.max(0, Number(customCarbsG.value) || 0),
        notes: notes.value.trim(),
      });
      emit('logged', created);
      emit('close');
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '记录饮食失败';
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
    <div
      class="bg-white w-full sm:max-w-xl max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-4 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2 font-semibold text-slate-900">
          <Utensils class="w-4 h-4 text-emerald-600" />
          <span>记录饮食 · {{ logDate }}</span>
        </div>
        <button
          type="button"
          @click="emit('close')"
          class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <!-- Meal type selector -->
      <div class="grid grid-cols-4 gap-1.5 bg-slate-100 p-1 rounded-xl">
        <button
          v-for="m in MEAL_TYPES"
          :key="m"
          type="button"
          @click="mealType = m"
          class="py-1.5 rounded-lg text-xs font-medium transition"
          :class="
            mealType === m
              ? 'bg-white text-emerald-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          {{ MEAL_TYPE_LABELS[m] }}
        </button>
      </div>

      <!-- Mode tabs (only when not locked to preselected food) -->
      <div v-if="!preselectedFood" class="flex gap-2 border-b border-slate-100 pb-2">
        <button
          type="button"
          @click="mode = 'library'"
          class="px-3 py-1.5 rounded-lg text-xs font-medium transition"
          :class="
            mode === 'library'
              ? 'bg-emerald-50 text-emerald-700'
              : 'text-slate-500 hover:bg-slate-100'
          "
        >
          从食品库选择
        </button>
        <button
          type="button"
          @click="mode = 'custom'"
          class="px-3 py-1.5 rounded-lg text-xs font-medium transition"
          :class="
            mode === 'custom'
              ? 'bg-emerald-50 text-emerald-700'
              : 'text-slate-500 hover:bg-slate-100'
          "
        >
          临时手动填写
        </button>
      </div>

      <div
        v-if="errorMessage"
        class="px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs"
      >
        {{ errorMessage }}
      </div>

      <!-- Library mode -->
      <div v-if="mode === 'library'" class="space-y-3">
        <div v-if="!preselectedFood" class="relative">
          <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索已入库食品名称或品牌..."
            class="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>

        <div
          v-if="!preselectedFood"
          class="max-h-48 overflow-y-auto border border-slate-200/80 rounded-xl divide-y divide-slate-100"
        >
          <div v-if="loadingFoods" class="p-4 text-center text-xs text-slate-400">
            加载食品库中...
          </div>
          <div
            v-else-if="filteredFoods.length === 0"
            class="p-4 text-center text-xs text-slate-400"
          >
            暂无匹配食品，可先去「食品入库」拍照添加或切换“临时手动填写”
          </div>
          <button
            v-else
            v-for="item in filteredFoods"
            :key="item.id"
            type="button"
            @click="selectFood(item)"
            class="w-full text-left px-3 py-2.5 flex items-center justify-between gap-2 transition"
            :class="
              selectedFood?.id === item.id
                ? 'bg-emerald-50/90'
                : 'hover:bg-slate-50'
            "
          >
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 text-sm font-medium text-slate-800 truncate">
                <span
                  class="w-2 h-2 rounded-full shrink-0"
                  :class="TRAFFIC_LIGHT_META[item.trafficLight || 'yellow'].dotClass"
                  :title="TRAFFIC_LIGHT_META[item.trafficLight || 'yellow'].label"
                ></span>
                <span class="truncate">{{ item.name }}</span>
                <span v-if="item.brand" class="text-xs font-normal text-slate-400 shrink-0">
                  · {{ item.brand }}
                </span>
              </div>
              <div class="text-[11px] text-slate-400 mt-0.5">
                {{ formatBasisLabel(item) }} · 蛋白 {{ item.proteinG }}g · 脂肪 {{ item.fatG }}g · 碳水 {{ item.carbsG }}g
              </div>
            </div>
            <span class="text-xs font-semibold text-emerald-700 shrink-0">
              {{ item.calories }} kcal
            </span>
          </button>
        </div>

        <div
          v-if="selectedFood"
          class="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-3"
        >
          <div class="flex items-center justify-between">
            <div class="font-medium text-sm text-slate-900">
              {{ selectedFood.name }}
            </div>
            <span class="text-xs text-slate-400">基准：{{ formatBasisLabel(selectedFood) }}</span>
          </div>

          <div class="grid grid-cols-2 gap-2.5">
            <div>
              <label class="block text-xs text-slate-500 mb-1">食用数量</label>
              <input
                v-model.number="amount"
                type="number"
                step="0.5"
                min="0.1"
                class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm"
              />
            </div>
            <div>
              <label class="block text-xs text-slate-500 mb-1">单位</label>
              <select
                v-model="unit"
                class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm"
              >
                <option value="g">g（克）</option>
                <option value="ml">ml（毫升）</option>
                <option :value="selectedFood.servingUnit || '份'">
                  {{ selectedFood.servingUnit || '份' }}
                </option>
              </select>
            </div>
          </div>

          <div
            v-if="liveMacros"
            class="grid grid-cols-4 gap-2 text-center bg-white rounded-xl p-2.5 border border-slate-200/60"
          >
            <div>
              <div class="text-[11px] text-slate-400">热量</div>
              <div class="text-sm font-bold text-slate-900">{{ liveMacros.calories }}</div>
              <div class="text-[10px] text-slate-400">kcal</div>
            </div>
            <div>
              <div class="text-[11px] text-slate-400">蛋白质</div>
              <div class="text-sm font-semibold text-emerald-700">{{ liveMacros.proteinG }}g</div>
            </div>
            <div>
              <div class="text-[11px] text-slate-400">碳水</div>
              <div class="text-sm font-semibold text-amber-600">{{ liveMacros.carbsG }}g</div>
            </div>
            <div>
              <div class="text-[11px] text-slate-400">脂肪</div>
              <div class="text-sm font-semibold text-rose-600">{{ liveMacros.fatG }}g</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Custom mode -->
      <div v-else class="space-y-3">
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div class="sm:col-span-2">
            <label class="block text-xs text-slate-500 mb-1">食物名称 *</label>
            <input
              v-model="customName"
              type="text"
              placeholder="例如：食堂鸡腿饭"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div class="grid grid-cols-2 gap-2">
            <div>
              <label class="block text-xs text-slate-500 mb-1">份量</label>
              <input
                v-model.number="customAmount"
                type="number"
                step="0.5"
                min="0.1"
                class="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label class="block text-xs text-slate-500 mb-1">单位</label>
              <input
                v-model="customUnit"
                type="text"
                class="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div>
            <label class="block text-xs text-slate-500 mb-1">热量 (kcal)</label>
            <input
              v-model.number="customCalories"
              type="number"
              step="1"
              min="0"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">蛋白质 (g)</label>
            <input
              v-model.number="customProteinG"
              type="number"
              step="0.1"
              min="0"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">碳水 (g)</label>
            <input
              v-model.number="customCarbsG"
              type="number"
              step="0.1"
              min="0"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">脂肪 (g)</label>
            <input
              v-model.number="customFatG"
              type="number"
              step="0.1"
              min="0"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-500 mb-1">备注（可选）</label>
        <input
          v-model="notes"
          type="text"
          placeholder="记录食用时间或备注..."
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
          type="button"
          :disabled="submitting"
          @click="handleSubmit"
          class="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45"
        >
          {{ submitting ? '保存中...' : '记入饮食' }}
        </button>
      </div>
    </div>
  </div>
</template>
