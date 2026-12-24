<script setup lang="ts">
import {
  AlertCircle,
  ArrowLeft,
  Camera,
  Check,
  CheckCircle2,
  ClipboardPaste,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  Trash2,
  Upload,
  Utensils,
  X,
} from 'lucide-vue-next';
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import AiImportConfigModal from '../components/AiImportConfigModal.vue';
import {
  aiEstimateMealImage,
  aiParseDietText,
  batchCreateDietLogs,
  deleteDietLog,
  FOOD_CATEGORIES,
  FOOD_CATEGORY_LABELS,
  formatBasisLabel,
  getDietSummary,
  getTodayIsoDate,
  listFoods,
  MEAL_TYPE_LABELS,
  MEAL_TYPES,
  previewIntakeNutrition,
  TRAFFIC_LIGHT_META,
} from '../lib/diet';
import { getImportConfig } from '../modules/ai-import/api';
import type {
  DietLogItem,
  FoodCategory,
  FoodItem,
  ImportConfigStatus,
  MealType,
  ParsedDietItem,
} from '../types/api';

const route = useRoute();

function resolveInitialMeal(): MealType {
  const qMeal = String(route.query.meal || '');
  if (MEAL_TYPES.includes(qMeal as MealType)) {
    return qMeal as MealType;
  }
  const hour = new Date().getHours();
  if (hour < 10) return 'breakfast';
  if (hour < 14) return 'lunch';
  if (hour < 20) return 'dinner';
  return 'snack';
}

const logDate = ref(
  typeof route.query.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(route.query.date)
    ? route.query.date
    : getTodayIsoDate()
);
const selectedMeal = ref<MealType>(resolveInitialMeal());
const activeMode = ref<'ai_image' | 'ai_text' | 'library'>('ai_image');

const errorMessage = ref<string | null>(null);
const infoNotice = ref<string | null>(null);
const lastFailedAction = ref<'image' | 'text' | null>(null);
const lastUploadedFile = ref<File | null>(null);

// Already logged items for logDate + selectedMeal
const dayLogs = ref<DietLogItem[]>([]);
const loadingLogs = ref(false);
const deletingLogId = ref<number | null>(null);

// AI Config
const configStatus = ref<ImportConfigStatus>({
  hasAiKey: false,
  provider: 'gemini',
  model: '',
  baseUrl: '',
});
const showConfigModal = ref(false);

// Mode 1: AI Image Estimate
const imageHint = ref('');
const estimatingImage = ref(false);
const isDragging = ref(false);
const previewUrl = ref<string | null>(null);
const imageSummaryNotes = ref('');
const fileInputRef = ref<HTMLInputElement | null>(null);
const cameraInputRef = ref<HTMLInputElement | null>(null);

// Mode 2: AI Text Recognition
const textQuery = ref('');
const parsingText = ref(false);

// Mode 3: Food Library Picker with search & category dropdown
const foods = ref<FoodItem[]>([]);
const loadingFoods = ref(false);
const librarySearch = ref('');
const libraryCategory = ref<'all' | FoodCategory>('all');

// Pending items (each food has 1 tab + 1 individual log button)
const pendingItems = ref<ParsedDietItem[]>([]);
const activePendingIdx = ref(0);
const committingIdx = ref<number | null>(null);

const activePendingItem = computed(() => {
  if (pendingItems.value.length === 0) return null;
  const idx = Math.min(activePendingIdx.value, pendingItems.value.length - 1);
  return pendingItems.value[idx] ?? null;
});

const loggedMealItems = computed(() =>
  dayLogs.value.filter((item) => item.mealType === selectedMeal.value)
);

const loggedMealTotals = computed(() =>
  loggedMealItems.value.reduce(
    (acc, item) => ({
      calories: Math.round((acc.calories + item.calories) * 10) / 10,
      proteinG: Math.round((acc.proteinG + item.proteinG) * 10) / 10,
      carbsG: Math.round((acc.carbsG + item.carbsG) * 10) / 10,
      fatG: Math.round((acc.fatG + item.fatG) * 10) / 10,
    }),
    { calories: 0, proteinG: 0, carbsG: 0, fatG: 0 }
  )
);

