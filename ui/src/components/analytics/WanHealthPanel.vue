<template>
    <div class="space-y-4">
        <!-- Top KPI Row (matches DNS Security & Traffic tabs) -->
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div class="card-stat">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-medium text-slate-500 dark:text-slate-400">WAN Status</span>
                    <div class="p-1.5 rounded-lg"
                        :class="status.wan?.reachable === true ? 'bg-emerald-500/10' : (status.wan?.reachable === false ? 'bg-red-500/10' : 'bg-slate-100 dark:bg-slate-800')">
                        <Globe class="h-3.5 w-3.5"
                            :class="status.wan?.reachable === true ? 'text-emerald-500' : (status.wan?.reachable === false ? 'text-red-500' : 'text-slate-400')" />
                    </div>
                </div>
                <div class="heading-xl mt-2"
                    :class="status.wan?.reachable === true ? '!text-emerald-600 dark:!text-emerald-400' : (status.wan?.reachable === false ? '!text-red-600 dark:!text-red-400' : '')">
                    {{ status.wan?.reachable === true ? 'Online' : (status.wan?.reachable === false ? 'Offline' : 'Pending') }}
                </div>
                <div class="text-[11px] text-slate-400 font-mono truncate mt-0.5">{{ status.wan?.target || '1.1.1.1' }}</div>
            </div>

            <div class="card-stat">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-medium text-slate-500 dark:text-slate-400">24h Uptime</span>
                    <div class="p-1.5 bg-blue-500/10 rounded-lg">
                        <Activity class="h-3.5 w-3.5 text-blue-500" />
                    </div>
                </div>
                <div class="heading-xl mt-2 tabular-nums">
                    {{ status.uptime_24h_pct != null ? `${status.uptime_24h_pct}%` : '—' }}
                </div>
                <div class="text-[11px] text-slate-400 mt-0.5">{{ status.samples_24h || 0 }} samples</div>
            </div>

            <div class="card-stat">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-medium text-slate-500 dark:text-slate-400">WAN RTT</span>
                    <div class="p-1.5 bg-amber-500/10 rounded-lg">
                        <Clock class="h-3.5 w-3.5 text-amber-500" />
                    </div>
                </div>
                <div class="heading-xl mt-2 tabular-nums">
                    {{ status.wan?.latency_ms != null ? `${status.wan.latency_ms} ms` : '—' }}
                </div>
                <div class="text-[11px] text-slate-400 mt-0.5">p95 {{ status.p95_latency_24h_ms ?? '—' }} ms</div>
            </div>

            <div class="card-stat">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Gateway RTT</span>
                    <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
                        <Router class="h-3.5 w-3.5 text-slate-600 dark:text-slate-300" />
                    </div>
                </div>
                <div class="heading-xl mt-2 tabular-nums">
                    {{ status.gateway?.latency_ms != null ? `${status.gateway.latency_ms} ms` : '—' }}
                </div>
                <div class="text-[11px] text-slate-400 font-mono truncate mt-0.5">{{ status.gateway?.target || 'Auto' }}</div>
            </div>

            <div class="card-stat col-span-2 lg:col-span-1">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Public IPv4</span>
                    <div class="p-1.5 bg-indigo-500/10 rounded-lg">
                        <Network class="h-3.5 w-3.5 text-indigo-500" />
                    </div>
                </div>
                <div class="text-lg font-semibold font-mono text-slate-900 dark:text-white mt-2.5 truncate" :title="status.public_ip || ''">
                    {{ status.public_ip || '—' }}
                </div>
                <div class="text-[11px] text-slate-400 mt-0.5">WAN Address</div>
            </div>
        </div>

        <!-- Latency History Card -->
        <div class="card-base !p-5 shadow-sm">
            <div class="flex flex-wrap items-center justify-between gap-2 mb-4">
                <div>
                    <h3 class="text-base font-semibold text-slate-900 dark:text-white">Latency History</h3>
                    <p class="text-[11px] text-slate-400">WAN &amp; gateway TCP round-trip time ({{ timeRange }})</p>
                </div>
            </div>
            <div v-if="chartSeries[0].data.length > 1" class="h-[260px]">
                <apexchart type="line" height="100%" :options="chartOptions" :series="chartSeries" />
            </div>
            <div v-else class="py-10 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
                Not enough latency samples for this range yet. Configure or trigger a probe in Settings → Discovery &amp; Monitoring.
            </div>
        </div>

        <!-- Speedtest History Card -->
        <div class="card-base !p-5 shadow-sm space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <div>
                    <h3 class="text-base font-semibold text-slate-900 dark:text-white">Speedtest History</h3>
                    <p class="text-[11px] text-slate-400">
                        {{ speedChartTab === 'throughput' ? 'Download & upload bandwidth (Mbps)' : 'Idle latency, loaded latency & jitter (ms)' }}
                        <span v-if="config.speedtest_enabled" class="text-emerald-600 dark:text-emerald-400 font-medium">
                            · Auto every {{ config.speedtest_interval_hours }}h
                        </span>
                    </p>
                </div>
                <div class="seg-tabs">
                    <button type="button" @click="speedChartTab = 'throughput'"
                        class="seg-tab !px-2.5 !py-1 !text-[11px]"
                        :class="{ 'seg-tab-active': speedChartTab === 'throughput' }">
                        Throughput
                    </button>
                    <button type="button" @click="speedChartTab = 'latency'"
                        class="seg-tab !px-2.5 !py-1 !text-[11px]"
                        :class="{ 'seg-tab-active': speedChartTab === 'latency' }">
                        Latency &amp; Jitter
                    </button>
                </div>
            </div>

            <div v-if="speedtests.length > 0" class="h-[260px]">
                <apexchart
                    :key="`${speedChartTab}-${speedChartType}`"
                    :type="speedChartType"
                    height="100%"
                    :options="speedChartTab === 'throughput' ? speedChartOptions : speedLatencyChartOptions"
                    :series="speedChartTab === 'throughput' ? speedChartSeries : speedLatencyChartSeries"
                />
            </div>
            <div v-else class="py-10 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
                No speedtests recorded yet. Run one or adjust the schedule in Settings → Discovery &amp; Monitoring.
            </div>
        </div>
    </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { Globe, Activity, Clock, Router, Network } from 'lucide-vue-next'
