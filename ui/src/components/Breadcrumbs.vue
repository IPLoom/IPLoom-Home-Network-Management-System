<template>
  <nav v-if="crumbs.length > 0" aria-label="Breadcrumb" class="mb-3 flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
    <router-link to="/" aria-label="Dashboard"
      class="inline-flex items-center hover:text-slate-900 dark:hover:text-white transition-colors">
      <Home class="w-3.5 h-3.5" />
    </router-link>
    <template v-for="(crumb, idx) in crumbs" :key="idx">
      <ChevronRight class="w-3.5 h-3.5 text-slate-300 dark:text-slate-600 shrink-0" />
      <router-link v-if="crumb.to && idx < crumbs.length - 1" :to="crumb.to"
        class="hover:text-slate-900 dark:hover:text-white transition-colors font-medium">
        {{ crumb.label }}
      </router-link>
      <span v-else class="font-semibold text-slate-800 dark:text-slate-200 truncate max-w-[260px]" aria-current="page">
        {{ crumb.label }}
      </span>
    </template>
  </nav>
</template>

<script setup>
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Home, ChevronRight } from 'lucide-vue-next'
import { useBreadcrumbs } from '@/composables/useBreadcrumbs'

const route = useRoute()
const { dynamicLabel, clearBreadcrumbLabel } = useBreadcrumbs()

watch(() => route.fullPath, () => {
  clearBreadcrumbLabel()
})

const crumbs = computed(() => {
  if (route.path === '/') return []
  const metaCrumbs = route.meta?.breadcrumbs || []
  const list = metaCrumbs.map(c => ({ ...c }))
  if (dynamicLabel.value && list.length > 0) {
    list[list.length - 1] = { ...list[list.length - 1], label: dynamicLabel.value }
  }
  return list
})
</script>
