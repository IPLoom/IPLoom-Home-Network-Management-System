<template>
  <div class="card-base !p-0 shadow-sm overflow-hidden">
    <!-- Header -->
    <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="p-1.5 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 shrink-0">
          <HardDriveDownload class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white leading-tight">Data by App &amp; Website</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
            Real byte totals from OpenWrt conntrack + AdGuard DNS-answer IP cache
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <Select
          v-model="selectedGroup"
          :options="groupOptions"
          optionLabel="label"
          optionValue="value"
          placeholder="All Devices"
          @change="fetchAppBytes"
          aria-label="Filter by device group"
          class="min-w-[140px] text-xs"
          :pt="{
            root: { class: 'h-8 px-2.5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between gap-2 text-xs font-medium text-slate-700 dark:text-slate-200 outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-400 cursor-pointer' },
            dropdown: { class: 'text-slate-400 w-3.5 h-3.5 flex items-center justify-center shrink-0' }
          }"
        />
      </div>
    </div>

    <div class="p-5 space-y-4">
      <div v-if="loading" class="space-y-4">
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Skeleton v-for="i in 4" :key="i" height="3.5rem" borderRadius="8px" />
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Skeleton height="16rem" borderRadius="8px" />
          <Skeleton height="16rem" borderRadius="8px" />
        </div>
      </div>

      <div
        v-else-if="!byteData.has_data || byteData.apps.length === 0"
        class="py-10 px-4 text-center text-xs text-slate-400 border border-dashed border-slate-200 dark:border-slate-700 rounded-lg space-y-1"
      >
        <p class="font-medium text-slate-600 dark:text-slate-300">No app byte-usage data recorded in this range yet.</p>
        <p class="text-[11px]">
          Enable <code class="font-mono">conntrack</code> + <code class="font-mono">nf_conntrack_acct=1</code> via the OpenWrt Setup Wizard; data populates after OpenWrt &amp; AdGuard syncs.
        </p>
      </div>

      <template v-else>
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Tracked Flow Data</div>
            <div class="text-lg font-semibold text-slate-900 dark:text-white tabular-nums mt-0.5">
              {{ formatBytes(byteData.total_bytes) }}
              <span
                v-if="byteData.nlbw_total_bytes > 0"
                class="text-[11px] font-medium text-slate-400"
                :title="`nlbwmon total: ${formatBytes(byteData.nlbw_total_bytes)}`"
              >
                / {{ formatBytes(byteData.nlbw_total_bytes) }} ({{ byteData.nlbw_parity_pct }}%)
              </span>
            </div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Mapped to Apps</div>
            <div class="text-lg font-semibold text-emerald-600 dark:text-emerald-400 tabular-nums mt-0.5">
              {{ formatBytes(byteData.mapped_bytes) }}
              <span class="text-[11px] font-medium text-slate-400">({{ byteData.coverage_pct }}%)</span>
            </div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Top App</div>
            <div class="text-sm font-semibold text-slate-900 dark:text-white truncate mt-1" :title="byteData.apps[0]?.app">
              {{ byteData.apps[0]?.app }}
              <span class="text-[11px] font-normal text-slate-400 tabular-nums">({{ formatBytes(byteData.apps[0]?.total_bytes) }})</span>
            </div>
          </div>
          <div class="px-3 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] font-medium uppercase tracking-wide text-slate-400">Unmapped (CDN/DoH)</div>
            <div class="text-lg font-semibold text-slate-700 dark:text-slate-300 tabular-nums mt-0.5">{{ formatBytes(byteData.unmapped_bytes) }}</div>
          </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div class="lg:col-span-6 divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <div
              v-for="(a, idx) in byteData.apps.slice(0, 8)"
              :key="a.app"
              class="px-3.5 py-2.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
            >
              <div class="flex items-center justify-between gap-2 text-xs">
                <div class="flex items-center gap-2 min-w-0">
                  <span class="w-2.5 h-2.5 rounded-full shrink-0" :style="{ backgroundColor: appColor(idx) }"></span>
                  <span class="font-semibold text-slate-900 dark:text-white truncate">{{ a.app }}</span>
                  <span class="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 shrink-0">
                    {{ a.category }}
                  </span>
                </div>
                <span class="font-semibold text-slate-900 dark:text-white text-[11px] tabular-nums shrink-0">{{ formatBytes(a.total_bytes) }}</span>
              </div>
              <div class="mt-1.5 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div
                  class="h-full rounded-full transition-all duration-300"
                  :style="{
                    width: `${Math.max(3, Math.round((a.total_bytes / maxBytes) * 100))}%`,
                    backgroundColor: appColor(idx)
                  }"
                ></div>
              </div>
              <div class="mt-1 flex items-center justify-between gap-2 text-[10px] text-slate-400">
                <span class="truncate">Top client: <span class="text-slate-600 dark:text-slate-300 font-medium">{{ a.top_client_name }}</span></span>
                <span class="font-mono tabular-nums shrink-0">↓ {{ formatBytes(a.rx_bytes) }} · ↑ {{ formatBytes(a.tx_bytes) }}</span>
              </div>
            </div>
          </div>

          <div class="lg:col-span-6 p-4 rounded-lg bg-slate-50/70 dark:bg-slate-900/40 border border-slate-200/70 dark:border-slate-700/60">
            <div class="flex items-center justify-between mb-2">
              <h4 class="text-xs font-semibold text-slate-700 dark:text-slate-200">Data Share (Top Apps)</h4>
              <span class="text-[10px] text-slate-400">{{ timeRange.toUpperCase() }}</span>
            </div>
            <div class="h-[270px]">
              <apexchart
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
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import { HardDriveDownload } from 'lucide-vue-next'
import api from '@/utils/api'
import { formatBytes } from '@/utils/format'
import { useTheme } from '@/composables/useTheme'

