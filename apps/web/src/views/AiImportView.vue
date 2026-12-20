<script setup lang="ts">
import {
  AlertCircle,
  CheckCheck,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Film,
  Link2,
  Loader2,
  MessageSquareText,
  RefreshCw,
  Settings,
  Sparkles,
  Trash2,
} from 'lucide-vue-next';
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import AiImportConfigModal from '../components/AiImportConfigModal.vue';
import ExerciseDraftReviewCard from '../components/ExerciseDraftReviewCard.vue';
import { formatDuration } from '../lib/fitness';
import {
  approveAllDrafts,
  createDouyinImport,
  deleteImport,
  getImportConfig,
  listImports,
  reanalyzeImport,
} from '../modules/ai-import/api';
import type {
  ExerciseDraftItem,
  ImportConfigStatus,
  VideoImportItem,
  VideoImportStatus,
} from '../types/api';

const shareText = ref('');
const submitting = ref(false);
const loading = ref(true);
const errorMessage = ref<string | null>(null);

const imports = ref<VideoImportItem[]>([]);
const configStatus = ref<ImportConfigStatus>({
  hasCookies: false,
  cookiesLineCount: 0,
  hasAiKey: false,
  provider: 'openai',
  model: '',
  baseUrl: '',
  asrModel: 'small',
});
const showConfigModal = ref(false);
const expandedTranscripts = reactive<Record<number, boolean>>({});

let pollTimer: ReturnType<typeof setInterval> | null = null;

function isProcessingStatus(status: VideoImportStatus): boolean {
  return (
    status === 'pending' ||
    status === 'downloading' ||
    status === 'transcribing' ||
    status === 'analyzing'
  );
}

function hasActiveTasks(): boolean {
  return imports.value.some((item) => isProcessingStatus(item.status));
}

function syncPolling() {
  if (hasActiveTasks() && !pollTimer) {
    pollTimer = setInterval(async () => {
      try {
        imports.value = await listImports();
        if (!hasActiveTasks() && pollTimer) {
          clearInterval(pollTimer);
          pollTimer = null;
        }
      } catch {
        // silent poll retry
      }
    }, 1500);
  } else if (!hasActiveTasks() && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function fetchAll() {
  loading.value = true;
  errorMessage.value = null;
  try {
    const [list, cfg] = await Promise.all([listImports(), getImportConfig()]);
    imports.value = list;
    configStatus.value = cfg;
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '加载导入列表失败';
  } finally {
    loading.value = false;
  }
}

onMounted(fetchAll);
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer);
});

async function handleSubmitDouyinLink() {
  const text = shareText.value.trim();
  if (!text) return;

  submitting.value = true;
  errorMessage.value = null;
  try {
    const created = await createDouyinImport(text);
    imports.value.unshift(created);
    shareText.value = '';
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '提交抖音链接失败';
  } finally {
    submitting.value = false;
  }
}

async function handleReanalyze(item: VideoImportItem) {
  errorMessage.value = null;
  try {
    const updated = await reanalyzeImport(item.id);
    const idx = imports.value.findIndex((x) => x.id === item.id);
    if (idx >= 0) imports.value[idx] = updated;
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '触发 AI 拆解失败';
  }
}

async function handleApproveAll(item: VideoImportItem) {
  errorMessage.value = null;
  try {
    const res = await approveAllDrafts(item.id);
    const idx = imports.value.findIndex((x) => x.id === item.id);
    if (idx >= 0) imports.value[idx] = res.importItem;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '批量入库失败';
  }
}

async function handleDelete(item: VideoImportItem) {
  try {
    await deleteImport(item.id);
    imports.value = imports.value.filter((x) => x.id !== item.id);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '删除失败';
  }
}

function handleDraftUpdated(item: VideoImportItem, updatedDraft: ExerciseDraftItem) {
  const idx = item.drafts.findIndex((d) => d.id === updatedDraft.id);
  if (idx >= 0) item.drafts[idx] = updatedDraft;
  const remaining = item.drafts.filter((d) => d.reviewStatus === 'pending').length;
  if (item.drafts.length > 0 && remaining === 0) {
    item.status = 'completed';
  }
}

