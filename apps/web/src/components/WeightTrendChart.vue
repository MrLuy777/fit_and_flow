<script setup lang="ts">
import { ChevronDown, ChevronUp, Scale, Trash2 } from 'lucide-vue-next';
import { computed, ref, watch } from 'vue';
import { WEIGHT_RANGE_OPTIONS } from '../lib/diet';
import type { BodyWeightHistory, BodyWeightItem, WeightRange } from '../types/api';

const props = defineProps<{
  history: BodyWeightHistory | null;
  activeRange: WeightRange;
  loading?: boolean;
  compact?: boolean;
  title?: string;
}>();

const emit = defineEmits<{
  (e: 'changeRange', range: WeightRange): void;
  (e: 'deleteWeight', item: BodyWeightItem): void;
}>();

const showTable = ref(false);
const hoveredIndex = ref<number | null>(null);

watch(
  () => props.history?.items.length,
  () => {
    hoveredIndex.value = null;
  }
);

const items = computed(() => props.history?.items ?? []);
const stats = computed(() => props.history?.stats);

const SVG_W = 640;
const SVG_H = 190;
const PAD_L = 42;
const PAD_R = 16;
const PAD_T = 18;
const PAD_B = 28;

const yBounds = computed(() => {
  if (items.value.length === 0) return { min: 50, max: 80 };
  const vals = items.value.map((i) => i.weightKg);
  const rawMin = Math.min(...vals);
  const rawMax = Math.max(...vals);
  const span = rawMax - rawMin;
  const pad = span < 1 ? 1.5 : span * 0.2;
  return {
    min: Math.floor((rawMin - pad) * 10) / 10,
    max: Math.ceil((rawMax + pad) * 10) / 10,
  };
});

const points = computed(() => {
  const list = items.value;
  if (list.length === 0) return [];
  const plotW = SVG_W - PAD_L - PAD_R;
  const plotH = SVG_H - PAD_T - PAD_B;
  const { min, max } = yBounds.value;
  const ySpan = Math.max(0.5, max - min);

  return list.map((item, idx) => {
    const x =
      list.length === 1
        ? PAD_L + plotW / 2
        : PAD_L + (idx / (list.length - 1)) * plotW;
    const y = PAD_T + ((max - item.weightKg) / ySpan) * plotH;
    return {
      x: Math.round(x * 10) / 10,
      y: Math.round(y * 10) / 10,
      item,
    };
  });
});

const polylinePoints = computed(() =>
  points.value.map((p) => `${p.x},${p.y}`).join(' ')
);

const areaPath = computed(() => {
  if (points.value.length < 2) return '';
  const first = points.value[0];
  const last = points.value[points.value.length - 1];
  const baseY = SVG_H - PAD_B;
  const linePart = points.value.map((p) => `L ${p.x} ${p.y}`).join(' ');
  return `M ${first.x} ${baseY} ${linePart} L ${last.x} ${baseY} Z`;
});

const yTicks = computed(() => {
  const { min, max } = yBounds.value;
  const mid = Math.round(((min + max) / 2) * 10) / 10;
  return [
    { val: max, y: PAD_T },
    { val: mid, y: PAD_T + (SVG_H - PAD_T - PAD_B) / 2 },
    { val: min, y: SVG_H - PAD_B },
  ];
});

const activePoint = computed(() => {
  if (points.value.length === 0) return null;
  if (hoveredIndex.value !== null && points.value[hoveredIndex.value]) {
    return points.value[hoveredIndex.value];
  }
  return points.value[points.value.length - 1];
});

const reversedItems = computed(() => [...items.value].reverse());
</script>

