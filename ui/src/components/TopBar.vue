<template>
    <header class="sticky top-0 z-30 w-full bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
        <div class="px-3 sm:px-5">
            <div class="flex min-h-12 flex-wrap md:flex-nowrap items-center justify-between gap-2 md:gap-3 py-1.5 md:py-0">
                <!-- Left: Branding -->
                <div class="flex items-center gap-3">
                    <div class="flex items-center md:hidden">
                        <button @click="$emit('toggle-mobile-menu')" aria-label="Toggle navigation menu"
                            class="p-1.5 -ml-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 transition-colors">
                            <MenuIcon class="h-5 w-5" />
                        </button>
                    </div>
                    <AppLogo />
                </div>

                <!-- Center: Search Bar -->
                <div class="flex-1 md:max-w-md relative group order-last md:order-none basis-full md:basis-auto"
                    v-click-outside="closeResults">
                    <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                        <SearchIcon class="h-3.5 w-3.5 text-slate-400 group-focus-within:text-blue-500 transition-colors" />
                    </div>
                    <input ref="searchInputRef" v-model="searchStore.searchQuery" type="text" placeholder="Search devices or activity..."
                        class="block w-full pl-8 pr-12 py-1.5 border border-slate-200 dark:border-slate-700/80 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-[13px] placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors dark:text-slate-200"
                        @input="handleInput" @focus="showResults = true"
                        @keyup.enter="goToDevices" @keyup.esc="closeSearch" />

                    <div class="absolute inset-y-0 right-0 pr-2 flex items-center pointer-events-none">
                        <kbd class="hidden sm:inline-flex items-center gap-0.5 px-1.5 py-0.5 font-sans text-[10px] font-medium text-slate-400 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded">
                            <span>⌘</span>K
                        </kbd>
                    </div>

                    <div v-if="searchStore.searchQuery" class="absolute inset-y-0 right-2 sm:right-10 pr-1.5 flex items-center">
                        <button @click="clearSearch" aria-label="Clear search" class="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-0.5">
                            <XIcon class="h-3.5 w-3.5" />
                        </button>
                    </div>

                    <!-- Search Results Dropdown (Absolute Container for Input width alignment) -->
                    <transition enter-active-class="transition duration-200 ease-out"
                        enter-from-class="transform scale-95 opacity-0" enter-to-class="transform scale-100 opacity-100"
                        leave-active-class="transition duration-150 ease-in"
                        leave-from-class="transform scale-100 opacity-100"
                        leave-to-class="transform scale-95 opacity-0">
                        <div v-if="showResults && (searchStore.results.length > 0 || searchStore.isLoading || (searchStore.searchQuery.length >= 2 && !searchStore.isLoading))"
                            class="absolute mt-2 w-full bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl overflow-hidden z-50">
                            <div v-if="searchStore.isLoading" class="p-6 flex items-center justify-center">
                                <Loader2Icon class="h-5 w-5 text-blue-500 animate-spin" />
                            </div>
                            <div v-else-if="searchStore.results.length > 0" class="py-2">
                                <button v-for="device in searchStore.results" :key="device.id"
                                    @click="goToDevice(device)"
                                    class="w-full flex items-center gap-3 px-4 py-2.5 hover:bg-blue-50 dark:hover:bg-blue-900/20 transition-colors text-left group/item">
                                    <div class="relative">
                                        <div class="p-2 bg-slate-100 dark:bg-slate-700 rounded-lg group-hover/item:bg-blue-100 dark:group-hover/item:bg-blue-900/40 transition-colors">
                                            <component :is="getIcon(device.icon || 'help-circle')" class="h-4 w-4 text-slate-600 dark:text-slate-400 group-hover/item:text-blue-600 dark:group-hover/item:text-blue-400" />
                                        </div>
                                        <span class="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-white dark:border-slate-800" :class="device.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"></span>
                                    </div>
                                    <div class="min-w-0 flex-1">
                                        <div class="text-xs font-bold text-slate-900 dark:text-white truncate">{{ device.display_name || 'Unnamed Device' }}</div>
                                        <div class="text-[10px] text-slate-500 font-mono tracking-tight">{{ device.ip }}</div>
                                    </div>
                                </button>
                                <div class="px-2 pt-2 mt-1 border-t border-slate-100 dark:border-slate-700/50">
                                    <button @click="goToDevices" class="w-full py-2 px-4 text-[10px] font-black uppercase tracking-widest text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/10 rounded-lg transition-all flex items-center justify-between">
                                        <span>Show all results</span>
                                        <ArrowRightIcon class="h-3 w-3" />
                                    </button>
                                </div>
                            </div>
                        </div>
                    </transition>
                </div>

                <!-- Right: Actions -->
                <div class="flex items-center gap-1.5">
                    <!-- Integrations Status -->
                    <div class="hidden lg:flex items-center gap-0.5 pr-1.5 border-r border-slate-200 dark:border-slate-800">
                        <div v-for="integration in ['mqtt', 'openwrt', 'adguard', 'deco']" :key="integration"
                            @click="router.push({ path: '/settings', query: { tab: 'integrations', provider: integration } })"
                            class="group relative flex items-center h-8 w-8 justify-center cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors">
                            <component :is="integration === 'mqtt' ? Share2Icon : (integration === 'openwrt' ? RouterIcon : (integration === 'deco' ? Wifi : ShieldCheckIcon))"
                                class="h-4 w-4 transition-colors"
                                :class="getIntegrationStatus(integration) ? getIntegrationColor(integration) : 'text-slate-400'" />
                            <div v-if="getIntegrationStatus(integration)"
                                class="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full border border-white dark:border-slate-900"
                                :class="getIntegrationPulse(integration)"></div>

                            <!-- Tooltip -->
                            <div class="hover-popover -bottom-12 left-1/2 -translate-x-1/2 flex flex-col gap-0.5 whitespace-nowrap">
                                <div class="flex items-center gap-1.5">
                                    <div class="w-1.5 h-1.5 rounded-full" :class="getIntegrationStatus(integration) ? 'bg-emerald-500' : 'bg-red-500'"></div>
                                    <span class="font-semibold">{{ integration.toUpperCase() }} {{ getIntegrationStatus(integration) ? 'Active' : 'Offline' }}</span>
                                </div>
                                <span class="text-slate-400">Manage in Settings</span>
                            </div>
                        </div>
                    </div>

                    <!-- System Hub: Live & Notifications -->
                    <div class="flex items-center gap-1">
                        <!-- New Devices Alert (PrimeVue Popover) -->
                        <div v-if="hasNewDevices" class="relative">
                            <button @click="toggleNewDevices($event)"
                                class="hidden sm:flex items-center gap-1.5 px-2.5 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 cursor-pointer hover:bg-emerald-500/20 transition-colors group relative">
                                <Radar class="w-3.5 h-3.5" />
                                <span class="text-[11px] font-semibold">{{ deviceStore.stats.new_24h }} New</span>
                            </button>

                            <!-- PrimeVue Popover for Newly Discovered Devices -->
                            <Popover ref="newDevicesPopover" :pt="{ content: 'p-0 overflow-hidden border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl bg-white dark:bg-slate-800' }">
                                <div class="w-72">
                                    <div class="px-4 py-3 border-b border-slate-100 dark:border-slate-700/50 flex items-center justify-between bg-emerald-50/50 dark:bg-emerald-900/10">
                                        <h3 class="text-[10px] font-black uppercase tracking-widest text-emerald-700 dark:text-emerald-400">Newly Discovered</h3>
                                        <button @click="dismissNewDevices" class="text-[9px] font-bold text-slate-500 hover:text-slate-900 dark:hover:text-white transition-colors">Dismiss</button>
                                    </div>
                                    <div class="max-h-80 overflow-y-auto custom-scrollbar">
                                        <div v-if="deviceStore.newDevices.length === 0" class="p-8 text-center text-slate-500 text-[10px] font-medium">Loading devices...</div>
                                        <button v-for="device in deviceStore.newDevices" :key="device.id" @click="goToDevice(device)" 
                                            class="w-full flex items-center gap-3 px-4 py-3 hover:bg-emerald-50 dark:hover:bg-emerald-500/5 transition-colors text-left border-b border-slate-50 dark:border-slate-700/30 last:border-0 group/new">
                                            <div class="p-2 bg-slate-100 dark:bg-slate-700 rounded-lg group-hover/new:bg-emerald-100 dark:group-hover/new:bg-emerald-900/30 transition-colors">
                                                <component :is="getIcon(device.icon || 'help-circle')" class="h-4 w-4 text-slate-600 dark:text-emerald-500" />
                                            </div>
                                            <div class="flex-1 min-w-0">
                                                <div class="text-xs font-bold text-slate-900 dark:text-white truncate">{{ device.display_name || device.name }}</div>
                                                <div class="text-[10px] text-slate-500 font-mono">{{ device.ip }}</div>
                                            </div>
                                            <ChevronRightIcon class="h-3 w-3 text-slate-300 group-hover/new:text-emerald-500 transition-colors" />
                                        </button>
                                    </div>
                                    <div class="p-2 border-t border-slate-100 dark:border-slate-700/50">
                                        <router-link to="/devices" @click="newDevicesPopover.hide()" class="w-full py-2 px-4 text-[10px] font-black uppercase tracking-widest text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-500/10 rounded-lg transition-all flex items-center justify-between">
                                            <span>Manage all devices</span>
                                            <ArrowRightIcon class="h-3 w-3" />
                                        </router-link>
                                    </div>
                                </div>
                            </Popover>
                        </div>

                        <!-- Zap Connection Status -->
                        <div class="hidden sm:flex items-center gap-1.5 px-2.5 h-8 rounded-lg border transition-colors"
                            :class="ws.connected.value ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/10 border-red-500/20 text-red-600 dark:text-red-400'">
                            <span class="h-1.5 w-1.5 rounded-full" :class="ws.connected.value ? 'bg-emerald-500' : 'bg-red-500'"></span>
                            <span class="text-[11px] font-semibold">{{ ws.connected.value ? 'Live' : 'Offline' }}</span>
                        </div>

                        <!-- Notifications Bell (PrimeVue Popover) -->
                        <div class="relative">
                            <button @click="toggleNotifications($event)" aria-label="Notifications"
                                class="h-8 w-8 flex items-center justify-center text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors relative">
                                <BellIcon class="h-4 w-4" />
                                <span v-if="notificationStore.unreadCount > 0" class="absolute top-1.5 right-1.5 flex h-2 w-2">
                                    <span class="relative inline-flex rounded-full h-2 w-2 bg-blue-500 border border-white dark:border-slate-900"></span>
                                </span>
                            </button>

                            <!-- PrimeVue Popover for Notifications -->
                            <Popover ref="notificationsPopover" :pt="{ content: 'p-0 overflow-hidden border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl bg-white dark:bg-slate-800' }">
                                <div class="w-80">
                                    <div class="px-4 py-3 border-b border-slate-100 dark:border-slate-700/50 flex items-center justify-between bg-slate-50/50 dark:bg-slate-800/30">
                                        <h3 class="text-xs font-black uppercase tracking-widest text-slate-900 dark:text-white">Recent Activity</h3>
                                        <button @click="markAllAsRead" class="text-[10px] font-bold text-blue-600 dark:text-blue-400 hover:underline">Clear all</button>
                                    </div>
                                    <div class="max-h-96 overflow-y-auto custom-scrollbar">
                                        <div v-if="notificationStore.events.length === 0" class="p-10 text-center text-slate-500 text-[10px] font-medium">All caught up!</div>
                                        <button v-for="event in notificationStore.events" :key="event.id" @click="goToEvent(event)" class="notif-item group/notif">
                                            <div v-if="!event.read_at" class="notif-indicator"></div>
                                            <div class="p-2 rounded-lg" :class="getEventColor(event.level)"><component :is="getEventIcon(event)" class="h-4 w-4" /></div>
                                            <div class="flex-1 min-w-0">
                                                <div class="flex items-center justify-between gap-2">
                                                    <span class="text-[10px] font-black uppercase tracking-tighter text-slate-400">{{ event.task_type?.replace('_', ' ') || 'System' }}</span>
                                                    <span class="text-[9px] text-slate-400">{{ formatRelativeTime(event.created_at) }}</span>
                                                </div>
                                                <p class="text-xs font-medium text-slate-900 dark:text-slate-100 line-clamp-2 mt-0.5 leading-snug">{{ event.message }}</p>
                                            </div>
                                        </button>
                                    </div>
                                    <div class="p-2 border-t border-slate-100 dark:border-slate-700/50">
                                        <router-link to="/events" @click="notificationsPopover.hide()" class="w-full py-2 px-4 text-[10px] font-black uppercase tracking-widest text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/10 rounded-lg transition-all flex items-center justify-between">
                                            <span>View all events</span>
                                            <ArrowRightIcon class="h-3 w-3" />
                                        </router-link>
                                    </div>
                                </div>
                            </Popover>
                        </div>
                    </div>

                    <!-- Theme Switcher -->
                    <button @click="toggleTheme" aria-label="Toggle theme"
                        class="h-8 w-8 flex items-center justify-center text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
                        v-tooltip="'Toggle Theme'">
                        <component :is="isDark ? SunIcon : MoonIcon" class="h-4 w-4" />
                    </button>

                    <!-- User Profile -->
                    <div class="relative">
                        <button @click="toggleUserMenu($event)" class="flex items-center gap-2 h-8 pl-1 pr-2 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors relative group">
                            <div class="w-6 h-6 rounded bg-slate-900 dark:bg-white flex items-center justify-center text-white dark:text-slate-900 text-[11px] font-semibold">
                                {{ authStore.user?.username?.charAt(0).toUpperCase() || 'U' }}
                            </div>
                            <span class="hidden sm:block text-xs font-medium text-slate-700 dark:text-slate-300">{{ authStore.user?.username || 'User' }}</span>
                            <ChevronDownIcon class="h-3 w-3 text-slate-400 transition-transform duration-200" :class="userMenuOpen ? 'rotate-180 text-blue-500' : ''" />
                        </button>
                        
                        <!-- PrimeVue Popover for User Profile Options -->
                        <Popover ref="userMenuPopover" @show="userMenuOpen = true" @hide="userMenuOpen = false" :pt="{ content: 'p-0 overflow-hidden border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl bg-white dark:bg-slate-800' }">
                            <div class="w-56">
                                <div class="px-4 py-4 bg-slate-50 dark:bg-slate-800/30 border-b border-slate-100 dark:border-slate-700/50">
                                    <p class="text-xs font-black uppercase tracking-tight text-slate-900 dark:text-white">{{ authStore.user?.full_name || authStore.user?.username }}</p>
                                    <p class="text-[10px] text-slate-500 truncate mt-0.5">System Administrator</p>
                                </div>
                                <div class="p-1.5 flex flex-col">
                                    <router-link to="/settings" @click="userMenuPopover.hide()" class="user-menu-item rounded-lg">
                                        <UserIcon class="h-4 w-4" />
                                        <span>Profile Settings</span>
                                    </router-link>
                                    <button @click="handleLogout" class="user-menu-item rounded-lg text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/10 w-full text-left mt-1">
                                        <LogOutIcon class="h-4 w-4" />
                                        <span>Sign Out</span>
                                    </button>
                                </div>
                            </div>
                        </Popover>
                    </div>
                </div>
            </div>
        </div>
    </header>
