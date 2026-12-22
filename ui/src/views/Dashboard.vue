<template>
  <div class="space-y-3">
    <ErrorBanner :message="fetchError" @retry="fetchAllData" />
    <!-- Integration Health Alert Banner -->
    <div
      v-if="integrationStore.unhealthyIntegrations.length > 0"
      class="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 rounded-lg border text-xs"
      :class="integrationStore.unhealthyIntegrations.some(i => i.health?.state === 'error')
        ? 'bg-red-500/10 border-red-500/25 text-red-700 dark:text-red-400'
        : 'bg-amber-500/10 border-amber-500/25 text-amber-800 dark:text-amber-300'"
    >
      <div class="flex flex-wrap items-center gap-2 min-w-0">
        <span class="font-semibold">Integration sync attention:</span>
        <span v-for="i in integrationStore.unhealthyIntegrations" :key="i.key" class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-white/70 dark:bg-slate-900/40 font-medium text-[11px] tabular-nums">
          {{ i.label }} ({{ i.health?.ageLabel }})
        </span>
      </div>
      <router-link to="/integrations" class="text-[11px] font-semibold underline shrink-0">Inspect</router-link>
    </div>
    <!-- Header -->
    <div class="page-header">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Dashboard</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Network overview and real-time monitoring</p>
      </div>
      <div class="flex items-center gap-2">
        <router-link
          v-if="wanStatus && wanStatus.wan?.reachable != null"
          to="/analytics?tab=wan"
          class="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700/50 transition-colors"
          :title="wanStatus.public_ip ? `Public IP: ${wanStatus.public_ip}` : 'WAN Health'"
        >
          <span class="w-2 h-2 rounded-full" :class="wanStatus.wan.reachable ? 'bg-emerald-500' : 'bg-red-500'"></span>
          <span>WAN</span>
          <span v-if="wanStatus.wan.latency_ms != null" class="font-mono text-[11px] text-slate-500 dark:text-slate-400">
            {{ wanStatus.wan.latency_ms }}ms
          </span>
          <span v-if="wanStatus.uptime_24h_pct != null" class="hidden sm:inline font-mono text-[11px] text-emerald-600 dark:text-emerald-400">
            Â· {{ wanStatus.uptime_24h_pct }}%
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
                {{ globalStats.unique_vendors || 0 }} brands Â· {{ globalStats.offline }} offline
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
              â†“{{ formatBytes(aggregateTotals.download, 1) }} Â· â†‘{{ formatBytes(aggregateTotals.upload, 1) }}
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
            <div class="flex items-center gap-2">
              <div class="p-1 bg-blue-500/10 text-blue-600 dark:text-blue-400 rounded-md">
                <Activity class="w-3.5 h-3.5" />
              </div>
              <div>
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white leading-tight">Network Throughput &amp; DNS Pulse</h2>
                <p class="text-[11px] text-slate-500">Traffic (left axis) overlaid with DNS queries (right axis) Â· 24h</p>
              </div>
            </div>
            <div class="hidden sm:flex items-center gap-2">
              <button
                v-for="item in combinedLegend"
                :key="item.key"
                type="button"
                @click="toggleSeries(item.key)"
                class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium border transition-colors"
                :class="hiddenSeries.has(item.key)
                  ? 'opacity-40 border-slate-200 dark:border-slate-700 text-slate-400 line-through'
                  : 'border-slate-200/80 dark:border-slate-700/80 bg-slate-50/70 dark:bg-slate-800/70 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700'"
              >
                <span class="w-2 h-2 rounded-full shrink-0" :style="{ backgroundColor: item.color }"></span>
                <span>{{ item.label }}</span>
              </button>
            </div>
          </div>

          <div class="h-[220px] w-full">
            <template v-if="loading && trafficData.length === 0 && dnsHistory.length === 0">
              <div class="skeleton-chart h-full flex flex-col justify-end gap-1 p-4">
                <Skeleton width="100%" height="60%" />
              </div>
            </template>
            <template v-else>
              <apexchart v-if="hasCombinedData" type="line" height="100%" :options="combinedChartOptions"
                :series="combinedSeries" />
              <div v-else class="h-full flex flex-col items-center justify-center text-slate-400 italic space-y-2">
                <Activity class="w-6 h-6 opacity-25" />
                <p class="text-xs">No traffic or DNS data recorded in the last 24h</p>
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

          <div class="h-[165px] flex items-center justify-center">
            <template v-if="loading && distributionSeries.length === 0">
              <Skeleton shape="circle" size="10rem" />
            </template>
            <template v-else>
              <apexchart v-if="distributionSeries.length > 0" type="donut" height="100%" :options="distributionOptions"
                :series="distributionSeries" />
              <div v-else class="text-slate-400 text-xs italic">Insufficient data</div>
            </template>
          </div>

          <div class="mt-2 space-y-1">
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

    <!-- Service & WAN 30d Uptime Bars (Uptime-Kuma style) -->
    <UptimeStripCard :status-data="statusSummary" />

    <!-- Bottom Row: Activity, Top Consumers, Top DNS Queries & Top Apps -->
    <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
      <!-- Live Activity -->
      <Card
        :pt="{
          root: 'dashboard-card-lg overflow-hidden',
          body: 'p-3',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-2.5">
            <div class="flex items-center gap-2">
              <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Recent Activity</h2>
              <span v-if="recentEvents.length" class="text-[10px] font-medium text-slate-400 tabular-nums">
                ({{ recentEvents.length }})
              </span>
            </div>
            <router-link to="/logs?tab=connectivity"
              class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline">
              View all
            </router-link>
          </div>

          <div class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <template v-if="loading && recentEvents.length === 0">
              <div v-for="i in 5" :key="'skel-event-' + i"
                class="flex items-center gap-2.5 px-2.5 py-1.5 bg-white dark:bg-slate-900/20">
                <Skeleton width="1.5rem" height="1.5rem" borderRadius="6px" />
                <div class="flex-1 space-y-1">
                  <Skeleton width="55%" height="0.625rem" />
                  <Skeleton width="40%" height="0.5rem" />
                </div>
                <Skeleton width="2.5rem" height="0.5rem" />
              </div>
            </template>
            <template v-else>
              <router-link
                v-for="event in recentEvents"
                :key="event.id"
                :to="event.device_id ? `/devices/${event.device_id}` : '/logs?tab=connectivity'"
                class="flex items-center gap-2.5 px-2.5 py-1.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-700/40 transition-colors group"
              >
                <div class="relative shrink-0">
                  <div :class="[
                    event.status === 'online'
                      ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                      : 'bg-slate-100 dark:bg-slate-700 text-slate-500 dark:text-slate-400',
                    'p-1.5 rounded-md'
                  ]">
                    <component :is="getIcon(event.icon || 'help-circle')" class="w-3.5 h-3.5" />
                  </div>
                  <span
                    class="absolute -bottom-0.5 -right-0.5 w-2 h-2 rounded-full border border-white dark:border-slate-800"
                    :class="event.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"
                  ></span>
                </div>
                <div class="flex-1 min-w-0">
                  <div class="flex items-center justify-between gap-2 leading-tight">
                    <p class="text-xs font-medium text-slate-900 dark:text-white truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                      {{ event.display_name || event.ip }}
                    </p>
                    <span class="text-[10px] font-medium text-slate-400 whitespace-nowrap tabular-nums" :title="event.changed_at">
                      {{ formatTime(event.changed_at) }}
                    </span>
                  </div>
                  <div class="flex items-center gap-1.5 mt-0.5 text-[10px] text-slate-500 dark:text-slate-400 leading-tight min-w-0">
                    <span
                      :class="[
                        'px-1 py-0 rounded font-semibold uppercase tracking-wide shrink-0',
                        event.status === 'online'
                          ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                          : 'bg-slate-100 dark:bg-slate-700/80 text-slate-500 dark:text-slate-400'
                      ]"
                    >
                      {{ event.status }}
                    </span>
                    <span class="font-mono tabular-nums truncate">{{ event.ip }}</span>
                    <span v-if="event.device_type" class="text-slate-300 dark:text-slate-600">Â·</span>
                    <span v-if="event.device_type" class="truncate text-slate-500 dark:text-slate-400">{{ event.device_type }}</span>
                  </div>
                </div>
              </router-link>
              <div v-if="recentEvents.length === 0" class="py-6 text-center text-slate-400 italic text-xs">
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
          body: 'p-3',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-2.5">
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Top Consumers <span
                class="text-[10px] font-normal text-slate-400 ml-1">(24h)</span></h2>
            <span v-if="topConsumers.length > 0" class="text-[10px] font-semibold text-slate-500 dark:text-slate-400 tabular-nums">
              {{ formatBytes(aggregateTotals.download + aggregateTotals.upload) }}
            </span>
          </div>

          <div class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <template v-if="loading && topConsumers.length === 0">
              <div v-for="i in 5" :key="'skel-consumer-' + i" class="flex items-center gap-2.5 px-2.5 py-1.5">
                <Skeleton width="1.5rem" height="1.5rem" borderRadius="6px" />
                <div class="flex-1 space-y-1">
                  <Skeleton width="55%" height="0.625rem" />
                  <Skeleton width="35%" height="0.5rem" />
                </div>
                <Skeleton width="3rem" height="0.625rem" />
              </div>
            </template>
            <template v-else>
              <router-link
                v-for="(device, idx) in topConsumers"
                :key="device.id"
                :to="device.id ? `/devices/${device.id}` : '/devices'"
                class="block px-2.5 py-1.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-700/40 transition-colors group"
              >
                <div class="flex items-center gap-2">
                  <div class="w-6 h-6 p-1 bg-slate-100 dark:bg-slate-800 rounded-md shrink-0">
                    <component :is="getIcon(device.icon || 'help-circle')"
                      class="w-full h-full text-slate-600 dark:text-slate-400" />
                  </div>
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center justify-between gap-2 leading-tight">
                      <p class="text-xs font-medium text-slate-900 dark:text-white truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                        {{ device.name || device.ip }}
                      </p>
                      <span class="text-xs font-semibold text-slate-900 dark:text-white tabular-nums shrink-0">{{ formatBytes(device.total, 1) }}</span>
                    </div>
                    <div class="flex items-center justify-between gap-2 mt-0.5 text-[10px] text-slate-500 leading-tight">
                      <span class="font-mono tabular-nums truncate">{{ device.ip }}</span>
                      <span class="flex items-center gap-1.5 font-medium tabular-nums shrink-0">
                        <span class="inline-flex items-center gap-0.5">
                          <ArrowDown class="w-2.5 h-2.5 text-emerald-500" />{{ formatBytes(device.download, 0) }}
                        </span>
                        <span class="inline-flex items-center gap-0.5">
                          <ArrowUp class="w-2.5 h-2.5 text-blue-500" />{{ formatBytes(device.upload, 0) }}
                        </span>
                      </span>
                    </div>
                  </div>
                </div>
                <div v-if="maxConsumerTotal > 0" class="mt-1 ml-8">
                  <div class="h-1 bg-slate-100 dark:bg-slate-700/80 rounded-full overflow-hidden">
                    <div
                      class="h-full rounded-full transition-all duration-500"
                      :class="consumerBarColors[idx % consumerBarColors.length]"
                      :style="{ width: Math.max(2, Math.round((device.total / maxConsumerTotal) * 100)) + '%' }"
                    ></div>
                  </div>
                </div>
              </router-link>
              <div v-if="topConsumers.length === 0" class="py-6 text-center text-slate-400 italic text-xs">
                No traffic data available. Ensure OpenWRT integration is active.
              </div>
            </template>
          </div>
        </template>
      </Card>

      <!-- Top DNS Queries -->
      <Card
        :pt="{
          root: 'dashboard-card-lg overflow-hidden',
          body: 'p-3',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-2.5">
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Top DNS Queries <span
                class="text-[10px] font-normal text-slate-400 ml-1">(24h)</span></h2>
            <router-link to="/analytics?view=dns"
              class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline">
              View all
            </router-link>
          </div>

          <div class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <template v-if="loading && topDnsDomains.length === 0">
              <div v-for="i in 5" :key="'skel-dns-' + i" class="flex items-center gap-2.5 px-2.5 py-1.5">
                <Skeleton width="1.5rem" height="1.5rem" borderRadius="6px" />
                <div class="flex-1 space-y-1">
                  <Skeleton width="60%" height="0.625rem" />
                  <Skeleton width="40%" height="0.5rem" />
                </div>
                <Skeleton width="2.5rem" height="0.625rem" />
              </div>
            </template>
            <template v-else>
              <router-link
                v-for="dom in topDnsDomains"
                :key="dom.root_domain"
                :to="{ path: '/logs', query: { tab: 'dns', search: dom.root_domain } }"
                class="block px-2.5 py-1.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-700/40 transition-colors group"
              >
                <div class="flex items-center gap-2">
                  <div class="w-6 h-6 p-1 bg-slate-100 dark:bg-slate-800 rounded-md shrink-0 flex items-center justify-center">
                    <Globe class="w-3.5 h-3.5" :class="dom.block_rate >= 50 ? 'text-red-500' : 'text-slate-500 dark:text-slate-400'" />
                  </div>
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center justify-between gap-2 leading-tight">
                      <p class="text-xs font-medium text-slate-900 dark:text-white truncate font-mono group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                        {{ dom.root_domain }}
                      </p>
                      <span class="text-xs font-semibold text-slate-900 dark:text-white tabular-nums shrink-0">
                        {{ dom.total_queries.toLocaleString() }}
                      </span>
                    </div>
                    <div class="flex items-center justify-between gap-2 mt-0.5 text-[10px] text-slate-500 leading-tight min-w-0">
                      <div class="flex items-center gap-1.5 min-w-0 truncate">
                        <span v-if="dom.category" class="px-1 py-0 rounded bg-slate-100 dark:bg-slate-700/80 text-slate-600 dark:text-slate-300 font-medium capitalize shrink-0">
                          {{ dom.category }}
                        </span>
                        <span class="tabular-nums truncate">{{ dom.unique_devices }} client{{ dom.unique_devices === 1 ? '' : 's' }}</span>
                      </div>
                      <span v-if="dom.blocked_queries > 0" class="text-red-600 dark:text-red-400 font-semibold tabular-nums shrink-0">
                        {{ dom.block_rate }}% blk
                      </span>
                    </div>
                  </div>
                </div>
                <div v-if="maxDnsQueries > 0" class="mt-1 ml-8">
                  <div class="h-1 bg-slate-100 dark:bg-slate-700/80 rounded-full overflow-hidden">
                    <div
                      class="h-full rounded-full transition-all duration-500"
                      :class="dom.block_rate >= 50 ? 'bg-red-500' : 'bg-blue-500'"
                      :style="{ width: Math.max(2, Math.round((dom.total_queries / maxDnsQueries) * 100)) + '%' }"
                    ></div>
                  </div>
                </div>
              </router-link>
              <div v-if="topDnsDomains.length === 0" class="py-6 text-center text-slate-400 italic text-xs">
                No DNS queries recorded in the last 24h.
              </div>
            </template>
          </div>
        </template>
      </Card>

      <!-- Top Apps (DNS) -->
      <Card
        :pt="{
          root: 'dashboard-card-lg overflow-hidden',
          body: 'p-3',
          content: 'p-0'
        }"
      >
        <template #content>
          <div class="flex items-center justify-between mb-2.5">
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Top Apps <span
                class="text-[10px] font-normal text-slate-400 ml-1">(24h)</span></h2>
            <router-link to="/analytics?tab=dns"
              class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline">
              View all
            </router-link>
          </div>

          <div class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/70 dark:border-slate-700/60 rounded-lg overflow-hidden">
            <template v-if="loading && topApps.length === 0">
              <div v-for="i in 5" :key="'skel-app-' + i" class="flex items-center gap-2.5 px-2.5 py-1.5">
                <Skeleton width="1.5rem" height="1.5rem" borderRadius="6px" />
                <div class="flex-1 space-y-1">
                  <Skeleton width="55%" height="0.625rem" />
                  <Skeleton width="35%" height="0.5rem" />
                </div>
                <Skeleton width="2.5rem" height="0.625rem" />
              </div>
            </template>
            <template v-else>
              <router-link
                v-for="(app, idx) in topApps"
                :key="app.app"
                to="/analytics?tab=dns"
                class="block px-2.5 py-1.5 bg-white dark:bg-slate-900/20 hover:bg-slate-50 dark:hover:bg-slate-700/40 transition-colors group"
              >
                <div class="flex items-center gap-2">
                  <div class="w-6 h-6 p-1 bg-slate-100 dark:bg-slate-800 rounded-md shrink-0 flex items-center justify-center">
                    <span class="w-2.5 h-2.5 rounded-full" :style="{ backgroundColor: appPalette[idx % appPalette.length] }"></span>
                  </div>
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center justify-between gap-2 leading-tight">
                      <p class="text-xs font-medium text-slate-900 dark:text-white truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                        {{ app.app }}
                      </p>
                      <span class="text-xs font-semibold text-slate-900 dark:text-white tabular-nums shrink-0">
                        {{ app.queries.toLocaleString() }}
                      </span>
                    </div>
                    <div class="flex items-center justify-between gap-2 mt-0.5 text-[10px] text-slate-500 leading-tight min-w-0">
                      <div class="flex items-center gap-1.5 min-w-0 truncate">
                        <span class="px-1 py-0 rounded bg-slate-100 dark:bg-slate-700/80 text-slate-600 dark:text-slate-300 font-medium shrink-0">
                          {{ app.category }}
                        </span>
                        <span class="tabular-nums truncate">~{{ formatAppMinutes(app.active_minutes_est) }}</span>
                      </div>
                      <span v-if="app.blocked > 0" class="text-red-600 dark:text-red-400 font-semibold tabular-nums shrink-0">
                        {{ app.blocked }} blk
                      </span>
                    </div>
                  </div>
                </div>
                <div v-if="maxAppQueries > 0" class="mt-1 ml-8">
                  <div class="h-1 bg-slate-100 dark:bg-slate-700/80 rounded-full overflow-hidden">
                    <div
                      class="h-full rounded-full transition-all duration-500"
                      :style="{
                        width: Math.max(2, Math.round((app.queries / maxAppQueries) * 100)) + '%',
                        backgroundColor: appPalette[idx % appPalette.length]
                      }"
                    ></div>
                  </div>
                </div>
              </router-link>
              <div v-if="topApps.length === 0" class="py-6 text-center text-slate-400 italic text-xs">
                No recognized app traffic in the last 24h.
              </div>
            </template>
          </div>
        </template>
      </Card>
    </div>
  </div>
