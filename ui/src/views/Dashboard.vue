<template>
  <div class="space-y-3">
    <ErrorBanner :message="fetchError" @retry="fetchAllData" />
    <!-- Header -->
    <div class="page-header">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Dashboard</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Network overview and real-time monitoring</p>
      </div>
      <div class="flex items-center gap-2">
        <router-link
          v-if="wanStatus && wanStatus.wan?.reachable != null"
          to="/analytics?tab=traffic"
          class="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700/50 transition-colors"
          :title="wanStatus.public_ip ? `Public IP: ${wanStatus.public_ip}` : 'WAN Health'"
        >
          <span class="w-2 h-2 rounded-full" :class="wanStatus.wan.reachable ? 'bg-emerald-500' : 'bg-red-500'"></span>
          <span>WAN</span>
          <span v-if="wanStatus.wan.latency_ms != null" class="font-mono text-[11px] text-slate-500 dark:text-slate-400">
            {{ wanStatus.wan.latency_ms }}ms
          </span>
          <span v-if="wanStatus.uptime_24h_pct != null" class="hidden sm:inline font-mono text-[11px] text-emerald-600 dark:text-emerald-400">
            · {{ wanStatus.uptime_24h_pct }}%
          </span>
        </router-link>
        <Button
          @click="fetchAllData"
          :loading="loading"
          severity="secondary"
          text
          v-tooltip="'Refresh All Data'"
          :pt="{ root: 'h-8 w-8 p-0 rounded-lg border border-slate-200 dark:border-slate-700 flex items-center justify-center bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/50' }"
        >
          <template #icon>
            <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          </template>
        </Button>
      </div>
    </div>

    <!-- Combined 4 KPI Cards with Inline Mini-Charts -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
      <template v-if="loading && !statsLoaded">
        <div v-for="i in 4" :key="'skel-stat-' + i" class="card-stat min-h-[108px]">
          <div class="flex items-center justify-between">
            <Skeleton width="5rem" height="0.75rem" />
            <Skeleton width="3rem" height="1rem" borderRadius="4px" />
          </div>
          <div class="mt-2 flex items-end justify-between gap-2">
            <div class="space-y-1.5">
              <Skeleton width="4rem" height="1.5rem" />
              <Skeleton width="6rem" height="0.65rem" />
            </div>
            <Skeleton width="3.5rem" height="2.25rem" borderRadius="8px" />
          </div>
        </div>
      </template>
      <template v-else>
        <!-- 1. Devices & Online -->
        <div class="card-stat min-h-[108px] cursor-pointer" role="link" tabindex="0" @click="router.push('/devices?status=online')" @keydown.enter="router.push('/devices?status=online')">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <div class="p-1 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                <Wifi class="h-3.5 w-3.5" />
              </div>
              <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Devices Online</span>
            </div>
            <span class="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded tabular-nums">
              {{ onlinePercent }}%
            </span>
          </div>

          <div class="mt-2 flex items-end justify-between gap-3">
            <div class="min-w-0">
              <div class="flex items-baseline gap-1">
                <span class="heading-xl">{{ globalStats.online }}</span>
                <span class="text-xs font-medium text-slate-400 tabular-nums">/ {{ globalStats.total }}</span>
              </div>
              <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 truncate">
                {{ globalStats.unique_vendors || 0 }} brands · {{ globalStats.offline }} offline
              </p>
            </div>
            <!-- Mini Radial Ring -->
            <svg class="w-11 h-11 shrink-0 -rotate-90" viewBox="0 0 36 36" aria-hidden="true">
              <circle cx="18" cy="18" r="14" fill="none" stroke="currentColor" stroke-width="3.5"
                class="text-slate-100 dark:text-slate-700/80" />
              <circle cx="18" cy="18" r="14" fill="none" stroke="#10b981" stroke-width="3.5"
                stroke-linecap="round" :stroke-dasharray="`${onlinePercent * 0.88} 88`" />
            </svg>
          </div>
        </div>

        <!-- 2. Security & Ports -->
        <div class="card-stat min-h-[108px] cursor-pointer" role="link" tabindex="0" @click="router.push('/analytics')" @keydown.enter="router.push('/analytics')">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <div class="p-1 rounded" :class="globalStats.untrusted > 0 ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-blue-500/10 text-blue-600 dark:text-blue-400'">
                <ShieldAlert v-if="globalStats.untrusted > 0" class="h-3.5 w-3.5" />
                <ShieldCheck v-else class="h-3.5 w-3.5" />
              </div>
              <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Network Trust</span>
            </div>
            <span class="text-[11px] font-semibold px-1.5 py-0.5 rounded tabular-nums"
              :class="globalStats.untrusted > 0 ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'">
              {{ globalStats.untrusted > 0 ? `${globalStats.untrusted} Untrusted` : 'Secure' }}
            </span>
          </div>

          <div class="mt-2 flex items-end justify-between gap-3">
            <div class="min-w-0">
              <div class="flex items-baseline gap-1">
                <span class="heading-xl">{{ trustedPercent }}%</span>
                <span class="text-xs font-medium text-slate-400">trusted</span>
              </div>
              <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 truncate tabular-nums">
                {{ globalStats.total_ports || 0 }} open ports audited
              </p>
            </div>
            <!-- Mini Radial Ring -->
            <svg class="w-11 h-11 shrink-0 -rotate-90" viewBox="0 0 36 36" aria-hidden="true">
              <circle cx="18" cy="18" r="14" fill="none" stroke="currentColor" stroke-width="3.5"
                class="text-slate-100 dark:text-slate-700/80" />
              <circle cx="18" cy="18" r="14" fill="none"
                :stroke="globalStats.untrusted > 0 ? '#f43f5e' : '#3b82f6'" stroke-width="3.5"
                stroke-linecap="round" :stroke-dasharray="`${trustedPercent * 0.88} 88`" />
            </svg>
          </div>
        </div>

        <!-- 3. 24h Throughput -->
        <div class="card-stat min-h-[108px] cursor-pointer" role="link" tabindex="0" @click="router.push('/analytics')" @keydown.enter="router.push('/analytics')">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <div class="p-1 rounded bg-blue-500/10 text-blue-600 dark:text-blue-400">
                <Activity class="h-3.5 w-3.5" />
              </div>
              <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Traffic (24h)</span>
            </div>
            <span class="text-[11px] font-medium text-slate-500 dark:text-slate-400 tabular-nums truncate">
              ↓{{ formatBytes(aggregateTotals.download, 1) }} · ↑{{ formatBytes(aggregateTotals.upload, 1) }}
            </span>
          </div>

          <div class="mt-2 flex items-end justify-between gap-2">
            <div class="min-w-0">
              <p class="heading-xl">{{ formatBytes(aggregateTotals.download + aggregateTotals.upload, 1) }}</p>
              <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 truncate">
                Aggregate throughput
              </p>
            </div>
            <!-- Mini Area Sparkline -->
            <svg v-if="trafficSparkPath.line" class="w-24 h-10 shrink-0 overflow-visible" viewBox="0 0 96 36" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="kpi-traffic-grad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#3b82f6" stop-opacity="0.28" />
                  <stop offset="100%" stop-color="#3b82f6" stop-opacity="0" />
                </linearGradient>
              </defs>
              <path :d="trafficSparkPath.area" fill="url(#kpi-traffic-grad)" />
              <path :d="trafficSparkPath.line" fill="none" stroke="#3b82f6" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span v-else class="text-[10px] text-slate-400 italic shrink-0">No data</span>
          </div>
        </div>

        <!-- 4. DNS Queries & Threats -->
        <div class="card-stat min-h-[108px] cursor-pointer" role="link" tabindex="0" @click="router.push('/analytics')" @keydown.enter="router.push('/analytics')">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <div class="p-1 rounded bg-slate-100 dark:bg-slate-700/80 text-slate-700 dark:text-slate-300">
                <Globe class="h-3.5 w-3.5" />
              </div>
              <span class="text-xs font-medium text-slate-500 dark:text-slate-400">DNS Queries (24h)</span>
            </div>
            <span class="text-[11px] font-semibold text-red-600 dark:text-red-400 bg-red-500/10 px-1.5 py-0.5 rounded tabular-nums">
              {{ summary.dns?.block_rate || 0 }}% blocked
            </span>
          </div>

          <div class="mt-2 flex items-end justify-between gap-2">
            <div class="min-w-0">
              <p class="heading-xl">{{ summary.dns?.total?.toLocaleString() || 0 }}</p>
              <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 truncate" :title="summary.dns?.top_client || 'None'">
                Top: {{ summary.dns?.top_client || 'None' }}
              </p>
            </div>
            <!-- Mini Area Sparkline -->
            <svg v-if="dnsSparkPath.line" class="w-24 h-10 shrink-0 overflow-visible text-slate-900 dark:text-slate-100" viewBox="0 0 96 36" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="kpi-dns-grad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="currentColor" stop-opacity="0.22" />
                  <stop offset="100%" stop-color="currentColor" stop-opacity="0" />
                </linearGradient>
              </defs>
              <path :d="dnsSparkPath.area" fill="url(#kpi-dns-grad)" />
              <path :d="dnsSparkPath.line" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span v-else class="text-[10px] text-slate-400 italic shrink-0">No data</span>
          </div>
        </div>
      </template>
    </div>

    <!-- Charts Row -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <!-- Aggregate Traffic Chart -->
      <Card
        class="lg:col-span-2"
        :pt="{
          root: 'dashboard-card overflow-hidden',
          body: 'p-4',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2.5">
              <div class="p-1.5 bg-blue-500/10 text-blue-600 dark:text-blue-400 rounded-lg">
                <Activity class="w-4 h-4" />
              </div>
              <div>
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Network Throughput</h2>
                <p class="text-[11px] text-slate-500">Aggregate traffic across all devices (24h)</p>
              </div>
            </div>
            <div class="hidden sm:flex items-center gap-3">
              <div class="flex items-center gap-1.5">
                <div class="w-2 h-2 rounded-full bg-emerald-500"></div>
                <span class="text-[11px] font-medium text-slate-600 dark:text-slate-300">Download</span>
              </div>
              <div class="flex items-center gap-1.5">
                <div class="w-2 h-2 rounded-full bg-blue-500"></div>
                <span class="text-[11px] font-medium text-slate-600 dark:text-slate-300">Upload</span>
              </div>
            </div>
          </div>

          <div class="h-[250px] w-full">
            <template v-if="loading && trafficSeries[0].data.length === 0">
              <div class="skeleton-chart h-full flex flex-col justify-end gap-1 p-4">
                <Skeleton width="100%" height="60%" />
              </div>
            </template>
            <template v-else>
              <apexchart v-if="trafficSeries[0].data.length > 0" type="area" height="100%" :options="trafficChartOptions"
                :series="trafficSeries" />
              <div v-else class="h-full flex flex-col items-center justify-center text-slate-400 italic space-y-3">
                <div class="p-4 bg-slate-100 dark:bg-slate-900/50 rounded-full">
                  <Activity class="w-8 h-8 opacity-20" />
                </div>
                <p class="text-sm">No traffic data recorded in the last 24h</p>
              </div>
            </template>
          </div>
        </template>
      </Card>

      <!-- Device Distribution -->
      <Card
        :pt="{
          root: 'dashboard-card overflow-hidden',
          body: 'p-4',
          content: 'p-0'
        }"
      >
        <template #content>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white mb-0.5">Device Types</h2>
          <p class="text-[11px] text-slate-500 mb-3">Inventory by category</p>

          <div class="h-[200px] flex items-center justify-center">
            <template v-if="loading && distributionSeries.length === 0">
              <Skeleton shape="circle" size="10rem" />
            </template>
            <template v-else>
              <apexchart v-if="distributionSeries.length > 0" type="donut" height="100%" :options="distributionOptions"
                :series="distributionSeries" />
              <div v-else class="text-slate-400 text-xs italic">Insufficient data</div>
            </template>
          </div>

          <div class="mt-3 space-y-1.5">
            <div v-for="(item, index) in distributionData.types.slice(0, 4)" :key="item.label"
              class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <div class="w-2 h-2 rounded-full" :class="categoryColorClasses[index]"></div>
                <span class="text-xs text-slate-600 dark:text-slate-400 capitalize">{{ item.label }}</span>
              </div>
              <span class="text-xs font-semibold text-slate-900 dark:text-white tabular-nums">{{ item.value }}</span>
            </div>
          </div>
        </template>
      </Card>
    </div>

    <!-- DNS Activity Row -->
    <Card
      :pt="{
        root: 'dashboard-card overflow-hidden',
        body: 'p-4',
        content: 'p-0'
      }"
    >
      <template #content>
        <div class="flex items-center justify-between mb-3">
          <div class="flex items-center gap-2.5">
            <div class="p-1.5 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 rounded-lg">
              <ShieldCheck class="w-4 h-4" />
            </div>
            <div>
              <h2 class="text-sm font-semibold text-slate-900 dark:text-white">DNS Security Pulse</h2>
              <p class="text-[11px] text-slate-500">Global DNS activity and blocked threats (24h)</p>
            </div>
          </div>
          <div class="hidden sm:flex items-center gap-3">
            <div class="flex items-center gap-1.5">
              <div class="w-2 h-2 rounded-full bg-emerald-500"></div>
              <span class="text-[11px] font-medium text-slate-600 dark:text-slate-300">Passed</span>
            </div>
            <div class="flex items-center gap-1.5">
              <div class="w-2 h-2 rounded-full bg-red-500"></div>
              <span class="text-[11px] font-medium text-slate-600 dark:text-slate-300">Blocked</span>
            </div>
          </div>
        </div>

        <div class="h-[180px] w-full">
          <template v-if="loading && dnsHistory.length === 0">
            <div class="skeleton-chart h-full flex flex-col justify-end gap-1 p-4">
              <Skeleton width="100%" height="50%" />
            </div>
          </template>
          <template v-else>
            <apexchart v-if="dnsHistory.length > 0" type="area" height="100%" :options="dnsChartOptions"
              :series="dnsHistorySeries" />
            <div v-else class="h-full flex flex-col items-center justify-center text-slate-400 italic space-y-3">
              <p class="text-sm">Waiting for DNS data sync...</p>
            </div>
          </template>
        </div>
      </template>
    </Card>

    <!-- Bottom Row: Activity & Top Consumers -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <!-- Live Activity -->
      <Card
        :pt="{
          root: 'dashboard-card-lg overflow-hidden',
          body: 'p-6',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-6">
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">Recent Activity</h2>
            <router-link to="/logs?tab=connectivity"
              class="text-xs font-bold text-blue-500 hover:text-blue-600 transition-colors uppercase tracking-widest">
              View All
            </router-link>
          </div>

          <div class="space-y-4">
            <template v-if="loading && recentEvents.length === 0">
              <div v-for="i in 4" :key="'skel-event-' + i"
                class="flex items-center gap-4 p-3 bg-white/50 dark:bg-slate-900/30 rounded-lg border border-slate-100 dark:border-slate-700/50">
                <Skeleton shape="circle" size="2.25rem" />
                <div class="flex-1 space-y-2">
                  <Skeleton width="60%" height="0.875rem" />
                  <Skeleton width="40%" height="0.625rem" />
                </div>
                <Skeleton width="3rem" height="0.625rem" />
              </div>
            </template>
            <template v-else>
              <div v-for="event in recentEvents" :key="event.id"
                class="flex items-center gap-4 p-3 bg-white/50 dark:bg-slate-900/30 rounded-lg border border-slate-100 dark:border-slate-700/50 hover:border-blue-500/30 transition-all group">
                <div :class="[
                  event.status === 'online' ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-600' : 'bg-slate-100 dark:bg-slate-700 text-slate-500',
                  'p-2 rounded-lg'
                ]">
                  <component :is="getIcon(event.icon || 'help-circle')" class="w-4 h-4" />
                </div>
                <div class="flex-1 min-w-0">
                  <div class="flex items-center justify-between">
                    <p
                      class="text-sm font-bold text-slate-900 dark:text-white truncate group-hover:text-blue-600 transition-colors">
                      {{ event.display_name || event.ip }}
                    </p>
                    <span class="text-[10px] font-medium text-slate-500 whitespace-nowrap">{{ formatTime(event.changed_at)
                    }}</span>
                  </div>
                  <p class="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                    <Tag
                      :severity="event.status === 'online' ? 'success' : 'secondary'"
                      :value="event.status"
                      :pt="{
                        root: 'px-1.5 py-0 text-[10px] font-bold uppercase tracking-widest rounded'
                      }"
                    />
                  </p>
                </div>
              </div>
              <div v-if="recentEvents.length === 0" class="py-12 text-center text-slate-400 italic text-sm">
                No recent activity detected
              </div>
            </template>
          </div>
        </template>
      </Card>

      <!-- Top Consumers -->
      <Card
        :pt="{
          root: 'dashboard-card-lg overflow-hidden',
          body: 'p-6',
          content: 'p-0'
        }"
      >
        <template #content>
          <h2 class="text-lg font-bold text-slate-900 dark:text-white mb-6">Top Consumers <span
              class="text-xs font-normal text-slate-500 ml-2">(24h)</span></h2>

          <div class="space-y-4">
            <template v-if="loading && topConsumers.length === 0">
              <div v-for="i in 5" :key="'skel-consumer-' + i" class="flex items-center gap-4">
                <Skeleton width="2.5rem" height="2.5rem" borderRadius="8px" />
                <div class="flex-1 space-y-2">
                  <Skeleton width="50%" height="0.875rem" />
                  <Skeleton width="30%" height="0.625rem" />
                </div>
                <div class="space-y-1 flex flex-col items-end">
                  <Skeleton width="3.5rem" height="0.875rem" />
                  <Skeleton width="5rem" height="0.5rem" />
                </div>
              </div>
            </template>
            <template v-else>
              <div v-for="(device, idx) in topConsumers" :key="device.id" class="group">
                <div class="flex items-center gap-4">
                  <div class="relative">
                    <div
                      class="w-10 h-10 p-2 bg-slate-100 dark:bg-slate-900/50 rounded-lg group-hover:bg-blue-50 dark:group-hover:bg-blue-900/30 transition-colors">
                      <component :is="getIcon(device.icon || 'help-circle')"
                        class="w-full h-full text-slate-600 dark:text-slate-400" />
                    </div>
                  </div>
                  <div class="flex-1 min-w-0">
                    <p class="text-sm font-bold text-slate-900 dark:text-white truncate">{{ device.name || device.ip }}</p>
                    <p class="text-[10px] text-slate-500 font-mono">{{ device.ip }}</p>
                  </div>
                  <div class="text-right">
                    <p class="text-sm font-bold text-slate-900 dark:text-white">{{ formatBytes(device.total) }}</p>
                    <div class="flex items-center justify-end gap-2 text-[10px] font-bold text-slate-500">
                      <span class="flex items-center gap-0.5">
                        <ArrowDown class="w-2 h-2 text-emerald-500" /> {{ formatBytes(device.download, 0) }}
                      </span>
                      <span class="flex items-center gap-0.5">
                        <ArrowUp class="w-2 h-2 text-blue-500" /> {{ formatBytes(device.upload, 0) }}
                      </span>
                    </div>
                  </div>
                </div>
                <!-- Bandwidth proportion bar -->
                <div v-if="maxConsumerTotal > 0" class="mt-2 ml-14">
                  <ProgressBar
                    :value="Math.round((device.total / maxConsumerTotal) * 100)"
                    :showValue="false"
                    :pt="{
                      root: 'h-1 bg-slate-100 dark:bg-slate-700 rounded-full overflow-hidden',
                      value: 'h-full rounded-full transition-all duration-500 ' + consumerBarColors[idx % consumerBarColors.length]
                    }"
                  />
                </div>
              </div>
              <div v-if="topConsumers.length === 0" class="py-12 text-center text-slate-400 italic text-sm">
                No traffic data available. Ensure OpenWRT integration is active.
              </div>
            </template>
          </div>

          <!-- Total Throughput Footer -->
          <div v-if="topConsumers.length > 0"
            class="mt-5 pt-3 border-t border-slate-100 dark:border-slate-700/60 flex items-center justify-between text-xs">
            <span class="text-slate-500 dark:text-slate-400">Total 24h Throughput</span>
            <span class="font-semibold text-slate-900 dark:text-white tabular-nums">{{ formatBytes(aggregateTotals.download + aggregateTotals.upload) }}</span>
          </div>
        </template>
      </Card>
    </div>
  </div>
