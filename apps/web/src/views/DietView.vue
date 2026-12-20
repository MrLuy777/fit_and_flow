<script setup lang="ts">
import { Utensils } from 'lucide-vue-next';

const plannedFeatures = [
  '常见食物库与自定义菜品营养成分（热量 / 蛋白质 / 碳水 / 脂肪）',
  '每日三餐与加餐记录、热量目标进度条',
  '宏量营养素比例与每周饮食趋势统计',
];
</script>

<template>
  <div class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900">饮食营养</h1>
      <p class="text-sm text-slate-500 mt-1">
        记录每日三餐与加餐，追踪热量与宏量营养素摄入。
      </p>
    </div>

    <div class="bg-white rounded-2xl border border-dashed border-slate-300 p-6 sm:p-8 space-y-4">
      <div
        class="w-11 h-11 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center"
      >
        <Utensils class="w-5 h-5" />
      </div>
      <div>
        <h2 class="font-semibold text-slate-800">模块架构已就绪，待接入 FastAPI 与 SQLite</h2>
        <p class="text-sm text-slate-500 mt-1">
          后续在 <code class="px-1.5 py-0.5 bg-slate-100 rounded text-xs">apps/api/app/modules/</code> 新增路由与数据库迁移即可接入。
        </p>
      </div>
      <ul class="space-y-1.5 text-sm text-slate-600 list-disc list-inside">
        <li v-for="item in plannedFeatures" :key="item">{{ item }}</li>
      </ul>
    </div>
  </div>
</template>
