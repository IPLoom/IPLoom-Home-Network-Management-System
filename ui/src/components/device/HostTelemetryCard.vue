<template>
  <div class="card-base space-y-3">
    <div class="flex items-center justify-between gap-2">
      <div>
        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Host Telemetry (SSH)</h3>
        <p class="text-[11px] text-slate-500 dark:text-slate-400">Agentless CPU, RAM, disk &amp; Docker stats via saved SSH profile</p>
      </div>
      <button type="button" @click="pollNow" :disabled="polling"
        class="pagination-btn h-7 !px-2.5 text-[11px] disabled:opacity-40">
        {{ polling ? 'Polling…' : 'Poll SSH' }}
      </button>
    </div>

    <div v-if="error" class="text-xs text-amber-600 dark:text-amber-400">{{ error }}</div>

    <div v-if="telemetry" class="space-y-3 text-xs">
      <div class="grid grid-cols-3 gap-2 tabular-nums">
        <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-100 dark:border-slate-700/60">
          <div class="text-[10px] uppercase font-bold text-slate-400">Load (1m)</div>
          <div class="text-sm font-bold text-slate-900 dark:text-white mt-0.5">{{ telemetry.load_1m ?? '—' }}</div>
        </div>
        <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-100 dark:border-slate-700/60">
          <div class="text-[10px] uppercase font-bold text-slate-400">Memory</div>
          <div class="text-sm font-bold text-slate-900 dark:text-white mt-0.5">{{ telemetry.mem_used_pct != null ? `${telemetry.mem_used_pct}%` : '—' }}</div>
        </div>
        <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-100 dark:border-slate-700/60">
          <div class="text-[10px] uppercase font-bold text-slate-400">Root Disk</div>
          <div class="text-sm font-bold text-slate-900 dark:text-white mt-0.5">{{ telemetry.disk_used_pct != null ? `${telemetry.disk_used_pct}%` : '—' }}</div>
        </div>
      </div>

      <div v-if="telemetry.containers?.length" class="space-y-1">
        <div class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Docker Containers ({{ telemetry.containers.length }})</div>
        <div class="flex flex-wrap gap-1.5">
          <span v-for="c in telemetry.containers" :key="c.name"
            class="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 font-mono text-[10px] text-slate-700 dark:text-slate-300">
            {{ c.name }} · {{ c.status }}
          </span>
        </div>
      </div>
    </div>
    <p v-else-if="!error" class="text-[11px] text-slate-400">
      Save credentials for this host in the SSH Workspace, then click <strong>Poll SSH</strong> to collect live metrics.
    </p>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import api from '@/utils/api'

const props = defineProps({
  deviceId: { type: String, required: true },
  initialTelemetry: { type: Object, default: null },
})

const telemetry = ref(props.initialTelemetry)
const polling = ref(false)
const error = ref('')

watch(() => props.initialTelemetry, (val) => {
  if (val) telemetry.value = val
})

const pollNow = async () => {
  polling.value = true
  error.value = ''
  try {
    const res = await api.post(`/ssh/telemetry/${props.deviceId}`)
    telemetry.value = res.data
  } catch (e) {
    error.value = e.response?.data?.detail || 'SSH telemetry poll failed'
  } finally {
    polling.value = false
  }
}
</script>
