<template>
  <div class="inline-flex flex-wrap items-center gap-1.5">
    <!-- Ping Button -->
    <button type="button" @click="openPing" :disabled="!ip"
      class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
      v-tooltip="'Open live ICMP ping monitor'">
      <Radio class="w-3.5 h-3.5" />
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

    <!-- Port Check & DNS Diff Button -->
    <button type="button" @click="showToolsModal = true" :disabled="!ip"
      class="h-8 px-2.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
      v-tooltip="'TCP Port Check & Local vs Upstream DNS Diff'">
      <span>Ports / DNS</span>
    </button>

    <span v-if="wolStatus"
      class="px-2 py-1 rounded-lg text-[11px] font-medium bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300">
      {{ wolStatus }}
    </span>

    <!-- Live Ping Modal -->
    <Dialog v-model:visible="showPingModal" modal :draggable="false"
      :style="{ width: '42rem', maxWidth: '94vw' }"
      :header="`Live Ping · ${ip}`"
      @hide="stopPing">
      <div class="space-y-4 text-xs">
        <!-- Controls & Status -->
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <span class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg text-[11px] font-semibold border"
              :class="pingRunning
                ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-700 dark:text-emerald-400'
                : 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'">
              <span class="w-1.5 h-1.5 rounded-full" :class="pingRunning ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'"></span>
              {{ pingRunning ? 'Pinging (1s)' : 'Stopped' }}
            </span>
            <span v-if="lastSample" class="font-mono text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
              Last:
              <strong :class="lastSample.reachable ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'">
                {{ lastSample.reachable && lastSample.ms != null ? `${lastSample.ms.toFixed(1)} ms` : 'Timeout' }}
              </strong>
            </span>
          </div>
          <div class="flex items-center gap-1.5">
            <button v-if="!pingRunning" type="button" @click="startPing"
              class="h-8 px-3 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors">
              <Play class="w-3.5 h-3.5" /> Start
            </button>
            <button v-else type="button" @click="stopPing"
              class="h-8 px-3 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 bg-red-600 hover:bg-red-700 text-white transition-colors">
              <Square class="w-3 h-3" /> Stop
            </button>
            <button type="button" @click="clearPing" :disabled="pingSamples.length === 0"
              class="h-8 px-2.5 rounded-lg text-xs font-medium inline-flex items-center gap-1 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 disabled:opacity-40 transition-colors">
              <RotateCcw class="w-3.5 h-3.5" /> Clear
            </button>
          </div>
        </div>

        <!-- Live Stats Strip -->
        <div class="grid grid-cols-3 sm:grid-cols-6 gap-2">
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Sent / Recv</div>
            <div class="text-sm font-bold font-mono tabular-nums text-slate-900 dark:text-white mt-0.5">
              {{ pingStats.sent }}/{{ pingStats.received }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Loss</div>
            <div class="text-sm font-bold font-mono tabular-nums mt-0.5"
              :class="pingStats.lossPct > 0 ? 'text-red-600 dark:text-red-400' : 'text-emerald-600 dark:text-emerald-400'">
              {{ pingStats.lossPct.toFixed(0) }}%
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Min</div>
            <div class="text-sm font-bold font-mono tabular-nums text-slate-900 dark:text-white mt-0.5">
              {{ pingStats.min != null ? `${pingStats.min.toFixed(1)}ms` : '—' }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Avg</div>
            <div class="text-sm font-bold font-mono tabular-nums text-blue-600 dark:text-blue-400 mt-0.5">
              {{ pingStats.avg != null ? `${pingStats.avg.toFixed(1)}ms` : '—' }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Max</div>
            <div class="text-sm font-bold font-mono tabular-nums text-slate-900 dark:text-white mt-0.5">
              {{ pingStats.max != null ? `${pingStats.max.toFixed(1)}ms` : '—' }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/70">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Jitter</div>
            <div class="text-sm font-bold font-mono tabular-nums text-slate-900 dark:text-white mt-0.5">
              {{ pingStats.jitter != null ? `${pingStats.jitter.toFixed(1)}ms` : '—' }}
            </div>
          </div>
        </div>

        <!-- Live Latency Chart -->
        <div class="px-2 pt-1.5 pb-0.5 rounded-lg bg-white dark:bg-slate-900/50 border border-slate-200/80 dark:border-slate-700/80">
          <div class="h-[180px]">
            <div v-if="pingSamples.length === 0" class="h-full flex items-center justify-center text-slate-400">
              Waiting for first ICMP reply…
            </div>
            <apexchart v-else type="area" height="100%" :options="pingChartOptions" :series="pingChartSeries" />
          </div>
        </div>

        <!-- Reply Log -->
        <div>
          <div class="text-[10px] uppercase font-semibold text-slate-400 mb-1">
            ICMP Replies ({{ pingSamples.length }})
          </div>
          <div class="h-36 overflow-y-auto custom-scrollbar border border-slate-200 dark:border-slate-700 rounded-lg divide-y divide-slate-100 dark:divide-slate-800 font-mono text-[11px]">
            <div v-if="pingSamples.length === 0" class="px-3 py-4 text-center text-slate-400">
              No replies yet
            </div>
            <div v-for="s in reversedSamples" :key="s.seq" class="px-3 py-1.5 flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <span class="w-1.5 h-1.5 rounded-full shrink-0" :class="s.reachable ? 'bg-emerald-500' : 'bg-red-500'"></span>
                <span class="text-slate-400 tabular-nums">#{{ s.seq }}</span>
                <span class="text-slate-500 dark:text-slate-400 tabular-nums">{{ s.time }}</span>
              </div>
              <span class="font-semibold tabular-nums" :class="s.reachable ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'">
                {{ s.reachable && s.ms != null ? `${s.ms.toFixed(1)} ms` : 'Request timed out' }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </Dialog>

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
    <!-- Port Check & DNS Diff Modal -->
    <Dialog v-model:visible="showToolsModal" modal :draggable="false"
      :style="{ width: '36rem', maxWidth: '94vw' }"
      :header="`Diagnostics · ${ip}`">
      <div class="space-y-5 text-xs">
        <!-- Quick TCP Port Check -->
        <div class="space-y-2">
          <div class="font-semibold text-slate-900 dark:text-white">Quick TCP Port Check</div>
          <form @submit.prevent="runPortCheck" class="flex gap-2">
            <input v-model="portListInput" type="text" placeholder="22, 80, 443, 8123" class="box-input h-8 !text-xs font-mono flex-1" />
            <button type="submit" :disabled="portChecking" class="btn-primary h-8 !px-3 !text-xs">
              {{ portChecking ? 'Checking…' : 'Check' }}
            </button>
          </form>
          <div v-if="portResults.length" class="flex flex-wrap gap-1.5 pt-1">
            <span v-for="r in portResults" :key="r.port"
              class="px-2 py-0.5 rounded font-mono text-[11px] font-semibold"
              :class="r.open ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-400'">
              :{{ r.port }} {{ r.open ? `OPEN (${r.latency_ms}ms)` : 'closed' }}
            </span>
          </div>
        </div>

        <!-- Local vs Upstream DNS Diff -->
        <div class="space-y-2 pt-3 border-t border-slate-100 dark:border-slate-700/60">
          <div class="font-semibold text-slate-900 dark:text-white">DNS Lookup Diff (Local vs 1.1.1.1)</div>
          <form @submit.prevent="runDnsDiff" class="flex gap-2">
            <input v-model="dnsDomainInput" type="text" placeholder="example.com" class="box-input h-8 !text-xs font-mono flex-1" />
            <button type="submit" :disabled="dnsChecking" class="btn-primary h-8 !px-3 !text-xs">
              {{ dnsChecking ? 'Looking up…' : 'Lookup' }}
            </button>
          </form>
          <div v-if="dnsResult" class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 space-y-1 font-mono text-[11px]">
            <div>Local ({{ dnsResult.local.server }}): <strong>{{ dnsResult.local.answers.join(', ') || dnsResult.local.error || 'NXDOMAIN/None' }}</strong></div>
            <div>Upstream ({{ dnsResult.upstream.server }}): <strong>{{ dnsResult.upstream.answers.join(', ') || dnsResult.upstream.error || 'None' }}</strong></div>
            <div v-if="dnsResult.blocked_locally" class="text-amber-600 dark:text-amber-400 font-sans font-semibold">Blocked or sinkholed locally</div>
          </div>
        </div>
      </div>
    </Dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onUnmounted } from 'vue'
import { Radio, Power, Loader2, Network, Play, Square, RotateCcw } from 'lucide-vue-next'
import Dialog from 'primevue/dialog'
import api from '@/utils/api'
import { useTheme } from '@/composables/useTheme'

const props = defineProps({
  ip: { type: String, default: '' },
  mac: { type: String, default: '' }
})

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')

const waking = ref(false)
const wolStatus = ref('')

// Live Ping Modal state
const showPingModal = ref(false)
const pingRunning = ref(false)
const pingSamples = ref([]) // { seq, time, reachable, ms }
let pingSeq = 0
let pingTimer = null
let pingRunId = 0
const MAX_SAMPLES = 60

const reversedSamples = computed(() => [...pingSamples.value].reverse())
const lastSample = computed(() => pingSamples.value[pingSamples.value.length - 1] || null)

const pingStats = computed(() => {
  const sent = pingSamples.value.length
  const rtts = pingSamples.value.filter(s => s.reachable && s.ms != null).map(s => s.ms)
  const received = pingSamples.value.filter(s => s.reachable).length
  const lossPct = sent > 0 ? ((sent - received) / sent) * 100 : 0
  if (!rtts.length) {
    return { sent, received, lossPct, min: null, avg: null, max: null, jitter: null }
  }
  const min = Math.min(...rtts)
  const max = Math.max(...rtts)
  const avg = rtts.reduce((a, b) => a + b, 0) / rtts.length
  let jitter = null
  if (rtts.length > 1) {
    let diffs = 0
    for (let i = 1; i < rtts.length; i++) diffs += Math.abs(rtts[i] - rtts[i - 1])
    jitter = diffs / (rtts.length - 1)
  }
  return { sent, received, lossPct, min, avg, max, jitter }
})

const pingChartSeries = computed(() => [{
  name: 'RTT (ms)',
  data: pingSamples.value.map(s => ({ x: `#${s.seq}`, y: s.reachable && s.ms != null ? Number(s.ms.toFixed(2)) : null }))
}])

const pingChartOptions = computed(() => ({
  chart: {
    type: 'area',
    toolbar: { show: false },
    zoom: { enabled: false },
    animations: { enabled: false },
    parentHeightOffset: 0,
    background: 'transparent',
    fontFamily: 'inherit'
  },
  theme: { mode: isDark.value ? 'dark' : 'light' },
  stroke: { curve: 'smooth', width: 2 },
  colors: ['#3b82f6'],
  fill: { type: 'gradient', gradient: { opacityFrom: 0.35, opacityTo: 0.04 } },
  markers: { size: 3, strokeWidth: 0 },
  dataLabels: { enabled: false },
  xaxis: {
    labels: { style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' } },
    axisBorder: { show: false },
    axisTicks: { show: false }
  },
  yaxis: {
    min: 0,
    labels: {
      style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' },
      formatter: (v) => (v != null ? `${Number(v).toFixed(1)} ms` : '')
    }
  },
  grid: {
    borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)',
    strokeDashArray: 4,
    xaxis: { lines: { show: true } },
    yaxis: { lines: { show: true } },
    padding: { top: -8, right: 6, bottom: -6, left: 4 }
  },
  tooltip: {
    theme: isDark.value ? 'dark' : 'light',
    y: { formatter: (v) => (v != null ? `${Number(v).toFixed(1)} ms` : 'Timeout') }
  }
}))

const formatTimeNow = () => {
  const d = new Date()
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map(n => String(n).padStart(2, '0')).join(':')
}

const pollOnce = async (runId) => {
  if (!pingRunning.value || runId !== pingRunId || !props.ip) return
  try {
    const res = await api.post('/tools/ping', { ip: props.ip, count: 1 })
    if (runId !== pingRunId) return
    const data = res.data || {}
    pingSeq += 1
    const sample = {
      seq: pingSeq,
      time: formatTimeNow(),
      reachable: Boolean(data.reachable),
      ms: data.avg_ms ?? data.min_ms ?? null
    }
    const next = [...pingSamples.value, sample]
    pingSamples.value = next.length > MAX_SAMPLES ? next.slice(next.length - MAX_SAMPLES) : next
  } catch {
    if (runId !== pingRunId) return
    pingSeq += 1
    const next = [...pingSamples.value, { seq: pingSeq, time: formatTimeNow(), reachable: false, ms: null }]
    pingSamples.value = next.length > MAX_SAMPLES ? next.slice(next.length - MAX_SAMPLES) : next
  }
  if (pingRunning.value && runId === pingRunId) {
    pingTimer = setTimeout(() => pollOnce(runId), 1000)
  }
}

const startPing = () => {
  if (!props.ip || pingRunning.value) return
  pingRunning.value = true
  pingRunId += 1
  pollOnce(pingRunId)
}

const stopPing = () => {
  pingRunning.value = false
  pingRunId += 1
  if (pingTimer) {
    clearTimeout(pingTimer)
    pingTimer = null
  }
}

const clearPing = () => {
  pingSamples.value = []
  pingSeq = 0
}

const openPing = () => {
  if (!props.ip) return
  clearPing()
  showPingModal.value = true
  startPing()
}

watch(showPingModal, (visible) => {
  if (!visible) stopPing()
})

onUnmounted(stopPing)

// SNMP Probe Modal state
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

const showToolsModal = ref(false)
const portListInput = ref('22, 80, 443')
const portChecking = ref(false)
const portResults = ref([])
const dnsDomainInput = ref('')
const dnsChecking = ref(false)
const dnsResult = ref(null)

const runPortCheck = async () => {
  const ports = portListInput.value.split(',').map(p => parseInt(p.trim(), 10)).filter(n => n >= 1 && n <= 65535).slice(0, 10)
  if (!ports.length || !props.ip) return
  portChecking.value = true
  try {
    const res = await api.post('/tools/port-check', { ip: props.ip, ports })
    portResults.value = res.data?.results || []
  } finally {
    portChecking.value = false
  }
}

const runDnsDiff = async () => {
  if (!dnsDomainInput.value.trim()) return
  dnsChecking.value = true
  try {
    const res = await api.post('/tools/dns-lookup', { domain: dnsDomainInput.value.trim() })
    dnsResult.value = res.data
  } finally {
    dnsChecking.value = false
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
