<template>
    <div class="space-y-4 !overflow-visible">
        <!-- Header -->
        <div class="page-header flex-col lg:flex-row lg:items-center relative z-20">
            <div>
                <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">IP Occupancy</h1>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    {{ selectedSubnet ? `Network map for ${selectedSubnet}.0/24` : 'Loading network map...' }}
                </p>
            </div>

            <div class="flex flex-wrap items-center gap-2 w-full lg:w-auto">
                <div class="flex p-1 bg-white dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700/80 rounded-lg items-center gap-1.5 w-full sm:w-auto">
                    <!-- Filter Select (PrimeVue) -->
                    <Select
                        v-model="filterStatus"
                        :options="occupancyStatusOptions"
                        optionLabel="label"
                        optionValue="value"
                        class="flex-1 sm:flex-none sm:w-32 text-xs"
                        :pt="{
                            root: { class: 'h-8 px-2.5 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between text-xs font-medium text-slate-700 dark:text-slate-200 outline-none' }
                        }"
                    />

                    <!-- Subnet Select (PrimeVue) -->
                    <Select
                        v-model="selectedSubnet"
                        :options="subnetSelectOptions"
                        optionLabel="label"
                        optionValue="value"
                        placeholder="Subnet"
                        class="flex-1 sm:flex-none sm:w-40 text-xs font-mono"
                        :pt="{
                            root: { class: 'h-8 px-2.5 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between text-xs font-mono font-medium text-slate-700 dark:text-slate-200 outline-none' }
                        }"
                    />

                    <!-- Refresh Button -->
                    <button aria-label="Refresh occupancy" @click="fetchOccupancy" :disabled="loading"
                        class="h-8 w-8 bg-slate-50 dark:bg-slate-900/60 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-lg border border-slate-200 dark:border-slate-700 transition-colors flex items-center justify-center disabled:opacity-50"
                        v-tooltip="'Refresh Occupancy Data'">
                        <component :is="refreshIcon" class="w-3.5 h-3.5"
                            :class="{ 'animate-spin': loading, 'text-emerald-500': showSuccess }" />
                    </button>
                </div>
            </div>
        </div>

        <!-- Error State -->
        <ErrorBanner :message="fetchError" @retry="fetchOccupancy" />

        <!-- IPAM Conflict Alert Banner -->
        <div v-if="ipam.conflicts.length > 0" role="alert"
            class="px-4 py-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-700 dark:text-red-400 text-xs flex flex-wrap items-center justify-between gap-2">
            <div>
                <strong class="font-semibold">IP Conflict Detected ({{ ipam.conflicts.length }}):</strong>
                <span class="ml-1 font-mono">{{ ipam.conflicts.map(c => c.ip).join(', ') }}</span>
            </div>
            <span class="text-[11px] opacity-80">Multiple MAC addresses seen on the same IP</span>
            <div class="w-full space-y-2 mt-1">
                <div v-for="c in ipam.conflicts" :key="c.ip" class="rounded-md border border-red-500/20 p-2">
                    <div class="flex flex-wrap items-center gap-2">
                        <span class="font-mono font-semibold">{{ c.ip }}</span>
                        <span class="px-1.5 py-0.5 rounded text-[10px] uppercase font-semibold" :class="sevClass[c.severity]">{{ c.severity }}</span>
                        <span class="text-[11px] opacity-80">{{ c.record_count }} records · {{ c.online_count }} online</span>
                    </div>
                    <p class="mt-1 text-[11px]">{{ c.diagnosis }}</p>
                    <div class="mt-2 overflow-x-auto">
                        <table class="w-full text-[11px] text-left">
                            <thead class="opacity-70">
                                <tr><th class="pr-3">Device</th><th class="pr-3">MAC</th><th class="pr-3">Vendor</th><th class="pr-3">IP type</th><th class="pr-3">Status</th><th class="pr-3">Last seen</th><th>Seen by</th></tr>
                            </thead>
                            <tbody>
                                <tr v-for="d in c.devices" :key="d.id">
                                    <td class="pr-3 font-medium">{{ d.name }}</td>
                                    <td class="pr-3 font-mono">{{ d.mac }}<span v-if="d.mac_randomized" class="ml-1 opacity-70" title="Locally-administered bit set: private/randomized MAC">(private)</span></td>
                                    <td class="pr-3">{{ d.vendor || '—' }}</td>
                                    <td class="pr-3">{{ d.ip_type }}</td>
                                    <td class="pr-3">{{ d.status }}</td>
                                    <td class="pr-3" :title="d.last_seen">{{ ago(d.seconds_since_seen) }}</td>
                                    <td>{{ d.sources.map(s => `${s.source} (${s.status}, ${ago(s.last_seen ? Math.max(0, Math.round((Date.now() - new Date(s.last_seen)) / 1000)) : null)})`).join(', ') || '—' }}</td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                    <div class="mt-2 text-[11px]">
                        <strong>What to do:</strong>
                        <ul class="list-disc ml-4 mt-0.5 space-y-0.5"><li v-for="a in c.actions" :key="a">{{ a }}</li></ul>
                    </div>
                </div>
            </div>
        </div>

        <!-- Summary Stats -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <template v-if="loading && devices.length === 0">
                <div v-for="i in 4" :key="'occ-skel-' + i" class="card-stat">
                    <Skeleton width="1.75rem" height="1.75rem" borderRadius="8px" />
                    <div class="mt-2 space-y-1.5">
                        <Skeleton width="3rem" height="1.5rem" />
                        <Skeleton width="4.5rem" height="0.65rem" />
                    </div>
                </div>
            </template>
            <template v-else>
                <div v-for="stat in summaryStats" :key="stat.label" class="card-stat group">
                    <div class="relative z-10 flex items-center justify-between w-full">
                        <div :class="[stat.bgClass, 'p-1.5 rounded-lg']">
                            <component :is="stat.icon" class="h-4 w-4" />
                        </div>
                    </div>
                    <div class="relative z-10 mt-2">
                        <p class="heading-xl">
                            {{ stat.value }}
                        </p>
                        <p class="subtext-caps">
                            {{ stat.label }}
                        </p>
                    </div>
                </div>
            </template>
        </div>

        <!-- IP Grid -->
        <div class="card-base !p-4 sm:!p-6 !rounded-lg !overflow-visible">
            <div v-if="loading && devices.length === 0" class="space-y-4">
                <div v-for="r in 4" :key="'grid-skel-' + r" class="grid grid-cols-8 md:grid-cols-16 gap-2">
                    <Skeleton v-for="c in 16" :key="c" height="2.5rem" borderRadius="8px" />
                </div>
            </div>
            <div v-else class="space-y-6">
                <div v-for="rowIndex in 8" :key="rowIndex">
                    <div class="flex items-center gap-3 mb-3">
                        <span class="text-xs font-medium text-slate-500 dark:text-slate-400">.{{ (rowIndex - 1) * 32 + 1
                            }} - .{{ Math.min(rowIndex * 32, 254) }}</span>
                        <div class="flex-1 h-px bg-slate-200/50 dark:bg-slate-700/30"></div>
                    </div>
                    <div class="grid grid-cols-4 min-[480px]:grid-cols-5 sm:grid-cols-8 md:grid-cols-16 gap-1 sm:gap-2">
                        <template v-for="i in 32" :key="i">
                            <div v-if="((rowIndex - 1) * 32 + i) <= 254" class="relative group min-w-0 hover:z-30 focus-within:z-30">
                                <button v-if="getDevice((rowIndex - 1) * 32 + i)"
                                    type="button"
                                    :aria-label="`${selectedSubnet}.${(rowIndex - 1) * 32 + i} — ${getDevice((rowIndex - 1) * 32 + i).display_name || getDevice((rowIndex - 1) * 32 + i).hostname || 'Active'}`"
                                    :class="['w-full h-10 flex flex-col items-center justify-center text-[10px] font-mono leading-none rounded-lg transition-all gap-0.5 px-0.5 cursor-pointer', getStatusClass((rowIndex - 1) * 32 + i)]"
                                    @click="goToDevice((rowIndex - 1) * 32 + i)">
                                    <span class="opacity-40 text-[10px] font-bold">{{ (rowIndex - 1) * 32 + i }}</span>
                                    <span class="truncate w-full text-center font-bold px-0.5">
                                        {{ getDevice((rowIndex - 1) * 32 + i).display_name || getDevice((rowIndex - 1) *
                                            32 + i).hostname || 'Active' }}
                                    </span>
                                </button>
                                <div v-else :class="['h-10 flex flex-col items-center justify-center text-[10px] font-mono leading-none rounded-lg transition-all gap-0.5 px-0.5 cursor-default', getStatusClass((rowIndex - 1) * 32 + i)]">
                                    <span class="opacity-40 text-[10px] font-bold">{{ (rowIndex - 1) * 32 + i }}</span>
                                </div>
                                <div v-if="getDevice((rowIndex - 1) * 32 + i)"
                                    :class="[
                                        'hover-popover group-focus-within:opacity-100 bottom-full mb-2 w-52 !pointer-events-none',
                                        ((i - 1) % 16) <= 1 ? 'left-0' : ((i - 1) % 16) >= 14 ? 'right-0' : 'left-1/2 -translate-x-1/2'
                                    ]">
                                    <div class="font-bold truncate text-xs">{{ getDevice((rowIndex - 1) * 32 +
                                        i).display_name || getDevice((rowIndex - 1) * 32 + i).ip }}</div>
                                    <div class="text-[10px] font-mono opacity-60 truncate mt-0.5">{{ getDevice((rowIndex -
                                        1) * 32 + i).mac || 'N/A' }}</div>

                                    <div class="mt-2.5 space-y-1.5 border-t border-white/10 dark:border-slate-200/50 pt-2">
                                        <div class="flex justify-between items-center">
                                            <span class="opacity-60">Status</span>
                                            <span
                                                :class="getDevice((rowIndex - 1) * 32 + i).status === 'online' ? 'text-emerald-400 font-bold' : 'text-slate-400 font-bold'">
                                                {{ getDevice((rowIndex - 1) * 32 + i).status }}
                                            </span>
                                        </div>
                                        <div class="flex justify-between items-center">
                                            <span class="opacity-60">Last Seen</span>
                                            <span class="font-semibold">{{ formatRelativeTime(getDevice((rowIndex - 1) * 32 + i).last_seen)
                                            }}</span>
                                        </div>
                                        <div class="flex justify-between items-center">
                                            <span class="opacity-60">Open Ports</span>
                                            <span class="font-mono text-blue-400 font-bold">
                                                {{ parsePortsCount(getDevice((rowIndex - 1) * 32 + i).open_ports) }}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </template>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import api from '@/utils/api'