</template>

<script setup>
import {
    Search as SearchIcon,
    X as XIcon,
    Bell as BellIcon,
    Menu as MenuIcon,
    Loader2 as Loader2Icon,
    ArrowRight as ArrowRightIcon,
    HelpCircle,
    Smartphone,
    Tablet,
    Laptop,
    Monitor,
    Server,
    Network,
    Wifi,
    WifiOff,
    User as UserIcon,
    LogOut as LogOutIcon,
    ChevronDown as ChevronDownIcon,
    Tv,
    Printer,
    Activity,
    CheckCircle,
    AlertTriangle,
    ShieldAlert,
    ScanSearch,
    Zap,
    Share2 as Share2Icon,
    Router as RouterIcon,
    ShieldCheck as ShieldCheckIcon,
    ChevronRight as ChevronRightIcon,
    Radar,
    Sun as SunIcon,
    Moon as MoonIcon
} from 'lucide-vue-next'
import { useNotifications } from '@/composables/useNotifications'
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import AppLogo from './AppLogo.vue'
import Popover from 'primevue/popover'
import { useSearchStore } from '@/stores/search'
import { useNotificationStore } from '@/stores/notifications'
import { useIntegrationStore } from '@/stores/integrations'
import { useAuthStore } from '@/stores/authStore'
import { useDeviceStore } from '@/stores/devices'
import { useRouter } from 'vue-router'
import { formatRelativeTime } from '@/utils/date'
import { useWebSockets } from '@/composables/useWebSockets'
import { useTheme } from '@/composables/useTheme'

