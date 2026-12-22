<template>
  <!-- Settings Configuration Mode -->
  <div v-if="configMode" class="card-base !p-0">
    <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <div class="p-1.5 bg-indigo-500/10 rounded-lg text-indigo-600 dark:text-indigo-400">
          <Server class="w-4 h-4" />
        </div>
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Homelab Service &amp; TLS Monitors</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400">HTTP(S), TCP port, and TLS certificate expiry monitoring for local services</p>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <router-link to="/analytics?tab=services"
          aria-label="Open Services Analytics"
          v-tooltip="'Open Services Analytics'"
          class="h-8 w-8 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors inline-flex items-center justify-center">
          <ExternalLink class="w-3.5 h-3.5" />
        </router-link>
        <button type="button" @click="showForm = !showForm"
          class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors">
          {{ showForm ? 'Cancel' : 'Add Monitor' }}
        </button>
      </div>
    </div>

    <div class="p-5 space-y-4">
      <div v-if="showForm" class="p-4 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
        <div>
          <label class="block text-[11px] font-medium text-slate-500 mb-1">Name</label>
          <input v-model="form.name" type="text" placeholder="Home Assistant" class="box-input h-8 !text-xs" />
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-500 mb-1">Type</label>
          <select v-model="form.kind" class="box-input h-8 !text-xs">
            <option value="http">HTTP / HTTPS</option>
            <option value="tcp">TCP Port</option>
            <option value="tls">TLS Cert Only</option>
          </select>
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-500 mb-1">Target</label>
          <input v-model="form.target" type="text" :placeholder="form.kind === 'http' ? 'http://192.168.1.10:8123' : '192.168.1.10:443'" class="box-input h-8 !text-xs font-mono" />
        </div>
        <button type="button" @click="createMonitor" :disabled="saving" class="btn-primary h-8 !text-xs">
          {{ saving ? 'Adding…' : 'Create' }}
        </button>
      </div>

      <div v-if="monitors.length === 0" class="py-6 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
        No service monitors configured yet. Click <strong class="not-italic">Add Monitor</strong> to track an HTTP, TCP, or TLS target.
      </div>
      <div v-else class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/80 dark:border-slate-700/70 rounded-lg overflow-hidden">
        <div v-for="m in monitors" :key="m.id" class="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs bg-white dark:bg-slate-800/60">
          <div class="min-w-0 flex items-center gap-2.5">
            <span class="h-2 w-2 rounded-full shrink-0"
              :class="m.latest?.up === true ? 'bg-emerald-500' : m.latest?.up === false ? 'bg-red-500' : 'bg-slate-400'"></span>
            <div class="min-w-0">
              <div class="font-semibold text-slate-900 dark:text-white truncate">
                {{ m.name }}
                <span class="ml-1.5 px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[10px] font-mono uppercase text-slate-500">{{ m.kind }}</span>
              </div>
              <div class="text-[11px] font-mono text-slate-400 truncate">{{ m.target }}</div>
            </div>
          </div>
          <div class="flex items-center gap-3 shrink-0 tabular-nums">
            <span v-if="m.uptime_24h_pct != null" class="text-[11px] text-slate-500">{{ m.uptime_24h_pct }}% (24h)</span>
            <span v-if="m.latest?.latency_ms != null" class="text-[11px] font-mono text-slate-500">{{ m.latest.latency_ms }} ms</span>
            <span v-if="m.latest?.cert_days_left != null"
              class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
              :class="m.latest.cert_days_left < 14 ? 'bg-amber-500/15 text-amber-600 dark:text-amber-400' : 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'">
              TLS {{ m.latest.cert_days_left }}d
            </span>
            <button type="button" @click="probeNow(m.id)" class="pagination-btn h-7 !px-2 text-[11px]">Probe</button>
            <button type="button" @click="removeMonitor(m.id)" class="text-xs text-red-500 hover:underline">Delete</button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Analytics Services Tab View -->
  <div v-else class="space-y-4">
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="card-stat">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Total Monitors</span>
          <div class="p-1.5 bg-indigo-500/10 rounded-lg">
            <Server class="h-3.5 w-3.5 text-indigo-500" />
          </div>
        </div>
        <div class="heading-xl mt-2 tabular-nums">{{ monitors.length }}</div>
      </div>

      <div class="card-stat">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Online</span>
          <div class="p-1.5 bg-emerald-500/10 rounded-lg">
            <CheckCircle class="h-3.5 w-3.5 text-emerald-500" />
          </div>
        </div>
        <div class="heading-xl !text-emerald-600 dark:!text-emerald-400 mt-2 tabular-nums">{{ upCount }}</div>
      </div>

      <div class="card-stat">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Down</span>
          <div class="p-1.5 bg-red-500/10 rounded-lg">
            <AlertTriangle class="h-3.5 w-3.5 text-red-500" />
          </div>
        </div>
        <div class="heading-xl mt-2 tabular-nums" :class="downCount > 0 ? '!text-red-600 dark:!text-red-400' : ''">{{ downCount }}</div>
      </div>

      <div class="card-stat">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Expiring TLS (&lt;14d)</span>
          <div class="p-1.5 bg-amber-500/10 rounded-lg">
            <ShieldAlert class="h-3.5 w-3.5 text-amber-500" />
          </div>
        </div>
        <div class="heading-xl mt-2 tabular-nums" :class="expiringTlsCount > 0 ? '!text-amber-600 dark:!text-amber-400' : ''">{{ expiringTlsCount }}</div>
      </div>
    </div>

    <div class="card-base !p-5 shadow-sm space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 class="text-base font-semibold text-slate-900 dark:text-white">Homelab Service &amp; TLS Monitors</h3>
          <p class="text-[11px] text-slate-400">HTTP(S), TCP port, and TLS certificate expiry monitoring for local services</p>
        </div>
      </div>

      <div v-if="monitors.length === 0" class="py-10 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
        No service monitors configured yet. Add HTTP, TCP, or TLS targets in <router-link to="/settings?tab=monitoring" class="text-blue-600 dark:text-blue-400 not-italic hover:underline">Settings → Discovery &amp; Monitoring</router-link>.
      </div>
      <div v-else class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/80 dark:border-slate-700/70 rounded-lg overflow-hidden">
        <div v-for="m in monitors" :key="m.id" class="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs bg-white dark:bg-slate-800/60">
          <div class="min-w-0 flex items-center gap-2.5">
            <span class="h-2 w-2 rounded-full shrink-0"
              :class="m.latest?.up === true ? 'bg-emerald-500' : m.latest?.up === false ? 'bg-red-500' : 'bg-slate-400'"></span>
            <div class="min-w-0">
              <div class="font-semibold text-slate-900 dark:text-white truncate">
                {{ m.name }}
                <span class="ml-1.5 px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[10px] font-mono uppercase text-slate-500">{{ m.kind }}</span>
              </div>
              <div class="text-[11px] font-mono text-slate-400 truncate">{{ m.target }}</div>
            </div>
          </div>
          <div class="flex items-center gap-3 shrink-0 tabular-nums">
            <span v-if="m.uptime_24h_pct != null" class="text-[11px] text-slate-500">{{ m.uptime_24h_pct }}% (24h)</span>
            <span v-if="m.latest?.latency_ms != null" class="text-[11px] font-mono text-slate-500">{{ m.latest.latency_ms }} ms</span>
            <span v-if="m.latest?.cert_days_left != null"
              class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
              :class="m.latest.cert_days_left < 14 ? 'bg-amber-500/15 text-amber-600 dark:text-amber-400' : 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'">
              TLS {{ m.latest.cert_days_left }}d
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Server, CheckCircle, AlertTriangle, ShieldAlert, ExternalLink } from 'lucide-vue-next'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