import { useRouter } from 'vue-router'
import { Network, ChevronDown, Database, Wifi, ZapOff, CheckCircle, RefreshCw, Check } from 'lucide-vue-next'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import ErrorBanner from '@/components/ErrorBanner.vue'
import Sparkline from '@/components/Sparkline.vue'
import { formatRelativeTime } from '@/utils/date'

const devices = ref([])
const router = useRouter()
const selectedSubnet = ref('')
const filterStatus = ref('all')

const occupancyStatusOptions = [
    { value: 'all', label: 'All Status' },
    { value: 'online', label: 'Online' },
    { value: 'offline', label: 'Offline' },
    { value: 'available', label: 'Available' }
]
const subnetSelectOptions = computed(() =>
    availableSubnets.value.map(sub => ({ value: sub, label: `${sub}.0/24` }))
)

const availableSubnets = computed(() => {
    const subnets = new Set()
    devices.value.forEach(d => {
        const parts = d.ip.split('.')
        if (parts.length === 4) {
            subnets.add(`${parts[0]}.${parts[1]}.${parts[2]}`)
        }
    })
    return Array.from(subnets).sort()
})

const getDevice = (suffix) => {
    return devices.value.find(d => {
        const parts = d.ip.split('.')
        return parts.length === 4 && `${parts[0]}.${parts[1]}.${parts[2]}` === selectedSubnet.value && parseInt(parts[3]) === suffix
    })
}

