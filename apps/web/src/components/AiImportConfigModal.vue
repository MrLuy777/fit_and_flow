<script setup lang="ts">
import { Bot, CheckCircle2, Loader2, Wifi, X } from 'lucide-vue-next';
import { ref, watch } from 'vue';
import { testImportConfig, updateImportConfig } from '../modules/ai-import/api';
import type { ImportConfigStatus } from '../types/api';

const props = defineProps<{
  open: boolean;
  config: ImportConfigStatus;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'updated', status: ImportConfigStatus): void;
}>();

const provider = ref<'gemini' | 'openai'>('gemini');
const apiKey = ref('');
const model = ref('');
const baseUrl = ref('');
const saving = ref(false);
const testing = ref(false);
const testResult = ref<string | null>(null);
const errorMessage = ref<string | null>(null);

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return;
    provider.value = props.config.provider;
    model.value = props.config.model;
    baseUrl.value = props.config.baseUrl;
    apiKey.value = '';
    testResult.value = null;
    errorMessage.value = null;
  }
);

async function handleTestConnection() {
  testing.value = true;
  testResult.value = null;
  errorMessage.value = null;
  try {
    const res = await testImportConfig({
      provider: provider.value,
      model: model.value.trim(),
      baseUrl: baseUrl.value.trim(),
      ...(apiKey.value.trim() ? { apiKey: apiKey.value.trim() } : {}),
    });
    testResult.value = `连接成功（${res.provider} / ${res.model}，耗时 ${res.latencyMs}ms）`;
  } catch (err) {
    errorMessage.value = err instanceof Error ? err.message : '连接测试失败';
  } finally {
    testing.value = false;
  }
}

async function handleSave() {
  saving.value = true;
  errorMessage.value = null;
  try {
    const payload: {
      provider: 'gemini' | 'openai';
      model: string;
      baseUrl: string;
      apiKey?: string;
    } = {
      provider: provider.value,
      model: model.value.trim(),
      baseUrl: baseUrl.value.trim(),
    };
    if (apiKey.value.trim()) {
      payload.apiKey = apiKey.value.trim();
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
      class="bg-white w-full sm:max-w-lg max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl p-5 space-y-5 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2 font-semibold text-slate-900">
          <Bot class="w-4 h-4 text-emerald-600" />
          <span>AI 模型设置</span>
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

      <div
        v-if="testResult"
        class="px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs flex items-center gap-1.5"
      >
        <CheckCircle2 class="w-3.5 h-3.5 shrink-0" />
        <span>{{ testResult }}</span>
      </div>

      <div class="space-y-3.5">
        <div class="flex items-center justify-between gap-2">
          <div>
            <span class="text-xs font-semibold text-slate-700">纯文本动作解析接口</span>
            <p class="text-[11px] text-slate-400 mt-0.5">
              本机 GPU 默认使用最佳精度模型提取时间轴，仅发送纯文字时间轴给 LLM。
            </p>
          </div>
          <div class="flex items-center gap-2 shrink-0">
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
              <option value="gemini">Google Gemini（纯文本）</option>
              <option value="openai">OpenAI 兼容接口（DeepSeek / 通义千问 / Ollama / GPT）</option>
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
            API Key（仅保存在本机 data/，留空则保持当前设置；本机 Ollama 可留空）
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
          <label class="block text-xs text-slate-500 mb-1">自定义 Base URL（可选，中转或本机 Ollama）</label>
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

      <div class="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
        <button
          type="button"
          :disabled="testing || saving"
          @click="handleTestConnection"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-45"
        >
          <Loader2 v-if="testing" class="w-3.5 h-3.5 animate-spin" />
          <Wifi v-else class="w-3.5 h-3.5 text-emerald-600" />
          <span>{{ testing ? '测试中...' : '测试 AI 连接' }}</span>
        </button>
        <div class="flex gap-2">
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
      </div>
    </form>
  </div>
</template>