defineEmits(['toggle-mobile-menu'])

const searchStore = useSearchStore()
const notificationStore = useNotificationStore()
const integrationStore = useIntegrationStore()
const authStore = useAuthStore()
const deviceStore = useDeviceStore()
const router = useRouter()
const ws = useWebSockets()
const { isDark, toggleTheme } = useTheme()

const showResults = ref(false)
const searchInputRef = ref(null)

const handleGlobalKeydown = (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        searchInputRef.value?.focus()
        showResults.value = true
    }
}

const closeSearch = () => {
    showResults.value = false
    searchInputRef.value?.blur()
}

// Popover component references
const newDevicesPopover = ref(null)
const notificationsPopover = ref(null)
const userMenuPopover = ref(null)
const userMenuOpen = ref(false)

// Last seen timestamp for "New" badge dismissal
const lastDismissed = ref(localStorage.getItem('new_devices_last_dismissed') || '0')

const hasNewDevices = computed(() => {
    if (deviceStore.stats.new_24h <= 0) return false
    return lastDismissed.value !== 'all_seen'
})

const toggleNewDevices = (event) => {
    newDevicesPopover.value.toggle(event)
    notificationsPopover.value.hide()
    userMenuPopover.value.hide()
    showResults.value = false
    deviceStore.fetchNewDevices()
}