</template>

<script setup>
import ErrorBanner from '@/components/ErrorBanner.vue'
import { useRouter } from 'vue-router'
const router = useRouter()
import { ref, onMounted, computed, onUnmounted, watch } from 'vue'
import api from '@/utils/api'
import { formatBytes } from '@/utils/format'
import { getIcon } from '@/utils/icons'
import {
  Wifi, WifiOff, ShieldAlert, Activity, RefreshCw,
  ArrowDown, ArrowUp, Zap, HelpCircle, ShieldCheck, Search, Globe
} from 'lucide-vue-next'
import { formatRelativeTime, parseUTC } from '@/utils/date'
import { useWebSockets } from '@/composables/useWebSockets'
import { useTheme } from '@/composables/useTheme'

// PrimeVue components
import Card from 'primevue/card'
import Button from 'primevue/button'
import Tag from 'primevue/tag'
import ProgressBar from 'primevue/progressbar'
import Skeleton from 'primevue/skeleton'

const { lastNotification } = useWebSockets()
const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')

watch(lastNotification, (notif) => {
  if (notif && (notif.event_type === 'new_device' || notif.event_type === 'status_changed' || notif.event_type === 'completed')) {
    fetchAllData()
  }
})

const loading = ref(false)
const statsLoaded = ref(false)
const wanStatus = ref(null)
const globalStats = ref({
  total: 0,
  online: 0,
  offline: 0,
  untrusted: 0,
  trusted: 0,
  new_24h: 0,
  total_ports: 0,
  unique_vendors: 0
})
const trafficData = ref([])
const aggregateTotals = ref({ download: 0, upload: 0 })
const distributionData = ref({ vendors: [], types: [] })
const recentEvents = ref([])
const topConsumers = ref([])
const dnsHistory = ref([])
const summary = ref({
  traffic: { download: 0, upload: 0 },
  dns: { total: 0, blocked: 0, block_rate: 0, top_client: 'None' }
})

