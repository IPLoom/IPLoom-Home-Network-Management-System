<template>
  <div class="space-y-4">
    <!-- Controls Strip -->
    <div class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-white dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700/80">
      <div class="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
        <span class="font-semibold text-slate-900 dark:text-white">Day × Hour Patterns</span>
        <span class="text-slate-400">·</span>
        <span class="text-[11px] text-slate-500">Range: <b class="uppercase">{{ timeRange }}</b> (local time)</span>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <label class="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600 dark:text-slate-300 cursor-pointer">
          <input type="checkbox" v-model="showAnomalies" class="rounded border-slate-300 dark:border-slate-600" />
          <span>Highlight anomalies (&gt;2× avg)</span>
        </label>
        <button type="button" @click="fetchAll" :disabled="loading"
          class="h-7 px-2.5 inline-flex items-center gap-1.5 rounded-md text-xs font-medium bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-700 dark:text-slate-200 transition-colors disabled:opacity-50">
          <RefreshCw class="w-3 h-3" :class="{ 'animate-spin': loading }" />
          Refresh
        </button>
      </div>
    </div>

    <!-- Cell Drilldown Bar -->
    <div v-if="drilldown" class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 text-xs">
      <div class="flex flex-wrap items-center gap-2 min-w-0">
        <span class="px-1.5 py-0.5 rounded bg-slate-900 text-white dark:bg-white dark:text-slate-900 text-[10px] font-bold uppercase">{{ drilldown.kind }}</span>
        <span class="font-semibold text-slate-900 dark:text-white">{{ drilldown.day }} {{ drilldown.hour }}</span>
        <span class="text-slate-500 tabular-nums">{{ drilldown.summary }}</span>
        <span v-if="drilldown.anomaly" class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-400 text-[10px] font-bold">
          {{ drilldown.ratio }}× avg
        </span>
        <div v-if="drilldown.top?.length" class="flex flex-wrap items-center gap-1 ml-1">
          <router-link
            v-for="dev in drilldown.top"
            :key="dev.id || dev.name"
            :to="dev.id ? `/devices/${dev.id}` : '/devices'"
            class="px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-[10px] font-medium text-slate-700 dark:text-slate-200 hover:border-blue-400 transition-colors"
          >
            {{ dev.name }} · {{ drilldown.formatVal(dev.value) }}
          </router-link>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <router-link v-if="drilldown.logsLink" :to="drilldown.logsLink"
          class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline">
          View logs
        </router-link>
        <button type="button" @click="drilldown = null" aria-label="Close drilldown"
          class="p-1 rounded text-slate-400 hover:text-slate-700 dark:hover:text-white">
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>

    <!-- 1. Traffic Consumption Heatmap -->
    <div class="card-base !p-4 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Traffic Consumption</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Rolled-up hourly + live bytes by day &amp; hour · click a cell to drill down</p>
        </div>
        <span v-if="trafficAnomalyCount > 0 && showAnomalies" class="text-[10px] font-semibold px-2 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-400">
          {{ trafficAnomalyCount }} spike{{ trafficAnomalyCount === 1 ? '' : 's' }}
        </span>
      </div>
      <div class="h-[250px]">
        <apexchart v-if="trafficSeries.length" type="heatmap" height="100%" :options="trafficOptions" :series="trafficSeries" />
        <div v-else class="h-full flex items-center justify-center text-xs text-slate-400 italic">No traffic data for this range</div>
      </div>
    </div>

    <!-- 2. DNS Activity Heatmap -->
    <div class="card-base !p-4 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">DNS Activity</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Rolled-up `dns_device_hourly` + live `dns_logs` · click a cell to drill down</p>
        </div>
        <div class="flex items-center gap-2">
          <span v-if="dnsAnomalyCount > 0 && showAnomalies" class="text-[10px] font-semibold px-2 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-400">
            {{ dnsAnomalyCount }} spike{{ dnsAnomalyCount === 1 ? '' : 's' }}
          </span>
          <div class="seg-tabs">
            <button v-for="m in dnsModes" :key="m.id" type="button" @click="setDnsMode(m.id)"
              class="seg-tab !px-2 !py-0.5 !text-[11px]"
              :class="{ 'seg-tab-active': dnsMode === m.id }">
              {{ m.label }}
            </button>
          </div>
        </div>
      </div>
      <div class="h-[250px]">
        <apexchart v-if="dnsSeries.length" type="heatmap" height="100%" :options="dnsOptions" :series="dnsSeries" />
        <div v-else class="h-full flex items-center justify-center text-xs text-slate-400 italic">No DNS data for this range</div>
      </div>
    </div>

    <!-- 3. Connectivity Flaps / Offline Heatmap -->
    <div class="card-base !p-4 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Connectivity Flaps (Offline Transitions)</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Recurring offline drops from `device_status_history` · click a cell to inspect devices</p>
        </div>
      </div>
      <div class="h-[250px]">
        <apexchart v-if="flapSeries.length" type="heatmap" height="100%" :options="flapOptions" :series="flapSeries" />
        <div v-else class="h-full flex items-center justify-center text-xs text-slate-400 italic">No offline transitions in this range</div>
      </div>
    </div>

    <!-- 4. Device Compare -->
    <div class="card-base !p-4 shadow-sm space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Device Compare</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Overlay up to 3 devices' hourly traffic or DNS queries</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <MultiSelect
            v-model="compareIds"
            :options="deviceOptions"
            optionLabel="label"
            optionValue="value"
            :selectionLimit="3"
            filter
            placeholder="Pick up to 3 devices"
            display="chip"
            class="w-64 text-xs"
            @change="fetchCompare"
          />
          <div class="seg-tabs">
            <button type="button" @click="compareMetric = 'traffic'; fetchCompare()"
              class="seg-tab !px-2 !py-0.5 !text-[11px]"
              :class="{ 'seg-tab-active': compareMetric === 'traffic' }">
              Traffic
            </button>
            <button type="button" @click="compareMetric = 'dns'; fetchCompare()"
              class="seg-tab !px-2 !py-0.5 !text-[11px]"
              :class="{ 'seg-tab-active': compareMetric === 'dns' }">
              DNS
            </button>
          </div>
        </div>
      </div>
      <div class="h-[240px]">
        <apexchart v-if="compareChartSeries.length" type="line" height="100%" :options="compareOptions" :series="compareChartSeries" />
        <div v-else class="h-full flex items-center justify-center text-xs text-slate-400 italic">
          Select 1–3 devices above to compare hourly usage.
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import MultiSelect from 'primevue/multiselect'
import { RefreshCw, X } from 'lucide-vue-next'
import api from '@/utils/api'
import { formatBytes } from '@/utils/format'
import { DateTime, parseUTC } from '@/utils/date'
import { useTheme } from '@/composables/useTheme'

