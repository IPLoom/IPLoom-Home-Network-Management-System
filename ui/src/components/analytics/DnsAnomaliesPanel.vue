<template>
    <div class="card-base !p-5 shadow-sm space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
                <h3 class="text-base font-semibold text-slate-900 dark:text-white">Deep DNS Threat & Behavior Analysis</h3>
                <p class="text-[11px] text-slate-400">Newly observed domains, NXDOMAIN/DGA spikes, tunneling heuristics, beaconing, DoH bypass, and volume spikes</p>
            </div>
            <div class="flex items-center gap-2 text-xs">
                <span v-if="anomalies.summary.high > 0" class="px-2 py-0.5 rounded-full bg-red-500/15 text-red-600 dark:text-red-400 font-semibold">
                    {{ anomalies.summary.high }} High
                </span>
                <span v-if="anomalies.summary.medium > 0" class="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-400 font-semibold">
                    {{ anomalies.summary.medium }} Medium
                </span>
                <span v-if="anomalies.summary.total_findings === 0 && !loading" class="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-semibold">
                    No anomalies
                </span>
            </div>
        </div>

        <!-- Sub-tabs -->
        <div class="seg-tabs flex-wrap !whitespace-normal !overflow-visible">
            <button v-for="t in tabs" :key="t.key" @click="activeTab = t.key"
                class="seg-tab !px-2.5 !py-1 !text-xs"
                :class="{ 'seg-tab-active': activeTab === t.key }">
                {{ t.label }}
                <span class="ml-1 text-[10px] opacity-75">({{ t.count }})</span>
            </button>
        </div>

        <!-- Tab: Newly Observed Domains -->
        <div v-if="activeTab === 'nod'" class="overflow-x-auto">
            <table v-if="newDomains.length" class="w-full text-xs">
                <thead>
                    <tr class="text-left text-[10px] uppercase text-slate-400 border-b border-slate-100 dark:border-slate-700/60">
                        <th class="py-2 pr-3">Domain</th>
                        <th class="py-2 pr-3">Category</th>
                        <th class="py-2 pr-3">Top Client</th>
                        <th class="py-2 pr-3 text-right">Queries</th>
                        <th class="py-2 text-right">Action</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
                    <tr v-for="d in newDomains" :key="d.domain" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                        <td class="py-2 pr-3 font-mono text-slate-800 dark:text-slate-100 max-w-xs truncate" :title="d.domain">{{ d.domain }}</td>
                        <td class="py-2 pr-3 text-slate-500 dark:text-slate-400">{{ d.category }}</td>
                        <td class="py-2 pr-3">
                            <router-link v-if="d.top_device_id" :to="`/devices/${d.top_device_id}`" class="text-slate-700 dark:text-slate-200 hover:underline">
                                {{ d.top_device_name }}
                            </router-link>
                            <span v-else class="text-slate-500">{{ d.top_device_name }}</span>
                        </td>
                        <td class="py-2 pr-3 text-right font-mono">{{ d.query_count }}</td>
                        <td class="py-2 text-right">
                            <button @click="toggleDomain(d.domain, d.is_blocked ? 'allow' : 'block')"
                                class="px-2 py-0.5 rounded text-[11px] font-medium border transition"
                                :class="d.is_blocked
                                    ? 'border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10'
                                    : 'border-red-500/40 text-red-600 dark:text-red-400 hover:bg-red-500/10'">
                                {{ d.is_blocked ? 'Allow' : 'Block' }}
                            </button>
                        </td>
                    </tr>
                </tbody>
            </table>
            <div v-else class="text-xs text-slate-400 italic py-6 text-center">No newly observed domains in this window.</div>
        </div>

        <!-- Tab: NXDOMAIN / DGA -->
        <div v-else-if="activeTab === 'nxdomain'" class="space-y-2">
            <div v-for="item in anomalies.nxdomain_spikes" :key="item.device_id || item.client_ip"
                class="flex items-center justify-between p-3 rounded-lg border border-slate-100 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
                <div>
                    <router-link v-if="item.device_id" :to="`/devices/${item.device_id}`" class="font-semibold text-slate-800 dark:text-slate-100 hover:underline">
                        {{ item.device_name }}
                    </router-link>
                    <span v-else class="font-semibold text-slate-800 dark:text-slate-100">{{ item.device_name }}</span>
                    <div class="text-[11px] text-slate-400 mt-0.5">
                        {{ item.nxdomain_queries }} NXDOMAIN of {{ item.total_queries }} queries · {{ item.unique_nxdomains }} unique failed domains
                    </div>
                </div>
                <span class="px-2 py-0.5 rounded font-mono font-semibold" :class="sevBadge(item.severity)">{{ item.nxdomain_rate }}%</span>
            </div>
            <div v-if="!anomalies.nxdomain_spikes.length" class="text-xs text-slate-400 italic py-6 text-center">No elevated NXDOMAIN rates detected.</div>
        </div>

        <!-- Tab: Tunneling / Exfil -->
        <div v-else-if="activeTab === 'tunneling'" class="space-y-2">
            <div v-for="item in anomalies.tunneling_suspects" :key="`${item.domain}-${item.device_id}`"
                class="flex items-center justify-between gap-3 p-3 rounded-lg border border-slate-100 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
                <div class="min-w-0">
                    <div class="font-mono font-semibold text-slate-800 dark:text-slate-100 truncate" :title="item.domain">{{ item.domain }}</div>
                    <div class="text-[11px] text-slate-400 mt-0.5">
                        {{ item.reason }}
                        <span v-if="item.entropy"> · entropy {{ item.entropy }}</span>
                        · {{ item.query_count }} queries · {{ item.device_name }}
                    </div>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                    <span class="px-2 py-0.5 rounded text-[10px] uppercase font-semibold" :class="sevBadge(item.severity)">{{ item.severity }}</span>
                    <button @click="toggleDomain(item.etld1, 'block')"
                        class="px-2 py-0.5 rounded text-[11px] font-medium border border-red-500/40 text-red-600 dark:text-red-400 hover:bg-red-500/10">
                        Block Root
                    </button>
                </div>
            </div>
            <div v-if="!anomalies.tunneling_suspects.length" class="text-xs text-slate-400 italic py-6 text-center">No tunneling or high-entropy subdomain patterns detected.</div>
        </div>

        <!-- Tab: Beaconing -->
        <div v-else-if="activeTab === 'beaconing'" class="space-y-2">
            <div v-for="item in anomalies.beaconing" :key="`${item.device_id}-${item.etld1}`"
                class="flex items-center justify-between p-3 rounded-lg border border-slate-100 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
                <div>
                    <span class="font-mono font-semibold text-slate-800 dark:text-slate-100">{{ item.etld1 }}</span>
                    <span class="text-slate-400"> · {{ item.device_name }}</span>
                    <div class="text-[11px] text-slate-400 mt-0.5">
                        {{ item.query_count }} queries every ~{{ item.avg_interval_s }}s (jitter CV {{ item.jitter_cv }})
                    </div>
                </div>
                <button @click="toggleDomain(item.etld1, 'block')"
                    class="px-2 py-0.5 rounded text-[11px] font-medium border border-red-500/40 text-red-600 dark:text-red-400 hover:bg-red-500/10">
                    Block
                </button>
            </div>
            <div v-if="!anomalies.beaconing.length" class="text-xs text-slate-400 italic py-6 text-center">No periodic beaconing patterns detected.</div>
        </div>

        <!-- Tab: DoH Bypass -->
        <div v-else-if="activeTab === 'doh'" class="space-y-2">
            <div v-for="item in anomalies.doh_bypass" :key="`${item.device_id}-${item.domain}`"
                class="flex items-center justify-between p-3 rounded-lg border border-slate-100 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
                <div>
                    <span class="font-mono font-semibold text-slate-800 dark:text-slate-100">{{ item.domain }}</span>
                    <span class="text-slate-400"> · {{ item.device_name }}</span>
                    <div class="text-[11px] text-slate-400 mt-0.5">
                        {{ item.query_count }} attempts · {{ item.is_blocked ? 'Blocked' : 'Allowed (bypass risk)' }}
                    </div>
                </div>
                <button v-if="!item.is_blocked" @click="toggleDomain(item.domain, 'block')"
                    class="px-2 py-0.5 rounded text-[11px] font-medium border border-red-500/40 text-red-600 dark:text-red-400 hover:bg-red-500/10">
                    Block DoH
                </button>
                <span v-else class="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium">Blocked</span>
            </div>
            <div v-if="!anomalies.doh_bypass.length" class="text-xs text-slate-400 italic py-6 text-center">No public DoH/DoT bypass attempts detected.</div>
        </div>

        <!-- Tab: Volume Spikes -->
        <div v-else-if="activeTab === 'spikes'" class="space-y-2">
            <div v-for="item in anomalies.volume_spikes" :key="item.device_id"
                class="flex items-center justify-between p-3 rounded-lg border border-slate-100 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
                <div>
                    <router-link v-if="item.device_id" :to="`/devices/${item.device_id}`" class="font-semibold text-slate-800 dark:text-slate-100 hover:underline">
                        {{ item.device_name }}
                    </router-link>
                    <div class="text-[11px] text-slate-400 mt-0.5">
                        {{ item.last_hour_queries }} queries in last hour vs {{ item.baseline_hourly_avg }}/hr 7d baseline
                    </div>
                </div>
                <span class="px-2 py-0.5 rounded font-mono font-semibold" :class="sevBadge(item.severity)">{{ item.spike_ratio }}x</span>
            </div>
            <div v-if="!anomalies.volume_spikes.length" class="text-xs text-slate-400 italic py-6 text-center">No abnormal query volume spikes in the last hour.</div>
        </div>

        <!-- Threat Feed Matches -->
        <div v-else-if="activeTab === 'threats'" class="space-y-2">
            <div class="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 pb-1">
                <span>Cross-checked against cached Abuse.ch URLhaus malicious domains</span>
                <button type="button" @click="refreshThreatFeed" :disabled="refreshingFeed"
                    class="px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 font-medium">
                    {{ refreshingFeed ? 'Refreshing…' : 'Refresh Feed' }}
                </button>
            </div>
            <div v-for="item in (anomalies.threat_feed_matches || [])" :key="item.domain"
                class="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-lg bg-red-500/5 border border-red-500/20 text-xs">
                <div class="min-w-0">
                    <div class="font-mono font-semibold text-red-700 dark:text-red-400 truncate">{{ item.domain }}</div>
                    <div class="text-[11px] text-slate-500">{{ item.description }}</div>
                </div>
                <button type="button" @click="toggleDomain(item.domain, 'block')"
                    class="px-2.5 py-1 rounded-md bg-red-600 hover:bg-red-700 text-white text-[11px] font-semibold">
                    Block
                </button>
            </div>
            <div v-if="!(anomalies.threat_feed_matches || []).length" class="text-xs text-slate-400 italic py-6 text-center">
                No observed domains match the cached threat feed.
            </div>
        </div>
    </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import api from '@/utils/api'

