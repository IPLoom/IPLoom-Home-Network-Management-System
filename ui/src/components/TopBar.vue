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
                        <SearchIcon class="h-3.5 w-3.5 text-slate-400 group-focus-within:text-slate-900 dark:group-focus-within:text-white transition-colors" />
                    </div>
                    <input ref="searchInputRef" v-model="searchStore.searchQuery" type="text" placeholder="Search devices or activity..."
                        class="block w-full pl-8 pr-12 py-1.5 border border-slate-200 dark:border-slate-700/80 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-[13px] placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors dark:text-slate-200"
                        @input="handleInput" @focus="showResults = true"
                        @keydown.down.prevent="moveActive(1)" @keydown.up.prevent="moveActive(-1)"
                        @keydown.enter="submitSearch" @keyup.esc="closeSearch" />

                    <div class="absolute inset-y-0 right-0 pr-2 flex items-center pointer-events-none">
                        <kbd class="hidden sm:inline-flex items-center gap-0.5 px-1.5 py-0.5 font-sans text-[10px] font-medium text-slate-400 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded">
                            <span>{{ isMac ? '⌘' : 'Ctrl ' }}</span>K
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
                                <button v-for="(device, idx) in searchStore.results" :key="device.id"
                                    @click="goToDevice(device)"
                                    :class="idx === activeIdx ? 'bg-slate-100 dark:bg-slate-700/60' : ''"
                                    class="w-full flex items-center gap-3 px-4 py-2.5 hover:bg-slate-100 dark:hover:bg-slate-700/60 transition-colors text-left group/item">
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
                                    <button @click="goToDevices" class="w-full py-2 px-4 text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/10 rounded-lg transition-all flex items-center justify-between">
                                        <span>Show all results</span>
                                        <ArrowRightIcon class="h-3 w-3" />
                                    </button>
                                </div>
                            </div>
                            <div v-else class="p-6 text-center">
                                <p class="text-xs font-medium text-slate-500 dark:text-slate-400">
                                    No devices matching "{{ searchStore.searchQuery }}"
                                </p>
                            </div>
                        </div>
                    </transition>
                </div>

                <!-- Right: Actions -->
                <div class="flex items-center gap-1.5">
                    <!-- System Hub: Unified Status, New Devices & Notifications -->
                    <div class="flex items-center gap-1">
                        <!-- Unified System & Integrations Status Pill + Popover -->
                        <div class="relative">
                            <button
                                type="button"
                                @click="toggleSystemStatus($event)"
                                aria-label="System & Integrations Status"
                                class="flex items-center gap-1.5 px-2.5 h-8 rounded-lg border transition-colors cursor-pointer"
                                :class="ws.connected.value
                                    ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/15'
                                    : 'bg-red-500/10 border-red-500/20 text-red-600 dark:text-red-400 hover:bg-red-500/15'"
                            >
                                <span class="h-1.5 w-1.5 rounded-full" :class="ws.connected.value ? 'bg-emerald-500' : 'bg-red-500'"></span>
                                <span class="text-[11px] font-semibold">{{ ws.connected.value ? 'Live' : 'Offline' }}</span>
                                <span class="hidden sm:inline text-[10px] opacity-60">·</span>
                                <span class="hidden sm:inline text-[11px] font-semibold tabular-nums">{{ activeIntegrationCount }}/{{ integrationList.length }}</span>
                                <ChevronDownIcon class="w-3 h-3 opacity-70" />
                            </button>

                            <Popover ref="systemStatusPopover" :pt="{ content: 'p-0 overflow-hidden border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl bg-white dark:bg-slate-800' }">
                                <div class="w-64">
                                    <!-- Core Services -->
                                    <div class="px-3.5 py-2.5 border-b border-slate-100 dark:border-slate-700/60 space-y-1.5">
                                        <div class="text-[10px] font-bold uppercase tracking-widest text-slate-400">System</div>
                                        <div class="flex items-center justify-between text-xs">
                                            <span class="font-medium text-slate-700 dark:text-slate-200 flex items-center gap-2">
                                                <Activity class="w-3.5 h-3.5 text-slate-400" />
                                                Realtime Feed
                                            </span>
                                            <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded"
                                                :class="ws.connected.value ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/10 text-red-600 dark:text-red-400'">
                                                {{ ws.connected.value ? 'Live' : 'Offline' }}
                                            </span>
                                        </div>
                                        <button
                                            type="button"
                                            @click="systemStatusPopover.hide(); router.push({ path: '/settings', query: { tab: 'general' } })"
                                            class="w-full flex items-center justify-between text-xs py-0.5 hover:text-blue-600 dark:hover:text-blue-400 transition-colors cursor-pointer bg-transparent border-none text-left"
                                        >
                                            <span class="font-medium text-slate-700 dark:text-slate-200 flex items-center gap-2">
                                                <Radar class="w-3.5 h-3.5 text-emerald-500" />
                                                Network Scanner
                                            </span>
                                            <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                                                Active
                                            </span>
                                        </button>
                                    </div>

                                    <!-- Integrations -->
                                    <div class="p-2">
                                        <div class="px-1.5 py-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
                                            Integrations ({{ activeIntegrationCount }}/{{ integrationList.length }})
                                        </div>
                                        <div class="space-y-0.5">
                                            <button
                                                v-for="item in integrationList"
                                                :key="item.key"
                                                type="button"
                                                @click="openIntegrationSettings(item.key)"
                                                class="w-full flex items-center justify-between px-2 py-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-700/60 transition-colors cursor-pointer bg-transparent border-none text-left"
                                            >
                                                <div class="flex items-center gap-2 min-w-0">
                                                    <component
                                                        :is="getIntegrationIcon(item.key)"
                                                        class="w-3.5 h-3.5 shrink-0"
                                                        :class="getIntegrationStatus(item.key) ? getIntegrationColor(item.key) : 'text-slate-400'"
                                                    />
                                                    <span class="text-xs font-medium text-slate-700 dark:text-slate-200 truncate">{{ item.label }}</span>
                                                </div>
                                                <span
                                                    class="text-[10px] font-semibold px-1.5 py-0.5 rounded shrink-0"
                                                    :class="getIntegrationStatus(item.key)
                                                        ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                                                        : 'bg-slate-100 dark:bg-slate-700 text-slate-400'"
                                                >
                                                    {{ getIntegrationStatus(item.key) ? 'Active' : 'Offline' }}
                                                </span>
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            </Popover>
                        </div>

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
                                        <h3 class="text-[10px] font-bold uppercase tracking-widest text-emerald-700 dark:text-emerald-400">Newly Discovered</h3>
                                        <button @click="dismissNewDevices" class="text-[10px] font-bold text-slate-500 hover:text-slate-900 dark:hover:text-white transition-colors">Dismiss</button>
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
                                        <router-link to="/devices" @click="newDevicesPopover.hide()" class="w-full py-2 px-4 text-[10px] font-bold uppercase tracking-widest text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-500/10 rounded-lg transition-all flex items-center justify-between">
                                            <span>Manage all devices</span>
                                            <ArrowRightIcon class="h-3 w-3" />
                                        </router-link>
                                    </div>
                                </div>
                            </Popover>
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
                                        <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-900 dark:text-white">Recent Activity</h3>
                                        <button @click="markAllAsRead" class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline">Mark all read</button>
                                    </div>
                                    <div class="max-h-96 overflow-y-auto custom-scrollbar">
                                        <div v-if="notificationStore.events.length === 0" class="p-10 text-center text-slate-500 text-[10px] font-medium">All caught up!</div>
                                        <button v-for="event in notificationStore.events" :key="event.id" @click="goToEvent(event)" class="notif-item group/notif">
                                            <div v-if="!event.read_at" class="notif-indicator"></div>
                                            <div class="p-2 rounded-lg" :class="getEventColor(event.level)"><component :is="getEventIcon(event)" class="h-4 w-4" /></div>
                                            <div class="flex-1 min-w-0">
                                                <div class="flex items-center justify-between gap-2">
                                                    <span class="text-[10px] font-bold uppercase tracking-tighter text-slate-400">{{ event.task_type?.replace('_', ' ') || 'System' }}</span>
                                                    <span class="text-[10px] text-slate-400">{{ formatRelativeTime(event.created_at) }}</span>
                                                </div>
                                                <p class="text-xs font-medium text-slate-900 dark:text-slate-100 line-clamp-2 mt-0.5 leading-snug">{{ event.message }}</p>
                                            </div>
                                        </button>
                                    </div>
                                    <div class="p-2 border-t border-slate-100 dark:border-slate-700/50">
                                        <router-link to="/logs?tab=connectivity" @click="notificationsPopover.hide()" class="w-full py-2 px-4 text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/10 rounded-lg transition-all flex items-center justify-between">
                                            <span>View all activity</span>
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
                                    <p class="text-xs font-bold uppercase tracking-tight text-slate-900 dark:text-white">{{ authStore.user?.full_name || authStore.user?.username }}</p>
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
    Moon as MoonIcon,
    Cloud as CloudIcon
} from 'lucide-vue-next'
import { getIcon } from '@/utils/icons'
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
const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent)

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
    systemStatusPopover.value?.hide()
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

