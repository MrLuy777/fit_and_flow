<script setup lang="ts">
import { CheckCircle2, Circle, Plus, Trash2 } from 'lucide-vue-next';
import { computed, onMounted, ref } from 'vue';
import { apiRequest } from '../lib/api';
import type { TaskCategory, TaskItem } from '../types/api';

const CATEGORY_LABELS: Record<TaskCategory, string> = {
  daily: '日常',
  fitness: '健身',
  diet: '饮食',
  other: '其他',
};

const tasks = ref<TaskItem[]>([]);
const title = ref('');
const category = ref<TaskCategory>('daily');
const filter = ref<'all' | TaskCategory>('all');
const loading = ref(true);
const error = ref<string | null>(null);

async function loadTasks() {
  try {
    loading.value = true;
    tasks.value = await apiRequest<TaskItem[]>('/api/tasks');
    error.value = null;
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载失败';
  } finally {
    loading.value = false;
  }
}

onMounted(loadTasks);

async function handleCreate() {
  const trimmed = title.value.trim();
  if (!trimmed) return;
  try {
    const created = await apiRequest<TaskItem>('/api/tasks', {
      method: 'POST',
      body: JSON.stringify({ title: trimmed, category: category.value }),
    });
    tasks.value.unshift(created);
    title.value = '';
    error.value = null;
  } catch (err) {
    error.value = err instanceof Error ? err.message : '创建失败';
  }
}

async function handleToggle(task: TaskItem) {
  try {
    const updated = await apiRequest<TaskItem>(`/api/tasks/${task.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ completed: !task.completed }),
    });
    const idx = tasks.value.findIndex((t) => t.id === task.id);
    if (idx !== -1) tasks.value[idx] = updated;
  } catch (err) {
    error.value = err instanceof Error ? err.message : '更新失败';
  }
}

async function handleDelete(id: number) {
  try {
    await apiRequest(`/api/tasks/${id}`, { method: 'DELETE' });
    tasks.value = tasks.value.filter((t) => t.id !== id);
  } catch (err) {
    error.value = err instanceof Error ? err.message : '删除失败';
  }
}

const visibleTasks = computed(() =>
  filter.value === 'all'
    ? tasks.value
    : tasks.value.filter((t) => t.category === filter.value)
);
</script>

<template>
  <div class="space-y-5">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900">日常事项</h1>
      <p class="text-sm text-slate-500 mt-1">
        已对接 FastAPI + SQLite 持久化存储，支持分类筛选与即时打卡。
      </p>
    </div>

    <!-- Add Form -->
    <form
      @submit.prevent="handleCreate"
      class="bg-white rounded-2xl border border-slate-200/80 p-3 sm:p-4 flex flex-col sm:flex-row gap-2.5"
    >
      <input
        v-model="title"
        type="text"
        placeholder="添加一条待办，例如：深蹲 5 组 / 准备明日鸡胸肉..."
        class="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500 transition"
      />
      <div class="flex gap-2">
        <select
          v-model="category"
          class="px-3 py-2.5 rounded-xl border border-slate-200/80 text-sm bg-white focus:outline-none"
        >
          <option v-for="(label, key) in CATEGORY_LABELS" :key="key" :value="key">
            {{ label }}
          </option>
        </select>
        <button
          type="submit"
          class="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 active:scale-[0.98] transition"
        >
          <Plus class="w-4 h-4" />
          添加
        </button>
      </div>
    </form>

    <!-- Filter Pills -->
    <div class="flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="key in (['all', 'daily', 'fitness', 'diet', 'other'] as const)"
        :key="key"
        type="button"
        @click="filter = key"
        class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition"
        :class="
          filter === key
            ? 'bg-slate-900 text-white'
            : 'bg-white border border-slate-200/80 text-slate-600 hover:bg-slate-100'
        "
      >
        {{ key === 'all' ? '全部' : CATEGORY_LABELS[key] }}
      </button>
    </div>

    <div
      v-if="error"
      class="p-3 rounded-xl bg-rose-50 text-rose-700 text-sm border border-rose-200"
    >
      {{ error }}
    </div>

    <!-- List -->
    <div
      class="bg-white rounded-2xl border border-slate-200/80 divide-y divide-slate-100 overflow-hidden"
    >
      <div v-if="loading" class="p-8 text-center text-sm text-slate-400">加载中...</div>
      <div
        v-else-if="visibleTasks.length === 0"
        class="p-10 text-center text-sm text-slate-400"
      >
        暂无事项，在上方添加一条吧
      </div>
      <div
        v-else
        v-for="task in visibleTasks"
        :key="task.id"
        class="flex items-center justify-between gap-3 px-4 py-3.5 hover:bg-slate-50/70 transition-colors"
      >
        <button
          type="button"
          @click="handleToggle(task)"
          class="flex items-center gap-3 flex-1 text-left min-w-0"
        >
          <CheckCircle2
            v-if="task.completed"
            class="w-5 h-5 text-emerald-600 shrink-0"
          />
          <Circle v-else class="w-5 h-5 text-slate-300 shrink-0" />
          <span
            class="text-sm truncate transition"
            :class="task.completed ? 'line-through text-slate-400' : 'text-slate-800'"
          >
            {{ task.title }}
          </span>
        </button>

        <div class="flex items-center gap-2 shrink-0">
          <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-500">
            {{ CATEGORY_LABELS[task.category] }}
          </span>
          <button
            type="button"
            @click="handleDelete(task.id)"
            aria-label="删除"
            class="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition"
          >
            <Trash2 class="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
