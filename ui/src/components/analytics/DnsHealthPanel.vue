<template>
    <div class="card-base !p-5 shadow-sm space-y-4">
        <div class="flex items-center justify-between">
            <div>
                <h3 class="text-base font-semibold text-slate-900 dark:text-white">Resolver Health & Performance</h3>
                <p class="text-[11px] text-slate-400">Cache efficiency, latency percentiles, response codes, and upstream resolvers</p>
            </div>
            <span v-if="loading" class="text-xs text-slate-400">Loading...</span>
        </div>

        <!-- Latency & Cache Strip -->
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">Cache Hit</div>
                <div class="text-lg font-bold text-emerald-600 dark:text-emerald-400 mt-0.5">{{ health.cache_hit_rate }}%</div>
                <div class="text-[10px] text-slate-400">{{ (health.cached_queries || 0).toLocaleString() }} cached</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">p50 Latency</div>
                <div class="text-lg font-bold text-slate-900 dark:text-white mt-0.5">{{ health.latency_ms?.p50 ?? 0 }} ms</div>
                <div class="text-[10px] text-slate-400">Median</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">p95 Latency</div>
                <div class="text-lg font-bold text-slate-900 dark:text-white mt-0.5">{{ health.latency_ms?.p95 ?? 0 }} ms</div>
                <div class="text-[10px] text-slate-400">Tail</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">p99 Latency</div>
                <div class="text-lg font-bold text-amber-600 dark:text-amber-400 mt-0.5">{{ health.latency_ms?.p99 ?? 0 }} ms</div>
                <div class="text-[10px] text-slate-400">Worst 1%</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div class="text-[10px] uppercase font-bold text-slate-400">Encrypted DNS</div>
                <div class="text-lg font-bold text-slate-900 dark:text-white mt-0.5">{{ encryptedPct }}%</div>
                <div class="text-[10px] text-slate-400">DoH / DoT / DoQ</div>
            </div>
        </div>

        <!-- Breakdowns: Rcodes, Upstreams, Categories -->
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 pt-1">
            <!-- Response Codes -->
            <div class="rounded-lg border border-slate-100 dark:border-slate-700/60 p-3.5">
                <h4 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2.5">Response Codes</h4>
                <div v-if="health.rcodes?.length" class="space-y-2">
                    <div v-for="rc in health.rcodes" :key="rc.label" class="space-y-1">
                        <div class="flex justify-between text-xs">
                            <span class="font-mono font-semibold" :class="rcodeClass(rc.label)">{{ rc.label }}</span>
                            <span class="text-slate-500 dark:text-slate-400">{{ rc.count.toLocaleString() }} ({{ rc.percentage }}%)</span>
                        </div>
                        <div class="w-full h-1.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                            <div class="h-full rounded-full" :class="rcodeBarClass(rc.label)" :style="{ width: `${Math.min(100, rc.percentage)}%` }"></div>
                        </div>
                    </div>
                </div>
                <div v-else class="text-xs text-slate-400 italic py-4 text-center">No response code data</div>
            </div>

            <!-- Upstreams -->
            <div class="rounded-lg border border-slate-100 dark:border-slate-700/60 p-3.5">
                <h4 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2.5">Upstream Resolvers</h4>
                <div v-if="health.upstreams?.length" class="space-y-2">
                    <div v-for="up in health.upstreams.slice(0, 6)" :key="up.upstream" class="flex items-center justify-between text-xs gap-2">
                        <span class="font-mono text-slate-700 dark:text-slate-200 truncate" :title="up.upstream">{{ up.upstream }}</span>
                        <span class="text-slate-500 dark:text-slate-400 shrink-0">{{ up.count.toLocaleString() }} · {{ up.p95_ms }}ms p95</span>
                    </div>
                </div>
                <div v-else class="text-xs text-slate-400 italic py-4 text-center">No upstream data yet</div>
            </div>

            <!-- Categories -->
            <div class="rounded-lg border border-slate-100 dark:border-slate-700/60 p-3.5">
                <h4 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2.5">Domain Categories</h4>
                <div v-if="health.categories?.length" class="space-y-2">
                    <div v-for="cat in health.categories.slice(0, 6)" :key="cat.label" class="flex items-center justify-between text-xs gap-2">
                        <span class="font-medium text-slate-700 dark:text-slate-200 truncate">{{ cat.label }}</span>
                        <span class="text-slate-500 dark:text-slate-400 shrink-0">
                            {{ cat.count.toLocaleString() }}
                            <span v-if="cat.blocked > 0" class="text-red-500">({{ cat.blocked }} blocked)</span>
                        </span>
                    </div>
                </div>
                <div v-else class="text-xs text-slate-400 italic py-4 text-center">No category data</div>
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
const health = ref({
    total_queries: 0,
    cached_queries: 0,
    cache_hit_rate: 0,
    latency_ms: { avg: 0, p50: 0, p95: 0, p99: 0 },
    rcodes: [],
    upstreams: [],
    protocols: [],
    categories: [],
})

const encryptedPct = computed(() => {
    const protos = health.value.protocols || []
    const total = protos.reduce((s, p) => s + (p.count || 0), 0)
    if (!total) return 0
    const enc = protos
        .filter(p => ['DOH', 'DOT', 'DOQ', 'DNSCRYPT'].includes((p.label || '').toUpperCase()))
        .reduce((s, p) => s + (p.count || 0), 0)
    return Math.round((enc / total) * 1000) / 10
})

const rcodeClass = (rc) => {
    if (rc === 'NXDOMAIN') return 'text-amber-600 dark:text-amber-400'
    if (rc === 'SERVFAIL' || rc === 'REFUSED') return 'text-red-600 dark:text-red-400'
    return 'text-slate-700 dark:text-slate-200'
}

const rcodeBarClass = (rc) => {
    if (rc === 'NXDOMAIN') return 'bg-amber-500'
    if (rc === 'SERVFAIL' || rc === 'REFUSED') return 'bg-red-500'
    return 'bg-slate-600 dark:bg-slate-400'
}

const fetchHealth = async () => {
    loading.value = true
    try {
        const res = await api.get('/analytics/dns/health', { params: { range: props.timeRange } })
        health.value = res.data || health.value
    } catch (e) {
        console.error('Failed to fetch DNS health:', e)
    } finally {
        loading.value = false
    }
}

watch(() => props.timeRange, fetchHealth)
onMounted(fetchHealth)
</script>
