<script setup lang="ts">
import {
  AlertCircle,
  CheckCheck,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Crop,
  Film,
  HelpCircle,
  Link2,
  ListChecks,
  Loader2,
  MessageSquareText,
  Plus,
  RefreshCw,
  Settings,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-vue-next';
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import AiImportConfigModal from '../components/AiImportConfigModal.vue';
import ExerciseDraftReviewCard from '../components/ExerciseDraftReviewCard.vue';
import { formatDuration } from '../lib/fitness';
import {
  approveAllDrafts,
  autoCropImport,
  createBilibiliImport,
  deleteImport,
  getImportConfig,
  listImports,
  reanalyzeImport,
  uploadVideoImport,
} from '../modules/ai-import/api';
import type {
  ExerciseDraftItem,
  ImportConfigStatus,
  VideoImportItem,
  VideoImportStatus,
} from '../types/api';

const bilibiliInput = ref('');
const submittingBilibili = ref(false);
const customTitle = ref('');
const uploading = ref(false);
const loading = ref(true);
const errorMessage = ref<string | null>(null);
const showDownloadGuide = ref(false);
const isDragging = ref(false);

const imports = ref<VideoImportItem[]>([]);
const configStatus = ref<ImportConfigStatus>({
  hasAiKey: false,
  provider: 'gemini',
  model: '',
  baseUrl: '',
});
const showConfigModal = ref(false);
const expandedTranscripts = reactive<Record<number, boolean>>({});
const expandedLogs = reactive<Record<number, boolean>>({});
const croppingIds = reactive<Record<number, boolean>>({});
const addingDraftIds = reactive<Record<number, boolean>>({});
const infoNotice = ref<string | null>(null);
const showCompletedImports = ref(false);

const SEEK_STEP_STORAGE_KEY = 'fit_and_flow_import_seek_step_sec';
function loadInitialSeekStep(): number {
  try {
    const raw = window.localStorage.getItem(SEEK_STEP_STORAGE_KEY);
    if (raw) {
      const parsed = Number(raw);
      if (Number.isFinite(parsed) && parsed > 0) return parsed;
    }
  } catch {
    // ignore storage access issues
  }
  return 3;
}
const seekStepSec = ref<number>(loadInitialSeekStep());

function updateSeekStep(val: number) {
  const clean = Number.isFinite(val) && val > 0 ? Math.min(60, Math.round(val * 10) / 10) : 3;
  seekStepSec.value = clean;
  try {
    window.localStorage.setItem(SEEK_STEP_STORAGE_KEY, String(clean));
  } catch {
    // ignore storage errors
  }
}

function handleVideoArrowKeydown(event: KeyboardEvent) {
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
  const video = event.currentTarget as HTMLVideoElement | null;
  if (!video) return;
  event.preventDefault();
  event.stopPropagation();
  const delta = event.key === 'ArrowLeft' ? -seekStepSec.value : seekStepSec.value;
  const maxDur = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : Infinity;
  video.currentTime = Math.min(maxDur, Math.max(0, video.currentTime + delta));
}

const activeImports = computed(() =>
  imports.value.filter((item) => item.status !== 'completed')
);
const completedImports = computed(() =>
  imports.value.filter((item) => item.status === 'completed')
);
const displayedImports = computed(() =>
  showCompletedImports.value ? imports.value : activeImports.value
);

function visibleDrafts(item: VideoImportItem): ExerciseDraftItem[] {
  return item.drafts.filter((d) => d.reviewStatus !== 'approved');
}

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
    }, 1000);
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

async function handleBilibiliSubmit() {
  const text = bilibiliInput.value.trim();
  if (!text) return;
  submittingBilibili.value = true;
  errorMessage.value = null;
  try {
    const created = await createBilibiliImport(text);
    imports.value.unshift(created);
    bilibiliInput.value = '';
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '提交 B站链接失败';
  } finally {
    submittingBilibili.value = false;
  }
}

async function submitVideoFile(file: File) {
  uploading.value = true;
  errorMessage.value = null;
  try {
    const created = await uploadVideoImport(file, customTitle.value.trim());
    imports.value.unshift(created);
    customTitle.value = '';
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '上传视频失败';
  } finally {
    uploading.value = false;
  }
}

async function handleFileSelect(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  await submitVideoFile(file);
  input.value = '';
}

async function handleDrop(event: DragEvent) {
  isDragging.value = false;
  const file = event.dataTransfer?.files?.[0];
  if (!file) return;
  await submitVideoFile(file);
}

