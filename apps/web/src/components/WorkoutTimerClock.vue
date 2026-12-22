<script setup lang="ts">
import { Clock } from 'lucide-vue-next';
import { onUnmounted, ref, watch } from 'vue';
import { formatTimerClock } from '../lib/fitness';

const props = defineProps<{
  status: 'in_progress' | 'completed';
  activeStartedAt: number | null;
  accumulatedSec: number;
  durationSec: number;
  elapsedSec: number;
  serverNowEpoch: number;
}>();

const liveElapsedSec = ref(0);
let timerHandle: ReturnType<typeof setInterval> | null = null;
let serverOffsetMs = 0;

function updateLiveElapsed() {
  if (props.status === 'in_progress' && props.activeStartedAt !== null) {
    const adjustedNowSec = (Date.now() - serverOffsetMs) / 1000;
    const segment = Math.max(0, Math.floor(adjustedNowSec - props.activeStartedAt));
    liveElapsedSec.value = (props.accumulatedSec || 0) + segment;
  } else {
    liveElapsedSec.value = props.durationSec || props.elapsedSec || 0;
  }
}

function stopTimerLoop() {
  if (timerHandle !== null) {
    clearInterval(timerHandle);
    timerHandle = null;
  }
}

function syncAndStart() {
  stopTimerLoop();
  if (props.serverNowEpoch) {
    serverOffsetMs = Date.now() - props.serverNowEpoch * 1000;
  } else {
    serverOffsetMs = 0;
  }
  updateLiveElapsed();
  if (props.status === 'in_progress' && props.activeStartedAt !== null) {
    timerHandle = setInterval(updateLiveElapsed, 1000);
  }
}

watch(
  () => [
    props.status,
    props.activeStartedAt,
    props.accumulatedSec,
    props.durationSec,
    props.elapsedSec,
    props.serverNowEpoch,
  ],
  syncAndStart,
  { immediate: true }
);

onUnmounted(stopTimerLoop);
</script>

<template>
  <div
    class="px-3.5 py-2 rounded-xl bg-slate-900 text-white font-mono text-lg sm:text-xl font-bold tabular-nums flex items-center gap-2"
  >
    <Clock class="w-4 h-4 text-emerald-400" />
    <span>{{ formatTimerClock(liveElapsedSec) }}</span>
  </div>
</template>
