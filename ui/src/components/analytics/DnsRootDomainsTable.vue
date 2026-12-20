<template>
    <div class="card-base !p-5 shadow-sm space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
                <h3 class="text-base font-semibold text-slate-900 dark:text-white">Root Domain Rollup (eTLD+1)</h3>
                <p class="text-[11px] text-slate-400">Groups noisy subdomains under their registered root domain</p>
            </div>
            <div class="seg-tabs">
                <button v-for="f in ['all', 'blocked', 'allowed']" :key="f" @click="filterType = f"
                    class="seg-tab !px-2.5 !py-1 !text-[11px] capitalize"
                    :class="{ 'seg-tab-active': filterType === f }">
                    {{ f }}
                </button>
            </div>
        </div>

        <div class="overflow-x-auto">
            <table v-if="rows.length" class="w-full text-xs">
                <thead>
                    <tr class="text-left text-[10px] uppercase text-slate-400 border-b border-slate-100 dark:border-slate-700/60">
                        <th class="py-2 pr-3">Root Domain</th>
                        <th class="py-2 pr-3">Category</th>
                        <th class="py-2 pr-3 text-right">Subdomains</th>
                        <th class="py-2 pr-3 text-right">Clients</th>
                        <th class="py-2 pr-3 text-right">Queries</th>
                        <th class="py-2 text-right">Blocked %</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
                    <tr v-for="r in rows" :key="r.root_domain" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                        <td class="py-2 pr-3 font-mono font-medium text-slate-800 dark:text-slate-100">{{ r.root_domain }}</td>
                        <td class="py-2 pr-3 text-slate-500 dark:text-slate-400">{{ r.category }}</td>
                        <td class="py-2 pr-3 text-right font-mono text-slate-600 dark:text-slate-300">{{ r.unique_subdomains }}</td>
                        <td class="py-2 pr-3 text-right font-mono text-slate-600 dark:text-slate-300">{{ r.unique_devices }}</td>
                        <td class="py-2 pr-3 text-right font-mono font-semibold text-slate-800 dark:text-slate-100">{{ r.total_queries.toLocaleString() }}</td>
                        <td class="py-2 text-right font-mono" :class="r.block_rate > 0 ? 'text-red-500' : 'text-slate-400'">{{ r.block_rate }}%</td>
                    </tr>
                </tbody>
            </table>
            <div v-else class="text-xs text-slate-400 italic py-6 text-center">No root domain data in this window.</div>
        </div>
    </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import api from '@/utils/api'

const props = defineProps({
    timeRange: { type: String, default: '24h' }
})

const filterType = ref('all')
const rows = ref([])

const fetchRoots = async () => {
    try {
        const res = await api.get('/analytics/dns/root-domains', {
            params: { range: props.timeRange, type: filterType.value, limit: 20 }
        })
        rows.value = res.data || []
    } catch (e) {
        console.error('Failed to fetch root domains:', e)
    }
}

watch([() => props.timeRange, filterType], fetchRoots)
onMounted(fetchRoots)
</script>