async function handleReanalyze(item: VideoImportItem) {
  errorMessage.value = null;
  infoNotice.value = null;
  try {
    const updated = await reanalyzeImport(item.id);
    const idx = imports.value.findIndex((x) => x.id === item.id);
    if (idx >= 0) imports.value[idx] = updated;
    syncPolling();
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '触发 AI 拆解失败';
  }
}

async function handleAutoCrop(item: VideoImportItem) {
  errorMessage.value = null;
  infoNotice.value = null;
  croppingIds[item.id] = true;
  try {
    const res = await autoCropImport(item.id);
    const idx = imports.value.findIndex((x) => x.id === item.id);
    if (idx >= 0) imports.value[idx] = res.importItem;
    infoNotice.value = res.message;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '自动去黑边失败';
  } finally {
    croppingIds[item.id] = false;
  }
}

async function handleApproveAll(item: VideoImportItem) {
  errorMessage.value = null;
  try {
    const res = await approveAllDrafts(item.id);
    const idx = imports.value.findIndex((x) => x.id === item.id);
    if (idx >= 0) imports.value[idx] = res.importItem;
    infoNotice.value = `「${item.title || `导入视频 #${item.id}`}」已全部入库`;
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
  if (updatedDraft.reviewStatus === 'approved') {
    infoNotice.value = `「${updatedDraft.name}」已入库`;
  } else if (updatedDraft.reviewStatus === 'pending') {
    infoNotice.value = `「${updatedDraft.name}」已解除忽略，恢复为待审核`;
  }
  const remaining = item.drafts.filter((d) => d.reviewStatus === 'pending').length;
  if (item.drafts.length > 0 && remaining === 0) {
    item.status = 'completed';
  } else if (remaining > 0 && item.status === 'completed') {
    item.status = 'ready_for_review';
  }
}

function handleDraftCreated(item: VideoImportItem, createdDraft: ExerciseDraftItem) {
  item.drafts.push(createdDraft);
  item.status = 'ready_for_review';
  addingDraftIds[item.id] = false;
  infoNotice.value = `已补录「${createdDraft.name}」草稿，可预览后通过入库`;
}

function statusBadge(status: VideoImportStatus): { text: string; cls: string } {
  switch (status) {
    case 'pending':
      return { text: '排队中', cls: 'bg-amber-50 text-amber-700' };
    case 'downloading':
      return { text: '正在拉取 B站视频 (480p-720p H.264)...', cls: 'bg-amber-50 text-amber-700' };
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

type StepState = 'done' | 'active' | 'pending' | 'error';

function getPipelineSteps(item: VideoImportItem): Array<{ label: string; state: StepState }> {
  const hasVideo = Boolean(item.videoUrl);
  const hasTranscript = item.transcript.length > 0;
  const s = item.status;

  const step1: StepState =
    s === 'failed'
      ? 'error'
      : hasVideo
        ? 'done'
        : s === 'pending' || s === 'downloading'
          ? 'active'
          : 'pending';

  const step2: StepState =
    hasTranscript
      ? 'done'
      : s === 'transcribing'
        ? 'active'
        : s === 'analysis_failed' && !hasTranscript
          ? 'error'
          : 'pending';

  const step3: StepState =
    s === 'ready_for_review' || s === 'completed'
      ? 'done'
      : s === 'analyzing'
        ? 'active'
        : s === 'analysis_failed' || s === 'needs_ai_config'
          ? hasTranscript
            ? 'error'
            : 'pending'
          : 'pending';

  const step4: StepState =
    s === 'completed' ? 'done' : s === 'ready_for_review' ? 'active' : 'pending';

  return [
    { label: item.sourceType === 'bilibili_url' ? '1. 拉取视频' : '1. 上传视频', state: step1 },
    { label: '2. GPU 语音转写', state: step2 },
    { label: '3. LLM 拆解切片', state: step3 },
    { label: '4. 人工审核', state: step4 },
  ];
}
</script>

<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900">AI动作库导入</h1>
        <p class="text-sm text-slate-500 mt-1">
          支持 B站链接一键导入，也支持离线 MP4 视频上传（抖音等平台），本机 GPU 提取时间轴并由 AI 拆解审核入库。
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2 self-start">
        <div
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-slate-200/80 text-xs text-slate-600"
          title="设置播放器左右方向键快退/快进秒数"
        >
          <span class="whitespace-nowrap">←/→ 跳转</span>
          <input
            :value="seekStepSec"
            @change="updateSeekStep(Number(($event.target as HTMLInputElement).value))"
            type="number"
            min="0.5"
            max="60"
            step="0.5"
            aria-label="左右键跳转秒数"
            class="w-12 px-1.5 py-0.5 rounded-lg bg-slate-50 border border-slate-200 text-center font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/25 tabular-nums"
          />
          <span>秒</span>
        </div>

        <button
          type="button"
          @click="showConfigModal = true"
          class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200/80 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          <Settings class="w-4 h-4" :class="configStatus.hasAiKey ? 'text-emerald-600' : 'text-amber-500'" />
          <span>AI 模型设置</span>
        </button>
      </div>
    </div>

    <div
      v-if="errorMessage"
      class="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm"
    >
      {{ errorMessage }}
    </div>

    <div
      v-if="infoNotice"
      class="px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm"
    >
      {{ infoNotice }}
    </div>

    <!-- Entry 1: Bilibili One-Click Import -->
    <form
      @submit.prevent="handleBilibiliSubmit"
      class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-3"
    >
      <div class="flex items-center justify-between gap-2">
        <div class="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Link2 class="w-4 h-4 text-sky-600" />
          <span>方式一：B站视频一键导入</span>
        </div>
        <span class="text-[11px] px-2 py-0.5 rounded-full bg-sky-50 text-sky-700 font-medium">
          自动拉取 480p-720p H.264
        </span>
      </div>

      <div class="flex flex-col sm:flex-row gap-2.5">
        <input
          v-model="bilibiliInput"
          type="text"
          required
          placeholder="粘贴 B站视频链接或分享文案（如 https://www.bilibili.com/video/BV... 或 b23.tv/...）"
          class="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-50/70 border border-slate-200/80 text-sm focus:outline-none focus:bg-white focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
        />

        <button
          type="submit"
          :disabled="submittingBilibili || !bilibiliInput.trim()"
          class="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45 transition shrink-0"
        >
          <Sparkles class="w-4 h-4" />
          <span>{{ submittingBilibili ? '提交中...' : 'B站一键解析' }}</span>
        </button>
      </div>
    </form>

    <!-- Entry 2: Offline Local MP4 Upload (Douyin / Other Platforms) -->
    <div class="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 space-y-3.5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Upload class="w-4 h-4 text-emerald-600" />
          <span>方式二：离线 MP4 视频导入（抖音 / 小红书 / 本地视频）</span>
        </div>

        <button
          type="button"
          @click="showDownloadGuide = !showDownloadGuide"
          class="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:text-emerald-800"
        >
          <HelpCircle class="w-3.5 h-3.5" />
          <span>抖音视频怎么保存为离线 MP4？</span>
        </button>
      </div>

      <!-- Quick Douyin Offline MP4 Tips -->
      <div
        v-if="showDownloadGuide"
        class="rounded-xl bg-emerald-50/70 border border-emerald-200/70 p-3.5 text-xs text-slate-700 space-y-1.5 leading-relaxed"
      >
        <div class="font-semibold text-emerald-900">抖音视频保存为本地 MP4 的推荐方式：</div>
        <p>
          <strong>1. 手机抖音 App「保存本地」：</strong>打开视频右下角「分享」→ 点击「保存本地」，再通过手机浏览器访问本页（或微信传到电脑）上传，直接得到完整带声音的 <code class="px-1 py-0.5 rounded bg-white">.mp4</code>。
        </p>
        <p>
          <strong>2. 禁下载视频用系统录屏：</strong>电脑播放时按 <code class="px-1 py-0.5 rounded bg-white">Win + Alt + R</code>（或 OBS 录窗口+桌面音频）录制一遍，生成的 <code class="px-1 py-0.5 rounded bg-white">.mp4</code> 直接拖进来一样能精确提取语音并切片。详细说明见 <code class="px-1 py-0.5 rounded bg-white">docs/guides/06-ai-import.md</code>。
        </p>
      </div>

      <input
        v-model="customTitle"
        type="text"
        placeholder="可选：填写视频主题标题（如 练背黄金5动作，留空则默认使用文件名）"
        class="w-full px-3.5 py-2 rounded-xl bg-slate-50/70 border border-slate-200/80 text-xs sm:text-sm focus:outline-none focus:bg-white focus:ring-2 focus:ring-emerald-500/25 focus:border-emerald-500"
      />

      <label
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDrop"
        class="flex flex-col items-center justify-center gap-2 py-7 px-4 rounded-2xl border-2 border-dashed cursor-pointer transition text-center"
        :class="
          isDragging
            ? 'border-emerald-500 bg-emerald-50/60'
            : 'border-slate-300 bg-slate-50/60 hover:bg-slate-100/70 hover:border-emerald-400'
        "
      >
        <Loader2 v-if="uploading" class="w-6 h-6 text-emerald-600 animate-spin" />
        <Upload v-else class="w-6 h-6 text-emerald-600" />
        <div class="text-sm font-medium text-slate-700">
          {{ uploading ? '正在上传视频并启动解析...' : '点击选择或拖拽离线视频文件到此处' }}
        </div>
        <div class="text-xs text-slate-400">
          支持 .mp4 / .mov / .webm / .m4v（最大 200MB）
        </div>
        <input
          type="file"
          accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm,.m4v"
          class="hidden"
          :disabled="uploading"
          @change="handleFileSelect"
        />
      </label>
    </div>

    <!-- Task & Review List -->
    <div v-if="loading" class="bg-white rounded-2xl border border-slate-200/80 p-8 text-center text-sm text-slate-400">
      正在加载解析任务...
    </div>

    <div
      v-else-if="displayedImports.length === 0"
      class="bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center space-y-2"
    >
      <Film class="w-7 h-7 text-slate-300 mx-auto" />
      <p class="text-sm font-medium text-slate-600">
        {{ completedImports.length > 0 ? '所有导入任务均已入库完成' : '还没有解析任务' }}
      </p>
      <p class="text-xs text-slate-400">
        粘贴一条 B站视频链接，或上传离线 MP4 视频开始拆解。
      </p>
      <button
        v-if="completedImports.length > 0"
        type="button"
        @click="showCompletedImports = true"
        class="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline pt-1"
      >
        查看已入库 / 已处理任务 ({{ completedImports.length }})
      </button>
    </div>

    <div v-else class="space-y-5">
      <div
        v-if="completedImports.length > 0"
        class="flex items-center justify-end"
      >
        <button
          type="button"
          @click="showCompletedImports = !showCompletedImports"
          class="text-xs font-medium text-slate-500 hover:text-slate-800 transition"
        >
          {{
            showCompletedImports
              ? '隐藏已全部处理任务'
              : `查看已入库 / 已处理任务 (${completedImports.length})`
          }}
        </button>
      </div>

      <div
        v-for="item in displayedImports"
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

              <span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                {{ item.sourceType === 'bilibili_url' ? 'B站链接' : '离线视频' }}
              </span>

              <h3 class="font-semibold text-sm sm:text-base text-slate-900 truncate">
                {{ item.title || item.sourceUrl || `导入视频 #${item.id}` }}
              </h3>
            </div>

            <div class="flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span v-if="item.author">UP主：{{ item.author }}</span>
              <span v-if="item.durationSec !== null">时长：{{ formatDuration(item.durationSec) }}</span>
              <span v-if="item.width && item.height">分辨率：{{ item.width }}×{{ item.height }}</span>
              <span v-if="item.sourceUrl" class="truncate max-w-md">{{ item.sourceUrl }}</span>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 shrink-0">
            <button
              v-if="item.videoUrl && !isProcessingStatus(item.status)"
              type="button"
              @click="addingDraftIds[item.id] = !addingDraftIds[item.id]"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-emerald-200 bg-emerald-50/70 text-xs font-medium text-emerald-700 hover:bg-emerald-100/70 transition"
            >
              <Plus class="w-3.5 h-3.5" />
              <span>{{ addingDraftIds[item.id] ? '收起补录' : '手动补录动作' }}</span>
            </button>
            <button
              v-if="item.videoUrl && !isProcessingStatus(item.status)"
              type="button"
              :disabled="croppingIds[item.id]"
              @click="handleAutoCrop(item)"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
            >
              <Crop class="w-3.5 h-3.5" />
              <span>{{ croppingIds[item.id] ? '去黑边中...' : '自动去黑边' }}</span>
            </button>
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

        <!-- 4-Step Pipeline Stepper + Live Status -->
        <div class="rounded-xl bg-slate-50/70 border border-slate-200/70 p-3 space-y-2.5">
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div
              v-for="step in getPipelineSteps(item)"
              :key="step.label"
              class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border"
              :class="
                step.state === 'done'
                  ? 'bg-emerald-50 border-emerald-200/80 text-emerald-700'
                  : step.state === 'active'
                    ? 'bg-sky-50 border-sky-200 text-sky-700'
                    : step.state === 'error'
                      ? 'bg-rose-50 border-rose-200 text-rose-700'
                      : 'bg-white border-slate-200/70 text-slate-400'
              "
            >
              <Loader2 v-if="step.state === 'active'" class="w-3.5 h-3.5 animate-spin shrink-0" />
              <CheckCircle2 v-else-if="step.state === 'done'" class="w-3.5 h-3.5 shrink-0" />
              <AlertCircle v-else-if="step.state === 'error'" class="w-3.5 h-3.5 shrink-0" />
              <span
                v-else
                class="w-3.5 h-3.5 rounded-full border border-slate-300 shrink-0"
              ></span>
              <span class="truncate">{{ step.label }}</span>
            </div>
          </div>

          <div
            v-if="item.progressMessage"
            class="flex flex-wrap items-center justify-between gap-2 text-xs"
          >
            <div class="flex items-center gap-1.5 text-slate-700 font-medium">
              <Loader2
                v-if="isProcessingStatus(item.status)"
                class="w-3.5 h-3.5 text-sky-600 animate-spin shrink-0"
              />
              <span>{{ item.progressMessage }}</span>
            </div>

            <button
              v-if="item.progressLogs.length > 0"
              type="button"
              @click="expandedLogs[item.id] = !expandedLogs[item.id]"
              class="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-800"
            >
              <ListChecks class="w-3.5 h-3.5" />
              <span>
                {{
                  expandedLogs[item.id] || isProcessingStatus(item.status)
                    ? '收起明细'
                    : `处理明细 (${item.progressLogs.length})`
                }}
              </span>
            </button>
          </div>

          <div
            v-if="item.progressLogs.length > 0 && (expandedLogs[item.id] || isProcessingStatus(item.status))"
            class="pt-2 border-t border-slate-200/70 max-h-36 overflow-y-auto space-y-1 text-[11px] text-slate-600"
          >
            <div v-for="(log, idx) in item.progressLogs" :key="idx" class="flex gap-2">
              <span class="font-mono text-slate-400 shrink-0">[{{ log.time }}]</span>
              <span>{{ log.message }}</span>
            </div>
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
        <div
          v-if="item.videoUrl && item.drafts.length === 0 && !addingDraftIds[item.id]"
          class="flex justify-center rounded-xl bg-slate-100/80 p-1.5"
        >
          <video
            :key="item.videoUrl + item.updatedAt"
            :src="item.videoUrl"
            :poster="item.thumbnailUrl ?? undefined"
            controls
            playsinline
            preload="metadata"
            @keydown.capture="handleVideoArrowKeydown"
            class="w-full max-h-[65vh] sm:max-h-[560px] rounded-lg bg-black shadow-xs"
          ></video>
        </div>

        <!-- Generated Exercise Drafts & Manual Draft Addition -->
        <div
          v-if="visibleDrafts(item).length > 0 || addingDraftIds[item.id]"
          class="space-y-3 pt-1 border-t border-slate-100"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-xs sm:text-sm font-semibold text-slate-800">
              AI 拆解出 {{ item.drafts.length }} 个动作（待审核
              {{ item.drafts.filter((d) => d.reviewStatus === 'pending').length }} 个，已入库
              {{ item.drafts.filter((d) => d.reviewStatus === 'approved').length }} 个）
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button
                v-if="item.videoUrl && !isProcessingStatus(item.status) && !addingDraftIds[item.id]"
                type="button"
                @click="addingDraftIds[item.id] = true"
                class="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-emerald-200 bg-emerald-50/70 text-emerald-700 text-xs font-medium hover:bg-emerald-100/70 transition"
              >
                <Plus class="w-3.5 h-3.5" />
                <span>手动补录动作</span>
              </button>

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
          </div>

          <ExerciseDraftReviewCard
            v-if="addingDraftIds[item.id]"
            :create-mode="true"
            :import-id="item.id"
            :source-video-url="item.videoUrl"
            :source-duration="item.durationSec"
            :seek-step-sec="seekStepSec"
            :transcript="item.transcript"
            @created="(created) => handleDraftCreated(item, created)"
            @cancel="addingDraftIds[item.id] = false"
            @error="(msg) => { errorMessage = msg; }"
          />

          <div v-if="visibleDrafts(item).length > 0" class="flex flex-col gap-3">
            <ExerciseDraftReviewCard
              v-for="draft in visibleDrafts(item)"
              :key="draft.id"
              :draft="draft"
              :import-id="item.id"
              :source-video-url="item.videoUrl"
              :source-duration="item.durationSec"
              :seek-step-sec="seekStepSec"
              :transcript="item.transcript"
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
