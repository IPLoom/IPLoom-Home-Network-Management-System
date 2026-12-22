<template>
  <div class="card-base !p-0 shadow-sm overflow-hidden">
    <!-- Header -->
    <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="p-1.5 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 shrink-0">
          <LayoutGrid class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white leading-tight">App Usage &amp; Activity Windows</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
            DNS domain grouping with estimated 5-min active windows
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <select
          v-model="selectedGroup"
          @change="fetchApps"
          aria-label="Filter by device group"
          class="h-8 px-2.5 pr-7 rounded-lg text-xs font-medium bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 outline-none focus:border-slate-400"
        >
          <option value="">All Devices</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
      </div>
    </div>

    <div class="p-5 space-y-4">
      <!-- Loading -->
      <div v-if="loading" class="space-y-4">
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Skeleton v-for="i in 4" :key="i" height="3.5rem" borderRadius="8px" />
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Skeleton height="16rem" borderRadius="8px" />
          <Skeleton height="16rem" borderRadius="8px" />
        </div>
      </div>

      <!-- Empty -->
      <div
        v-else-if="apps.length === 0"
        class="py-10 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg"
      >
        No recognized app traffic in this range yet.
      </div>

      <!-- Content -->
      <template v-else>
        <!-- Compact Summary Strip -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Classified Queries</div>
            <div class="text-lg font-semibold text-slate-900 dark:text-white tabular-nums mt-0.5">{{ totalClassified.toLocaleString() }}</div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Apps Detected</div>
            <div class="text-lg font-semibold text-slate-900 dark:text-white tabular-nums mt-0.5">{{ apps.length }}</div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Top App</div>
            <div class="text-sm font-semibold text-slate-900 dark:text-white truncate mt-1" :title="apps[0]?.app">
              {{ apps[0]?.app }}
              <span class="text-[11px] font-normal text-slate-400 tabular-nums">({{ formatMinutes(apps[0]?.active_minutes_est) }})</span>
            </div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Blocked (Apps)</div>
            <div class="text-lg font-semibold tabular-nums mt-0.5" :class="totalBlocked > 0 ? 'text-red-600 dark:text-red-400' : 'text-slate-900 dark:text-white'">
              {{ totalBlocked.toLocaleString() }}
            </div>
          </div>
        </div>

        <!-- Ranked List + Chart -->
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <!-- Ranked Apps List -->
          <div class="lg:col-span-6 divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <div
              v-for="(a, idx) in apps.slice(0, 8)"
              :key="a.app"
              class="px-3.5 py-2.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
            >
              <div class="flex items-center justify-between gap-2 text-xs">
                <div class="flex items-center gap-2 min-w-0">
                  <span
                    class="w-2.5 h-2.5 rounded-full shrink-0"
                    :style="{ backgroundColor: appColor(idx) }"
                  ></span>
                  <span class="font-semibold text-slate-900 dark:text-white truncate">{{ a.app }}</span>
                  <span class="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 shrink-0">
                    {{ a.category }}
                  </span>
                </div>
                <div class="flex items-center gap-2 shrink-0 text-[11px] tabular-nums">
                  <span class="font-semibold text-slate-900 dark:text-white">{{ a.queries.toLocaleString() }}</span>
                  <span class="text-slate-400">· ~{{ formatMinutes(a.active_minutes_est) }}</span>
                </div>
              </div>
              <div class="mt-1.5 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div
                  class="h-full rounded-full transition-all duration-300"
                  :style="{
                    width: `${Math.max(3, Math.round((a.queries / maxQueries) * 100))}%`,
                    backgroundColor: appColor(idx)
                  }"
                ></div>
              </div>
              <div class="mt-1 flex items-center justify-between gap-2 text-[10px] text-slate-400">
                <span class="truncate">Top client: <span class="text-slate-600 dark:text-slate-300 font-medium">{{ a.top_client_name }}</span></span>
                <span v-if="a.blocked > 0" class="text-red-500 font-semibold shrink-0 tabular-nums">
                  {{ a.blocked.toLocaleString() }} blocked
                </span>
              </div>
            </div>
          </div>

          <!-- Right Visualization: Stacked Daily Bars (multi-day) OR Share Donut (single-day) -->
          <div class="lg:col-span-6 p-4 rounded-lg bg-slate-50/70 dark:bg-slate-900/40 border border-slate-200/70 dark:border-slate-700/60">
            <div class="flex items-center justify-between mb-2">
              <h4 class="text-xs font-semibold text-slate-700 dark:text-slate-200">
                {{ useBarChart ? 'Daily Activity (Top 5 Apps)' : 'Query Share (Top Apps)' }}
              </h4>
              <span class="text-[10px] text-slate-400">
                {{ useBarChart ? `${dayCount} days` : timeRange.toUpperCase() }}
              </span>
            </div>
            <div class="h-[270px]">
              <apexchart
                v-if="useBarChart"
                type="bar"
                height="100%"
                :options="barChartOptions"
                :series="daily"
              />
              <apexchart
                v-else
                type="donut"
                height="100%"
                :options="donutOptions"
                :series="donutSeries"
              />
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import Skeleton from 'primevue/skeleton'
import { LayoutGrid } from 'lucide-vue-next'
import api from '@/utils/api'
import { useTheme } from '@/composables/useTheme'
import { DateTime } from '@/utils/date'

const props = defineProps({
  timeRange: { type: String, default: '7d' }
})

