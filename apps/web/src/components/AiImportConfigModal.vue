<script setup lang="ts">
import { Bot, KeyRound, X } from 'lucide-vue-next';
import { ref, watch } from 'vue';
import { updateImportConfig } from '../modules/ai-import/api';
import type { AsrModelOption, ImportConfigStatus } from '../types/api';

const props = defineProps<{
  open: boolean;
  config: ImportConfigStatus;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'updated', status: ImportConfigStatus): void;
}>();

const provider = ref<'gemini' | 'openai'>('openai');
const apiKey = ref('');
const model = ref('');
const baseUrl = ref('');
const asrModel = ref<AsrModelOption>('small');
const cookiesText = ref('');
const saving = ref(false);
const errorMessage = ref<string | null>(null);

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return;
    provider.value = props.config.provider;
    model.value = props.config.model;
    baseUrl.value = props.config.baseUrl;
    asrModel.value = props.config.asrModel;
    apiKey.value = '';
    cookiesText.value = '';
    errorMessage.value = null;
  }
);

async function handleSave() {
  saving.value = true;
  errorMessage.value = null;
  try {
    const payload: {
      provider: 'gemini' | 'openai';
      model: string;
      baseUrl: string;
      asrModel: AsrModelOption;
      apiKey?: string;
      cookiesText?: string;
    } = {
      provider: provider.value,
      model: model.value.trim(),
      baseUrl: baseUrl.value.trim(),
      asrModel: asrModel.value,
    };
    if (apiKey.value.trim()) {
      payload.apiKey = apiKey.value.trim();
    }
    if (cookiesText.value.trim()) {
      payload.cookiesText = cookiesText.value.trim();
    }
    const next = await updateImportConfig(payload);
    emit('updated', next);
    emit('close');
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '保存设置失败';
  } finally {
    saving.value = false;
  }
}

async function handleClearCookies() {
  saving.value = true;
  errorMessage.value = null;
  try {
    const next = await updateImportConfig({ cookiesText: '' });
    emit('updated', next);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '清空 Cookie 失败';
  } finally {
    saving.value = false;
  }
}

async function handleClearAiKey() {
  saving.value = true;
  errorMessage.value = null;
  try {
    const next = await updateImportConfig({ apiKey: '' });
    emit('updated', next);
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '清空 API Key 失败';
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
  >
    <form
      @submit.prevent="handleSave"
      class="bg-white w-full sm:max-w-xl max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-5 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2 font-semibold text-slate-900">
          <Bot class="w-4 h-4 text-emerald-600" />
          <span>AI 模型与抖音 Cookie 设置</span>
        </div>
        <button
          type="button"
          @click="emit('close')"
          class="p-1 rounded-lg text-slate-400 hover:bg-slate-100"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div
        v-if="errorMessage"
        class="px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs"
      >
        {{ errorMessage }}
      </div>

      <!-- AI Section -->
      <div class="space-y-3 border-b border-slate-100 pb-4">
        <div class="flex items-center justify-between">
          <div>
            <span class="text-xs font-semibold text-slate-700">1. 纯文本动作解析模型（LLM）</span>
            <p class="text-[11px] text-slate-400 mt-0.5">
              音频转写由本机 GPU（faster-whisper）完成，仅发送纯文字时间轴给 LLM，不上传视频。
            </p>
          </div>
          <div class="flex items-center gap-2">
            <span
              class="text-[11px] px-2 py-0.5 rounded-full font-medium"
              :class="
                config.hasAiKey
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-amber-50 text-amber-700'
              "
            >
              {{ config.hasAiKey ? 'Key 已配置' : '未配置 Key' }}
            </span>
            <button
              v-if="config.hasAiKey"
              type="button"
              :disabled="saving"
              @click="handleClearAiKey"
              class="text-[11px] text-rose-600 hover:underline"
            >
              清空 Key
            </button>
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs text-slate-500 mb-1">模型提供方</label>
            <select
              v-model="provider"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option value="openai">OpenAI 兼容纯文本（DeepSeek / 通义千问 / Ollama / GPT）</option>
              <option value="gemini">Google Gemini（纯文本模式）</option>
            </select>
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">模型名称（可选）</label>
            <input
              v-model="model"
              type="text"
              :placeholder="provider === 'gemini' ? 'gemini-2.5-flash' : 'gpt-4o-mini'"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">
            API Key（仅保存在本机 data/，留空则保持当前设置）
          </label>
          <input
            v-model="apiKey"
            type="password"
            autocomplete="off"
            :placeholder="config.hasAiKey ? '已配置（如需替换请重新输入）' : '输入 API Key...'"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">本机 GPU 语音转写模型（faster-whisper）</label>
          <select
            v-model="asrModel"
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
          >
            <option value="small">small（本机已缓存，极快，推荐默认）</option>
            <option value="medium">medium（中文更准，首次使用需自动下载）</option>
            <option value="large-v3-turbo">large-v3-turbo（高精度 + 速度均衡，8GB 显存可跑）</option>
          </select>
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">自定义 Base URL（可选，中转或本地模型）</label>
          <input
            v-model="baseUrl"
            type="text"
            :placeholder="
              provider === 'gemini'
                ? 'https://generativelanguage.googleapis.com'
                : 'https://api.openai.com/v1'
            "
            class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
          />
        </div>
      </div>

      <!-- Cookies Section -->
      <div class="space-y-2.5">
        <div class="flex items-center justify-between">
          <span class="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700">
            <KeyRound class="w-3.5 h-3.5 text-slate-500" />
            <span>2. 抖音 Cookie（可选，遇登录校验时使用）</span>
          </span>
          <div class="flex items-center gap-2">
            <span
              class="text-[11px] px-2 py-0.5 rounded-full font-medium"
              :class="
                config.hasCookies
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-slate-100 text-slate-500'
              "
            >
              {{ config.hasCookies ? `${config.cookiesLineCount} 条` : '未配置' }}
            </span>
            <button
              v-if="config.hasCookies"
              type="button"
              :disabled="saving"
              @click="handleClearCookies"
              class="text-[11px] text-rose-600 hover:underline"
            >
              清空 Cookie
            </button>
          </div>
        </div>

        <textarea
          v-model="cookiesText"
          rows="4"
          placeholder="粘贴 Netscape 格式 cookies.txt 内容（留空则保持当前设置）"
          class="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500/25"
        ></textarea>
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
          type="submit"
          :disabled="saving"
          class="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-45"
        >
          {{ saving ? '保存中...' : '保存配置' }}
        </button>
      </div>
    </form>
  </div>
</template>