const getIntegrationIcon = (key) => {
    if (key === 'mqtt') return Share2Icon
    if (key === 'openwrt') return RouterIcon
    if (key === 'deco') return Wifi
    if (key === 'tailscale') return CloudIcon
    return ShieldCheckIcon
}

const getIntegrationStatus = (key) => {
    if (key === 'mqtt') return integrationStore.mqttStatus.reachable
    if (key === 'openwrt') return integrationStore.openwrtStatus.verified
    if (key === 'adguard') return integrationStore.adguardStatus.verified
    if (key === 'deco') return integrationStore.decoStatus.verified
    if (key === 'tailscale') return integrationStore.tailscaleStatus.verified
    return false
}

const getIntegrationColor = (key) => {
    if (key === 'mqtt') return 'text-emerald-500'
    if (key === 'openwrt') return 'text-blue-500'
    if (key === 'adguard') return 'text-emerald-500'
    if (key === 'deco') return 'text-teal-500'
    if (key === 'tailscale') return 'text-sky-500'
    return 'text-slate-400'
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

const systemStatusPopover = ref(null)
const integrationList = [
    { key: 'mqtt', label: 'MQTT' },
    { key: 'openwrt', label: 'OpenWrt' },
    { key: 'adguard', label: 'AdGuard Home' },
    { key: 'deco', label: 'TP-Link Deco' },
    { key: 'tailscale', label: 'Tailscale VPN' },
]

const activeIntegrationCount = computed(() =>
    integrationList.filter(i => getIntegrationStatus(i.key)).length
)

const toggleSystemStatus = (event) => {
    systemStatusPopover.value?.toggle(event)
    newDevicesPopover.value?.hide()
    notificationsPopover.value?.hide()
    userMenuPopover.value?.hide()
    showResults.value = false
}

const openIntegrationSettings = (key) => {
    systemStatusPopover.value?.hide()
    router.push({ path: '/settings', query: { tab: 'integrations', provider: key } })
}

const toggleNotifications = (event) => {
    notificationsPopover.value?.toggle(event)
    systemStatusPopover.value?.hide()
    newDevicesPopover.value?.hide()
    userMenuPopover.value?.hide()
    showResults.value = false
    notificationStore.fetchNotifications(true)
    notificationStore.fetchUnreadCount()
}

const toggleUserMenu = (event) => {
    userMenuPopover.value?.toggle(event)
    systemStatusPopover.value?.hide()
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
    activeIdx.value = -1
}

const activeIdx = ref(-1)
const moveActive = (dir) => {
    const n = searchStore.results.length
    if (!n) return
    showResults.value = true
    activeIdx.value = (activeIdx.value + dir + n) % n
}
const submitSearch = () => {
    const d = searchStore.results[activeIdx.value]
    if (d) goToDevice(d)
    else goToDevices()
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
</script>