const onlinePercent = computed(() =>
  Math.round((globalStats.value.online / (globalStats.value.total || 1)) * 100)
)

const trustedPercent = computed(() =>
  Math.round((globalStats.value.trusted / (globalStats.value.total || 1)) * 100)
)

const buildSparkPaths = (values, width = 96, height = 36) => {
  if (!values || values.length < 2) return { line: '', area: '' }
  const max = Math.max(...values)
  const min = Math.min(...values)
  const range = (max - min) || 1
  const padY = 4
  const pts = values.map((v, i) => {
    const x = (i / (values.length - 1)) * width
    const y = height - padY - ((v - min) / range) * (height - padY * 2)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })
  const line = `M ${pts.join(' L ')}`
  const area = `${line} L ${width},${height} L 0,${height} Z`
  return { line, area }
}

const trafficSparkPath = computed(() =>
  buildSparkPaths(trafficData.value.map(d => (d.download || 0) + (d.upload || 0)))
)

const dnsSparkPath = computed(() =>
  buildSparkPaths(dnsHistory.value.map(d => d.total || 0))
)

const categoryColorClasses = [
  'bg-blue-500',
  'bg-emerald-500',
  'bg-amber-500',
  'bg-red-500',
  'bg-violet-500',
  'bg-cyan-500'
]

