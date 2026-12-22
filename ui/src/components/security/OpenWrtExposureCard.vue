<template>
  <div class="card-base !p-0 shadow-sm overflow-hidden">
    <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <div class="p-1.5 bg-amber-500/10 rounded-lg text-amber-600 dark:text-amber-400">
          <Router class="w-4 h-4" />
        </div>
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">OpenWrt Firewall &amp; Exposure</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">
            Live WAN→LAN port forwards and active firewall rules
            <span v-if="summary.high_risk_count > 0" class="text-red-500 font-semibold">
              · {{ summary.high_risk_count }} high-risk exposed
            </span>
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <div class="seg-tabs">
          <button type="button" @click="mode = 'forwards'"
            class="seg-tab !px-2.5 !py-1 !text-[11px]"
            :class="{ 'seg-tab-active': mode === 'forwards' }">
            Port Forwards ({{ summary.port_forwards_total }})
          </button>
          <button type="button" @click="mode = 'wan_rules'"
            class="seg-tab !px-2.5 !py-1 !text-[11px]"
            :class="{ 'seg-tab-active': mode === 'wan_rules' }">
            WAN Rules ({{ summary.wan_rules_exposed }})
          </button>
          <button type="button" @click="mode = 'all_rules'"
            class="seg-tab !px-2.5 !py-1 !text-[11px]"
            :class="{ 'seg-tab-active': mode === 'all_rules' }">
            All Rules ({{ summary.firewall_rules_total }})
          </button>
        </div>
        <button type="button" @click="load" :disabled="loading" aria-label="Refresh firewall rules"
          class="h-7 w-7 rounded-md border border-slate-200 dark:border-slate-700 inline-flex items-center justify-center text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        </button>
      </div>
    </div>

    <div v-if="error" class="p-4 text-xs text-amber-700 dark:text-amber-300 bg-amber-50/50 dark:bg-amber-950/20">
      Could not read OpenWrt firewall rules: {{ error }}
    </div>
    <div v-else-if="!configured && !loading" class="py-8 text-center text-xs text-slate-400 italic">
      OpenWrt integration not configured. Enable it in Settings → Integrations to audit port forwards and firewall rules.
    </div>

    <!-- Port Forwards Table -->
    <div v-else-if="mode === 'forwards'">
      <div v-if="portForwards.length === 0" class="py-8 text-center text-xs text-slate-400 italic">
        No WAN→LAN port forwards configured.
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-xs">
          <thead class="bg-slate-50 dark:bg-slate-900/40 text-[10px] uppercase tracking-wider text-slate-400">
            <tr>
              <th class="px-4 py-2 text-left">Rule</th>
              <th class="px-4 py-2 text-left">WAN Port / Proto</th>
              <th class="px-4 py-2 text-left">Target Device</th>
              <th class="px-4 py-2 text-left">LAN Port</th>
              <th class="px-4 py-2 text-left">Status</th>
              <th class="px-4 py-2 text-right">Risk</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 dark:divide-slate-700/60 tabular-nums">
            <tr v-for="(pf, idx) in portForwards" :key="idx" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
              <td class="px-4 py-2 font-medium text-slate-900 dark:text-white">{{ pf.name }}</td>
              <td class="px-4 py-2 font-mono text-[11px] text-slate-600 dark:text-slate-300">{{ pf.src_dport || '*' }} / {{ pf.proto }}</td>
              <td class="px-4 py-2">
                <router-link v-if="pf.device" :to="`/devices/${pf.device.id}`" class="font-medium text-blue-600 dark:text-blue-400 hover:underline">
                  {{ pf.device.name }}
                </router-link>
                <span v-else class="font-mono text-[11px] text-slate-500">{{ pf.dest_ip || '—' }}</span>
              </td>
              <td class="px-4 py-2 font-mono text-[11px] text-slate-500">{{ pf.dest_port || pf.src_dport || '*' }}</td>
              <td class="px-4 py-2">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
                  :class="pf.enabled ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-slate-100 dark:bg-slate-700 text-slate-500'">
                  {{ pf.enabled ? 'Enabled' : 'Disabled' }}
                </span>
              </td>
              <td class="px-4 py-2 text-right">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase" :class="riskClass(pf.risk)">
                  {{ pf.risk }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Firewall Rules Table -->
    <div v-else>
      <div v-if="displayedRules.length === 0" class="py-8 text-center text-xs text-slate-400 italic">
        {{ mode === 'wan_rules' ? 'No WAN-exposed ACCEPT rules found.' : 'No firewall rules found.' }}
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-xs">
          <thead class="bg-slate-50 dark:bg-slate-900/40 text-[10px] uppercase tracking-wider text-slate-400">
            <tr>
              <th class="px-4 py-2 text-left">Rule</th>
              <th class="px-4 py-2 text-left">Direction</th>
              <th class="px-4 py-2 text-left">Port / Proto</th>
              <th class="px-4 py-2 text-left">Action</th>
              <th class="px-4 py-2 text-left">Status</th>
              <th class="px-4 py-2 text-right">Risk</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 dark:divide-slate-700/60 tabular-nums">
            <tr v-for="(r, idx) in displayedRules" :key="idx" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
              <td class="px-4 py-2 font-medium text-slate-900 dark:text-white">{{ r.name }}</td>
              <td class="px-4 py-2 font-mono text-[11px] text-slate-500">{{ r.src }} → {{ r.dest }}</td>
              <td class="px-4 py-2 font-mono text-[11px] text-slate-600 dark:text-slate-300">{{ r.dest_port || '*' }} / {{ r.proto }}</td>
              <td class="px-4 py-2">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase"
                  :class="r.target === 'ACCEPT' ? 'bg-blue-500/10 text-blue-600 dark:text-blue-400' : 'bg-slate-100 dark:bg-slate-700 text-slate-500'">
                  {{ r.target }}
                </span>
              </td>
              <td class="px-4 py-2">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
                  :class="r.enabled ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-slate-100 dark:bg-slate-700 text-slate-500'">
                  {{ r.enabled ? 'Enabled' : 'Disabled' }}
                </span>
              </td>
              <td class="px-4 py-2 text-right">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase" :class="riskClass(r.risk)">
                  {{ r.risk }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { Router, RefreshCw } from 'lucide-vue-next'
import api from '@/utils/api'

const mode = ref('forwards')
const loading = ref(false)
const configured = ref(true)
const error = ref(null)
const portForwards = ref([])
const firewallRules = ref([])
const summary = ref({
  port_forwards_total: 0,
  port_forwards_exposed: 0,
  firewall_rules_total: 0,
  wan_rules_exposed: 0,
  high_risk_count: 0,
})

const displayedRules = computed(() =>
  mode.value === 'wan_rules'
    ? firewallRules.value.filter(r => r.wan_exposed)
    : firewallRules.value
)

const riskClass = (risk) => {
  if (risk === 'high') return 'bg-red-500/15 text-red-600 dark:text-red-400'
  if (risk === 'medium') return 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
  return 'bg-slate-100 dark:bg-slate-700 text-slate-500'
}

const load = async () => {
  loading.value = true
  error.value = null
  try {
    const res = await api.get('/analytics/security/exposures')
    const d = res.data || {}
    configured.value = Boolean(d.configured)
    error.value = d.error || null
    portForwards.value = d.port_forwards || []
    firewallRules.value = d.firewall_rules || []
    summary.value = d.summary || summary.value
  } catch (e) {
    error.value = e.response?.data?.detail || e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
