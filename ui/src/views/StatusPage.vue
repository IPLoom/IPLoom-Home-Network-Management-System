<template>
  <div class="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 py-10 px-4">
    <div class="max-w-3xl mx-auto space-y-6">
      <!-- Minimal Header -->
      <div class="flex items-center justify-between gap-3">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">IPLoom Status</h1>
          <p class="text-xs text-slate-500 dark:text-slate-400">30-day uptime for internet uplink &amp; homelab services</p>
        </div>
        <button @click="toggleTheme" aria-label="Toggle theme"
          class="h-8 w-8 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 inline-flex items-center justify-center text-slate-600 dark:text-slate-300">
          <Sun v-if="isDark" class="w-4 h-4" />
          <Moon v-else class="w-4 h-4" />
        </button>
      </div>

      <!-- Private / Unauthorized State -->
      <div v-if="isPrivate" class="card-base !p-8 text-center space-y-3">
        <h2 class="text-base font-semibold">Status page is private</h2>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          Sign in or enable public access under Settings → Discovery &amp; Monitoring.
        </p>
        <router-link to="/login" class="btn-primary inline-flex">Sign In</router-link>
      </div>

      <template v-else-if="statusData">
        <!-- Overall Banner -->
        <div class="px-5 py-3.5 rounded-xl border flex items-center justify-between gap-3" :class="overallBannerClass">
          <div class="flex items-center gap-2.5 text-sm font-semibold">
            <span class="w-2.5 h-2.5 rounded-full" :class="overallDotClass"></span>
            <span>{{ overallLabel }}</span>
          </div>
          <span class="text-[11px] opacity-75 tabular-nums">Updated {{ updatedLabel }}</span>
        </div>

        <!-- WAN Card -->
        <div class="card-base !p-5 space-y-3">
          <div class="flex items-center justify-between gap-2">
            <div>
              <div class="text-sm font-semibold">{{ statusData.wan.label }}</div>
              <div v-if="statusData.wan.target" class="text-[11px] font-mono text-slate-400">{{ statusData.wan.target }}</div>
            </div>
            <div class="flex items-center gap-3 text-xs tabular-nums">
              <span v-if="statusData.wan.latency_ms != null" class="text-slate-500 font-mono">{{ statusData.wan.latency_ms }} ms</span>
              <span v-if="statusData.wan.uptime_30d_pct != null" class="text-slate-500">{{ statusData.wan.uptime_30d_pct }}%</span>
              <span class="px-2 py-0.5 rounded-full text-[11px] font-semibold" :class="badgeClass(statusData.wan.up)">
                {{ statusLabel(statusData.wan.up) }}
              </span>
            </div>
          </div>
          <div class="flex gap-1 h-7">
            <div v-for="b in statusData.wan.daily_bars" :key="b.date"
              class="flex-1 rounded-sm transition-opacity hover:opacity-80"
              :class="barClass(b.status)"
              :title="`${b.date}: ${b.uptime_pct != null ? b.uptime_pct + '%' : 'No data'}`"></div>
          </div>
          <div class="flex justify-between text-[10px] text-slate-400">
            <span>30 days ago</span>
            <span>Today</span>
          </div>
        </div>

        <!-- Service Monitors -->
        <div v-if="statusData.services.length > 0" class="card-base !p-5 space-y-5">
          <div class="text-xs font-semibold uppercase tracking-wider text-slate-400">Homelab Services</div>
          <div v-for="svc in statusData.services" :key="svc.id" class="space-y-2">
            <div class="flex items-center justify-between gap-2">
              <div>
                <div class="text-sm font-semibold flex items-center gap-2">
                  <span>{{ svc.name }}</span>
                  <span class="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{{ svc.kind }}</span>
                </div>
                <div v-if="svc.target" class="text-[11px] font-mono text-slate-400">{{ svc.target }}</div>
              </div>
              <div class="flex items-center gap-3 text-xs tabular-nums">
                <span v-if="svc.cert_days_left != null" class="text-[11px]"
                  :class="svc.cert_days_left < 14 ? 'text-amber-600 dark:text-amber-400 font-semibold' : 'text-slate-400'">
                  TLS {{ svc.cert_days_left }}d
                </span>
                <span v-if="svc.latency_ms != null" class="text-slate-500 font-mono">{{ svc.latency_ms }} ms</span>
                <span v-if="svc.uptime_30d_pct != null" class="text-slate-500">{{ svc.uptime_30d_pct }}%</span>
                <span class="px-2 py-0.5 rounded-full text-[11px] font-semibold" :class="badgeClass(svc.up)">
                  {{ statusLabel(svc.up) }}
                </span>
              </div>
            </div>
            <div class="flex gap-1 h-6">
              <div v-for="b in svc.daily_bars" :key="b.date"
                class="flex-1 rounded-sm transition-opacity hover:opacity-80"
                :class="barClass(b.status)"
                :title="`${b.date}: ${b.uptime_pct != null ? b.uptime_pct + '%' : 'No data'}`"></div>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import { Sun, Moon } from 'lucide-vue-next'
import { useTheme } from '@/composables/useTheme'
import { formatDate } from '@/utils/date'

const { theme, toggleTheme } = useTheme()
const isDark = computed(() => theme.value === 'dark')
const statusData = ref(null)
const isPrivate = ref(false)
let timer = null

const updatedLabel = computed(() =>
  statusData.value?.generated_at ? formatDate(statusData.value.generated_at) : ''
)

const overallLabel = computed(() => {
  const o = statusData.value?.overall
  if (o === 'operational') return 'All Systems Operational'
  if (o === 'degraded') return 'Partial Outage / Degraded'
  if (o === 'outage') return 'Major Outage'
  return 'Status Pending'
})

const overallBannerClass = computed(() => {
  const o = statusData.value?.overall
  if (o === 'operational') return 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
  if (o === 'degraded') return 'bg-amber-500/10 border-amber-500/30 text-amber-700 dark:text-amber-300'
  if (o === 'outage') return 'bg-red-500/10 border-red-500/30 text-red-700 dark:text-red-300'
  return 'bg-slate-100 dark:bg-slate-900 border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
})

const overallDotClass = computed(() => {
  const o = statusData.value?.overall
  if (o === 'operational') return 'bg-emerald-500'
  if (o === 'degraded') return 'bg-amber-500'
  if (o === 'outage') return 'bg-red-500'
  return 'bg-slate-400'
})

const statusLabel = (up) => (up === true ? 'Up' : up === false ? 'Down' : 'Pending')
const badgeClass = (up) =>
  up === true
    ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
    : up === false
      ? 'bg-red-500/10 text-red-600 dark:text-red-400'
      : 'bg-slate-100 dark:bg-slate-800 text-slate-500'

const barClass = (st) => {
  if (st === 'up') return 'bg-emerald-500'
  if (st === 'degraded') return 'bg-amber-400'
  if (st === 'down') return 'bg-red-500'
  return 'bg-slate-200 dark:bg-slate-800'
}

const loadStatus = async () => {
  try {
    const token = localStorage.getItem('token')
    const headers = token ? { Authorization: `Bearer ${token}` } : {}
    const res = await axios.get('/api/v1/status-page', { headers })
    statusData.value = res.data
    isPrivate.value = false
  } catch (e) {
    if (e.response?.status === 401) {
      isPrivate.value = true
    }
  }
}

onMounted(() => {
  loadStatus()
  timer = setInterval(loadStatus, 60000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>
