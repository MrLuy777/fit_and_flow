<script setup lang="ts">
import { ArrowUpRight, Check, Copy, Server, Smartphone, Wifi } from 'lucide-vue-next';
import { computed, onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';
import { apiRequest } from '../lib/api';
import { APP_MODULES } from '../modules/registry';
import type { SystemInfo, TaskItem } from '../types/api';

const sysInfo = ref<SystemInfo | null>(null);
const tasks = ref<TaskItem[]>([]);
const copiedUrl = ref<string | null>(null);

onMounted(async () => {
  try {
    const [info, taskList] = await Promise.all([
      apiRequest<SystemInfo>('/api/system/info'),
      apiRequest<TaskItem[]>('/api/tasks'),
    ]);
    sysInfo.value = info;
    tasks.value = taskList;
  } catch (err) {
    console.error(err);
  }
});

const pendingCount = computed(() => tasks.value.filter((t) => !t.completed).length);
const completedCount = computed(() => tasks.value.filter((t) => t.completed).length);
const completionRate = computed(() => {
  if (tasks.value.length === 0) return 0;
  return Math.round((completedCount.value / tasks.value.length) * 100);
});

async function copyUrl(url: string) {
  try {
    await navigator.clipboard.writeText(url);
    copiedUrl.value = url;
    setTimeout(() => {
      copiedUrl.value = null;
    }, 1500);
  } catch {
    // ignore clipboard errors on non-HTTPS LAN origins
  }
}
</script>

<template>
  <div class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900">今日概览</h1>
      <p class="text-sm text-slate-500 mt-1">
        FastAPI + Vue 3 本机自托管个人平台，电脑与手机浏览器同局域网即开即用。
      </p>
    </div>

    <!-- Bento Summary -->
    <div class="grid grid-cols-2 sm:grid-cols-3 gap-3.5">
      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5">
        <div class="text-xs font-medium text-slate-400">待办事项</div>
        <div class="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
          {{ pendingCount }}
        </div>
        <div class="text-xs text-slate-400 mt-1">已完成 {{ completedCount }} 项</div>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5">
        <div class="text-xs font-medium text-slate-400">今日完成率</div>
        <div class="text-2xl sm:text-3xl font-bold text-emerald-600 mt-1.5">
          {{ completionRate }}%
        </div>
        <div class="w-full h-1.5 bg-slate-100 rounded-full mt-2.5 overflow-hidden">
          <div
            class="h-full bg-emerald-500 rounded-full transition-all duration-300"
            :style="{ width: `${completionRate}%` }"
          ></div>
        </div>
      </div>

      <div
        class="col-span-2 sm:col-span-1 bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5"
      >
        <div class="text-xs font-medium text-slate-400">平台模块</div>
        <div class="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
          {{ APP_MODULES.filter((m) => m.ready).length }}
          <span class="text-base font-normal text-slate-400">/ {{ APP_MODULES.length }}</span>
        </div>
        <div class="text-xs text-slate-400 mt-1">后端: {{ sysInfo?.backend ?? 'FastAPI' }}</div>
      </div>
    </div>

    <!-- LAN Access Card -->
    <div class="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2 font-semibold text-sm text-slate-900">
          <Smartphone class="w-4 h-4 text-emerald-600" />
          <span>手机 / 平板局域网访问</span>
        </div>
        <span class="text-[11px] text-slate-400">端口 {{ sysInfo?.port ?? 3000 }}</span>
      </div>

      <div v-if="sysInfo" class="space-y-2.5">
        <div v-if="sysInfo.lanUrls.length > 0" class="flex flex-wrap gap-2">
          <button
            v-for="url in sysInfo.lanUrls"
            :key="url"
            type="button"
            @click="copyUrl(url)"
            class="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200/80 font-mono text-xs sm:text-sm text-slate-800 transition"
          >
            <Wifi class="w-3.5 h-3.5 text-emerald-600" />
            <span>{{ url }}</span>
            <Check v-if="copiedUrl === url" class="w-3.5 h-3.5 text-emerald-600" />
            <Copy v-else class="w-3.5 h-3.5 text-slate-400" />
          </button>
        </div>
        <p v-else class="text-xs text-slate-500">
          未检测到局域网 IP，本机可通过 http://localhost:{{ sysInfo.port }} 访问。
        </p>

        <div class="flex items-center gap-1.5 text-xs text-slate-400">
          <Server class="w-3.5 h-3.5" />
          <span class="truncate">SQLite: {{ sysInfo.dbPath }}</span>
        </div>
      </div>
      <div v-else class="text-xs text-slate-400">正在连接后端服务...</div>
    </div>

    <!-- Module Directory -->
    <div class="space-y-3">
      <h2 class="text-sm font-semibold text-slate-700">功能模块</h2>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
        <RouterLink
          v-for="mod in APP_MODULES.filter((m) => m.id !== 'dashboard')"
          :key="mod.id"
          :to="mod.path"
          class="group bg-white rounded-2xl border border-slate-200/80 p-4 hover:border-emerald-300 hover:shadow-xs transition-all flex items-start justify-between gap-3"
        >
          <div class="flex items-start gap-3.5 min-w-0">
            <div class="p-2.5 rounded-xl bg-emerald-50 text-emerald-600 shrink-0">
              <component :is="mod.icon" class="w-5 h-5" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span class="font-semibold text-sm text-slate-900">{{ mod.label }}</span>
                <span
                  class="text-[10px] px-2 py-0.5 rounded-full font-medium"
                  :class="
                    mod.ready
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-slate-100 text-slate-500'
                  "
                >
                  {{ mod.ready ? '已就绪' : '规划中' }}
                </span>
              </div>
              <p class="text-xs text-slate-500 mt-1 truncate">{{ mod.description }}</p>
            </div>
          </div>

          <ArrowUpRight
            class="w-4 h-4 text-slate-300 group-hover:text-emerald-600 transition shrink-0 mt-1"
          />
        </RouterLink>
      </div>
    </div>
  </div>
</template>