const dismissNewDevices = () => {
    newDevicesPopover.value.hide()
    lastDismissed.value = 'all_seen'
    localStorage.setItem('new_devices_last_dismissed', 'all_seen')
}

watch(ws.lastNotification, (notif) => {
    if (notif && notif.event_type === 'new_device') {
        deviceStore.fetchStats()
        lastDismissed.value = 'new_event'
        localStorage.removeItem('new_devices_last_dismissed')
    }
})

onMounted(() => {
    notificationStore.fetchNotifications(true)
    notificationStore.fetchUnreadCount()
    integrationStore.fetchStatuses()
    deviceStore.fetchStats()
    window.addEventListener('keydown', handleGlobalKeydown)
})

onUnmounted(() => {
    window.removeEventListener('keydown', handleGlobalKeydown)
})

const getIntegrationStatus = (key) => {
    if (key === 'mqtt') return integrationStore.mqttStatus.reachable
    if (key === 'openwrt') return integrationStore.openwrtStatus.verified
    if (key === 'adguard') return integrationStore.adguardStatus.verified
    if (key === 'deco') return integrationStore.decoStatus.verified
    return false
}

const getIntegrationColor = (key) => {
    if (key === 'mqtt') return 'text-emerald-500'
    if (key === 'openwrt') return 'text-blue-500'
    if (key === 'adguard') return 'text-indigo-500'
    if (key === 'deco') return 'text-teal-500'
    return 'text-slate-400'
}

