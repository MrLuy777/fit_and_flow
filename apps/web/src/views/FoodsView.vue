<script setup lang="ts">
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  ClipboardPaste,
  Image as ImageIcon,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  ScanLine,
  Search,
  Settings,
  Sparkles,
  Trash2,
  Upload,
  Utensils,
  X,
} from 'lucide-vue-next';
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import AiImportConfigModal from '../components/AiImportConfigModal.vue';
import FoodFormModal from '../components/FoodFormModal.vue';
import LogFoodModal from '../components/LogFoodModal.vue';
import {
  deleteFood,
  FOOD_CATEGORIES,
  FOOD_CATEGORY_LABELS,
  formatBasisLabel,
  getTodayIsoDate,
  importFoodFromImage,
  listFoods,
  nextTrafficLight,
  reanalyzeFood,
  TRAFFIC_LIGHT_META,
  TRAFFIC_LIGHTS,
  updateFood,
} from '../lib/diet';
import { getImportConfig } from '../modules/ai-import/api';
import type {
  FoodCategory,
  FoodImportResult,
  FoodItem,
  ImportConfigStatus,
  TrafficLight,
} from '../types/api';

const foods = ref<FoodItem[]>([]);
const loading = ref(true);
const errorMessage = ref<string | null>(null);
const infoNotice = ref<string | null>(null);

const searchQuery = ref('');
const activeCategory = ref<'all' | FoodCategory>('all');
const activeTrafficLight = ref<'all' | TrafficLight>('all');

// Upload & vision recognition state
const hintName = ref('');
const isDragging = ref(false);
const recognizing = ref(false);
const previewUrl = ref<string | null>(null);
const lastImported = ref<FoodImportResult | null>(null);
const lastFailedFile = ref<File | null>(null);
const reanalyzingId = ref<number | null>(null);

const fileInputRef = ref<HTMLInputElement | null>(null);
const cameraInputRef = ref<HTMLInputElement | null>(null);

// Modals
const showFormModal = ref(false);
const editingFood = ref<FoodItem | null>(null);
const showLogModal = ref(false);
const loggingFood = ref<FoodItem | null>(null);
const zoomImageUrl = ref<string | null>(null);
const zoomImageTitle = ref<string>('');

const configStatus = ref<ImportConfigStatus>({
  hasAiKey: false,
  provider: 'gemini',
  model: '',
  baseUrl: '',
});
const showConfigModal = ref(false);

async function loadData() {
  loading.value = true;
  try {
    const [foodList, cfg] = await Promise.all([listFoods(), getImportConfig()]);
    foods.value = foodList;
    configStatus.value = cfg;
    errorMessage.value = null;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载食品库失败';
  } finally {
    loading.value = false;
  }
}

function revokePreview() {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = null;
  }
}

async function processImageFile(file: File) {
  if (!file.type.startsWith('image/') && !/\.(jpg|jpeg|png|webp|heic|heif)$/i.test(file.name)) {
    errorMessage.value = '请选择有效的图片文件（jpg / png / webp / heic）';
    return;
  }

  lastFailedFile.value = null;
  revokePreview();
  previewUrl.value = URL.createObjectURL(file);
  recognizing.value = true;
  errorMessage.value = null;
  infoNotice.value = null;

  try {
    const result = await importFoodFromImage({
      file,
      hintName: hintName.value.trim(),
      autoLog: false,
    });
    lastImported.value = result;
    hintName.value = '';
    foods.value = [result.food, ...foods.value.filter((f) => f.id !== result.food.id)];
    infoNotice.value = `「${result.food.name}」已自动入库！`;
  } catch (err) {
    lastFailedFile.value = file;
    errorMessage.value = err instanceof Error ? err.message : '识别或入库失败';
  } finally {
    recognizing.value = false;
    revokePreview();
  }
}

async function handleRetryUpload() {
  if (lastFailedFile.value) {
    await processImageFile(lastFailedFile.value);
  }
}

function handleFileInputChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (file) {
    processImageFile(file);
  }
}

function handleDrop(event: DragEvent) {
  isDragging.value = false;
  const file = event.dataTransfer?.files?.[0];
  if (file) {
    processImageFile(file);
  }
}

function handlePaste(event: ClipboardEvent) {
  const items = event.clipboardData?.items;
  if (!items) return;
  for (const item of items) {
    if (item.type.startsWith('image/')) {
      const file = item.getAsFile();
      if (file) {
        event.preventDefault();
        processImageFile(file);
        return;
      }
    }
  }
}

onMounted(() => {
  loadData();
  window.addEventListener('paste', handlePaste);
});