const consumerBarColors = [
  'bg-blue-500',
  'bg-emerald-500',
  'bg-amber-500',
  'bg-violet-500',
  'bg-cyan-500'
]

const maxConsumerTotal = computed(() => {
  if (topConsumers.value.length === 0) return 0
  return Math.max(...topConsumers.value.map(d => d.total || 0))
})

const formatTime = (ts) => formatRelativeTime(ts)

// Chart Options
const trafficChartOptions = computed(() => ({
  chart: {
    id: 'aggregate-traffic',
    toolbar: { show: false },
    background: 'transparent',
    fontFamily: 'inherit',
    sparkline: { enabled: false },
    zoom: { enabled: false }
  },
  theme: {
    mode: isDark.value ? 'dark' : 'light'
  },
  xaxis: {
    type: 'datetime',
    labels: {
      datetimeUTC: false,
      style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '9px', fontWeight: 600 },
      datetimeFormatter: { hour: 'HH:mm' }
    },
    axisBorder: { show: false },
    axisTicks: { show: false }
  },
  yaxis: {
    labels: {
      style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '9px' },
      formatter: (val) => formatBytes(val, 0)
    }
  },
  stroke: { curve: 'smooth', width: 3 },
  colors: ['#10b981', '#3b82f6'],
  fill: {
    type: 'gradient',
    gradient: { opacityFrom: 0.4, opacityTo: 0.05 }
  },
  dataLabels: { enabled: false },
  grid: {
    borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)',
    strokeDashArray: 4,
    xaxis: { lines: { show: true } },
    yaxis: { lines: { show: true } }
  },
  tooltip: {
    theme: isDark.value ? 'dark' : 'light',
    x: { format: 'HH:mm' },
    y: { formatter: (val) => formatBytes(val) }
  }
}))