const props = defineProps({
  timeRange: { type: String, default: '24h' }
})

const PALETTE = [
  '#10b981', // emerald
  '#3b82f6', // blue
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
const byteData = ref({ apps: [], mapped_bytes: 0, unmapped_bytes: 0, total_bytes: 0, coverage_pct: 0, has_data: false })
const groups = ref([])
const selectedGroup = ref('')
const groupOptions = computed(() => [
  { label: 'All Devices', value: '' },
  ...groups.value.map(g => ({ label: g.name, value: g.id })),
])

const maxBytes = computed(() => (byteData.value.apps.length ? Math.max(...byteData.value.apps.map(a => a.total_bytes || 0)) : 1))
const donutTop = computed(() => byteData.value.apps.slice(0, 5))
const donutOther = computed(() => {
  const topSum = donutTop.value.reduce((acc, a) => acc + (a.total_bytes || 0), 0)
  return Math.max(0, (byteData.value.mapped_bytes || 0) - topSum)
})

const donutSeries = computed(() => {
  const s = donutTop.value.map(a => a.total_bytes)
  if (donutOther.value > 0) s.push(donutOther.value)
  if (byteData.value.unmapped_bytes > 0) s.push(byteData.value.unmapped_bytes)
  return s
})

const donutOptions = computed(() => {
  const labels = donutTop.value.map(a => a.app)
  const colors = [...PALETTE.slice(0, donutTop.value.length)]
  if (donutOther.value > 0) {
    labels.push('Other')
    colors.push(isDark.value ? '#64748b' : '#94a3b8')
  }
  if (byteData.value.unmapped_bytes > 0) {
    labels.push('Unmapped')
    colors.push(isDark.value ? '#334155' : '#cbd5e1')
  }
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
              label: 'Total',
              fontSize: '10px',
              fontWeight: 600,
              color: isDark.value ? '#94a3b8' : '#64748b',
              formatter: () => formatBytes(byteData.value.total_bytes),
            },
            value: {
              fontSize: '16px',
              fontWeight: 700,
              color: isDark.value ? '#f8fafc' : '#0f172a',
              formatter: (v) => formatBytes(Number(v)),
            },
          },
        },
      },
    },
    tooltip: {
      theme: isDark.value ? 'dark' : 'light',
      y: { formatter: (v) => formatBytes(v || 0) },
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

const fetchAppBytes = async () => {
  loading.value = true
  try {
    const params = { range: props.timeRange, limit: 12 }
    if (selectedGroup.value) params.group_id = selectedGroup.value
    const res = await api.get('/analytics/dns/app-bytes', { params })
    byteData.value = res.data || { apps: [], mapped_bytes: 0, unmapped_bytes: 0, total_bytes: 0, coverage_pct: 0, has_data: false }
  } catch {
    byteData.value = { apps: [], mapped_bytes: 0, unmapped_bytes: 0, total_bytes: 0, coverage_pct: 0, has_data: false }
  } finally {
    loading.value = false
  }
}

watch(() => props.timeRange, fetchAppBytes)
onMounted(() => {
  fetchGroups()
  fetchAppBytes()
})
</script>