const getIntegrationPulse = (key) => {
    const base = 'absolute top-1.5 right-1.5 h-2 w-2 rounded-full border-2 border-white dark:border-slate-800 shadow-sm'
    if (key === 'mqtt') return `${base} bg-emerald-500 animate-pulse`
    if (key === 'openwrt') return `${base} bg-blue-500`
    if (key === 'adguard') return `${base} bg-indigo-500`
    if (key === 'deco') return `${base} bg-teal-500`
    return base
}

const getEventIcon = (event) => {
    if (event.level === 'ERROR' || event.event_type === 'failed') return AlertTriangle
    if (event.level === 'WARNING') return AlertTriangle
    if (event.task_type === 'audit') return ScanSearch
    if (event.event_type === 'completed') return CheckCircle
    if (event.event_type === 'security_alert') return ShieldAlert
    if (event.type === 'device') return event.event_type === 'status_changed' && event.message.includes('online') ? Wifi : WifiOff
    return Activity
}

const getEventColor = (level) => {
    if (level === 'ERROR') return 'bg-red-500/10 text-red-500'
    if (level === 'WARNING') return 'bg-amber-500/10 text-amber-500'
    return 'bg-blue-500/10 text-blue-500'
}

const toggleNotifications = (event) => {
    notificationsPopover.value?.toggle(event)
    newDevicesPopover.value?.hide()
    userMenuPopover.value?.hide()
    showResults.value = false
    notificationStore.fetchNotifications(true)
    notificationStore.fetchUnreadCount()
}

