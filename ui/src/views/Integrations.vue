<template>
  <div class="space-y-4">
    <!-- Page Title, Description & Tabs Header row -->
    <div class="page-header items-start sm:items-center">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Integrations</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Monitor status, synced clients, and performance metrics for connected systems
        </p>
      </div>

      <!-- Tab Switcher -->
      <div class="seg-tabs shrink-0" role="tablist">
        <button v-for="tab in tabs" :key="tab.id" @click="activeTab = tab.id"
            role="tab" :aria-selected="activeTab === tab.id"
            class="seg-tab"
            :class="{ 'seg-tab-active': activeTab === tab.id }">
            <component :is="tab.icon" class="w-3.5 h-3.5" />
            <span>{{ tab.name }}</span>
        </button>
      </div>
    </div>

    <!-- Tab View Panel -->
    <div class="transition-all duration-300">
      <component :is="activeTabComponent" />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DecoTab from '@/components/integrations/DecoTab.vue'
import AdguardTab from '@/components/integrations/AdguardTab.vue'
import OpenWrtTab from '@/components/integrations/OpenWrtTab.vue'
import TailscaleTab from '@/components/integrations/TailscaleTab.vue'
import PiholeTab from '@/components/integrations/PiholeTab.vue'

import {
  Wifi,
  ShieldCheck,
  Router,
  Cloud
} from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()
const validTabs = ['deco', 'adguard', 'pihole', 'openwrt', 'tailscale']
const activeTab = ref(validTabs.includes(route.query.tab) ? route.query.tab : 'deco')

watch(activeTab, (tab) => {
  if (route.query.tab !== tab) {
    router.replace({ query: { ...route.query, tab } })
  }
})
watch(() => route.query.tab, (tab) => {
  if (validTabs.includes(tab) && activeTab.value !== tab) {
    activeTab.value = tab
  }
})

const activeTabComponent = computed(() => {
  switch (activeTab.value) {
    case 'deco':
      return DecoTab
    case 'adguard':
      return AdguardTab
    case 'pihole':
      return PiholeTab
    case 'openwrt':
      return OpenWrtTab
    case 'tailscale':
      return TailscaleTab
    default:
      return DecoTab
  }
})

const tabs = [
  { id: 'deco', name: 'TP-Link Deco', icon: Wifi },
  { id: 'adguard', name: 'AdGuard Home', icon: ShieldCheck },
  { id: 'pihole', name: 'Pi-hole v6', icon: ShieldCheck },
  { id: 'openwrt', name: 'OpenWrt Router', icon: Router },
  { id: 'tailscale', name: 'Tailscale VPN', icon: Cloud }
]
</script>

<style scoped>
</style>