const summaryStats = computed(() => {
    const subnetDevices = devices.value.filter(d => {
        const parts = d.ip.split('.')
        return parts.length === 4 && `${parts[0]}.${parts[1]}.${parts[2]}` === selectedSubnet.value
    })
    const onlineCount = subnetDevices.filter(d => d.status === 'online').length
    const offlineCount = subnetDevices.filter(d => d.status === 'offline').length
    const usedCount = subnetDevices.length
    const freeCount = 254 - usedCount

    return [
        {
            label: 'Total Known',
            value: usedCount,
            icon: Database,
            bgClass: 'bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400'
        },
        {
            label: 'Online',
            value: onlineCount,
            icon: Wifi,
            bgClass: 'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/30 dark:text-emerald-400'
        },
        {
            label: 'Offline',
            value: offlineCount,
            icon: ZapOff,
            bgClass: 'bg-slate-100 text-slate-600 dark:bg-slate-700/60 dark:text-slate-300'
        },
        {
            label: 'Available',
            value: freeCount,
            icon: CheckCircle,
            bgClass: 'bg-violet-100 text-violet-600 dark:bg-violet-900/30 dark:text-violet-400'
        }
    ]
})

const getStatusClass = (suffix) => {
    const d = getDevice(suffix)
    let opacityClass = ''

    // Dimming Logic & Highlighting
    let highlightClass = ''
    if (filterStatus.value === 'online') {
        if (!d || d.status !== 'online') opacityClass = 'opacity-5 grayscale blur-[1px] transition-all duration-500'
    } else if (filterStatus.value === 'offline') {
        if (!d || d.status !== 'offline') opacityClass = 'opacity-5 grayscale blur-[1px] transition-all duration-500'
    } else if (filterStatus.value === 'available') {
        if (d) {
            opacityClass = 'opacity-5 grayscale blur-[1px] transition-all duration-500'
        } else {
            // Highlight available slots
            highlightClass = 'ring-2 ring-blue-500/50 bg-blue-500/10 scale-105 z-10 shadow-md font-bold'
        }
    }

    // Non-used IP: Slate/gray accent
    if (!d) return `bg-slate-500/[0.03] dark:bg-slate-400/[0.05] text-slate-500 dark:text-slate-400 hover:bg-slate-500/[0.08] dark:hover:bg-slate-400/[0.1] border border-slate-200/50 dark:border-slate-700/30 shadow-sm ${opacityClass} ${highlightClass}`

    // Online Device: Emerald accent
    if (d.status === 'online') return `bg-emerald-500/10 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/20 dark:hover:bg-emerald-500/30 border border-emerald-500/20 dark:border-emerald-500/30 ${opacityClass}`

    // Offline Device: Neutral slate accent
    return `bg-slate-200/80 dark:bg-slate-700/60 text-slate-600 dark:text-slate-300 hover:bg-slate-300/80 dark:hover:bg-slate-600/70 border border-slate-300/70 dark:border-slate-600/60 ${opacityClass}`
}

