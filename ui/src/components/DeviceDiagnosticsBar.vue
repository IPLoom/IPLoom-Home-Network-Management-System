<template>
  <div class="inline-flex flex-wrap items-center gap-1.5">
    <!-- Ping Button -->
    <button type="button" @click="runPing" :disabled="pinging || !ip"
      class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
      v-tooltip="'Run 3-packet ICMP ping'">
      <Loader2 v-if="pinging" class="w-3.5 h-3.5 animate-spin" />
      <Radio v-else class="w-3.5 h-3.5" />
      <span>Ping</span>
    </button>

    <!-- Wake-on-LAN Button -->
    <button v-if="mac" type="button" @click="runWol" :disabled="waking"
      class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
      v-tooltip="'Send Wake-on-LAN magic packet'">
      <Loader2 v-if="waking" class="w-3.5 h-3.5 animate-spin" />
      <Power v-else class="w-3.5 h-3.5" />
      <span>Wake</span>
    </button>

    <!-- Inline Result Pill -->
    <span v-if="pingResult"
      class="px-2 py-1 rounded-lg text-[11px] font-mono font-semibold tabular-nums border"
      :class="pingResult.reachable
        ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-700 dark:text-emerald-400'
        : 'bg-red-500/10 border-red-500/20 text-red-600 dark:text-red-400'">
      {{ pingResult.reachable
        ? `${pingResult.avg_ms != null ? pingResult.avg_ms.toFixed(1) + ' ms' : 'Reachable'} · ${pingResult.packet_loss_pct}% loss`
        : 'Unreachable (100% loss)' }}
    </span>
    <span v-if="wolStatus"
      class="px-2 py-1 rounded-lg text-[11px] font-medium bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300">
      {{ wolStatus }}
    </span>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Radio, Power, Loader2 } from 'lucide-vue-next'
import api from '@/utils/api'

const props = defineProps({
  ip: { type: String, default: '' },
  mac: { type: String, default: '' }
})

const pinging = ref(false)
const waking = ref(false)
const pingResult = ref(null)
const wolStatus = ref('')

const runPing = async () => {
  if (!props.ip || pinging.value) return
  pinging.value = true
  pingResult.value = null
  try {
    pingResult.value = (await api.post('/tools/ping', { ip: props.ip, count: 3 })).data
  } catch {
    pingResult.value = { reachable: false, packet_loss_pct: 100 }
  } finally {
    pinging.value = false
  }
}

const runWol = async () => {
  if (!props.mac || waking.value) return
  waking.value = true
  wolStatus.value = ''
  try {
    await api.post('/tools/wol', { mac: props.mac })
    wolStatus.value = 'WoL packet sent'
    setTimeout(() => { wolStatus.value = '' }, 4000)
  } catch (e) {
    wolStatus.value = e.response?.data?.detail || 'WoL failed'
  } finally {
    waking.value = false
  }
}
</script>
