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

    <!-- SNMP Probe Button -->
    <button type="button" @click="openSnmp" :disabled="!ip"
      class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
      v-tooltip="'Probe SNMPv2c system info, interfaces & switch MAC table'">
      <Network class="w-3.5 h-3.5" />
      <span>SNMP</span>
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

    <!-- SNMP Probe Modal -->
    <Dialog v-model:visible="showSnmpModal" modal :draggable="false"
      :style="{ width: '38rem', maxWidth: '94vw' }"
      :header="`SNMPv2c Probe · ${ip}`">
      <div class="space-y-4 text-xs">
        <form @submit.prevent="runSnmp" class="flex flex-wrap items-center gap-2">
          <input v-model="snmpCommunity" type="text" placeholder="Community (public)"
            class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 font-mono text-xs flex-1" />
          <input v-model.number="snmpPort" type="number" min="1" max="65535"
            class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 font-mono text-xs w-24" />
          <button type="submit" :disabled="snmpLoading"
            class="h-8 px-3.5 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40">
            {{ snmpLoading ? 'Probing...' : 'Probe' }}
          </button>
        </form>

        <div v-if="snmpError" class="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-600 dark:text-red-400">
          {{ snmpError }}
        </div>

        <div v-if="snmpResult" class="space-y-3">
          <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70 space-y-1">
            <div><span class="text-slate-400">Name:</span> <span class="font-mono font-semibold">{{ snmpResult.sys_name || '—' }}</span></div>
            <div><span class="text-slate-400">Description:</span> <span class="font-mono break-words">{{ snmpResult.sys_descr || '—' }}</span></div>
            <div><span class="text-slate-400">Uptime:</span> <span class="font-mono">{{ snmpResult.uptime_seconds != null ? `${Math.floor(snmpResult.uptime_seconds / 3600)}h` : '—' }}</span></div>
          </div>

          <div v-if="snmpResult.interfaces?.length">
            <div class="text-[10px] uppercase font-semibold text-slate-400 mb-1">Interfaces ({{ snmpResult.interfaces.length }})</div>
            <div class="max-h-40 overflow-y-auto border border-slate-200 dark:border-slate-700 rounded-lg divide-y divide-slate-100 dark:divide-slate-800">
              <div v-for="iface in snmpResult.interfaces" :key="iface.index" class="px-3 py-1.5 flex items-center justify-between">
                <span class="font-mono">{{ iface.name }}</span>
                <span class="px-1.5 py-0.5 rounded text-[10px] uppercase font-bold"
                  :class="iface.status === 'up' ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' : 'bg-slate-200 dark:bg-slate-700 text-slate-500'">
                  {{ iface.status }}
                </span>
              </div>
            </div>
          </div>

          <div v-if="snmpResult.mac_ports?.length">
            <div class="text-[10px] uppercase font-semibold text-slate-400 mb-1">Bridge MAC Table ({{ snmpResult.mac_ports.length }})</div>
            <div class="max-h-40 overflow-y-auto border border-slate-200 dark:border-slate-700 rounded-lg divide-y divide-slate-100 dark:divide-slate-800">
              <div v-for="mp in snmpResult.mac_ports" :key="mp.mac" class="px-3 py-1.5 flex items-center justify-between font-mono">
                <span>{{ mp.mac }}</span>
                <span class="text-slate-400">Port {{ mp.bridge_port }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Radio, Power, Loader2, Network } from 'lucide-vue-next'
import Dialog from 'primevue/dialog'
import api from '@/utils/api'

const props = defineProps({
  ip: { type: String, default: '' },
  mac: { type: String, default: '' }
})

const pinging = ref(false)
const waking = ref(false)
const pingResult = ref(null)
const wolStatus = ref('')

const showSnmpModal = ref(false)
const snmpCommunity = ref('public')
const snmpPort = ref(161)
const snmpLoading = ref(false)
const snmpError = ref('')
const snmpResult = ref(null)

const openSnmp = () => {
  snmpError.value = ''
  showSnmpModal.value = true
}

const runSnmp = async () => {
  if (!props.ip || snmpLoading.value) return
  snmpLoading.value = true
  snmpError.value = ''
  snmpResult.value = null
  try {
    const res = await api.post('/tools/snmp-probe', {
      ip: props.ip,
      community: snmpCommunity.value || 'public',
      port: snmpPort.value || 161
    })
    snmpResult.value = res.data
  } catch (e) {
    snmpError.value = e.response?.data?.detail || 'SNMP probe failed'
  } finally {
    snmpLoading.value = false
  }
}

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