const goToDevice = (suffix) => {
    const d = getDevice(suffix)
    if (d) router.push(`/devices/${d.id}`)
}


const parsePortsCount = (ports) => {
    if (!ports) return 0
    if (Array.isArray(ports)) return ports.length
    try {
        const parsed = JSON.parse(ports)
        return Array.isArray(parsed) ? parsed.length : 0
    } catch (e) {
        return 0
    }
}

const loading = ref(false)
const fetchError = ref('')
const showSuccess = ref(false)
const ipam = ref({ reserved: [], conflicts: [], dhcp_pool: { start: null, end: null } })
const sevClass = { critical: 'bg-red-500/20 text-red-700 dark:text-red-300', low: 'bg-amber-500/20 text-amber-700 dark:text-amber-300', info: 'bg-slate-500/20 text-slate-600 dark:text-slate-300' }
const ago = (s) => s == null ? 'never' : s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)}m ago` : s < 129600 ? `${Math.round(s / 3600)}h ago` : `${Math.round(s / 86400)}d ago`
const refreshIcon = computed(() => showSuccess.value ? CheckCircle : RefreshCw)

const fetchOccupancy = async () => {
    loading.value = true
    fetchError.value = ''
    try {
        const [res, ipamRes] = await Promise.allSettled([
            api.get('/devices/export/json'),
            api.get('/devices/ipam')
        ])
        if (res.status !== 'fulfilled') throw res.reason
        devices.value = res.value.data.items || res.value.data
        if (ipamRes.status === 'fulfilled' && ipamRes.value.data) {
            ipam.value = ipamRes.value.data
        }

        // Show success state
        showSuccess.value = true
        setTimeout(() => {
            showSuccess.value = false
        }, 2000)
    } catch (e) {
        console.error("Failed to fetch devices:", e)
        fetchError.value = 'Failed to load IP occupancy data. Please check backend connectivity.'
    } finally {
        loading.value = false
    }
}

onMounted(async () => {
    await fetchOccupancy()
    if (devices.value.length > 0 && !selectedSubnet.value) {
        const counts = {}
        devices.value.forEach(d => {
            const parts = d.ip.split('.')
            if (parts.length === 4) {
                const sub = `${parts[0]}.${parts[1]}.${parts[2]}`
                counts[sub] = (counts[sub] || 0) + 1
            }
        })
        const subnetKeys = Object.keys(counts)
        if (subnetKeys.length > 0) {
            selectedSubnet.value = subnetKeys.reduce((a, b) => counts[a] > counts[b] ? a : b)
        }
    }
})
</script>