function appendPendingItems(items: ParsedDietItem[]) {
  const firstNewIdx = pendingItems.value.length;
  const normalized = items.map((item) => ({
    ...item,
    saveToLibrary: item.saveToLibrary ?? false,
  }));
  pendingItems.value = [...pendingItems.value, ...normalized];
  if (normalized.length > 0) {
    activePendingIdx.value = firstNewIdx;
  }
}

async function loadDayLogs() {
  loadingLogs.value = true;
  try {
    const summary = await getDietSummary(logDate.value);
    dayLogs.value = summary.logs;
  } catch {
    // keep view usable
  } finally {
    loadingLogs.value = false;
  }
}

async function loadFoodsLibrary() {
  loadingFoods.value = true;
  try {
    foods.value = await listFoods();
  } catch {
    // ignore background load failures
  } finally {
    loadingFoods.value = false;
  }
}

async function loadInitial() {
  await Promise.all([
    loadDayLogs(),
    loadFoodsLibrary(),
    getImportConfig()
      .then((cfg) => {
        configStatus.value = cfg;
      })
      .catch(() => {}),
  ]);
}

function revokePreview() {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = null;
  }
}

async function processMealPhoto(file: File) {
  if (!file.type.startsWith('image/') && !/\.(jpg|jpeg|png|webp|heic|heif)$/i.test(file.name)) {
    errorMessage.value = '请选择有效的图片文件（jpg / png / webp / heic）';
    return;
  }
  lastUploadedFile.value = file;
  lastFailedAction.value = null;
  revokePreview();
  previewUrl.value = URL.createObjectURL(file);
  estimatingImage.value = true;
  errorMessage.value = null;
  infoNotice.value = null;
  imageSummaryNotes.value = '';

  try {
    const result = await aiEstimateMealImage(file, imageHint.value);
    appendPendingItems(result.items);
    imageSummaryNotes.value = result.summaryNotes || '';
    infoNotice.value = `AI 已识别出 ${result.items.length} 项食物，点击对应食物的「计入${MEAL_TYPE_LABELS[selectedMeal.value]}」即可入账。`;
  } catch (err) {
    lastFailedAction.value = 'image';
    errorMessage.value = err instanceof Error ? err.message : '图片估算失败';
  } finally {
    estimatingImage.value = false;
  }
}

function handleFileInputChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (file) processMealPhoto(file);
}

function handleDrop(event: DragEvent) {
  isDragging.value = false;
  const file = event.dataTransfer?.files?.[0];
  if (file) {
    activeMode.value = 'ai_image';
    processMealPhoto(file);
  }
}

function handlePaste(event: ClipboardEvent) {
  if (activeMode.value !== 'ai_image') return;
  const items = event.clipboardData?.items;
  if (!items) return;
  for (const item of items) {
    if (item.type.startsWith('image/')) {
      const file = item.getAsFile();
      if (file) {
        event.preventDefault();
        processMealPhoto(file);
        return;
      }
    }
  }
}

onMounted(() => {
  loadInitial();
  window.addEventListener('paste', handlePaste);
});

onBeforeUnmount(() => {
  window.removeEventListener('paste', handlePaste);
  revokePreview();
});

watch(logDate, loadDayLogs);

async function handleParseNaturalText() {
  const q = textQuery.value.trim();
  if (!q) {
    errorMessage.value = '请输入饮食内容，例如：燕麦120g 火腿200g';
    return;
  }
  parsingText.value = true;
  lastFailedAction.value = null;
  errorMessage.value = null;
  infoNotice.value = null;

  try {
    const res = await aiParseDietText(q);
    appendPendingItems(res.items);
    const libCount = res.items.filter((i) => i.source === 'library').length;
    const estCount = res.items.length - libCount;
    infoNotice.value = `已解析 ${res.items.length} 项（库内精确匹配 ${libCount} 项，AI 检索计算 ${estCount} 项），可逐项点击「计入${MEAL_TYPE_LABELS[selectedMeal.value]}」。`;
    textQuery.value = '';
  } catch (err) {
    lastFailedAction.value = 'text';
    errorMessage.value = err instanceof Error ? err.message : 'AI 解析失败';
  } finally {
    parsingText.value = false;
  }
}

async function handleRetryLastAi() {
  if (lastFailedAction.value === 'image' && lastUploadedFile.value) {
    await processMealPhoto(lastUploadedFile.value);
  } else if (lastFailedAction.value === 'text') {
    await handleParseNaturalText();
  }
}