const props = defineProps({
  timeRange: { type: String, default: '7d' }
})

const { isDark } = useTheme()
const loading = ref(false)
const showAnomalies = ref(true)
const dnsMode = ref('total')
const dnsModes = [
  { id: 'total', label: 'All Queries' },
  { id: 'blocked', label: 'Blocked' },
  { id: 'block_rate', label: 'Block %' }
]

const trafficSeries = ref([])
const dnsSeries = ref([])
const flapSeries = ref([])
const drilldown = ref(null)

// Device Compare
const deviceOptions = ref([])
const compareIds = ref([])
const compareMetric = ref('traffic')
const compareRawSeries = ref([])

const tzOffsetMinutes = () => Math.trunc(DateTime.now().offset)

const countAnomalies = (series) =>
  series.reduce((acc, row) => acc + (row.data || []).filter(p => p.anomaly).length, 0)

const trafficAnomalyCount = computed(() => countAnomalies(trafficSeries.value))
const dnsAnomalyCount = computed(() => countAnomalies(dnsSeries.value))

const makeHeatmapOptions = ({ id, seriesRef, formatVal, kind, logsLink, highColor = '#ef4444', midColor = '#f59e0b', lowColor = '#10b981' }) => computed(() => {
  const flat = seriesRef.value.flatMap(r => (r.data || []).map(p => Number(p.y || 0))).filter(v => v > 0)
  const maxVal = flat.length ? Math.max(...flat) : 1
  const t1 = Math.max(0.01, maxVal * 0.33)
  const t2 = Math.max(t1 + 0.01, maxVal * 0.66)

  const annotations = { points: [] }
  if (showAnomalies.value) {
    for (const row of seriesRef.value) {
      for (const pt of row.data || []) {
        if (pt.anomaly) {
          annotations.points.push({
            x: pt.x,
            y: row.name,
            marker: { size: 4, fillColor: '#f59e0b', strokeColor: isDark.value ? '#0f172a' : '#ffffff', strokeWidth: 1.5 }
          })
        }
      }
    }
  }

  return {
    chart: {
      id,
      toolbar: { show: false },
      background: 'transparent',
      fontFamily: 'inherit',
      animations: { enabled: false },
      events: {
        dataPointSelection: (_ev, _ctx, cfg) => {
          const row = seriesRef.value[cfg.seriesIndex]
          const pt = row?.data?.[cfg.dataPointIndex]
          if (!row || !pt) return
          drilldown.value = {
            kind,
            day: row.name,
            hour: pt.x,
            summary: formatVal(pt.y) + (pt.baseline ? ` (avg ${formatVal(pt.baseline)})` : ''),
            anomaly: Boolean(pt.anomaly),
            ratio: pt.ratio,
            top: pt.top || [],
            formatVal,
            logsLink
          }
        }
      }
    },
    theme: { mode: isDark.value ? 'dark' : 'light' },
    dataLabels: { enabled: false },
    stroke: { width: 1, colors: [isDark.value ? '#0f172a' : '#ffffff'] },
    annotations,
    plotOptions: {
      heatmap: {
        shadeIntensity: 0.4,
        radius: 2,
        enableShades: false,
        colorScale: {
          ranges: [
            { from: 0, to: 0, name: 'None', color: isDark.value ? '#1e293b' : '#f1f5f9' },
            { from: 0.0001, to: t1, name: 'Low', color: lowColor },
            { from: t1 + 0.0001, to: t2, name: 'Medium', color: midColor },
            { from: t2 + 0.0001, to: maxVal * 2, name: 'High', color: highColor }
          ]
        }
      }
    },
    xaxis: { labels: { style: { fontSize: '9px', colors: isDark.value ? '#94a3b8' : '#64748b' } } },
    yaxis: { labels: { style: { fontSize: '10px', colors: isDark.value ? '#cbd5e1' : '#334155' } } },
    tooltip: {
      theme: isDark.value ? 'dark' : 'light',
      custom: ({ seriesIndex, dataPointIndex }) => {
        const row = seriesRef.value[seriesIndex]
        const pt = row?.data?.[dataPointIndex]
        if (!row || !pt) return ''
        const topHtml = (pt.top || []).map(d =>
          `<div style="display:flex;justify-content:space-between;gap:12px;"><span>${d.name}</span><b>${formatVal(d.value)}</b></div>`
        ).join('')
        const anom = pt.anomaly ? `<div style="color:#f59e0b;font-weight:700;margin-top:2px;">⚠ ${pt.ratio}× 7d avg</div>` : ''
        return `<div style="padding:6px 8px;font-size:11px;">
          <div style="font-weight:700;margin-bottom:2px;">${row.name} ${pt.x} — ${formatVal(pt.y)}</div>
          ${anom}
          ${topHtml ? `<div style="margin-top:4px;border-top:1px solid rgba(148,163,184,0.3);padding-top:3px;">${topHtml}</div>` : ''}
        </div>`
      }
    }
  }
})

