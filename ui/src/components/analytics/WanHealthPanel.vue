<template>
    <div class="card-base !p-5 shadow-sm space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
                <h3 class="text-base font-semibold text-slate-900 dark:text-white">WAN & Gateway Health</h3>
                <p class="text-[11px] text-slate-400">Continuous internet uplink reachability, latency, and public IPv4 monitoring</p>
            </div>
            <div class="flex items-center gap-2">
                <button @click="runSpeedtest" :disabled="testingSpeed"
                    class="h-8 px-3 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors">
                    {{ testingSpeed ? 'Testing Speed...' : 'Run Speedtest' }}
                </button>
                <button @click="probeNow" :disabled="probing"
                    class="h-8 px-3 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors">
                    {{ probing ? 'Probing...' : 'Probe Now' }}
                </button>
            </div>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">WAN Status</div>
                <div class="text-base font-bold mt-0.5"
                    :class="status.wan?.reachable === true ? 'text-emerald-600 dark:text-emerald-400' : (status.wan?.reachable === false ? 'text-red-500' : 'text-slate-400')">
                    {{ status.wan?.reachable === true ? 'Online' : (status.wan?.reachable === false ? 'Offline' : 'Pending') }}
                </div>
                <div class="text-[10px] text-slate-400 font-mono truncate">{{ status.wan?.target || '1.1.1.1' }}</div>
            </div>

            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">24h Uptime</div>
                <div class="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                    {{ status.uptime_24h_pct != null ? `${status.uptime_24h_pct}%` : '—' }}
                </div>
                <div class="text-[10px] text-slate-400">{{ status.samples_24h || 0 }} samples</div>
            </div>

            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">WAN RTT</div>
                <div class="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                    {{ status.wan?.latency_ms != null ? `${status.wan.latency_ms} ms` : '—' }}
                </div>
                <div class="text-[10px] text-slate-400">p95 {{ status.p95_latency_24h_ms ?? '—' }} ms</div>
            </div>

            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">Gateway RTT</div>
                <div class="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                    {{ status.gateway?.latency_ms != null ? `${status.gateway.latency_ms} ms` : '—' }}
                </div>
                <div class="text-[10px] text-slate-400 font-mono truncate">{{ status.gateway?.target || 'Auto' }}</div>
            </div>

            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">Public IPv4</div>
                <div class="text-sm font-bold font-mono text-slate-900 dark:text-white mt-1 truncate" :title="status.public_ip || ''">
                    {{ status.public_ip || '—' }}
                </div>
                <div class="text-[10px] text-slate-400">WAN Address</div>
            </div>
        </div>

        <!-- Latest Speedtest Strip -->
        <div v-if="latestSpeedtest" class="px-3.5 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div class="flex flex-wrap items-center gap-4 tabular-nums">
                <span class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Speedtest</span>
                <span>Down: <strong class="text-emerald-600 dark:text-emerald-400">{{ latestSpeedtest.down_mbps }} Mbps</strong></span>
                <span>Up: <strong class="text-slate-900 dark:text-white">{{ latestSpeedtest.up_mbps }} Mbps</strong></span>
                <span>Jitter: <strong class="text-slate-700 dark:text-slate-200">{{ latestSpeedtest.jitter_ms }} ms</strong></span>
                <span class="text-slate-400">Idle {{ latestSpeedtest.idle_ms }} ms / Loaded {{ latestSpeedtest.loaded_ms }} ms</span>
            </div>
        </div>

        <!-- 24h Latency Timeline Chart -->
        <div v-if="chartSeries[0].data.length > 1" class="pt-1">
            <div class="h-[180px]">
                <apexchart type="line" height="100%" :options="chartOptions" :series="chartSeries" />
            </div>
        </div>
    </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/utils/api'
import { useTheme } from '@/composables/useTheme'
import { parseUTC } from '@/utils/date'

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')

const probing = ref(false)
const testingSpeed = ref(false)
const latestSpeedtest = ref(null)
const status = ref({
    wan: null,
    gateway: null,
    public_ip: null,
    uptime_24h_pct: null,
    avg_latency_24h_ms: null,
    p95_latency_24h_ms: null,
    samples_24h: 0,
})
const history = ref([])

const chartSeries = computed(() => {
    const wanPts = []
    const gwPts = []
    for (const row of history.value) {
        if (!row.timestamp || row.latency_ms == null) continue
        const ts = parseUTC(row.timestamp).toMillis()
        if (row.target_type === 'wan') wanPts.push([ts, row.latency_ms])
        else if (row.target_type === 'gateway') gwPts.push([ts, row.latency_ms])
    }
    const out = [{ name: 'WAN RTT (ms)', data: wanPts }]
    if (gwPts.length > 0) out.push({ name: 'Gateway RTT (ms)', data: gwPts })
    return out
})

const chartOptions = computed(() => ({
    chart: { type: 'line', toolbar: { show: false }, zoom: { enabled: false }, background: 'transparent', fontFamily: 'inherit' },
    stroke: { curve: 'smooth', width: 2 },
    colors: ['#3b82f6', '#10b981'],
    xaxis: {
        type: 'datetime',
        labels: { datetimeUTC: false, style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' } },
        axisBorder: { show: false },
        axisTicks: { show: false },
    },
    yaxis: {
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' },
            formatter: (v) => `${Math.round(v)}ms`,
        },
    },
    grid: {
        borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)',
        strokeDashArray: 4,
        xaxis: { lines: { show: true } },
        yaxis: { lines: { show: true } },
    },
    legend: { position: 'top', horizontalAlign: 'right', fontSize: '11px', labels: { colors: isDark.value ? '#cbd5e1' : '#475569' } },
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'HH:mm' } },
}))

const fetchAll = async () => {
    const [stRes, histRes, spRes] = await Promise.allSettled([
        api.get('/wan/status'),
        api.get('/wan/history', { params: { range: '24h', limit: 300 } }),
        api.get('/wan/speedtests', { params: { limit: 1 } }),
    ])
    if (stRes.status === 'fulfilled' && stRes.value.data) status.value = stRes.value.data
    if (histRes.status === 'fulfilled' && Array.isArray(histRes.value.data)) history.value = histRes.value.data
    if (spRes.status === 'fulfilled' && Array.isArray(spRes.value.data) && spRes.value.data.length) {
        latestSpeedtest.value = spRes.value.data[0]
    }
}

const runSpeedtest = async () => {
    testingSpeed.value = true
    try {
        const res = await api.post('/wan/speedtest')
        if (res.data) latestSpeedtest.value = res.data
    } finally {
        testingSpeed.value = false
    }
}

const probeNow = async () => {
    probing.value = true
    try {
        await api.post('/wan/probe')
        await fetchAll()
    } finally {
        probing.value = false
    }
}

onMounted(fetchAll)
</script>