import api from '@/utils/api'
import { useTheme } from '@/composables/useTheme'
import { parseUTC } from '@/utils/date'

const props = defineProps({
    timeRange: { type: String, default: '24h' }
})

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')

const speedChartTab = ref('throughput')
const speedtests = ref([])
const speedChartType = computed(() => (speedtests.value.length <= 2 ? 'bar' : 'line'))
const config = ref({
    enabled: true,
    interval_seconds: 60,
    gateway_ip: '',
    wan_target: '1.1.1.1',
    wan_port: 443,
    check_public_ip: true,
    speedtest_enabled: true,
    speedtest_interval_hours: 1,
})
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
    chart: { type: 'line', toolbar: { show: false }, zoom: { enabled: false }, background: 'transparent', fontFamily: 'inherit', animations: { enabled: false } },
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
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'dd MMM HH:mm' } },
}))

const speedChartSeries = computed(() => {
    const ordered = [...speedtests.value].reverse()
    const down = []
    const up = []
    for (const s of ordered) {
        if (!s.timestamp) continue
        const ts = parseUTC(s.timestamp).toMillis()
        down.push([ts, s.down_mbps])
        up.push([ts, s.up_mbps])
    }
    return [
        { name: 'Download (Mbps)', data: down },
        { name: 'Upload (Mbps)', data: up },
    ]
})

const speedChartOptions = computed(() => ({
    chart: { type: speedChartType.value, toolbar: { show: false }, zoom: { enabled: false }, background: 'transparent', fontFamily: 'inherit', animations: { enabled: false } },
    stroke: { curve: 'smooth', width: speedChartType.value === 'bar' ? 0 : 2 },
    plotOptions: { bar: { columnWidth: '32%', borderRadius: 4 } },
    dataLabels: { enabled: speedChartType.value === 'bar', formatter: (v) => `${v}`, style: { fontSize: '10px' } },
    markers: { size: speedtests.value.length <= 5 ? 4 : 0, strokeWidth: 0 },
    colors: ['#10b981', '#3b82f6'],
    xaxis: {
        type: 'datetime',
        labels: { datetimeUTC: false, style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' } },
        axisBorder: { show: false },
        axisTicks: { show: false },
    },
    yaxis: {
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' },
            formatter: (v) => `${Math.round(v)}`,
        },
    },
    grid: { borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)', strokeDashArray: 4 },
    legend: { position: 'top', horizontalAlign: 'right', fontSize: '11px', labels: { colors: isDark.value ? '#cbd5e1' : '#475569' } },
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'dd MMM HH:mm' } },
}))

const speedLatencyChartSeries = computed(() => {
    const ordered = [...speedtests.value].reverse()
    const idle = []
    const loaded = []
    const jitter = []
    for (const s of ordered) {
        if (!s.timestamp) continue
        const ts = parseUTC(s.timestamp).toMillis()
        idle.push([ts, s.idle_ms])
        loaded.push([ts, s.loaded_ms])
        jitter.push([ts, s.jitter_ms])
    }
    return [
        { name: 'Idle (ms)', data: idle },
        { name: 'Loaded (ms)', data: loaded },
        { name: 'Jitter (ms)', data: jitter },
    ]
})

const speedLatencyChartOptions = computed(() => ({
    chart: { type: speedChartType.value, toolbar: { show: false }, zoom: { enabled: false }, background: 'transparent', fontFamily: 'inherit', animations: { enabled: false } },
    stroke: { curve: 'smooth', width: speedChartType.value === 'bar' ? 0 : 2 },
    plotOptions: { bar: { columnWidth: '32%', borderRadius: 4 } },
    dataLabels: { enabled: speedChartType.value === 'bar', formatter: (v) => `${v}`, style: { fontSize: '10px' } },
    markers: { size: speedtests.value.length <= 5 ? 4 : 0, strokeWidth: 0 },
    colors: ['#6366f1', '#f59e0b', '#ef4444'],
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
    grid: { borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)', strokeDashArray: 4 },
    legend: { position: 'top', horizontalAlign: 'right', fontSize: '11px', labels: { colors: isDark.value ? '#cbd5e1' : '#475569' } },
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'dd MMM HH:mm' } },
}))

const fetchHistory = async () => {
    const histRes = await api.get('/wan/history', { params: { range: props.timeRange, limit: 600 } }).catch(() => null)
    if (histRes && Array.isArray(histRes.data)) history.value = histRes.data
}

const fetchAll = async () => {
    const [stRes, cfgRes, spRes] = await Promise.allSettled([
        api.get('/wan/status'),
        api.get('/wan/config'),
        api.get('/wan/speedtests', { params: { limit: 30 } }),
    ])
    if (stRes.status === 'fulfilled' && stRes.value.data) status.value = stRes.value.data
    if (cfgRes.status === 'fulfilled' && cfgRes.value.data) config.value = { ...config.value, ...cfgRes.value.data }
    if (spRes.status === 'fulfilled' && Array.isArray(spRes.value.data)) speedtests.value = spRes.value.data
    await fetchHistory()
}

watch(() => props.timeRange, fetchHistory)
onMounted(fetchAll)
</script>