function handleAppendLibraryFood(food: FoodItem) {
  const defaultAmount =
    food.servingSize && food.servingSize > 0 && food.basisUnit !== '份'
      ? food.servingSize
      : food.basisAmount;
  const defaultUnit = food.basisUnit;
  const macros = previewIntakeNutrition(food, defaultAmount, defaultUnit);
  appendPendingItems([
    {
      foodId: food.id,
      foodName: food.name,
      amount: defaultAmount,
      unit: defaultUnit,
      calories: macros.calories,
      proteinG: macros.proteinG,
      fatG: macros.fatG,
      carbsG: macros.carbsG,
      notes: `来自食品库：${food.name}`,
      source: 'library',
      libraryFood: food,
    },
  ]);
}

function handleAddBlankManualItem() {
  appendPendingItems([
    {
      foodId: null,
      foodName: '',
      amount: 100,
      unit: 'g',
      calories: 0,
      proteinG: 0,
      fatG: 0,
      carbsG: 0,
      notes: '',
      source: 'manual',
      libraryFood: null,
      saveToLibrary: false,
    },
  ]);
}

function handleItemAmountOrUnitChange(item: ParsedDietItem) {
  if (item.libraryFood) {
    const macros = previewIntakeNutrition(
      item.libraryFood,
      Math.max(0, Number(item.amount) || 0),
      item.unit
    );
    item.calories = macros.calories;
    item.proteinG = macros.proteinG;
    item.fatG = macros.fatG;
    item.carbsG = macros.carbsG;
  }
}

function removePendingItem(idx: number) {
  pendingItems.value.splice(idx, 1);
  if (activePendingIdx.value >= pendingItems.value.length) {
    activePendingIdx.value = Math.max(0, pendingItems.value.length - 1);
  }
}

async function handleCommitSingleItem(idx: number) {
  const item = pendingItems.value[idx];
  if (!item) return;
  const cleanName = item.foodName.trim();
  if (!cleanName) {
    activePendingIdx.value = idx;
    errorMessage.value = '请先填写食物名称后再计入';
    return;
  }

  committingIdx.value = idx;
  errorMessage.value = null;

  try {
    await batchCreateDietLogs({
      logDate: logDate.value,
      mealType: selectedMeal.value,
      items: [
        {
          foodId: item.foodId,
          foodName: cleanName,
          amount: Math.max(0.1, Number(item.amount) || 1),
          unit: item.unit.trim() || 'g',
          calories: Math.max(0, Number(item.calories) || 0),
          proteinG: Math.max(0, Number(item.proteinG) || 0),
          fatG: Math.max(0, Number(item.fatG) || 0),
          carbsG: Math.max(0, Number(item.carbsG) || 0),
          notes: item.notes.trim(),
          saveToLibrary: item.foodId == null ? Boolean(item.saveToLibrary) : false,
        },
      ],
    });
    removePendingItem(idx);
    await loadDayLogs();
    if (item.foodId == null && item.saveToLibrary) {
      await loadFoodsLibrary();
    }
    infoNotice.value = `「${cleanName}」已计入${MEAL_TYPE_LABELS[selectedMeal.value]}！`;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '计入失败';
  } finally {
    committingIdx.value = null;
  }
}

async function handleDeleteLoggedItem(log: DietLogItem) {
  deletingLogId.value = log.id;
  errorMessage.value = null;
  try {
    await deleteDietLog(log.id);
    dayLogs.value = dayLogs.value.filter((item) => item.id !== log.id);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除记录失败';
  } finally {
    deletingLogId.value = null;
  }
}

const filteredLibraryFoods = computed(() => {
  const q = librarySearch.value.trim().toLowerCase();
  return foods.value.filter((f) => {
    if (libraryCategory.value !== 'all' && f.category !== libraryCategory.value) {
      return false;
    }
    if (!q) return true;
    return (
      f.name.toLowerCase().includes(q) ||
      f.brand.toLowerCase().includes(q) ||
      f.notes.toLowerCase().includes(q)
    );
  });
});

function sourceBadgeLabel(source: ParsedDietItem['source']): string {
  if (source === 'library') return '库内匹配';
  if (source === 'ai_image') return 'AI 图片估算';
  if (source === 'ai_estimate') return 'AI 检索估算';
  return '手动填写';
}
</script>

