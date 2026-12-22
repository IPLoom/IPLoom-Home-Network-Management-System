<template>
  <Card
    v-if="statusData"
    :pt="{
      root: 'dashboard-card-lg overflow-hidden',
      body: 'p-3.5',
      content: 'p-0'
    }"
  >
    <template #content>
      <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div class="flex items-center gap-2">
          <div class="p-1 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 rounded-md">
            <Activity class="w-3.5 h-3.5" />
          </div>
          <div>
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white leading-tight">
              Service &amp; WAN Uptime <span class="text-[10px] font-normal text-slate-400 ml-1">(30d)</span>
            </h2>
          </div>
        </div>
        <div class="flex items-center gap-2.5">
          <span
            class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-semibold"
            :class="overallBadgeClass"
          >
            <span class="w-1.5 h-1.5 rounded-full" :class="overallDotClass"></span>
            {{ overallLabel }}
          </span>
          <router-link
            to="/analytics?tab=services"
            class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline"
          >
            Manage
          </router-link>
        </div>
      </div>

      <div class="space-y-2.5">
        <div
          v-for="item in items"
          :key="item.key"
          class="px-3 py-2.5 rounded-lg bg-slate-50/70 dark:bg-slate-900/40 border border-slate-200/70 dark:border-slate-700/60 space-y-2"
        >
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5 min-w-0">
              <span
                class="w-2 h-2 rounded-full shrink-0"
                :class="item.up === true ? 'bg-emerald-500' : item.up === false ? 'bg-red-500' : 'bg-slate-400'"
              ></span>
              <span class="text-xs font-semibold text-slate-900 dark:text-white truncate">{{ item.label }}</span>
              <span
                v-if="item.kind"
                class="text-[9px] uppercase font-mono px-1 py-0 rounded bg-slate-200/70 dark:bg-slate-700/70 text-slate-500 dark:text-slate-300 shrink-0"
              >
                {{ item.kind }}
              </span>
            </div>
            <div class="flex items-center gap-2 text-[11px] tabular-nums shrink-0">
              <span v-if="item.latency_ms != null" class="text-slate-400 font-mono">{{ Math.round(item.latency_ms) }}ms</span>
              <span
                class="font-semibold"
                :class="item.uptime_30d_pct == null ? 'text-slate-400' : item.uptime_30d_pct >= 99 ? 'text-emerald-600 dark:text-emerald-400' : item.uptime_30d_pct >= 90 ? 'text-amber-600 dark:text-amber-400' : 'text-red-600 dark:text-red-400'"
              >
                {{ item.uptime_30d_pct != null ? `${item.uptime_30d_pct}%` : '—' }}
              </span>
            </div>
          </div>

          <div class="flex gap-0.5 h-5">
            <div
              v-for="b in item.daily_bars"
              :key="b.date"
              class="flex-1 rounded-[2px] transition-opacity hover:opacity-75"
              :class="barClass(b.status)"
              :title="`${item.label} · ${b.date}: ${b.uptime_pct != null ? b.uptime_pct + '%' : 'No data'}`"
            ></div>
          </div>
        </div>
      </div>
    </template>
  </Card>
</template>

<script setup>
import { computed } from 'vue'
import Card from 'primevue/card'
import { Activity } from 'lucide-vue-next'

const props = defineProps({
  statusData: { type: Object, default: null }
})

const items = computed(() => {
  if (!props.statusData) return []
  const out = []
  if (props.statusData.wan) {
    out.push({
      key: 'wan',
      label: props.statusData.wan.label || 'Internet (WAN)',
      kind: 'wan',
      up: props.statusData.wan.up,
      latency_ms: props.statusData.wan.latency_ms,
      uptime_30d_pct: props.statusData.wan.uptime_30d_pct,
      daily_bars: props.statusData.wan.daily_bars || [],
    })
  }
  for (const svc of (props.statusData.services || [])) {
    out.push({
      key: svc.id,
      label: svc.name,
      kind: svc.kind,
      up: svc.up,
      latency_ms: svc.latency_ms,
      uptime_30d_pct: svc.uptime_30d_pct,
      daily_bars: svc.daily_bars || [],
    })
  }
  return out
})

const overallLabel = computed(() => {
  const o = props.statusData?.overall
  if (o === 'operational') return 'All Operational'
  if (o === 'degraded') return 'Degraded'
  if (o === 'outage') return 'Outage'
  return 'Pending'
})

const overallBadgeClass = computed(() => {
  const o = props.statusData?.overall
  if (o === 'operational') return 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
  if (o === 'degraded') return 'bg-amber-500/10 text-amber-600 dark:text-amber-400'
  if (o === 'outage') return 'bg-red-500/10 text-red-600 dark:text-red-400'
  return 'bg-slate-100 dark:bg-slate-800 text-slate-500'
})

const overallDotClass = computed(() => {
  const o = props.statusData?.overall
  if (o === 'operational') return 'bg-emerald-500'
  if (o === 'degraded') return 'bg-amber-500'
  if (o === 'outage') return 'bg-red-500'
  return 'bg-slate-400'
})

const barClass = (st) => {
  if (st === 'up') return 'bg-emerald-500'
  if (st === 'degraded') return 'bg-amber-400'
  if (st === 'down') return 'bg-red-500'
  return 'bg-slate-200 dark:bg-slate-700/70'
}
</script>