const trafficOptions = makeHeatmapOptions({
  id: 'hm-traffic-tab',
  seriesRef: trafficSeries,
  formatVal: (v) => formatBytes(v || 0, 1),
  kind: 'Traffic',
  logsLink: null
})

const dnsOptions = makeHeatmapOptions({
  id: 'hm-dns-tab',
  seriesRef: dnsSeries,
  formatVal: (v) => dnsMode.value === 'block_rate' ? `${v ?? 0}%` : `${Math.round(v || 0)} q`,
  kind: 'DNS',
  logsLink: '/logs?tab=dns',
  lowColor: '#60a5fa',
  midColor: '#8b5cf6',
  highColor: '#ef4444'
})

const flapOptions = makeHeatmapOptions({
  id: 'hm-flap-tab',
  seriesRef: flapSeries,
  formatVal: (v) => `${Math.round(v || 0)} drop${Math.round(v || 0) === 1 ? '' : 's'}`,
  kind: 'Flaps',
  logsLink: '/logs?tab=connectivity',
  lowColor: '#fde68a',
  midColor: '#f59e0b',
  highColor: '#dc2626'
})

const compareChartSeries = computed(() =>
  compareRawSeries.value
    .filter(s => (s.data || []).length > 0)
    .map(s => ({
      name: s.name,
      data: s.data.map(p => ({ x: parseUTC(p.timestamp).toJSDate().getTime(), y: p.value || 0 }))
    }))
)