const toggleUserMenu = (event) => {
    userMenuPopover.value?.toggle(event)
    newDevicesPopover.value?.hide()
    notificationsPopover.value?.hide()
    showResults.value = false
}

const handleLogout = () => {
    userMenuPopover.value?.hide()
    authStore.logout()
    router.push('/login')
}

const markAllAsRead = async () => {
    await notificationStore.markAllAsRead()
    const { notifySuccess } = useNotifications()
    notifySuccess('All notifications marked as read')
}

const goToEvent = async (event) => {
    notificationsPopover.value.hide()
    if (!event.read_at) {
        try {
            await notificationStore.markAsRead([event.id])
        } catch (error) {
            console.error('Failed to mark notification as read:', error)
        }
    }
    const deviceId = event.type === 'device' ? (event.target || event.details?.id) : null
    if (deviceId && deviceId.length > 10) {
        router.push({ name: 'DeviceDetails', params: { id: deviceId } })
    } else if (event.task_type === 'scan') {
        router.push('/logs')
    } else if (event.task_type === 'adguard_sync' || event.task_type === 'openwrt_sync') {
        router.push('/analytics')
    }
}

const handleInput = (event) => {
    const val = event.target.value
    searchStore.setSearchQuery(val)
    showResults.value = true
}

const closeResults = () => {
    showResults.value = false
}

const clearSearch = () => {
    searchStore.searchQuery = ''
    searchStore.results = []
}

const goToDevice = (device) => {
    showResults.value = false
    newDevicesPopover.value?.hide()
    router.push({ name: 'DeviceDetails', params: { id: device.id } })
}

const goToDevices = () => {
    showResults.value = false
    router.push('/devices')
}

const getIcon = (name) => {
    const iconMap = {
        'smartphone': Smartphone,
        'tablet': Tablet,
        'laptop': Laptop,
        'monitor': Monitor,
        'server': Server,
        'router': RouterIcon,
        'network': Network,
        'tv': Tv,
        'printer': Printer,
        'help-circle': HelpCircle
    }
    const key = name.toLowerCase().replace('device-', '')
    return iconMap[key] || HelpCircle
}
</script>