defineProps({
  configMode: { type: Boolean, default: false }
})

const { notifySuccess, notifyError } = useNotifications()
const monitors = ref([])
const showForm = ref(false)
const saving = ref(false)
const form = reactive({ name: '', kind: 'http', target: '' })

const upCount = computed(() => monitors.value.filter(m => m.latest?.up === true).length)
const downCount = computed(() => monitors.value.filter(m => m.latest?.up === false).length)
const expiringTlsCount = computed(() => monitors.value.filter(m => m.latest?.cert_days_left != null && m.latest.cert_days_left < 14).length)

const load = async () => {
  try {
    const res = await api.get('/monitors/')
    monitors.value = res.data || []
  } catch { /* ignore */ }
}

const createMonitor = async () => {
  if (!form.name.trim() || !form.target.trim()) return
  saving.value = true
  try {
    await api.post('/monitors/', { ...form })
    notifySuccess('Service monitor added')
    form.name = ''
    form.target = ''
    showForm.value = false
    await load()
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to add monitor')
  } finally {
    saving.value = false
  }
}

const probeNow = async (id) => {
  try {
    await api.post(`/monitors/${id}/probe`)
    await load()
  } catch {
    notifyError('Probe failed')
  }
}

const removeMonitor = async (id) => {
  try {
    await api.delete(`/monitors/${id}`)
    await load()
  } catch {
    notifyError('Failed to delete monitor')
  }
}

onMounted(load)
</script>