const compareOptions = computed(() => ({
  chart: {
    id: 'device-compare-chart',
    toolbar: { show: false },
    background: 'transparent',
    fontFamily: 'inherit',
    animations: { enabled: false },
    zoom: { enabled: false }
  },
  theme: { mode: isDark.value ? 'dark' : 'light' },
  colors: ['#3b82f6', '#10b981', '#f59e0b'],
  stroke: { curve: 'smooth', width: 2 },
  dataLabels: { enabled: false },
  xaxis: {
    type: 'datetime',
    labels: {
      datetimeUTC: false,
      style: { fontSize: '9px', colors: isDark.value ? '#94a3b8' : '#64748b' }
    }
  },
  yaxis: {
    labels: {
      style: { fontSize: '9px', colors: isDark.value ? '#94a3b8' : '#64748b' },
      formatter: (v) => compareMetric.value === 'traffic' ? formatBytes(v, 0) : `${Math.round(v)}`
    }
  },
  grid: { borderColor: isDark.value ? 'rgba(148,163,184,0.18)' : 'rgba(148,163,184,0.35)', strokeDashArray: 4 },
  tooltip: {
    theme: isDark.value ? 'dark' : 'light',
    shared: true,
    intersect: false,
    x: { format: 'dd MMM HH:mm' },
    y: {
      formatter: (v) => compareMetric.value === 'traffic' ? formatBytes(v || 0) : `${Math.round(v || 0)} queries`
    }
  }
}))

const fetchDnsHeatmap = async () => {
  const res = await api.get(`/analytics/dns/heatmap?range=${props.timeRange}&tz_offset=${tzOffsetMinutes()}&mode=${dnsMode.value}&include_baseline=true`)
  dnsSeries.value = Array.isArray(res.data) ? res.data : []
}

const setDnsMode = async (mode) => {
  dnsMode.value = mode
  await fetchDnsHeatmap().catch(() => {})
}

const fetchCompare = async () => {
  if (!compareIds.value.length) {
    compareRawSeries.value = []
    return
  }
  const res = await api.get(`/analytics/compare?device_ids=${encodeURIComponent(compareIds.value.join(','))}&metric=${compareMetric.value}&range=${props.timeRange}`)
  compareRawSeries.value = res.data?.series || []
}

const fetchDevicesList = async () => {
  try {
    const res = await api.get('/devices/?limit=200')
    const items = res.data?.items || []
    deviceOptions.value = items.map(d => ({
      value: d.id,
      label: `${d.display_name || d.name || d.ip} (${d.ip})`
    }))
  } catch {
    deviceOptions.value = []
  }
}

const fetchAll = async () => {
  loading.value = true
  try {
    const tz = tzOffsetMinutes()
    const [trRes, dnsRes, flapRes] = await Promise.allSettled([
      api.get(`/analytics/heatmap?range=${props.timeRange}&tz_offset=${tz}&include_baseline=true`),
      api.get(`/analytics/dns/heatmap?range=${props.timeRange}&tz_offset=${tz}&mode=${dnsMode.value}&include_baseline=true`),
      api.get(`/analytics/status/heatmap?range=${props.timeRange}&tz_offset=${tz}`)
    ])
    trafficSeries.value = trRes.status === 'fulfilled' && Array.isArray(trRes.value.data) ? trRes.value.data : []
    dnsSeries.value = dnsRes.status === 'fulfilled' && Array.isArray(dnsRes.value.data) ? dnsRes.value.data : []
    flapSeries.value = flapRes.status === 'fulfilled' && Array.isArray(flapRes.value.data) ? flapRes.value.data : []
    if (compareIds.value.length) await fetchCompare()
  } finally {
    loading.value = false
  }
}

watch(() => props.timeRange, fetchAll)
onMounted(() => {
  fetchDevicesList()
  fetchAll()
})
</script>