const PALETTE = [
  '#3b82f6', // blue
  '#10b981', // emerald
  '#f59e0b', // amber
  '#8b5cf6', // violet
  '#06b6d4', // cyan
  '#ec4899', // pink
  '#f43f5e', // rose
  '#14b8a6', // teal
]
const appColor = (idx) => PALETTE[idx % PALETTE.length]

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')
const loading = ref(false)
const apps = ref([])
const daily = ref([])
const totalClassified = ref(0)
const groups = ref([])
const selectedGroup = ref('')

const maxQueries = computed(() => (apps.value.length ? Math.max(...apps.value.map(a => a.queries)) : 1))
const totalBlocked = computed(() => apps.value.reduce((acc, a) => acc + (a.blocked || 0), 0))
const dayCount = computed(() => daily.value[0]?.data?.length || 0)
const useBarChart = computed(() => daily.value.length > 0 && dayCount.value >= 2)

const formatMinutes = (mins) => {
  if (!mins) return '0m'
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return h > 0 ? `${h}h ${m}m` : `${m}m`
}

const formatDayLabel = (raw) => {
  const dt = DateTime.fromISO(String(raw))
  return dt.isValid ? dt.toFormat('MMM d') : String(raw)
}

const barChartOptions = computed(() => ({
  chart: {
    type: 'bar',
    stacked: true,
    toolbar: { show: false },
    background: 'transparent',
    fontFamily: 'inherit',
    animations: { enabled: false },
  },
  theme: { mode: isDark.value ? 'dark' : 'light' },
  colors: PALETTE.slice(0, 5),
  plotOptions: {
    bar: { borderRadius: 4, borderRadiusApplication: 'end', columnWidth: dayCount.value <= 4 ? '38%' : '52%' },
  },
  dataLabels: { enabled: false },
  xaxis: {
    type: 'category',
    labels: {
      style: { fontSize: '10px', colors: isDark.value ? '#94a3b8' : '#64748b' },
      formatter: formatDayLabel,
    },
    axisBorder: { show: false },
    axisTicks: { show: false },
  },
  yaxis: {
    labels: {
      style: { fontSize: '10px', colors: isDark.value ? '#94a3b8' : '#64748b' },
      formatter: (v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : `${Math.round(v)}`),
    },
  },
  grid: {
    borderColor: isDark.value ? 'rgba(148,163,184,0.16)' : 'rgba(148,163,184,0.32)',
    strokeDashArray: 4,
  },
  legend: {
    position: 'bottom',
    horizontalAlign: 'center',
    fontSize: '11px',
    markers: { size: 6, shape: 'circle' },
    labels: { colors: isDark.value ? '#cbd5e1' : '#475569' },
  },
  tooltip: {
    theme: isDark.value ? 'dark' : 'light',
    x: { formatter: formatDayLabel },
    y: { formatter: (v) => `${(v || 0).toLocaleString()} queries` },
  },
}))

const donutTopApps = computed(() => apps.value.slice(0, 5))
const donutOtherCount = computed(() =>
  apps.value.slice(5).reduce((acc, a) => acc + (a.queries || 0), 0)
)
const donutSeries = computed(() => {
  const s = donutTopApps.value.map(a => a.queries)
  if (donutOtherCount.value > 0) s.push(donutOtherCount.value)
  return s
})
const donutOptions = computed(() => {
  const labels = donutTopApps.value.map(a => a.app)
  if (donutOtherCount.value > 0) labels.push('Other')
  const colors = [...PALETTE.slice(0, donutTopApps.value.length)]
  if (donutOtherCount.value > 0) colors.push(isDark.value ? '#475569' : '#94a3b8')

  return {
    chart: { type: 'donut', background: 'transparent', fontFamily: 'inherit', animations: { enabled: false } },
    theme: { mode: isDark.value ? 'dark' : 'light' },
    labels,
    colors,
    stroke: { show: false },
    dataLabels: { enabled: false },
    legend: {
      position: 'bottom',
      horizontalAlign: 'center',
      fontSize: '11px',
      markers: { size: 6, shape: 'circle' },
      labels: { colors: isDark.value ? '#cbd5e1' : '#475569' },
    },
    plotOptions: {
      pie: {
        donut: {
          size: '72%',
          labels: {
            show: true,
            total: {
              show: true,
              label: 'Queries',
              fontSize: '10px',
              fontWeight: 600,
              color: isDark.value ? '#94a3b8' : '#64748b',
              formatter: () => totalClassified.value.toLocaleString(),
            },
            value: {
              fontSize: '18px',
              fontWeight: 700,
              color: isDark.value ? '#f8fafc' : '#0f172a',
              formatter: (v) => Number(v).toLocaleString(),
            },
          },
        },
      },
    },
    tooltip: {
      theme: isDark.value ? 'dark' : 'light',
      y: { formatter: (v) => `${(v || 0).toLocaleString()} queries` },
    },
  }
})

const fetchGroups = async () => {
  try {
    const res = await api.get('/groups/')
    groups.value = Array.isArray(res.data) ? res.data : []
  } catch {
    groups.value = []
  }
}

const fetchApps = async () => {
  loading.value = true
  try {
    const params = {
      range: props.timeRange,
      tz_offset: Math.trunc(DateTime.now().offset),
      limit: 12,
    }
    if (selectedGroup.value) params.group_id = selectedGroup.value
    const res = await api.get('/analytics/dns/apps', { params })
    apps.value = res.data?.apps || []
    daily.value = res.data?.daily || []
    totalClassified.value = res.data?.total_classified_queries || 0
  } catch {
    apps.value = []
    daily.value = []
    totalClassified.value = 0
  } finally {
    loading.value = false
  }
}

watch(() => props.timeRange, fetchApps)
onMounted(() => {
  fetchGroups()
  fetchApps()
})
</script>