const trafficSeries = computed(() => [
  { name: 'Download', data: trafficData.value.map(d => ({ x: parseUTC(d.timestamp).toJSDate().getTime(), y: d.download || 0 })) },
  { name: 'Upload', data: trafficData.value.map(d => ({ x: parseUTC(d.timestamp).toJSDate().getTime(), y: d.upload || 0 })) }
])

const distributionOptions = computed(() => ({
  chart: { fontFamily: 'inherit', background: 'transparent' },
  theme: {
    mode: isDark.value ? 'dark' : 'light'
  },
  labels: distributionData.value.types.map(t => t.label),
  colors: ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4'],
  stroke: { show: false },
  legend: { show: false },
  dataLabels: { enabled: false },
  plotOptions: {
    pie: {
      donut: {
        size: '75%',
        labels: {
          show: true,
          total: {
            show: true,
            label: 'Total',
            fontSize: '10px',
            fontFamily: 'inherit',
            fontWeight: 800,
            color: isDark.value ? '#94a3b8' : '#64748b',
            formatter: () => globalStats.value.total
          },
          value: {
            fontSize: '20px',
            fontWeight: 900,
            fontFamily: 'inherit',
            color: isDark.value ? '#ffffff' : '#1e293b'
          }
        }
      }
    }
  }
}))