<template>
  <section class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3.5 flex flex-col justify-between">
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
      <div class="flex items-center gap-2">
        <div
          v-if="!compact"
          class="w-8 h-8 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center"
        >
          <Scale class="w-4 h-4" />
        </div>
        <div>
          <h2 class="font-semibold text-sm text-slate-900">
            {{ title || (compact ? '近 15 天体重变化' : '历史体重变化') }}
          </h2>
          <p v-if="!compact" class="text-xs text-slate-400">
            支持按不同时间刻度查看体重曲线与区间变化
          </p>
        </div>
      </div>

      <!-- Compact inline stats -->
      <div
        v-if="compact && stats && stats.count > 0"
        class="flex flex-wrap items-center gap-1.5 text-[11px]"
      >
        <span
          class="px-2 py-0.5 rounded-full font-medium"
          :class="
            (stats.changeKg ?? 0) < 0
              ? 'bg-emerald-50 text-emerald-700'
              : (stats.changeKg ?? 0) > 0
                ? 'bg-amber-50 text-amber-700'
                : 'bg-slate-100 text-slate-600'
          "
        >
          15天 {{
            stats.changeKg === null
              ? '—'
              : `${stats.changeKg > 0 ? '+' : ''}${stats.changeKg} kg`
          }}
        </span>
        <span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
          低 {{ stats.minKg }} · 高 {{ stats.maxKg }} kg
        </span>
      </div>

      <!-- Timeframe selector (full mode only) -->
      <div
        v-if="!compact"
        class="inline-flex items-center bg-slate-100 p-1 rounded-xl self-start sm:self-auto"
      >
        <button
          v-for="opt in WEIGHT_RANGE_OPTIONS"
          :key="opt.key"
          type="button"
          @click="emit('changeRange', opt.key)"
          class="px-2.5 py-1 rounded-lg text-xs font-medium transition"
          :class="
            activeRange === opt.key
              ? 'bg-white text-emerald-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          {{ opt.label }}
        </button>
      </div>
    </div>

    <!-- Range stats (full mode) -->
    <div
      v-if="!compact && stats && stats.count > 0"
      class="grid grid-cols-2 sm:grid-cols-4 gap-2.5"
    >
      <div class="rounded-xl bg-slate-50 px-3 py-2 border border-slate-200/60">
        <div class="text-[11px] text-slate-400">区间变化</div>
        <div
          class="text-sm font-bold mt-0.5"
          :class="
            (stats.changeKg ?? 0) < 0
              ? 'text-emerald-700'
              : (stats.changeKg ?? 0) > 0
                ? 'text-amber-600'
                : 'text-slate-800'
          "
        >
          {{
            stats.changeKg === null
              ? '—'
              : `${stats.changeKg > 0 ? '+' : ''}${stats.changeKg} kg`
          }}
        </div>
      </div>
      <div class="rounded-xl bg-slate-50 px-3 py-2 border border-slate-200/60">
        <div class="text-[11px] text-slate-400">区间最低</div>
        <div class="text-sm font-bold text-slate-800 mt-0.5">{{ stats.minKg }} kg</div>
      </div>
      <div class="rounded-xl bg-slate-50 px-3 py-2 border border-slate-200/60">
        <div class="text-[11px] text-slate-400">区间最高</div>
        <div class="text-sm font-bold text-slate-800 mt-0.5">{{ stats.maxKg }} kg</div>
      </div>
      <div class="rounded-xl bg-slate-50 px-3 py-2 border border-slate-200/60">
        <div class="text-[11px] text-slate-400">区间均值（{{ stats.count }} 条）</div>
        <div class="text-sm font-bold text-slate-800 mt-0.5">{{ stats.avgKg }} kg</div>
      </div>
    </div>

    <!-- Chart -->
    <div v-if="loading && items.length === 0" class="py-10 text-center text-xs text-slate-400">
      加载体重数据中...
    </div>

    <div
      v-else-if="items.length === 0"
      class="rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400"
      :class="compact ? 'py-8' : 'py-10'"
    >
      {{ compact ? '近 15 天暂无体重记录，在左侧录入即可生成走势' : '当前时间刻度内暂无体重记录，可在饮食营养页面录入体重' }}
    </div>

    <div v-else class="space-y-1.5">
      <!-- Active point pill -->
      <div v-if="activePoint" class="flex items-center justify-between text-xs px-1">
        <span class="text-slate-500">
          {{ compact ? '数据点：' : '选中日期：' }}<strong class="text-slate-800">{{ activePoint.item.logDate }}</strong>
        </span>
        <span class="font-semibold text-emerald-700">
          {{ activePoint.item.weightKg }} kg
        </span>
      </div>

      <div class="w-full overflow-hidden">
        <svg
          :viewBox="`0 0 ${SVG_W} ${SVG_H}`"
          class="w-full select-none overflow-visible"
          :class="compact ? 'h-32 sm:h-36' : 'h-44 sm:h-48'"
        >
          <defs>
            <linearGradient id="weightAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#10b981" stop-opacity="0.22" />
              <stop offset="100%" stop-color="#10b981" stop-opacity="0.01" />
            </linearGradient>
          </defs>

          <!-- Horizontal gridlines & labels -->
          <g v-for="tick in yTicks" :key="tick.val">
            <line
              :x1="PAD_L"
              :y1="tick.y"
              :x2="SVG_W - PAD_R"
              :y2="tick.y"
              stroke="#e2e8f0"
              stroke-dasharray="3 3"
            />
            <text
              :x="PAD_L - 6"
              :y="tick.y + 3.5"
              text-anchor="end"
              class="fill-slate-400 text-[10px]"
            >
              {{ tick.val }}
            </text>
          </g>

          <!-- Area fill -->
          <path v-if="areaPath" :d="areaPath" fill="url(#weightAreaGrad)" />

          <!-- Line -->
          <polyline
            v-if="points.length >= 2"
            :points="polylinePoints"
            fill="none"
            stroke="#059669"
            stroke-width="2.5"
            stroke-linecap="round"
            stroke-linejoin="round"
          />

          <!-- Points -->
          <g
            v-for="(pt, idx) in points"
            :key="pt.item.id"
            class="cursor-pointer"
            @mouseenter="hoveredIndex = idx"
            @click="hoveredIndex = idx"
          >
            <circle :cx="pt.x" :cy="pt.y" r="10" fill="transparent" />
            <circle
              :cx="pt.x"
              :cy="pt.y"
              :r="activePoint?.item.id === pt.item.id ? 5 : 3.5"
              :fill="activePoint?.item.id === pt.item.id ? '#059669' : '#ffffff'"
              stroke="#059669"
              stroke-width="2"
            />
          </g>

          <!-- X-axis start/end labels -->
          <text
            v-if="points.length >= 1"
            :x="points[0].x"
            :y="SVG_H - 6"
            :text-anchor="points.length === 1 ? 'middle' : 'start'"
            class="fill-slate-400 text-[10px]"
          >
            {{ points[0].item.logDate.slice(5) }}
          </text>
          <text
            v-if="points.length >= 3"
            :x="points[Math.floor(points.length / 2)].x"
            :y="SVG_H - 6"
            text-anchor="middle"
            class="fill-slate-400 text-[10px]"
          >
            {{ points[Math.floor(points.length / 2)].item.logDate.slice(5) }}
          </text>
          <text
            v-if="points.length >= 2"
            :x="points[points.length - 1].x"
            :y="SVG_H - 6"
            text-anchor="end"
            class="fill-slate-400 text-[10px]"
          >
            {{ points[points.length - 1].item.logDate.slice(5) }}
          </text>
        </svg>
      </div>

      <!-- Collapsible history list (full mode only) -->
      <div v-if="!compact" class="pt-1 border-t border-slate-100">
        <button
          type="button"
          @click="showTable = !showTable"
          class="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
        >
          <component :is="showTable ? ChevronUp : ChevronDown" class="w-3.5 h-3.5" />
          <span>{{ showTable ? '收起体重记录明细' : `查看体重记录明细 (${items.length})` }}</span>
        </button>

        <div
          v-if="showTable"
          class="mt-2.5 max-h-48 overflow-y-auto divide-y divide-slate-100 border border-slate-200/70 rounded-xl"
        >
          <div
            v-for="row in reversedItems"
            :key="row.id"
            class="px-3 py-2 flex items-center justify-between text-xs hover:bg-slate-50"
          >
            <div class="flex items-center gap-3">
              <span class="font-medium text-slate-700">{{ row.logDate }}</span>
              <span class="font-semibold text-emerald-700">{{ row.weightKg }} kg</span>
              <span v-if="row.notes" class="text-slate-400">{{ row.notes }}</span>
            </div>
            <button
              type="button"
              @click="emit('deleteWeight', row)"
              class="p-1 rounded text-slate-300 hover:text-rose-600 hover:bg-rose-50"
              title="删除这条记录"
            >
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