const props = defineProps({
    timeRange: { type: String, default: '24h' }
})

const loading = ref(false)
const refreshingFeed = ref(false)
const activeTab = ref('nod')
const newDomains = ref([])
const anomalies = ref({
    summary: { total_findings: 0, high: 0, medium: 0, low: 0 },
    nxdomain_spikes: [],
    tunneling_suspects: [],
    beaconing: [],
    doh_bypass: [],
    volume_spikes: [],
    threat_feed_matches: [],
})

const tabs = computed(() => [
    { key: 'nod', label: 'New Domains', count: newDomains.value.length },
    { key: 'threats', label: 'Threat Feed', count: (anomalies.value.threat_feed_matches || []).length },
    { key: 'nxdomain', label: 'NXDOMAIN / DGA', count: anomalies.value.nxdomain_spikes.length },
    { key: 'tunneling', label: 'Tunneling', count: anomalies.value.tunneling_suspects.length },
    { key: 'beaconing', label: 'Beaconing', count: anomalies.value.beaconing.length },
    { key: 'doh', label: 'DoH Bypass', count: anomalies.value.doh_bypass.length },
    { key: 'spikes', label: 'Volume Spikes', count: anomalies.value.volume_spikes.length },
])

const sevBadge = (sev) => {
    if (sev === 'high') return 'bg-red-500/15 text-red-600 dark:text-red-400'
    if (sev === 'medium') return 'bg-amber-500/15 text-amber-600 dark:text-amber-400'
    return 'bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300'
}

const fetchAll = async () => {
    loading.value = true
    try {
        const [nodRes, anomRes] = await Promise.allSettled([
            api.get('/analytics/dns/new-domains', { params: { range: props.timeRange, limit: 30 } }),
            api.get('/analytics/dns/anomalies', { params: { range: props.timeRange } }),
        ])
        if (nodRes.status === 'fulfilled') newDomains.value = nodRes.value.data || []
        if (anomRes.status === 'fulfilled' && anomRes.value.data) anomalies.value = anomRes.value.data
    } finally {
        loading.value = false
    }
}

const refreshThreatFeed = async () => {
    refreshingFeed.value = true
    try {
        await api.post('/analytics/dns/threat-feed/refresh')
        await fetchAll()
    } catch (e) {
        console.error('Failed to refresh threat feed:', e)
    } finally {
        refreshingFeed.value = false
    }
}

const toggleDomain = async (domain, action) => {
    try {
        await api.post('/integrations/adguard/rules', { domain, action })
        await fetchAll()
    } catch (e) {
        console.error('Failed to update AdGuard domain rule:', e)
    }
}

watch(() => props.timeRange, fetchAll)
onMounted(fetchAll)
</script>
