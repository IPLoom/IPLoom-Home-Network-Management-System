<template>
  <div class="flex flex-col h-screen max-h-screen w-full bg-slate-50 dark:bg-slate-900/95 text-slate-800 dark:text-slate-100 overflow-hidden">
    <!-- Full Width Top Bar -->
    <TopBar @toggle-mobile-menu="mobileMenuOpen = !mobileMenuOpen" />

    <div class="flex flex-1 min-h-0 min-w-0 overflow-hidden">
      <!-- Desktop Sidebar -->
      <aside :class="[
        'hidden md:flex flex-col bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 transition-all duration-200 z-20',
        sidebarCollapsed ? 'w-14' : 'w-52'
      ]">
        <!-- Navigation -->
        <nav class="flex-1 overflow-y-auto py-2.5 px-2 custom-scrollbar">
          <ul class="space-y-0.5">
            <li v-for="item in navItems" :key="item.name">
              <router-link :to="item.path" class="nav-item group flex items-center" :class="[
                $route.path === item.path || ($route.path.startsWith(item.path) && item.path !== '/')
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100',
                sidebarCollapsed ? 'justify-center !px-0 w-9 h-9 mx-auto' : 'justify-between'
              ]" v-tooltip:right="sidebarCollapsed ? item.name : null">
                <div class="flex items-center">
                  <div class="relative">
                    <component :is="item.icon" class="h-[18px] w-[18px] flex-shrink-0" :class="sidebarCollapsed ? '' : 'mr-2.5'" />
                    <!-- Optional Badge dot on icon for collapsed state -->
                    <span v-if="sidebarCollapsed && item.badge"
                      class="absolute -top-1 -right-1 h-2 w-2 bg-emerald-500 rounded-full border border-white dark:border-slate-900"></span>
                  </div>
                  <span v-if="!sidebarCollapsed" class="text-[13px]">{{ item.name }}</span>
                </div>
                <Badge v-if="!sidebarCollapsed && item.badge" :value="item.badge" severity="success" class="scale-75 origin-right" />
              </router-link>
            </li>
          </ul>
        </nav>

        <!-- Settings, Version & Toggle -->
        <div class="p-2 border-t border-slate-200 dark:border-slate-800 space-y-1">
          <router-link to="/settings" class="nav-item group flex items-center" :class="[
            $route.path.startsWith('/settings')
              ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold shadow-sm'
              : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100',
            sidebarCollapsed ? 'justify-center !px-0 w-9 h-9 mx-auto' : 'justify-start'
          ]" v-tooltip:right="sidebarCollapsed ? 'Settings' : null">
            <Settings class="h-[18px] w-[18px] flex-shrink-0" :class="sidebarCollapsed ? '' : 'mr-2.5'" />
            <span v-if="!sidebarCollapsed" class="text-[13px]">Settings</span>
          </router-link>
          <button @click="sidebarCollapsed = !sidebarCollapsed"
            :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
            class="w-full flex items-center p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 transition-colors"
            :class="sidebarCollapsed ? 'justify-center' : 'px-2.5 gap-2.5'"
            v-tooltip:right="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'">
            <component :is="sidebarCollapsed ? ChevronRight : ChevronLeft" class="h-4 w-4 flex-shrink-0" />
            <span v-if="!sidebarCollapsed" class="text-xs font-medium">Collapse</span>
          </button>
          <div v-if="!sidebarCollapsed"
            class="text-[10px] font-medium tracking-wider text-slate-400 dark:text-slate-500 text-center py-0.5">
            {{ version }}
          </div>
        </div>
      </aside>

      <!-- Mobile Menu (PrimeVue Drawer) -->
      <Drawer v-model:visible="mobileMenuOpen" position="left" class="w-72 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
        <template #header>
          <AppLogo class="scale-95 origin-left" />
        </template>
        <div class="flex flex-col h-full justify-between py-4">
          <nav class="flex-1 overflow-y-auto px-2">
            <ul class="space-y-1">
              <li v-for="item in navItems" :key="item.name">
                <router-link :to="item.path" @click="mobileMenuOpen = false" class="nav-item flex items-center justify-between !px-4 !py-3" :class="[
                  $route.path === item.path || ($route.path.startsWith(item.path) && item.path !== '/')
                    ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
                ]">
                  <div class="flex items-center">
                    <component :is="item.icon" class="h-5 w-5 mr-3 flex-shrink-0" />
                    <span class="text-sm font-medium tracking-wide">{{ item.name }}</span>
                  </div>
                  <Badge v-if="item.badge" :value="item.badge" severity="success" class="scale-90" />
                </router-link>
              </li>
            </ul>
          </nav>
          <div class="px-2 pt-2 border-t border-slate-100 dark:border-slate-700/50 space-y-2">
            <router-link to="/settings" @click="mobileMenuOpen = false" class="nav-item flex items-center !px-4 !py-3" :class="[
              $route.path.startsWith('/settings')
                ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
            ]">
              <Settings class="h-5 w-5 mr-3 flex-shrink-0" />
              <span class="text-sm font-medium tracking-wide">Settings</span>
            </router-link>
            <div class="pb-2 text-[10px] uppercase font-bold tracking-widest text-slate-400 text-center">
              {{ version }}
            </div>
          </div>
        </div>
      </Drawer>

      <!-- Main Content Area -->
      <main class="flex-1 min-w-0 min-h-0 overflow-y-auto overflow-x-hidden bg-slate-50 dark:bg-slate-950/60">
        <div class="max-w-full min-w-0 mx-auto px-4 sm:px-6 py-4">
          <Breadcrumbs />
          <router-view />
        </div>
      </main>
    </div>

    <!-- Global Notifications -->
    <NotificationToast />
  </div>