onBeforeUnmount(() => {
  window.removeEventListener('paste', handlePaste);
  revokePreview();
});

const filteredFoods = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return foods.value.filter((item) => {
    if (activeCategory.value !== 'all' && item.category !== activeCategory.value) {
      return false;
    }
    if (activeTrafficLight.value !== 'all' && item.trafficLight !== activeTrafficLight.value) {
      return false;
    }
    if (!q) return true;
    return (
      item.name.toLowerCase().includes(q) ||
      item.brand.toLowerCase().includes(q) ||
      item.notes.toLowerCase().includes(q)
    );
  });
});

function openCreateModal() {
  editingFood.value = null;
  showFormModal.value = true;
}

function openEditModal(food: FoodItem) {
  editingFood.value = food;
  showFormModal.value = true;
}

function handleFoodSaved(saved: FoodItem) {
  const idx = foods.value.findIndex((f) => f.id === saved.id);
  if (idx !== -1) {
    foods.value[idx] = saved;
  } else {
    foods.value.unshift(saved);
  }
  if (lastImported.value?.food.id === saved.id) {
    lastImported.value = { ...lastImported.value, food: saved };
  }
}

async function handleCycleTrafficLight(food: FoodItem) {
  const target = nextTrafficLight(food.trafficLight || 'yellow');
  try {
    const updated = await updateFood(food.id, { trafficLight: target });
    handleFoodSaved(updated);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '更新红黄绿灯失败';
  }
}

async function handleReanalyze(food: FoodItem) {
  reanalyzingId.value = food.id;
  errorMessage.value = null;
  try {
    const updated = await reanalyzeFood(food.id, food.name);
    handleFoodSaved(updated);
    infoNotice.value = `已重新识别并更新「${updated.name}」的营养成分`;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '重新识别失败';
  } finally {
    reanalyzingId.value = null;
  }
}

async function handleDelete(food: FoodItem) {
  if (!window.confirm(`确定删除「${food.name}」吗？已有的饮食历史记录仍会保留名称与数值。`)) {
    return;
  }
  try {
    await deleteFood(food.id);
    foods.value = foods.value.filter((f) => f.id !== food.id);
    if (lastImported.value?.food.id === food.id) {
      lastImported.value = null;
    }
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除食品失败';
  }
}

function openLogModal(food: FoodItem) {
  loggingFood.value = food;
  showLogModal.value = true;
}

function handleFoodLogged() {
  infoNotice.value = '已记录到今日饮食！';
  loadData();
}

