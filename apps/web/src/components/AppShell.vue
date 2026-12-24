<script setup lang="ts">
import { Activity } from 'lucide-vue-next';
import { RouterLink, useRoute } from 'vue-router';
import { APP_MODULES } from '../modules/registry';

const route = useRoute();

function isActive(path: string) {
  if (path === '/') return route.path === '/';
  return route.path.startsWith(path);
}
</script>

<template>
  <div class="min-h-screen bg-[#f8fafc] text-slate-900 flex flex-col md:flex-row">
    <!-- Desktop Sidebar -->
    <aside
      class="hidden md:flex md:w-60 md:flex-col md:fixed md:inset-y-0 bg-white border-r border-slate-200/80"
    >
      <div class="flex items-center gap-2.5 px-5 h-16 border-b border-slate-100">
        <div
          class="w-8 h-8 rounded-xl bg-emerald-600 text-white flex items-center justify-center shadow-xs"
        >
          <Activity class="w-4 h-4" />
        </div>
        <div>
          <div class="font-semibold text-sm tracking-tight text-slate-900 leading-none">
            Fit & Flow
          </div>
          <div class="text-[11px] text-slate-400 mt-0.5">Personal OS</div>
        </div>
      </div>

      <nav class="flex-1 px-3 py-4 space-y-1">
        <RouterLink
          v-for="mod in APP_MODULES"
          :key="mod.id"
          :to="mod.path"
          class="flex items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all"
          :class="
            isActive(mod.path)
              ? 'bg-emerald-50 text-emerald-700'
              : 'text-slate-600 hover:bg-slate-100/70 hover:text-slate-900'
          "
        >
          <span class="flex items-center gap-2.5">
            <component
              :is="mod.icon"
              class="w-4 h-4"
              :class="isActive(mod.path) ? 'text-emerald-600' : 'text-slate-400'"
            />
            <span>{{ mod.label }}</span>
          </span>
          <span
            v-if="!mod.ready"
            class="text-[10px] px-1.5 py-0.5 rounded-md bg-slate-100 text-slate-400"
          >
            规划
          </span>
        </RouterLink>
      </nav>

      <div class="p-4 border-t border-slate-100">
        <div class="flex items-center gap-2 text-xs text-slate-500">
          <span class="w-2 h-2 rounded-full bg-emerald-500"></span>
          <span>FastAPI · 本机自托管</span>
        </div>
      </div>
    </aside>

    <!-- Mobile Top Header -->
    <header
      class="md:hidden sticky top-0 z-20 bg-white/85 backdrop-blur-md border-b border-slate-200/70 px-4 h-14 flex items-center justify-between"
    >
      <div class="flex items-center gap-2">
        <div
          class="w-7 h-7 rounded-lg bg-emerald-600 text-white flex items-center justify-center"
        >
          <Activity class="w-4 h-4" />
        </div>
        <span class="font-semibold text-sm tracking-tight text-slate-900">Fit & Flow</span>
      </div>
      <span
        class="inline-flex items-center gap-1.5 text-[11px] text-emerald-700 bg-emerald-50 px-2.5 py-0.5 rounded-full font-medium"
      >
        <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
        在线
      </span>
    </header>

    <!-- Main Content -->
    <main class="flex-1 md:pl-60 pb-24 md:pb-10">
      <div class="max-w-5xl mx-auto px-4 sm:px-8 py-6 sm:py-8">
        <slot />
      </div>
    </main>

    <!-- Mobile Bottom Navigation -->
    <nav
      class="md:hidden fixed bottom-0 inset-x-0 z-20 bg-white/95 backdrop-blur-md border-t border-slate-200/80 flex justify-around items-center h-16 px-1 pb-[env(safe-area-inset-bottom)]"
    >
      <RouterLink
        v-for="mod in APP_MODULES"
        :key="mod.id"
        :to="mod.path"
        class="flex flex-col items-center justify-center gap-0.5 flex-1 min-w-0 h-full text-[10px] transition-colors"
        :class="isActive(mod.path) ? 'text-emerald-600 font-semibold' : 'text-slate-400'"
      >
        <component :is="mod.icon" class="w-4 h-4 shrink-0" />
        <span class="truncate max-w-full px-0.5">{{ mod.shortLabel }}</span>
      </RouterLink>
    </nav>
  </div>
</template>