function statusBadge(status: VideoImportStatus): { text: string; cls: string } {
  switch (status) {
    case 'pending':
      return { text: '排队中', cls: 'bg-amber-50 text-amber-700' };
    case 'downloading':
      return { text: '正在下载抖音视频...', cls: 'bg-amber-50 text-amber-700' };
    case 'transcribing':
      return { text: '本机 GPU 正在提取语音时间轴...', cls: 'bg-violet-50 text-violet-700' };
    case 'analyzing':
      return { text: '纯文本 LLM 正在拆解动作...', cls: 'bg-sky-50 text-sky-700' };
    case 'needs_ai_config':
      return { text: '待配置 AI 模型', cls: 'bg-amber-50 text-amber-700' };
    case 'analysis_failed':
      return { text: 'AI 解析失败', cls: 'bg-rose-50 text-rose-700' };
    case 'ready_for_review':
      return { text: '待审核入库', cls: 'bg-emerald-50 text-emerald-700' };
    case 'completed':
      return { text: '全部已审核', cls: 'bg-slate-100 text-slate-600' };
    case 'failed':
      return { text: '获取失败', cls: 'bg-rose-50 text-rose-700' };
  }
}
</script>

<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">AI动作库导入</h1>
        <p class="text-sm text-slate-500 mt-1">
          粘贴一个抖音视频链接，自动拉取视频、AI 拆解动作并切片，由你审核后决定是否入库。
        </p>
      </div>

      <button
        type="button"
        @click="showConfigModal = true"
        class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition self-start"
      >
        <Settings class="w-4 h-4" :class="configStatus.hasAiKey ? 'text-emerald-600' : 'text-amber-500'" />
        <span>AI 与 Cookie 设置</span>
      </button>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <!-- Single Douyin Link Input -->
    <form
      @submit.prevent="handleSubmitDouyinLink"
      class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-3"
    >
      <div class="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <Link2 class="w-4 h-4 text-emerald-600" />
        <span>输入抖音视频链接</span>
      </div>

      <div class="flex flex-col sm:flex-row gap-2.5">
        <input
          v-model="shareText"
          type="text"
          required
          placeholder="粘贴抖音分享链接或口令（例如 https://v.douyin.com/xxxxx/）"
          class="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:outline-none focus:bg-white focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
        />

        <button
          type="submit"
          :disabled="submitting || !shareText.trim()"
          class="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45 transition shrink-0"
        >
          <Sparkles class="w-4 h-4" />
          <span>{{ submitting ? '提交中...' : '解析并生成动作' }}</span>
        </button>
      </div>
    </form>

    <!-- Task & Review List -->
    <div v-if="loading" class="bg-white rounded-2xl border border-slate-200/80 p-8 text-center text-sm text-slate-400">
      正在加载解析任务...
    </div>

    <div
      v-else-if="imports.length === 0"
      class="bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center space-y-2"
    >
      <Film class="w-7 h-7 text-slate-300 mx-auto" />
      <p class="text-sm font-medium text-slate-600">还没有解析任务</p>
      <p class="text-xs text-slate-400">在上方输入一个抖音视频链接，系统将自动拆解出一系列待审核动作。</p>
    </div>

    <div v-else class="space-y-5">
      <div
        v-for="item in imports"
        :key="item.id"
        class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-4"
      >
        <!-- Source Video Header -->
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0 space-y-1">
            <div class="flex items-center gap-2 flex-wrap">
              <span
                class="inline-flex items-center gap-1 text-[11px] px-2.5 py-0.5 rounded-full font-medium"
                :class="statusBadge(item.status).cls"
              >
                <Loader2 v-if="isProcessingStatus(item.status)" class="w-3 h-3 animate-spin" />
                <CheckCircle2 v-else-if="item.status === 'ready_for_review' || item.status === 'completed'" class="w-3 h-3" />
                <AlertCircle v-else class="w-3 h-3" />
                {{ statusBadge(item.status).text }}
              </span>

              <h3 class="font-semibold text-sm sm:text-base text-slate-900 truncate">
                {{ item.title || item.sourceUrl }}
              </h3>
            </div>

            <div class="flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span v-if="item.author">作者：{{ item.author }}</span>
              <span v-if="item.durationSec !== null">时长：{{ formatDuration(item.durationSec) }}</span>
              <span class="truncate max-w-md">{{ item.sourceUrl }}</span>
            </div>
          </div>

          <div class="flex items-center gap-1.5 shrink-0">
            <button
              v-if="item.videoUrl && !isProcessingStatus(item.status)"
              type="button"
              @click="handleReanalyze(item)"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw class="w-3.5 h-3.5" />
              <span>AI 重新拆解</span>
            </button>
            <button
              type="button"
              @click="handleDelete(item)"
              aria-label="删除任务"
              class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- Diagnostic Message -->
        <div
          v-if="item.errorMessage"
          class="px-3.5 py-2.5 rounded-xl border text-xs leading-relaxed flex flex-wrap items-center justify-between gap-2"
          :class="
            item.status === 'needs_ai_config'
              ? 'bg-amber-50 border-amber-200 text-amber-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          "
        >
          <span>{{ item.errorMessage }}</span>
          <button
            v-if="item.status === 'needs_ai_config'"
            type="button"
            @click="showConfigModal = true"
            class="px-2.5 py-1 rounded-lg bg-amber-600 text-white font-medium hover:bg-amber-700"
          >
            去配置 AI 模型
          </button>
        </div>

        <!-- Local Whisper Transcript Timeline -->
        <div
          v-if="item.transcript.length > 0"
          class="rounded-xl bg-slate-50/80 border border-slate-200/70 overflow-hidden"
        >
          <button
            type="button"
            @click="expandedTranscripts[item.id] = !expandedTranscripts[item.id]"
            class="w-full px-3.5 py-2 flex items-center justify-between text-xs font-medium text-slate-700 hover:bg-slate-100/70 transition"
          >
            <span class="inline-flex items-center gap-1.5">
              <MessageSquareText class="w-3.5 h-3.5 text-violet-600" />
              <span>本机语音识别时间轴 ({{ item.transcript.length }} 段 · 仅此纯文本发给 LLM)</span>
            </span>
            <ChevronUp v-if="expandedTranscripts[item.id]" class="w-4 h-4 text-slate-400" />
            <ChevronDown v-else class="w-4 h-4 text-slate-400" />
          </button>

          <div
            v-if="expandedTranscripts[item.id]"
            class="px-3.5 pb-3 pt-1 max-h-48 overflow-y-auto space-y-1 text-xs text-slate-600 border-t border-slate-200/60"
          >
            <div v-for="(seg, idx) in item.transcript" :key="idx" class="flex gap-2">
              <span class="font-mono text-[11px] text-violet-600 shrink-0">
                [{{ seg.start.toFixed(1) }}s - {{ seg.end.toFixed(1) }}s]
              </span>
              <span>{{ seg.text }}</span>
            </div>
          </div>
        </div>

        <!-- Original Video Preview (shown if no drafts yet) -->
        <div v-if="item.videoUrl && item.drafts.length === 0" class="rounded-xl overflow-hidden bg-slate-950">
          <video
            :src="item.videoUrl"
            :poster="item.thumbnailUrl ?? undefined"
            controls
            playsinline
            preload="metadata"
            class="w-full max-h-72 mx-auto"
          ></video>
        </div>

        <!-- Generated Exercise Drafts for Human Review -->
        <div v-if="item.drafts.length > 0" class="space-y-3 pt-1 border-t border-slate-100">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-xs sm:text-sm font-semibold text-slate-800">
              AI 拆解出 {{ item.drafts.length }} 个动作（待审核
              {{ item.drafts.filter((d) => d.reviewStatus === 'pending').length }} 个）
            </div>

            <button
              v-if="item.drafts.some((d) => d.reviewStatus === 'pending')"
              type="button"
              @click="handleApproveAll(item)"
              class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 transition"
            >
              <CheckCheck class="w-4 h-4" />
              <span>剩余全部通过入库</span>
            </button>
          </div>

          <div class="flex flex-col gap-3">
            <ExerciseDraftReviewCard
              v-for="draft in item.drafts"
              :key="draft.id"
              :draft="draft"
              @updated="(updated) => handleDraftUpdated(item, updated)"
              @error="(msg) => { errorMessage = msg; }"
            />
          </div>
        </div>
      </div>
    </div>

    <AiImportConfigModal
      :open="showConfigModal"
      :config="configStatus"
      @close="showConfigModal = false"
      @updated="(next) => { configStatus = next; }"
    />
  </div>
</template>