function openZoom(url: string, title: string) {
  zoomImageUrl.value = url;
  zoomImageTitle.value = title;
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">食品入库</h1>
        <p class="text-sm text-slate-500 mt-1">
          拍一下食物背面的营养成分表（或直接截图粘贴），AI 自动识别能量与宏量营养素并存入食品库。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          @click="showConfigModal = true"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          <Settings class="w-3.5 h-3.5 text-slate-500" />
          <span>AI 模型设置</span>
          <span
            class="w-1.5 h-1.5 rounded-full"
            :class="configStatus.hasAiKey ? 'bg-emerald-500' : 'bg-amber-500'"
          ></span>
        </button>
        <button
          type="button"
          @click="openCreateModal"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition"
        >
          <Plus class="w-4 h-4" />
          <span>手动录入</span>
        </button>
      </div>
    </div>

    <!-- Error / Notice -->
    <div
      v-if="errorMessage"
      class="flex items-start gap-2.5 p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      <AlertCircle class="w-4 h-4 mt-0.5 shrink-0" />
      <div class="flex-1">{{ errorMessage }}</div>
      <button
        v-if="lastFailedFile"
        type="button"
        :disabled="recognizing"
        @click="handleRetryUpload"
        class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-xs font-medium text-rose-700 hover:bg-rose-100 shrink-0 disabled:opacity-45"
      >
        <RefreshCw class="w-3.5 h-3.5" />
        <span>重试识别</span>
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

    <!-- Nutrition Label Photo Capture / Dropzone -->
    <section class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <div class="w-8 h-8 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
            <ScanLine class="w-4 h-4" />
          </div>
          <div>
            <h2 class="font-semibold text-sm text-slate-900">拍照 / 上传营养成分表自动入库</h2>
            <p class="text-xs text-slate-400">支持千焦(kJ)自动换算千卡(kcal)、每100g/100ml/每份识别</p>
          </div>
        </div>
        <span class="inline-flex items-center gap-1 text-[11px] text-slate-400">
          <ClipboardPaste class="w-3.5 h-3.5" />
          支持 Ctrl+V 粘贴截图
        </span>
      </div>

      <!-- Optional food name hint -->
      <div>
        <input
          v-model="hintName"
          type="text"
          :disabled="recognizing"
          placeholder="食品名称提示（选填，不填则由 AI 从图中识别）"
          class="w-full px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
        />
      </div>

      <!-- Dropzone -->
      <div
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDrop"
        class="relative rounded-2xl border-2 border-dashed p-6 sm:p-8 text-center transition-all"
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

        <div v-if="recognizing" class="flex flex-col items-center gap-3 py-2">
          <img
            v-if="previewUrl"
            :src="previewUrl"
            alt="待识别图片"
            class="w-28 h-28 object-cover rounded-xl border border-slate-200 shadow-xs"
          />
          <div class="inline-flex items-center gap-2 text-sm font-medium text-emerald-700">
            <Loader2 class="w-4 h-4 animate-spin" />
            <span>AI 正在识别营养成分表并自动入库...</span>
          </div>
        </div>

        <div v-else class="space-y-3">
          <div class="w-12 h-12 rounded-2xl bg-white border border-slate-200/80 text-emerald-600 flex items-center justify-center mx-auto shadow-2xs">
            <Sparkles class="w-5 h-5" />
          </div>
          <div>
            <p class="text-sm font-medium text-slate-700">
              拖拽营养成分表图片到这里，或点击下方按钮选择/拍照
            </p>
            <p class="text-xs text-slate-400 mt-1">
              支持 JPG / PNG / WebP / HEIC，上传后无需二次确认直接入库
            </p>
          </div>
          <div class="flex flex-wrap items-center justify-center gap-2.5 pt-1">
            <button
              type="button"
              @click="cameraInputRef?.click()"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs sm:text-sm font-medium hover:bg-emerald-700 transition"
            >
              <Camera class="w-4 h-4" />
              <span>拍一下成分表</span>
            </button>
            <button
              type="button"
              @click="fileInputRef?.click()"
              class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white border border-slate-200 text-slate-700 text-xs sm:text-sm font-medium hover:bg-slate-50 transition"
            >
              <Upload class="w-4 h-4" />
              <span>从相册/文件上传</span>
            </button>
          </div>
        </div>
      </div>

      <!-- Newly imported highlight card -->
      <div
        v-if="lastImported"
        class="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-3"
      >
        <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
          <div class="flex items-start gap-3">
            <button
              v-if="lastImported.food.imageUrl"
              type="button"
              @click="openZoom(lastImported.food.imageUrl!, lastImported.food.name)"
              class="w-16 h-16 rounded-xl overflow-hidden border border-emerald-200 shrink-0 bg-white hover:opacity-90 transition"
            >
              <img
                :src="lastImported.food.imageUrl"
                :alt="lastImported.food.name"
                class="w-full h-full object-cover"
              />
            </button>
            <div>
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-600 text-white">
                  刚刚自动入库
                </span>
                <button
                  type="button"
                  @click="handleCycleTrafficLight(lastImported.food)"
                  title="点击切换红黄绿灯"
                  class="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-0.5 rounded-full transition"
                  :class="TRAFFIC_LIGHT_META[lastImported.food.trafficLight || 'yellow'].badgeClass"
                >
                  <span
                    class="w-2 h-2 rounded-full"
                    :class="TRAFFIC_LIGHT_META[lastImported.food.trafficLight || 'yellow'].dotClass"
                  ></span>
                  <span>{{ TRAFFIC_LIGHT_META[lastImported.food.trafficLight || 'yellow'].label }}</span>
                </button>
                <span class="text-xs px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-600">
                  {{ FOOD_CATEGORY_LABELS[lastImported.food.category] }}
                </span>
                <span class="text-xs text-slate-500">
                  基准：{{ formatBasisLabel(lastImported.food) }}
                </span>
              </div>
              <h3 class="text-base font-bold text-slate-900 mt-1">
                {{ lastImported.food.name }}
                <span v-if="lastImported.food.brand" class="text-xs font-normal text-slate-500 ml-1">
                  （{{ lastImported.food.brand }}）
                </span>
              </h3>
              <p v-if="lastImported.food.notes" class="text-xs text-slate-500 mt-0.5">
                {{ lastImported.food.notes }}
              </p>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 shrink-0">
            <button
              type="button"
              @click="openEditModal(lastImported.food)"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs text-slate-700 hover:bg-slate-50"
            >
              <Pencil class="w-3.5 h-3.5" />
              <span>微调数值</span>
            </button>
            <button
              type="button"
              @click="openLogModal(lastImported.food)"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
            >
              <Utensils class="w-3.5 h-3.5" />
              <span>记入饮食</span>
            </button>
          </div>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-6 gap-2">
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">热量</div>
            <div class="text-sm font-bold text-slate-900">{{ lastImported.food.calories }} kcal</div>
            <div v-if="lastImported.food.energyKj" class="text-[10px] text-slate-400">
              {{ lastImported.food.energyKj }} kJ
            </div>
          </div>
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">蛋白质</div>
            <div class="text-sm font-bold text-emerald-700">{{ lastImported.food.proteinG }} g</div>
          </div>
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">脂肪</div>
            <div class="text-sm font-bold text-rose-600">{{ lastImported.food.fatG }} g</div>
          </div>
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">碳水化合物</div>
            <div class="text-sm font-bold text-amber-600">{{ lastImported.food.carbsG }} g</div>
          </div>
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">膳食纤维 / 糖</div>
            <div class="text-xs font-semibold text-slate-700 mt-0.5">
              {{ lastImported.food.fiberG != null ? `${lastImported.food.fiberG}g 纤维` : '—' }}
              <span v-if="lastImported.food.sugarG != null"> / {{ lastImported.food.sugarG }}g 糖</span>
            </div>
          </div>
          <div class="bg-white rounded-xl p-2.5 border border-emerald-100">
            <div class="text-[11px] text-slate-400">钠</div>
            <div class="text-xs font-semibold text-slate-700 mt-0.5">
              {{ lastImported.food.sodiumMg != null ? `${lastImported.food.sodiumMg} mg` : '—' }}
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Food Library List -->
    <section class="space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <h2 class="text-base font-semibold text-slate-900">
          我的食品库
          <span class="text-xs font-normal text-slate-400 ml-1">({{ foods.length }})</span>
        </h2>
        <div class="relative w-full sm:w-64">
          <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索食品名称 / 品牌..."
            class="w-full pl-9 pr-3 py-2 rounded-xl bg-white border border-slate-200/80 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
          />
        </div>
      </div>

      <!-- Traffic light + Category filters -->
      <div class="flex flex-col sm:flex-row sm:items-center gap-2">
        <div class="flex gap-1.5 overflow-x-auto pb-1 sm:pb-0 shrink-0">
          <button
            type="button"
            @click="activeTrafficLight = 'all'"
            class="px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
            :class="
              activeTrafficLight === 'all'
                ? 'bg-slate-900 text-white'
                : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
            "
          >
            全部灯级
          </button>
          <button
            v-for="tl in TRAFFIC_LIGHTS"
            :key="tl"
            type="button"
            @click="activeTrafficLight = tl"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
            :class="
              activeTrafficLight === tl
                ? TRAFFIC_LIGHT_META[tl].activePillClass
                : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
            "
          >
            <span
              class="w-2 h-2 rounded-full"
              :class="activeTrafficLight === tl ? 'bg-white' : TRAFFIC_LIGHT_META[tl].dotClass"
            ></span>
            <span>{{ TRAFFIC_LIGHT_META[tl].shortLabel }}</span>
          </button>
        </div>

        <span class="hidden sm:inline-block w-px h-4 bg-slate-200"></span>

        <div class="flex gap-1.5 overflow-x-auto pb-1 sm:pb-0">
          <button
            type="button"
            @click="activeCategory = 'all'"
            class="px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
            :class="
              activeCategory === 'all'
                ? 'bg-slate-900 text-white'
                : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
            "
          >
            全部分类
          </button>
          <button
            v-for="cat in FOOD_CATEGORIES"
            :key="cat"
            type="button"
            @click="activeCategory = cat"
            class="px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
            :class="
              activeCategory === cat
                ? 'bg-slate-900 text-white'
                : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
            "
          >
            {{ FOOD_CATEGORY_LABELS[cat] }}
          </button>
        </div>
      </div>

      <div v-if="loading" class="bg-white rounded-2xl border border-slate-200/80 p-10 text-center text-sm text-slate-400">
        加载中...
      </div>

      <div
        v-else-if="filteredFoods.length === 0"
        class="bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center space-y-2"
      >
        <ImageIcon class="w-8 h-8 text-slate-300 mx-auto" />
        <p class="text-sm text-slate-500">
          {{ foods.length === 0 ? '食品库还是空的，快拍一张营养成分表试试吧！' : '没有符合条件的食品' }}
        </p>
      </div>

      <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <article
          v-for="food in filteredFoods"
          :key="food.id"
          class="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col justify-between gap-3 hover:border-slate-300 transition"
        >
          <div class="flex items-start gap-3">
            <button
              v-if="food.imageUrl"
              type="button"
              @click="openZoom(food.imageUrl!, food.name)"
              class="w-16 h-16 rounded-xl overflow-hidden border border-slate-200 shrink-0 bg-slate-50 hover:opacity-90 transition"
              title="点击查看大图"
            >
              <img :src="food.imageUrl" :alt="food.name" class="w-full h-full object-cover" />
            </button>
            <div
              v-else
              class="w-16 h-16 rounded-xl border border-slate-200/70 bg-slate-50 text-slate-300 flex items-center justify-center shrink-0"
            >
              <Utensils class="w-5 h-5" />
            </div>

            <div class="min-w-0 flex-1">
              <div class="flex items-start justify-between gap-2">
                <div class="min-w-0">
                  <h3 class="font-semibold text-sm text-slate-900 truncate">
                    {{ food.name }}
                  </h3>
                  <div class="flex flex-wrap items-center gap-1.5 mt-1">
                    <button
                      type="button"
                      @click="handleCycleTrafficLight(food)"
                      title="点击切换红黄绿灯"
                      class="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-md transition"
                      :class="TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].badgeClass"
                    >
                      <span
                        class="w-1.5 h-1.5 rounded-full"
                        :class="TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].dotClass"
                      ></span>
                      <span>{{ TRAFFIC_LIGHT_META[food.trafficLight || 'yellow'].shortLabel }}</span>
                    </button>
                    <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                      {{ FOOD_CATEGORY_LABELS[food.category] }}
                    </span>
                    <span v-if="food.brand" class="text-[11px] text-slate-400">
                      {{ food.brand }}
                    </span>
                    <span class="text-[11px] text-slate-400">
                      · {{ formatBasisLabel(food) }}
                    </span>
                  </div>
                </div>
                <div class="text-right shrink-0">
                  <div class="text-sm font-bold text-slate-900">{{ food.calories }} kcal</div>
                  <div v-if="food.energyKj" class="text-[10px] text-slate-400">
                    {{ food.energyKj }} kJ
                  </div>
                </div>
              </div>

              <div class="flex flex-wrap gap-1.5 mt-2.5 text-[11px]">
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
            </div>
          </div>

          <div class="flex items-center justify-between pt-2.5 border-t border-slate-100 text-xs">
            <span class="text-slate-400">
              {{ food.eatCount > 0 ? `已吃过 ${food.eatCount} 次` : '尚未记入饮食' }}
            </span>
            <div class="flex items-center gap-1">
              <button
                type="button"
                @click="openLogModal(food)"
                class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 font-medium hover:bg-emerald-100 transition"
              >
                <Plus class="w-3.5 h-3.5" />
                <span>记一笔</span>
              </button>
              <button
                v-if="food.hasImage"
                type="button"
                :disabled="reanalyzingId === food.id"
                @click="handleReanalyze(food)"
                title="用 AI 重新识别营养成分表"
                class="p-1.5 rounded-lg text-slate-400 hover:text-emerald-600 hover:bg-slate-100 disabled:opacity-40"
              >
                <RefreshCw
                  class="w-3.5 h-3.5"
                  :class="reanalyzingId === food.id ? 'animate-spin' : ''"
                />
              </button>
              <button
                type="button"
                @click="openEditModal(food)"
                title="编辑"
                class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <Pencil class="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                @click="handleDelete(food)"
                title="删除"
                class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
              >
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- Modals -->
    <FoodFormModal
      :open="showFormModal"
      :food="editingFood"
      @close="showFormModal = false"
      @saved="handleFoodSaved"
    />

    <LogFoodModal
      :open="showLogModal"
      :log-date="getTodayIsoDate()"
      :preselected-food="loggingFood"
      @close="showLogModal = false"
      @logged="handleFoodLogged"
    />

    <AiImportConfigModal
      :open="showConfigModal"
      :config="configStatus"
      @close="showConfigModal = false"
      @updated="configStatus = $event"
    />

    <!-- Image Zoom Modal -->
    <div
      v-if="zoomImageUrl"
      @click="zoomImageUrl = null"
      class="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center p-4"
    >
      <div @click.stop class="relative max-w-2xl w-full bg-white rounded-2xl overflow-hidden shadow-2xl">
        <div class="flex items-center justify-between px-4 py-3 border-b border-slate-100">
          <span class="font-medium text-sm text-slate-800">{{ zoomImageTitle }}</span>
          <button
            type="button"
            @click="zoomImageUrl = null"
            class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
        <div class="bg-slate-900 flex items-center justify-center max-h-[75vh] overflow-auto">
          <img :src="zoomImageUrl" :alt="zoomImageTitle" class="max-w-full max-h-[75vh] object-contain" />
        </div>
      </div>
    </div>
  </div>
</template>
