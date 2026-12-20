<template>
  <div class="space-y-6">
    <!-- Header Summary Card -->
    <div class="card-base !p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <span>Pi-hole v6 DNS Blocker</span>
          <span :class="[
            'px-2 py-0.5 text-xs font-semibold rounded-full uppercase tracking-wider',
            isConfigured && isVerified
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-400'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-400'
          ]">
            {{ isConfigured && isVerified ? 'Connected' : (isConfigured ? 'Not Verified' : 'Not Configured') }}
          </span>
        </h2>
        <p v-if="url" class="text-xs font-mono text-slate-400 dark:text-slate-500 mt-1 truncate max-w-sm sm:max-w-md">
          Instance URL: {{ url }}
        </p>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Last Sync: {{ lastRun ? formatDate(lastRun) : 'Never' }}
        </p>
      </div>

      <div class="flex items-center gap-3">
        <button
          @click="syncPihole"
          :disabled="syncing || !isConfigured"
          class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer shadow-sm flex items-center gap-2 border-none"
        >
          <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': syncing }" />
          <span>{{ syncing ? 'Syncing...' : 'Sync Now' }}</span>
        </button>
      </div>
    </div>

    <!-- Error State -->
    <div v-if="error" class="bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg p-4 text-red-700 dark:text-red-400 text-sm flex items-start gap-3">
      <ShieldAlert class="h-5 w-5 mt-0.5 shrink-0 text-red-600 dark:text-red-400" />
      <div>
        <h4 class="font-semibold">Integration Error</h4>
        <p class="mt-0.5">{{ error }}</p>
      </div>
    </div>

    <!-- Loading Skeleton -->
    <div v-if="loading" class="grid grid-cols-1 md:grid-cols-4 gap-4">
      <div v-for="i in 4" :key="i" class="card-stat min-h-[104px] space-y-3">
        <div class="flex items-center justify-between">
          <Skeleton width="6rem" height="0.75rem" />
          <Skeleton width="2rem" height="2rem" borderRadius="8px" />
        </div>
        <Skeleton width="4.5rem" height="1.5rem" />
        <Skeleton width="7rem" height="0.65rem" />
      </div>
    </div>

    <template v-else-if="isConfigured && isVerified">
      <!-- 24h DNS Stats Overview -->
      <div v-if="stats" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Total Queries (24h)</span>
            <div class="p-2 rounded-lg bg-blue-50 dark:bg-blue-500/10 text-blue-600 dark:text-blue-400">
              <Search class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.total_queries_24h.toLocaleString() }}</div>
            <p class="text-xs text-slate-400 mt-1">Processed DNS lookups</p>
          </div>
        </div>

        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Blocked Queries (24h)</span>
            <div class="p-2 rounded-lg bg-red-50 dark:bg-red-500/10 text-red-600 dark:text-red-400">
              <ShieldAlert class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-red-600 dark:text-red-400">{{ stats.blocked_queries_24h.toLocaleString() }}</div>
            <p class="text-xs text-slate-400 mt-1">Threats & trackers filtered</p>
          </div>
        </div>

        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Blocking Ratio</span>
            <div class="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <Activity class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.block_percentage_24h }}%</div>
            <p class="text-xs text-slate-400 mt-1">Percent of traffic blocked</p>
          </div>
        </div>

        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Avg Resolution Latency</span>
            <div class="p-2 rounded-lg bg-amber-50 dark:bg-amber-500/10 text-amber-600 dark:text-amber-400">
              <Clock class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.avg_response_time_ms }} ms</div>
            <p class="text-xs text-slate-400 mt-1">Response time speed</p>
          </div>
        </div>
      </div>
    </template>

    <!-- Inactive State -->
    <div v-else class="bg-white dark:bg-slate-800 rounded-lg p-8 border border-slate-200/60 dark:border-slate-700/60 text-center shadow-sm">
      <div class="max-w-md mx-auto space-y-4">
        <div class="w-16 h-16 bg-amber-50 dark:bg-amber-500/10 text-amber-600 dark:text-amber-400 rounded-full flex items-center justify-center mx-auto">
          <ShieldAlert class="h-8 w-8 text-amber-600 dark:text-amber-400" />
        </div>
        <div>
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-100">Pi-hole v6 integration is inactive</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Please make sure that the integration is enabled and credentials are verified in Settings page.
          </p>
        </div>
        <div>
          <router-link
            to="/settings?tab=integrations&provider=pihole"
            class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 shadow-sm inline-flex items-center justify-center cursor-pointer border-none"
          >
            Go to Settings
          </router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'
import { formatDate } from '@/utils/date'
import Skeleton from 'primevue/skeleton'
import { RefreshCw, ShieldAlert, Search, Activity, Clock } from 'lucide-vue-next'

const { notifySuccess, notifyError } = useNotifications()

const loading = ref(true)
const error = ref(null)
const isConfigured = ref(false)
const isVerified = ref(false)
const url = ref('')
const lastRun = ref(null)
const stats = ref(null)
const syncing = ref(false)

const fetchData = async () => {
  loading.value = true
  error.value = null
  try {
    const res = await api.get('/integrations/pihole/data')
    if (res.data) {
      isConfigured.value = Boolean(res.data.enabled)
      isVerified.value = Boolean(res.data.verified)
      url.value = res.data.url || ''
      lastRun.value = res.data.last_run || null
      stats.value = res.data.stats || null
    }
  } catch (e) {
    error.value = e.response?.data?.detail || 'Failed to load Pi-hole data'
  } finally {
    loading.value = false
  }
}

const syncPihole = async () => {
  syncing.value = true
  try {
    await api.post('/integrations/pihole/sync')
    notifySuccess('Pi-hole sync started in background')
    setTimeout(fetchData, 2000)
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Pi-hole sync failed')
  } finally {
    syncing.value = false
  }
}

onMounted(fetchData)
</script>