</template>

<script setup>
import { ref, onMounted, watch, computed } from 'vue'
import AppLogo from './AppLogo.vue'
import TopBar from './TopBar.vue'
import Breadcrumbs from './Breadcrumbs.vue'
import NotificationToast from './NotificationToast.vue'
import { useWebSockets } from '@/composables/useWebSockets'
import Drawer from 'primevue/drawer'
import Badge from 'primevue/badge'

const { connect } = useWebSockets()

onMounted(() => {
  connect()
})

import {
  Home,
  Monitor,
  Grid3x3,
  Settings,
  ChevronLeft,
  ChevronRight,
  BarChart3,
  Terminal,
  ScrollText,
  Share2,
  Blocks,
  ShieldAlert,
  Wifi
} from 'lucide-vue-next'

const sidebarCollapsed = ref(localStorage.getItem('sidebarCollapsed') !== 'false')
watch(sidebarCollapsed, (val) => {
  localStorage.setItem('sidebarCollapsed', String(val))
})
const mobileMenuOpen = ref(false)
const version = import.meta.env.VITE_APP_VERSION || 'v1.1.0'

import { useDeviceStore } from '@/stores/devices'
const deviceStore = useDeviceStore()

const navItems = computed(() => [
  { name: 'Dashboard', path: '/', icon: Home },
  { name: 'Devices', path: '/devices', icon: Monitor, badge: deviceStore.stats.new_24h > 0 ? deviceStore.stats.new_24h : null },
  { name: 'Topology', path: '/topology', icon: Share2 },
  { name: 'Wi-Fi Map', path: '/wifi-map', icon: Wifi },
  { name: 'Integrations', path: '/integrations', icon: Blocks },
  { name: 'Analytics', path: '/analytics', icon: BarChart3 },
  { name: 'Security', path: '/security', icon: ShieldAlert },
  { name: 'IP Occupancy', path: '/occupancy', icon: Grid3x3 },
  { name: 'Logs & Activity', path: '/logs', icon: ScrollText },
  { name: 'SSH', path: '/ssh', icon: Terminal },
])
</script>