<template>
  <div class="space-y-5">
    <!-- Top Header -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <RouterLink
          to="/diet"
          class="p-2 rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition"
          title="返回饮食营养"
        >
          <ArrowLeft class="w-4 h-4" />
        </RouterLink>
        <div>
          <h1 class="text-xl sm:text-2xl font-bold tracking-tight text-slate-900">饮食记录</h1>
          <p class="text-xs sm:text-sm text-slate-500 mt-0.5">
            选择餐次后，每个食物独立计入，已计入的食物可直接查看与删除。
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <input
          v-model="logDate"
          type="date"
          class="px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs sm:text-sm font-medium text-slate-700"
        />
        <button
          type="button"
          @click="showConfigModal = true"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Settings class="w-3.5 h-3.5 text-slate-500" />
          <span>AI 模型设置</span>
          <span
            class="w-1.5 h-1.5 rounded-full"
            :class="configStatus.hasAiKey ? 'bg-emerald-500' : 'bg-amber-500'"
          ></span>
        </button>
      </div>
    </div>

    <!-- Step 1: Select Meal -->
    <section class="bg-white rounded-2xl border border-slate-200/80 p-3 sm:p-4">
      <div class="text-xs font-medium text-slate-500 mb-2">选择餐次</div>
      <div class="grid grid-cols-4 gap-2">
        <button
          v-for="meal in MEAL_TYPES"
          :key="meal"
          type="button"
          @click="selectedMeal = meal"
          class="py-2.5 rounded-xl text-sm font-semibold transition border"
          :class="
            selectedMeal === meal
              ? 'bg-emerald-600 text-white border-emerald-600 shadow-xs'
              : 'bg-slate-50/70 text-slate-600 border-slate-200/80 hover:bg-slate-100'
          "
        >
          {{ MEAL_TYPE_LABELS[meal] }}
        </button>
      </div>
    </section>

    <!-- Logged Items Display at the very top (can delete directly) -->
    <section class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-3">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <h2 class="font-semibold text-sm text-slate-900">
            已计入「{{ MEAL_TYPE_LABELS[selectedMeal] }}」
          </h2>
          <span class="text-xs text-slate-400">({{ loggedMealItems.length }} 项)</span>
        </div>
        <div class="flex flex-wrap items-center gap-1.5 text-xs">
          <span class="px-2.5 py-0.5 rounded-lg bg-slate-100 font-semibold text-slate-800">
            {{ loggedMealTotals.calories }} kcal
          </span>
          <span class="px-2 py-0.5 rounded-lg bg-emerald-50 text-emerald-700">
            蛋白 {{ loggedMealTotals.proteinG }}g
          </span>
          <span class="px-2 py-0.5 rounded-lg bg-amber-50 text-amber-700">
            碳水 {{ loggedMealTotals.carbsG }}g
          </span>
          <span class="px-2 py-0.5 rounded-lg bg-rose-50 text-rose-700">
            脂肪 {{ loggedMealTotals.fatG }}g
          </span>
        </div>
      </div>

      <div v-if="loadingLogs && loggedMealItems.length === 0" class="py-4 text-center text-xs text-slate-400">
        加载中...
      </div>
      <div
        v-else-if="loggedMealItems.length === 0"
        class="rounded-xl border border-dashed border-slate-200 py-4 text-center text-xs text-slate-400"
      >
        {{ logDate }} {{ MEAL_TYPE_LABELS[selectedMeal] }}暂未计入任何食物
      </div>
      <div v-else class="divide-y divide-slate-100 border border-slate-200/70 rounded-xl overflow-hidden">
        <div
          v-for="log in loggedMealItems"
          :key="log.id"
          class="px-3.5 py-2.5 flex items-center justify-between gap-3 bg-white hover:bg-slate-50/70 transition"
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
            <span class="text-xs font-semibold text-slate-800">
              {{ Math.round(log.calories) }} kcal
            </span>
            <button
              type="button"
              :disabled="deletingLogId === log.id"
              @click="handleDeleteLoggedItem(log)"
              class="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-45 transition"
              title="删除该条记录"
            >
              <Trash2 class="w-3.5 h-3.5" />
              <span>删除</span>
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- Error / Info Banners -->
    <div
      v-if="errorMessage"
      class="flex items-start gap-2.5 p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      <AlertCircle class="w-4 h-4 mt-0.5 shrink-0" />
      <div class="flex-1">{{ errorMessage }}</div>
      <button
        v-if="lastFailedAction === 'image' ? !!lastUploadedFile : lastFailedAction === 'text'"
        type="button"
        :disabled="estimatingImage || parsingText"
        @click="handleRetryLastAi"
        class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-xs font-medium text-rose-700 hover:bg-rose-100 shrink-0 disabled:opacity-45"
      >
        <RefreshCw class="w-3.5 h-3.5" />
        <span>重试</span>
      </button>
      <button type="button" @click="errorMessage = null" class="text-rose-400 hover:text-rose-600">
        <X class="w-4 h-4" />
      </button>
    </div>

    <div
      v-if="infoNotice"
      class="flex items-center gap-2.5 p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm"
    >
      <CheckCircle2 class="w-4 h-4 text-emerald-600 shrink-0" />
      <div class="flex-1">{{ infoNotice }}</div>
      <button type="button" @click="infoNotice = null" class="text-emerald-500 hover:text-emerald-700">
        <X class="w-4 h-4" />
      </button>
    </div>

    <!-- Pending Foods Queue (Above tools: 1 tab + 1 individual log button per food) -->
    <section class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 class="font-semibold text-sm text-slate-900">
            待计入「{{ MEAL_TYPE_LABELS[selectedMeal] }}」清单
            <span class="text-xs font-normal text-slate-400 ml-1">({{ pendingItems.length }} 项)</span>
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">
            点击上方食物 Tab 切换详情并微调克重或数值，点击卡片内「计入{{ MEAL_TYPE_LABELS[selectedMeal] }}」入账
          </p>
        </div>
      </div>

      <div
        v-if="pendingItems.length === 0"
        class="rounded-xl border border-dashed border-slate-200 py-6 text-center text-xs text-slate-400"
      >
        暂无待计入食物，请使用下方「AI 估算」「文字识别」或「食品库点选」添加
      </div>

      <div v-else class="space-y-4">
        <!-- Top selectable food tabs (clean tab + remove only) -->
        <div class="flex flex-wrap gap-2">
          <div
            v-for="(item, idx) in pendingItems"
            :key="idx"
            class="inline-flex items-center rounded-xl border transition overflow-hidden"
            :class="
              activePendingIdx === idx
                ? 'border-emerald-500 bg-emerald-50/70 shadow-2xs'
                : 'border-slate-200/80 bg-slate-50/60 hover:border-slate-300'
            "
          >
            <!-- Food Tab -->
            <button
              type="button"
              @click="activePendingIdx = idx"
              class="px-3 py-2 text-left flex items-center gap-1.5 text-xs font-medium"
              :class="activePendingIdx === idx ? 'text-emerald-800' : 'text-slate-700'"
            >
              <span class="truncate max-w-[140px]">
                {{ item.foodName.trim() || `未命名食物 #${idx + 1}` }}
              </span>
              <span class="text-[11px] text-slate-400 font-normal">
                {{ item.amount }}{{ item.unit }} · {{ Math.round(item.calories) }}kcal
              </span>
            </button>

            <button
              type="button"
              @click="removePendingItem(idx)"
              class="px-2 py-2 border-l border-slate-200/70 text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
              title="移除此项"
            >
              <X class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <!-- Active Food Detail Editor Card -->
        <div
          v-if="activePendingItem"
          class="rounded-xl border border-slate-200/80 bg-slate-50/50 p-3.5 space-y-2.5"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2 flex-1 min-w-[180px]">
              <span
                class="text-[11px] px-2 py-0.5 rounded-full font-medium shrink-0"
                :class="
                  activePendingItem.source === 'library'
                    ? 'bg-emerald-100 text-emerald-700'
                    : activePendingItem.source === 'manual'
                      ? 'bg-slate-200 text-slate-700'
                      : 'bg-sky-100 text-sky-700'
                "
              >
                {{ sourceBadgeLabel(activePendingItem.source) }}
              </span>
              <input
                v-model="activePendingItem.foodName"
                type="text"
                placeholder="食物名称 *"
                class="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-sm font-medium"
              />
            </div>

            <div class="flex items-center gap-2">
              <label
                v-if="activePendingItem.foodId == null"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-xs text-slate-600 cursor-pointer select-none"
              >
                <input
                  v-model="activePendingItem.saveToLibrary"
                  type="checkbox"
                  class="w-3.5 h-3.5 rounded accent-emerald-600"
                />
                <span>同时存入食品库</span>
              </label>
              <button
                type="button"
                :disabled="committingIdx === activePendingIdx"
                @click="handleCommitSingleItem(activePendingIdx)"
                class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-45"
              >
                <Check class="w-3.5 h-3.5" />
                <span>计入{{ MEAL_TYPE_LABELS[selectedMeal] }}</span>
              </button>
              <button
                type="button"
                @click="removePendingItem(activePendingIdx)"
                class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                title="移除此项"
              >
                <Trash2 class="w-4 h-4" />
              </button>
            </div>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-6 gap-2">
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">数量</label>
              <input
                v-model.number="activePendingItem.amount"
                type="number"
                step="0.5"
                min="0.1"
                @input="handleItemAmountOrUnitChange(activePendingItem)"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">单位</label>
              <input
                v-model="activePendingItem.unit"
                type="text"
                @input="handleItemAmountOrUnitChange(activePendingItem)"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">热量 (kcal)</label>
              <input
                v-model.number="activePendingItem.calories"
                type="number"
                step="0.5"
                min="0"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
              />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">蛋白质 (g)</label>
              <input
                v-model.number="activePendingItem.proteinG"
                type="number"
                step="0.1"
                min="0"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">碳水 (g)</label>
              <input
                v-model.number="activePendingItem.carbsG"
                type="number"
                step="0.1"
                min="0"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">脂肪 (g)</label>
              <input
                v-model.number="activePendingItem.fatG"
                type="number"
                step="0.1"
                min="0"
                class="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
          </div>

          <p v-if="activePendingItem.notes" class="text-[11px] text-slate-400">
            {{ activePendingItem.notes }}
          </p>
        </div>
      </div>
    </section>

    <!-- Tool Switcher (3 split tools below the list) -->
    <div class="grid grid-cols-3 gap-2 bg-slate-200/70 p-1 rounded-2xl">
      <button
        type="button"
        @click="activeMode = 'ai_image'"
        class="py-2.5 px-3 rounded-xl text-xs sm:text-sm font-semibold transition flex items-center justify-center gap-1.5"
        :class="
          activeMode === 'ai_image'
            ? 'bg-white text-emerald-700 shadow-xs'
            : 'text-slate-600 hover:text-slate-900'
        "
      >
        <Camera class="w-4 h-4 shrink-0" />
        <span>AI 估算</span>
      </button>
      <button
        type="button"
        @click="activeMode = 'ai_text'"
        class="py-2.5 px-3 rounded-xl text-xs sm:text-sm font-semibold transition flex items-center justify-center gap-1.5"
        :class="
          activeMode === 'ai_text'
            ? 'bg-white text-emerald-700 shadow-xs'
            : 'text-slate-600 hover:text-slate-900'
        "
      >
        <Sparkles class="w-4 h-4 shrink-0" />
        <span>文字识别</span>
      </button>
      <button
        type="button"
        @click="activeMode = 'library'"
        class="py-2.5 px-3 rounded-xl text-xs sm:text-sm font-semibold transition flex items-center justify-center gap-1.5"
        :class="
          activeMode === 'library'
            ? 'bg-white text-emerald-700 shadow-xs'
            : 'text-slate-600 hover:text-slate-900'
        "
      >
        <Utensils class="w-4 h-4 shrink-0" />
        <span>食品库点选</span>
      </button>
    </div>

    <!-- Tool 1: AI Image Estimation -->
    <section
      v-if="activeMode === 'ai_image'"
      class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-4"
    >
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="font-semibold text-sm text-slate-900">上传餐食照片，AI 自动识别并估算营养</h2>
          <p class="text-xs text-slate-400 mt-0.5">
            拍一盘菜、便当、饮品或外卖，自动拆解食物项并估算克重、热量与宏量营养素
          </p>
        </div>
        <span class="hidden sm:inline-flex items-center gap-1 text-[11px] text-slate-400">
          <ClipboardPaste class="w-3.5 h-3.5" />
          支持 Ctrl+V 粘贴截图
        </span>
      </div>

      <input
        v-model="imageHint"
        type="text"
        :disabled="estimatingImage"
        placeholder="补充提示（选填，如：米饭半碗约100g、水煮少油）"
        class="w-full px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
      />

      <div
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDrop"
        class="rounded-2xl border-2 border-dashed p-6 sm:p-8 text-center transition-all"
        :class="
          isDragging
            ? 'border-emerald-500 bg-emerald-50/60'
            : 'border-slate-200 bg-slate-50/50 hover:border-emerald-400/70'
        "
      >
        <input
          ref="fileInputRef"
          type="file"
          accept="image/*"
          class="hidden"
          @change="handleFileInputChange"
        />
        <input
          ref="cameraInputRef"
          type="file"
          accept="image/*"
          capture="environment"
          class="hidden"
          @change="handleFileInputChange"
        />

        <div v-if="estimatingImage" class="flex flex-col items-center gap-3 py-2">
          <img
            v-if="previewUrl"
            :src="previewUrl"
            alt="待估算食物"
            class="w-32 h-32 object-cover rounded-xl border border-slate-200"
          />
          <div class="inline-flex items-center gap-2 text-sm font-medium text-emerald-700">
            <Loader2 class="w-4 h-4 animate-spin" />
            <span>AI 正在识别食物并估算热量与营养素...</span>
          </div>
        </div>

        <div v-else class="space-y-3">
          <img
            v-if="previewUrl"
            :src="previewUrl"
            alt="已上传食物"
            class="w-32 h-32 object-cover rounded-xl border border-slate-200 mx-auto"
          />
          <p class="text-sm font-medium text-slate-700">
            拖拽餐食照片到这里，或点击下方按钮拍照/上传
          </p>
          <div class="flex flex-wrap items-center justify-center gap-2.5">
            <button
              type="button"
              @click="cameraInputRef?.click()"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700"
            >
              <Camera class="w-4 h-4" />
              <span>拍食物估算</span>
            </button>
            <button
              type="button"
              @click="fileInputRef?.click()"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white border border-slate-200 text-slate-700 text-xs sm:text-sm font-medium hover:bg-slate-50"
            >
              <Upload class="w-4 h-4" />
              <span>选择图片</span>
            </button>
          </div>
        </div>
      </div>

      <p v-if="imageSummaryNotes" class="text-xs text-slate-500 bg-slate-50 px-3 py-2 rounded-xl">
        AI 说明：{{ imageSummaryNotes }}
      </p>
    </section>

    <!-- Tool 2: Natural Language AI Text Recognition -->
    <section
      v-else-if="activeMode === 'ai_text'"
      class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3"
    >
      <div>
        <h2 class="font-semibold text-sm text-slate-900">自然语言文字识别（AI 自动匹配食品库并计算）</h2>
        <p class="text-xs text-slate-400 mt-0.5">
          输入食物和份量（如：<code class="px-1 py-0.5 bg-slate-100 rounded">燕麦120g 火腿200g 牛奶250ml</code>），优先按「食品库」已入库食品计算，库内没有的由 AI 检索营养数据估算。
        </p>
      </div>

      <div class="flex flex-col sm:flex-row gap-2.5">
        <textarea
          v-model="textQuery"
          rows="3"
          :disabled="parsingText"
          placeholder="例如：燕麦120g 火腿200g 两个水煮蛋 无糖豆浆300ml"
          class="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20 resize-none"
          @keydown.ctrl.enter.prevent="handleParseNaturalText"
        ></textarea>
        <button
          type="button"
          :disabled="parsingText"
          @click="handleParseNaturalText"
          class="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45 shrink-0"
        >
          <Loader2 v-if="parsingText" class="w-4 h-4 animate-spin" />
          <Sparkles v-else class="w-4 h-4" />
          <span>{{ parsingText ? '识别计算中...' : 'AI 自动计算' }}</span>
        </button>
      </div>
    </section>

    <!-- Tool 3: Food Library Picker with Search & Filters -->
    <section
      v-else
      class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-4"
    >
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <Utensils class="w-4 h-4 text-emerald-600" />
          <h2 class="font-semibold text-sm text-slate-900">
            从食品库选择
            <span class="text-xs font-normal text-slate-400 ml-1">({{ filteredLibraryFoods.length }})</span>
          </h2>
        </div>
        <button
          type="button"
          @click="handleAddBlankManualItem"
          class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 self-start sm:self-auto"
        >
          <Plus class="w-3.5 h-3.5" />
          <span>手动新增空白食物</span>
        </button>
      </div>

      <!-- Search + Category Dropdown on the right -->
      <div class="flex flex-col sm:flex-row gap-2">
        <div class="relative flex-1">
          <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            v-model="librarySearch"
            type="text"
            placeholder="搜索已入库食品名称、品牌或备注..."
            class="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200/80 text-sm"
          />
        </div>
        <select
          v-model="libraryCategory"
          class="px-3 py-2 rounded-xl border border-slate-200/80 bg-white text-sm text-slate-700 sm:w-40 shrink-0"
        >
          <option value="all">全部分类</option>
          <option v-for="cat in FOOD_CATEGORIES" :key="cat" :value="cat">
            {{ FOOD_CATEGORY_LABELS[cat] }}
          </option>
        </select>
      </div>

      <!-- Fixed-size list box, one spacious detailed row per food -->
      <div class="h-80 overflow-y-auto rounded-xl border border-slate-200/80 bg-slate-50/30">
        <div v-if="loadingFoods" class="h-full flex items-center justify-center text-sm text-slate-400">
          加载食品库中...
        </div>
        <div
          v-else-if="filteredLibraryFoods.length === 0"
          class="h-full flex items-center justify-center text-sm text-slate-400"
        >
          暂无符合条件的食品
        </div>
        <div v-else class="divide-y divide-slate-100 bg-white">
          <button
            v-for="food in filteredLibraryFoods"
            :key="food.id"
            type="button"
            @click="handleAppendLibraryFood(food)"
            class="w-full min-h-[72px] px-4 py-3 text-left hover:bg-emerald-50/50 transition flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
          >
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex flex-wrap items-center gap-2">
                <span
                  class="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-md shrink-0"
                  :class="TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].badgeClass"
                >
                  <span
                    class="w-1.5 h-1.5 rounded-full"
                    :class="TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].dotClass"
                  ></span>
                  <span>{{ TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].shortLabel }}</span>
                </span>
                <span class="text-sm font-semibold text-slate-900 truncate">
                  {{ food.name }}
                </span>
                <span v-if="food.brand" class="text-xs text-slate-400 shrink-0">
                  {{ food.brand }}
                </span>
                <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 shrink-0">
                  {{ FOOD_CATEGORY_LABELS[food.category] }}
                </span>
              </div>

              <div class="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <span class="font-medium text-slate-600">{{ formatBasisLabel(food) }}</span>
                <span v-if="food.servingSize" class="text-slate-400">
                  · 单份 {{ food.servingSize }}{{ food.servingUnit }}
                </span>
                <span v-if="food.eatCount > 0" class="text-slate-400">
                  · 吃过 {{ food.eatCount }} 次
                </span>
                <span v-if="food.notes" class="text-slate-400 truncate max-w-xs">
                  · {{ food.notes }}
                </span>
              </div>
            </div>

            <div class="flex flex-wrap items-center justify-between sm:justify-end gap-2 shrink-0">
              <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span class="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium">
                  蛋白 {{ food.proteinG }}g
                </span>
                <span class="px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 font-medium">
                  碳水 {{ food.carbsG }}g
                </span>
                <span class="px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 font-medium">
                  脂肪 {{ food.fatG }}g
                </span>
                <span v-if="food.sodiumMg != null" class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                  钠 {{ food.sodiumMg }}mg
                </span>
              </div>

              <div class="text-right min-w-[78px]">
                <div class="text-sm font-bold text-slate-900">{{ food.calories }} kcal</div>
                <div v-if="food.energyKj" class="text-[10px] text-slate-400">
                  {{ food.energyKj }} kJ
                </div>
              </div>

              <span class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-medium">
                <Plus class="w-3.5 h-3.5" />
                <span>加入</span>
              </span>
            </div>
          </button>
        </div>
      </div>
    </section>

    <AiImportConfigModal
      :open="showConfigModal"
      :config="configStatus"
      @close="showConfigModal = false"
      @updated="configStatus = $event"
    />
  </div>
</template>