const dnsHistorySeries = computed(() => [
  { name: 'Passed', data: dnsHistory.value.map(d => ({ x: parseUTC(d.timestamp).toJSDate().getTime(), y: d.total - d.blocked })) },
  { name: 'Blocked', data: dnsHistory.value.map(d => ({ x: parseUTC(d.timestamp).toJSDate().getTime(), y: d.blocked })) }
])

const dnsChartOptions = computed(() => ({
  ...trafficChartOptions.value,
  chart: { ...trafficChartOptions.value.chart, id: 'dns-security-trend' },
  colors: ['#10b981', '#ef4444'],
  yaxis: { ...trafficChartOptions.value.yaxis, labels: { ...trafficChartOptions.value.yaxis.labels, formatter: (val) => Math.round(val) } },
  tooltip: { ...trafficChartOptions.value.tooltip, y: { formatter: (val) => `${Math.round(val)} queries` } }
}))

const distributionSeries = computed(() => distributionData.value.types.map(t => t.value))

const fetchError = ref('')
const fetchAllData = async () => {
  loading.value = true
  fetchError.value = ''
  try {
    const [devs, traffic, dist, events, top, dnsTr] = await Promise.all([
      api.get('/devices/'),
      api.get('/analytics/traffic?range=24h'),
      api.get('/analytics/distribution'),
      api.get('/events/?limit=5'),
      api.get('/analytics/top-devices?limit=5'),
      api.get('/analytics/dns/traffic?range=24h')
    ])
    api.get('/wan/status').then(r => { wanStatus.value = r.data }).catch(() => {})

    if (devs.data.global_stats) globalStats.value = devs.data.global_stats
    trafficData.value = traffic.data.series
    aggregateTotals.value = traffic.data.totals
    distributionData.value = dist.data
    recentEvents.value = events.data
    topConsumers.value = top.data
    dnsHistory.value = dnsTr.data
    statsLoaded.value = true

    try {
      const gSummary = await api.get('/analytics/summary')
      summary.value = gSummary.data
    } catch (e) {
      console.error('Failed to fetch summary:', e)
    }
  } catch (e) {
    console.error('Failed to fetch dashboard data:', e)
    fetchError.value = 'Failed to load dashboard data. Check backend connectivity.'
  } finally {
    loading.value = false
  }
}

let pollTimer = null

onMounted(() => {
  fetchAllData()
  pollTimer = setInterval(fetchAllData, 30000)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>
