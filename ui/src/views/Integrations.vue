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

      <!-- Tab Switcher & Docs Link -->
      <div class="flex flex-wrap items-center gap-2 shrink-0">
        <div class="seg-tabs" role="tablist">
          <button v-for="tab in tabs" :key="tab.id" @click="activeTab = tab.id"
              role="tab" :aria-selected="activeTab === tab.id"
              class="seg-tab"
              :class="{ 'seg-tab-active': activeTab === tab.id }">
              <component :is="tab.icon" class="w-3.5 h-3.5" />
              <span>{{ tab.name }}</span>
          </button>
        </div>

        <a
          :href="activeDocUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors"
          :title="`Open ${activeTabName} documentation`"
        >
          <BookOpen class="w-3.5 h-3.5" />
          <span>Docs</span>
          <ExternalLink class="w-3 h-3 opacity-60" />
        </a>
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

import {
  Wifi,
  ShieldCheck,
  Router,
  Cloud,
  BookOpen,
  ExternalLink
} from 'lucide-vue-next'
import { getIntegrationDocUrl } from '@/config/integrationDocs'

const route = useRoute()
const router = useRouter()
const validTabs = ['deco', 'adguard', 'openwrt', 'tailscale']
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
  { id: 'openwrt', name: 'OpenWrt Router', icon: Router },
  { id: 'tailscale', name: 'Tailscale VPN', icon: Cloud }
]

const activeDocUrl = computed(() => getIntegrationDocUrl(activeTab.value))
const activeTabName = computed(() => tabs.find(t => t.id === activeTab.value)?.name || 'Integration')
</script>

<style scoped>
</style>