</template>

<script setup>
import ErrorBanner from '@/components/ErrorBanner.vue'
import UptimeStripCard from '@/components/dashboard/UptimeStripCard.vue'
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
import { formatRelativeTime, parseUTC, DateTime } from '@/utils/date'
import { useWebSockets } from '@/composables/useWebSockets'
import { useTheme } from '@/composables/useTheme'
import { useIntegrationStore } from '@/stores/integrations'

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
const integrationStore = useIntegrationStore()
const statsLoaded = ref(false)
const wanStatus = ref(null)
const statusSummary = ref(null)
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
const topDnsDomains = ref([])
const topApps = ref([])
const appPalette = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#06b6d4', '#ec4899', '#f43f5e', '#14b8a6']
const maxAppQueries = computed(() => Math.max(0, ...topApps.value.map(a => a.queries || 0)))
const formatAppMinutes = (mins) => {
  if (!mins) return '0m'
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return h > 0 ? `${h}h ${m}m` : `${m}m`
}
const dnsHistory = ref([])
const maxDnsQueries = computed(() => Math.max(0, ...topDnsDomains.value.map(d => d.total_queries || 0)))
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

// Combined dual-axis chart (Traffic + DNS Pulse)
const hiddenSeries = ref(new Set())
const combinedLegend = [
  { key: 'download', label: 'Download', color: '#10b981' },
  { key: 'upload', label: 'Upload', color: '#3b82f6' },
  { key: 'dns_passed', label: 'DNS Passed', color: '#8b5cf6' },
  { key: 'dns_blocked', label: 'DNS Blocked', color: '#ef4444' }
]
const toggleSeries = (key) => {
  const next = new Set(hiddenSeries.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  hiddenSeries.value = next
}

const hasCombinedData = computed(() => trafficData.value.length > 0 || dnsHistory.value.length > 0)

const toPoints = (rows, pick) => {
  const pts = []
  for (const d of rows) {
    const dt = parseUTC(d.timestamp)
    if (!dt || !dt.isValid) continue
    pts.push({ x: dt.toJSDate().getTime(), y: pick(d) })
  }
  return pts.sort((a, b) => a.x - b.x)
}

// Each series plots its own real points on the datetime axis (so outages are bridged like the Analytics page
// and sparse series sit at their true timestamps; no null-fill that would break lines).
const activeCombinedMeta = computed(() => {
  const items = [
    { key: 'download', name: 'Download', type: 'area', color: '#10b981', dash: 0, width: 2, axis: 'bytes',
      data: toPoints(trafficData.value, d => d.download || 0) },
    { key: 'upload', name: 'Upload', type: 'area', color: '#3b82f6', dash: 0, width: 2, axis: 'bytes',
      data: toPoints(trafficData.value, d => d.upload || 0) },
    { key: 'dns_passed', name: 'DNS Passed', type: 'line', color: '#8b5cf6', dash: 4, width: 2, axis: 'dns',
      data: toPoints(dnsHistory.value, d => Math.max(0, (d.total || 0) - (d.blocked || 0))) },
    { key: 'dns_blocked', name: 'DNS Blocked', type: 'line', color: '#ef4444', dash: 3, width: 1.75, axis: 'dns',
      data: toPoints(dnsHistory.value, d => d.blocked || 0) }
  ].map(s => ({ ...s, nonNullCount: s.data.length }))
  return items.filter(s => !hiddenSeries.value.has(s.key) && s.data.length > 0)
})
const combinedSeries = computed(() =>
  activeCombinedMeta.value.map(({ name, type, data }) => ({ name, type, data }))
)

const combinedChartOptions = computed(() => {
  const meta = activeCombinedMeta.value
  const labelColor = isDark.value ? '#94a3b8' : '#64748b'
  const showBytesAxis = meta.some(s => s.axis === 'bytes')
  const showDnsAxis = meta.some(s => s.axis === 'dns')
  const firstBytesName = meta.find(s => s.axis === 'bytes')?.name
  const firstDnsName = meta.find(s => s.axis === 'dns')?.name

  return {
    chart: {
      id: 'combined-traffic-dns',
      toolbar: { show: false },
      background: 'transparent',
      fontFamily: 'inherit',
      zoom: { enabled: false },
      animations: { enabled: false }
    },
    theme: { mode: isDark.value ? 'dark' : 'light' },
    colors: meta.map(s => s.color),
    stroke: {
      curve: 'smooth',
      width: meta.map(s => s.width),
      dashArray: meta.map(s => s.dash)
    },
    markers: {
      size: meta.map(s => (s.nonNullCount <= 3 ? 4 : 0)),
      strokeWidth: 0
    },
    fill: {
      type: meta.map(s => (s.type === 'area' ? 'gradient' : 'solid')),
      gradient: { opacityFrom: 0.35, opacityTo: 0.04 }
    },
    xaxis: {
      type: 'datetime',
      labels: {
        datetimeUTC: false,
        style: { colors: labelColor, fontSize: '9px', fontWeight: 600 },
        datetimeFormatter: { hour: 'HH:mm' }
      },
      axisBorder: { show: false },
      axisTicks: { show: false }
    },
    yaxis: meta.map(s => {
      if (s.axis === 'bytes') {
        return {
          seriesName: firstBytesName,
          show: showBytesAxis && s.name === firstBytesName,
          labels: {
            style: { colors: labelColor, fontSize: '9px' },
            formatter: (val) => formatBytes(val, 0)
          }
        }
      }
      return {
        seriesName: firstDnsName,
        opposite: true,
        show: showDnsAxis && s.name === firstDnsName,
        labels: {
          style: { colors: labelColor, fontSize: '9px' },
          formatter: (val) => `${Math.round(val)}`
        }
      }
    }),
    dataLabels: { enabled: false },
    legend: { show: false },
    grid: {
      borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)',
      strokeDashArray: 4,
      xaxis: { lines: { show: true } },
      yaxis: { lines: { show: true } }
    },
    tooltip: {
      theme: isDark.value ? 'dark' : 'light',
      shared: true,
      intersect: false,
      x: { format: 'HH:mm' },
      y: {
        formatter: (val, { seriesIndex }) => {
          const s = meta[seriesIndex]
          if (val == null) return 'â€”'
          return s?.axis === 'dns' ? `${Math.round(val)} queries` : formatBytes(val)
        }
      }
    }
  }
})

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
      api.get('/events/?limit=8'),
      api.get('/analytics/top-devices?limit=8'),
      api.get('/analytics/dns/traffic?range=24h')
    ])
    api.get('/wan/status').then(r => { wanStatus.value = r.data }).catch(() => {})
    api.get('/status-page').then(r => { statusSummary.value = r.data }).catch(() => {})
    api.get('/analytics/dns/root-domains?range=24h&limit=8').then(r => { topDnsDomains.value = Array.isArray(r.data) ? r.data : [] }).catch(() => {})
    api.get('/analytics/dns/apps', { params: { range: '24h', limit: 8, tz_offset: Math.trunc(DateTime.now().offset) } }).then(r => { topApps.value = Array.isArray(r.data?.apps) ? r.data.apps : [] }).catch(() => {})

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
