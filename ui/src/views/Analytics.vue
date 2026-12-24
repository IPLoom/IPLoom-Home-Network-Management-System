<template>
    <div class="space-y-4 min-w-0 overflow-x-clip">
        <!-- Row 1: Header + View Navigation -->
        <div class="page-header flex-col lg:flex-row lg:items-center !mb-2">
            <div>
                <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Network Analytics</h1>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Traffic insights, DNS security, heatmaps, and WAN health
                </p>
            </div>

            <!-- Primary View Switcher -->
            <div class="seg-tabs">
                <button @click="currentView = 'traffic'"
                    class="seg-tab"
                    :class="{ 'seg-tab-active': currentView === 'traffic' }">
                    <Activity class="w-3.5 h-3.5" />
                    Traffic
                </button>
                <button @click="currentView = 'dns'"
                    class="seg-tab"
                    :class="{ 'seg-tab-active': currentView === 'dns' }">
                    <ShieldCheck class="w-3.5 h-3.5" />
                    DNS Security
                </button>
                <button @click="currentView = 'heatmaps'"
                    class="seg-tab"
                    :class="{ 'seg-tab-active': currentView === 'heatmaps' }">
                    <Activity class="w-3.5 h-3.5" />
                    Heatmaps
                </button>
                <button @click="currentView = 'wan'"
                    class="seg-tab"
                    :class="{ 'seg-tab-active': currentView === 'wan' }">
                    <Globe class="w-3.5 h-3.5" />
                    WAN
                </button>
                <button @click="currentView = 'services'"
                    class="seg-tab"
                    :class="{ 'seg-tab-active': currentView === 'services' }">
                    <Server class="w-3.5 h-3.5" />
                    Services
                </button>
            </div>
        </div>

        <!-- Row 2: Dedicated Time Range Filter Strip (All 1-click pills + Custom From/To) -->
        <div v-if="(localConfigured && currentView === 'traffic') || (dnsConfigured && currentView === 'dns') || currentView === 'heatmaps' || currentView === 'wan'"
            class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-white dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700/80 shadow-sm">
            <div class="flex flex-wrap items-center gap-2 min-w-0">
                <span class="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 shrink-0">
                    <Clock class="w-3.5 h-3.5" />
                    Range
                </span>
                <div class="inline-flex flex-wrap items-center gap-0.5 p-0.5 rounded-md bg-slate-100 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-700/70">
                    <button v-for="r in presetRanges" :key="r.value" type="button"
                        @click="selectPresetRange(r.value)"
                        class="h-6 px-2.5 rounded text-[11px] font-medium transition-all cursor-pointer border-none"
                        :class="timeRange === r.value && !showCustomPicker
                            ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-semibold shadow-sm'
                            : 'bg-transparent text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-white/60 dark:hover:bg-slate-800/60'">
                        {{ r.label }}
                    </button>
                    <button type="button" @click="showCustomPicker = !showCustomPicker"
                        class="h-6 px-2.5 rounded text-[11px] font-medium transition-all cursor-pointer border-none"
                        :class="showCustomPicker || isCustomActive
                            ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-semibold shadow-sm'
                            : 'bg-transparent text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-white/60 dark:hover:bg-slate-800/60'">
                        {{ isCustomActive && !showCustomPicker ? `${customFrom} → ${customTo}` : 'Custom' }}
                    </button>
                </div>
            </div>

            <!-- Inline Custom From / To Date Picker -->
            <div v-if="showCustomPicker" class="flex flex-wrap items-center gap-1.5">
                <input type="date" v-model="customFrom" aria-label="From date"
                    class="h-7 px-2 rounded-md text-[11px] border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 text-slate-700 dark:text-slate-200 outline-none focus:border-slate-400 font-mono" />
                <span class="text-slate-400 text-[11px]">to</span>
                <input type="date" v-model="customTo" aria-label="To date"
                    class="h-7 px-2 rounded-md text-[11px] border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 text-slate-700 dark:text-slate-200 outline-none focus:border-slate-400 font-mono" />
                <button type="button" @click="applyCustomRange" :disabled="!customFrom || !customTo"
                    class="h-7 px-3 rounded-md text-[11px] font-semibold bg-slate-900 dark:bg-white text-white dark:text-slate-900 hover:opacity-90 disabled:opacity-40 transition-opacity cursor-pointer">
                    Apply
                </button>
            </div>
        </div>

        <!-- View Container -->
        <div v-if="currentView === 'dns'">
            <div v-if="dnsConfigured" class="space-y-4">
                <!-- DNS KPIs -->
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
                    <!-- Total Queries -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Total Queries</span>
                            <div class="p-1.5 bg-blue-500/10 rounded-lg">
                                <Activity class="h-3.5 w-3.5 text-blue-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2">{{ dnsStats.total_queries.toLocaleString() }}</div>
                    </div>

                    <!-- Blocked -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Blocked Queries</span>
                            <div class="p-1.5 bg-red-500/10 rounded-lg">
                                <ShieldAlert class="h-3.5 w-3.5 text-red-500" />
                            </div>
                        </div>
                        <div class="heading-xl !text-red-600 dark:!text-red-400 mt-2">{{ dnsStats.blocked_queries.toLocaleString() }}</div>
                    </div>

                    <!-- Block Rate -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Block Rate</span>
                            <div class="p-1.5 bg-amber-500/10 rounded-lg">
                                <ShieldCheck class="h-3.5 w-3.5 text-amber-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2">{{ dnsStats.block_percentage }}%</div>
                    </div>

                    <!-- Avg Response -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Avg Response</span>
                            <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
                                <Clock class="h-3.5 w-3.5 text-slate-700 dark:text-slate-300" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2">{{ dnsStats.avg_response_time }} ms</div>
                    </div>
                </div>

                <!-- DNS Traffic Chart -->
                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div
                        class="lg:col-span-3 card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-6">DNS Traffic</h3>
                        <div class="h-[350px]">
                            <apexchart type="area" height="100%" :options="dnsChartOptions"
                                :series="dnsTrafficSeries" />
                        </div>
                    </div>
                </div>

                <!-- Top Lists -->
                <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <!-- Top Blocked Domains -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div
                            class="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                            <h3 class="text-base font-semibold text-slate-900 dark:text-white">Top Blocked Domains</h3>
                            <div class="flex items-center gap-2">
                                <button aria-label="Next page" @click="changeDnsPage('blocked', -1)" :disabled="dnsPage.blocked === 1"
                                    class="pagination-btn !p-1.5">
                                    <ChevronLeft class="w-4 h-4" />
                                </button>
                                <span class="text-xs font-semibold px-3 py-1.5 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 rounded-lg">Page {{ dnsPage.blocked }}</span>
                                <button aria-label="Next page" @click="changeDnsPage('blocked', 1)"
                                    :disabled="topBlockedDomains.length < dnsLimit"
                                    class="pagination-btn !p-1.5">
                                    <ChevronRight class="w-4 h-4" />
                                </button>
                            </div>
                        </div>
                        <div class="flex-1 p-4 space-y-3">
                            <div v-for="(domain, idx) in topBlockedDomains" :key="idx" class="flex items-center gap-3">
                                <div class="w-6 text-center text-xs font-bold text-slate-400">#{{ ((dnsPage.blocked - 1)
                                    * dnsLimit) + idx + 1 }}</div>
                                <div class="flex-1 min-w-0">
                                    <div class="flex justify-between">
                                        <span class="text-sm font-medium text-red-600 dark:text-red-400 truncate"
                                            :title="domain.domain">{{ domain.domain }}</span>
                                        <span class="text-xs font-mono text-slate-500">{{ domain.count }}</span>
                                    </div>
                                    <div class="flex justify-between items-end">
                                        <div class="text-[10px] text-slate-400">
                                            {{ domain.category || 'Uncategorized' }}
                                        </div>
                                        <div
                                            class="flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-900/20 border border-blue-100 dark:border-blue-800 text-[10px] font-bold text-blue-700 dark:text-blue-300 shadow-sm">
                                            <component :is="getIcon(domain.top_client_icon || domain.top_client_type)"
                                                class="w-3 h-3" />
                                            <span>{{ domain.top_client_name }}</span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                            <div v-if="topBlockedDomains.length === 0" class="text-center text-sm text-slate-500 py-4">
                                No blocked domains</div>
                        </div>
                    </div>

                    <!-- Top Allowed Domains -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div
                            class="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                            <h3 class="text-base font-semibold text-slate-900 dark:text-white">Top Queried Domains</h3>
                            <div class="flex items-center gap-2">
                                <button aria-label="Next page" @click="changeDnsPage('allowed', -1)" :disabled="dnsPage.allowed === 1"
                                    class="pagination-btn !p-1.5">
                                    <ChevronLeft class="w-4 h-4" />
                                </button>
                                <span class="text-xs font-semibold px-3 py-1.5 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 rounded-lg">Page {{ dnsPage.allowed }}</span>
                                <button aria-label="Next page" @click="changeDnsPage('allowed', 1)"
                                    :disabled="topAllowedDomains.length < dnsLimit"
                                    class="pagination-btn !p-1.5">
                                    <ChevronRight class="w-4 h-4" />
                                </button>
                            </div>
                        </div>
                        <div class="flex-1 p-4 space-y-3">
                            <div v-for="(domain, idx) in topAllowedDomains" :key="idx" class="flex items-center gap-3">
                                <div class="w-6 text-center text-xs font-bold text-slate-400">#{{ ((dnsPage.allowed - 1)
                                    * dnsLimit) + idx + 1 }}</div>
                                <div class="flex-1 min-w-0">
                                    <div class="flex justify-between">
                                        <span class="text-sm font-medium text-slate-700 dark:text-slate-200 truncate"
                                            :title="domain.domain">{{ domain.domain }}</span>
                                        <span class="text-xs font-mono text-slate-500">{{ domain.count }}</span>
                                    </div>
                                    <div class="flex justify-between items-end">
                                        <div class="text-[10px] text-slate-400">
                                            {{ domain.category || 'Uncategorized' }}
                                        </div>
                                        <div
                                            class="flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-900/20 border border-blue-100 dark:border-blue-800 text-[10px] font-bold text-blue-700 dark:text-blue-300 shadow-sm">
                                            <component :is="getIcon(domain.top_client_icon || domain.top_client_type)"
                                                class="w-3 h-3" />
                                            <span>{{ domain.top_client_name }}</span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                            <div v-if="topAllowedDomains.length === 0" class="text-center text-sm text-slate-500 py-4">
                                No queries recorded</div>
                        </div>
                    </div>
                </div>

                <!-- Bottom DNS Row: Query Types & Risky Devices -->
                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <!-- Query Type Distribution -->
                    <div
                        class="card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-4">Query Types</h3>
                        <div class="h-[300px] flex items-center justify-center">
                            <div v-if="queryTypeSeries.length === 0" class="text-sm text-slate-400">No data</div>
                            <apexchart v-else type="donut" width="100%" height="300" :options="queryTypeOptions"
                                :series="queryTypeSeries" />
                        </div>
                    </div>

                    <!-- Risky Devices (High Block Rate) -->
                    <div class="lg:col-span-2 card-base !p-0 shadow-sm flex flex-col">
                        <div
                            class="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                            <div>
                                <h3 class="text-base font-semibold text-slate-900 dark:text-white">Risky Clients</h3>
                                <p class="text-[10px] text-slate-400 uppercase font-bold">Highest block rate (min 10
                                    queries)</p>
                            </div>
                            <ShieldAlert class="w-5 h-5 text-red-500 opacity-50" />
                        </div>
                        <div class="flex-1 p-4">
                            <div v-if="riskyDevices.length > 0" class="space-y-4">
                                <div v-for="device in riskyDevices" :key="device.id"
                                    class="flex items-center gap-4 group">
                                    <div class="icon-box-sm">
                                        <component :is="getIcon(device.icon || 'help-circle')" class="w-5 h-5" />
                                    </div>
                                    <div class="flex-1 min-w-0">
                                        <div class="flex justify-between mb-1">
                                            <span
                                                class="text-sm font-bold text-slate-700 dark:text-slate-200 truncate">{{
                                                    device.name }}</span>
                                            <span class="text-xs font-bold text-red-600 dark:text-red-400">{{
                                                device.block_rate }}% Blocked</span>
                                        </div>
                                        <div
                                            class="w-full h-1.5 bg-slate-100 dark:bg-slate-700 rounded-full overflow-hidden">
                                            <div class="h-full bg-red-500 rounded-full"
                                                :style="{ width: `${device.block_rate}%` }"></div>
                                        </div>
                                        <div class="flex justify-between mt-1 text-[10px] text-slate-400">
                                            <span>{{ device.ip }}</span>
                                            <span>{{ device.blocked }} of {{ device.total }} queries blocked</span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                            <div v-else class="py-12 text-center text-sm text-slate-500 italic">
                                No high-risk clients detected
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Top Clients (Chart) - Full Width -->
                <div class="grid grid-cols-1 gap-6">
                    <div
                        class="card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-4">Top Clients (DNS
                            Queries)
                        </h3>
                        <div class="h-[350px]">
                            <apexchart type="bar" height="100%" :options="dnsBarOptions" :series="dnsClientsSeries" />
                        </div>
                    </div>
                </div>

                <!-- Deep DNS Insights -->
                <DnsHealthPanel :time-range="timeRange" />
                <DnsAnomaliesPanel :time-range="timeRange" />
                <DnsRootDomainsTable :time-range="timeRange" />
                <DnsAppUsagePanel :time-range="timeRange" />
            </div>
            <div v-else
                class="premium-card !p-8 !rounded-lg text-center max-w-2xl mx-auto mt-12">
                <div
                    class="w-16 h-16 bg-slate-50 dark:bg-slate-700/50 rounded-full flex items-center justify-center mx-auto mb-4">
                    <ShieldCheck class="w-8 h-8 text-slate-400" />
                </div>
                <h2 class="text-lg font-semibold text-slate-900 dark:text-white mb-2">
                    {{ !configStatus.adguard.enabled ? 'AdGuard Integration Disabled' : 'AdGuard Integration Required'
                    }}
                </h2>
                <p v-if="configStatus.adguard.error"
                    class="text-red-500 dark:text-red-400 text-sm mb-4 bg-red-50 dark:bg-red-900/20 p-3 rounded-lg border border-red-100 dark:border-red-800/30">
                    <span class="font-bold">Error:</span> {{ configStatus.adguard.error }}
                </p>
                <p v-else class="text-slate-500 dark:text-slate-400 text-sm mb-6 max-w-md mx-auto">
                    {{ !configStatus.adguard.enabled ? 'Enable the AdGuard integration in settings to view DNS analytics.' : 'To view DNS analytics, connect your AdGuard Home instance.' }}
                </p>
                <router-link to="/settings" class="btn-primary">
                    <Settings class="w-4 h-4" />
                    {{ configStatus.adguard.error || !configStatus.adguard.enabled ? 'Fix in Settings' : 'Configure AdGuard' }}
                </router-link>
            </div>
        </div>

        <div v-else-if="currentView === 'wan'" class="space-y-4">
            <WanHealthPanel :time-range="timeRange" />
        </div>

        <div v-else-if="currentView === 'services'" class="space-y-4">
            <ServiceMonitorsPanel />
        </div>

        <div v-else-if="currentView === 'traffic'" class="space-y-4">
            <!-- Existing Traffic Dashboard Content (Wrapper) -->

            <!-- Not Configured State -->
            <div v-if="!loading && !localConfigured"
                class="premium-card !p-8 !rounded-lg text-center max-w-2xl mx-auto mt-12">
                <div
                    class="w-16 h-16 bg-slate-50 dark:bg-slate-700/50 rounded-full flex items-center justify-center mx-auto mb-4">
                    <Router class="w-8 h-8 text-slate-400" />
                </div>
                <h2 class="text-lg font-semibold text-slate-900 dark:text-white mb-2">
                    {{ !configStatus.openwrt.enabled ? 'OpenWRT Integration Disabled' : 'OpenWRT Integration Required'
                    }}
                </h2>
                <p v-if="configStatus.openwrt.error"
                    class="text-red-500 dark:text-red-400 text-sm mb-4 bg-red-50 dark:bg-red-900/20 p-3 rounded-lg border border-red-100 dark:border-red-800/30">
                    <span class="font-bold">Error:</span> {{ configStatus.openwrt.error }}
                </p>
                <p v-else class="text-slate-500 dark:text-slate-400 text-sm mb-6 max-w-md mx-auto">
                    {{ !configStatus.openwrt.enabled ? 'Enable the OpenWRT integration in settings to view traffic analytics.' : 'To view traffic analytics, you need to connect your OpenWRT router and install the nlbwmon package.' }}
                </p>
                <router-link to="/settings" class="btn-primary">
                    <Settings class="w-4 h-4" />
                    {{ configStatus.openwrt.error || !configStatus.openwrt.enabled ? 'Fix in Settings' : 'Configure OpenWRT' }}
                </router-link>

                <div class="mt-8 pt-8 border-t border-slate-100 dark:border-slate-700 text-left">
                    <p class="text-xs font-semibold text-slate-900 dark:text-white uppercase tracking-wider mb-3">Quick
                        Setup Guide</p>
                    <ol class="space-y-2 text-sm text-slate-600 dark:text-slate-400 list-decimal pl-4">
                        <li>SSH into your OpenWRT router</li>
                        <li>Run: <code
                                class="bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded font-mono text-xs">opkg update && opkg install nlbwmon</code>
                        </li>
                        <li>Go to Settings > Integrations in this app</li>
                        <li>Enter your router IP and credentials</li>
                    </ol>
                </div>
            </div>

            <!-- Dashboard -->
            <div v-else-if="!loading" class="space-y-4">

                <!-- Key Metrics (matches DNS Security & WAN tabs) -->
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
                    <!-- Total Download -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Total Download</span>
                            <div class="p-1.5 bg-emerald-500/10 rounded-lg">
                                <Download class="h-3.5 w-3.5 text-emerald-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2 tabular-nums">{{ formatBytes(trafficTotals.download) }}</div>
                    </div>

                    <!-- Total Upload -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Total Upload</span>
                            <div class="p-1.5 bg-blue-500/10 rounded-lg">
                                <Upload class="h-3.5 w-3.5 text-blue-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2 tabular-nums">{{ formatBytes(trafficTotals.upload) }}</div>
                    </div>

                    <!-- Active Devices -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Active Devices</span>
                            <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
                                <Users class="h-3.5 w-3.5 text-slate-700 dark:text-slate-300" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2 tabular-nums">{{ trafficTotals.active_devices }}</div>
                    </div>

                    <!-- Avg Throughput -->
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Avg Throughput</span>
                            <div class="p-1.5 bg-amber-500/10 rounded-lg">
                                <Activity class="h-3.5 w-3.5 text-amber-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2 tabular-nums">{{ calculateAvgThroughput() }}</div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <!-- Main Traffic Chart -->
                    <div
                        class="lg:col-span-3 card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-6">Traffic Overview</h3>
                        <div class="h-[350px]">
                            <apexchart type="area" height="100%" :options="chartOptions" :series="chartSeries" />
                        </div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <!-- Top Consumers List (Moved here, resized) -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div class="p-6 border-b border-slate-100 dark:border-slate-700">
                            <h3 class="text-base font-semibold text-slate-900 dark:text-white">Top Consumers</h3>
                        </div>
                        <div class="flex-1 overflow-y-auto max-h-[350px] p-4 space-y-4 custom-scrollbar">
                            <div v-for="(device, idx) in topDevices" :key="device.id"
                                class="flex items-center gap-3 group">
                                <div class="w-6 text-center text-xs font-bold text-slate-400">#{{ idx + 1 }}</div>
                                <div class="icon-box-sm">
                                    <component :is="getIcon(device.icon || 'help-circle')" class="w-5 h-5" />
                                </div>
                                <div class="flex-1 min-w-0">
                                    <div class="flex justify-between mb-1">
                                        <span class="text-sm font-medium text-slate-700 dark:text-slate-200 truncate">{{
                                            device.name }}</span>
                                        <span class="text-xs font-semibold text-slate-900 dark:text-white">{{
                                            formatBytes(device.total) }}</span>
                                    </div>
                                    <div
                                        class="w-full h-1.5 bg-slate-100 dark:bg-slate-700 rounded-full overflow-hidden">
                                        <div class="h-full bg-blue-500 rounded-full"
                                            :style="{ width: `${Math.round(getUsagePercent(device.total))}%` }"></div>
                                    </div>
                                    <div class="flex justify-between mt-1 text-[10px] text-slate-400">
                                        <span>↓ {{ formatBytes(device.download) }}</span>
                                        <span>↑ {{ formatBytes(device.upload) }}</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Vendor Distribution (Moved next to Top Consumers) -->
                    <div
                        class="card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-4">Vendor Distribution
                            (Count)
                        </h3>
                        <div class="h-[350px] flex items-center justify-center">
                            <apexchart type="donut" height="300" :options="donutOptions" :series="vendorSeries" />
                        </div>
                    </div>
                </div>

                <!-- Bottom Row: Category Usage & Device Types -->
                <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <!-- Usage by Category (Traffic) -->
                    <div class="card-base !p-6 shadow-sm flex flex-col">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-2">Traffic Volume by
                            Category
                        </h3>
                        <p class="text-sm text-slate-500 dark:text-slate-400 mb-4">Total data consumed by device type
                        </p>
                        <div class="flex-1 min-h-[300px] flex items-center justify-center">
                            <div v-if="categorySeries.length === 0" class="text-sm text-slate-400">No data available
                            </div>
                            <apexchart v-else type="donut" width="100%" height="300" :options="categoryOptions"
                                :series="categorySeries" />
                        </div>
                    </div>

                    <!-- Device Types (Count) -->
                    <div
                        class="card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-2">Device Count by Category
                        </h3>
                        <p class="text-sm text-slate-500 dark:text-slate-400 mb-4">Number of devices per type</p>
                        <div class="h-[300px]">
                            <apexchart type="bar" height="100%" :options="barOptions" :series="typeSeries" />
                        </div>
                    </div>
                </div>

                <!-- Data by App & Website (Bytes from conntrack + DNS cache) -->
                <AppDataUsagePanel :time-range="timeRange" />

            </div>

            <!-- Loading State (Skeletons matching KPI + Chart layout) -->
            <div v-else class="space-y-6">
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
                    <div v-for="i in 4" :key="i" class="card-base space-y-3">
                        <div class="flex items-center justify-between">
                            <Skeleton width="2.25rem" height="2.25rem" borderRadius="8px" />
                            <Skeleton width="4.5rem" height="1.25rem" borderRadius="6px" />
                        </div>
                        <Skeleton width="60%" height="2rem" borderRadius="6px" />
                        <Skeleton width="45%" height="0.75rem" borderRadius="4px" />
                    </div>
                </div>
                <div class="card-base !p-6 space-y-4">
                    <Skeleton width="10rem" height="1.25rem" borderRadius="6px" />
                    <Skeleton width="100%" height="320px" borderRadius="8px" />
                </div>
            </div>
        </div>

        <div v-else-if="currentView === 'heatmaps'">
            <HeatmapsTab :time-range="timeRange" />
        </div>

    </div>
</template>

<script setup>
import { useRoute, useRouter } from 'vue-router'
import { ref, reactive, onMounted, watch, computed } from 'vue'
import api from '@/utils/api'
import { DateTime } from 'luxon'
import { useNotifications } from '@/composables/useNotifications'
import { useTheme } from '@/composables/useTheme'
import { parseUTC } from '@/utils/date'
import { getIcon } from '@/utils/icons'
import {
    Router, Settings, Download, Upload, Users, Activity, ShieldCheck, ChevronLeft, ChevronRight, ShieldAlert,
    CheckCircle, Unlock, Lock, Clock, Globe, Server
} from 'lucide-vue-next'
import { formatBytes } from '@/utils/format'
import Skeleton from 'primevue/skeleton'
import DnsHealthPanel from '@/components/analytics/DnsHealthPanel.vue'
import DnsAnomaliesPanel from '@/components/analytics/DnsAnomaliesPanel.vue'
import DnsRootDomainsTable from '@/components/analytics/DnsRootDomainsTable.vue'
import DnsAppUsagePanel from '@/components/analytics/DnsAppUsagePanel.vue'
import AppDataUsagePanel from '@/components/analytics/AppDataUsagePanel.vue'
import WanHealthPanel from '@/components/analytics/WanHealthPanel.vue'
import ServiceMonitorsPanel from '@/components/analytics/ServiceMonitorsPanel.vue'
import HeatmapsTab from '@/components/analytics/HeatmapsTab.vue'

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')
const loading = ref(true)
const localConfigured = ref(false)
const dnsConfigured = ref(false)
const configStatus = reactive({
    openwrt: { enabled: true, verified: true, error: null },
    adguard: { enabled: true, verified: true, error: null }
})
const route = useRoute()
const router = useRouter()
const validAnalyticsViews = ['traffic', 'dns', 'heatmaps', 'wan', 'services']
if (route.query.tab === 'security') router.replace('/security')
const currentView = ref(validAnalyticsViews.includes(route.query.tab) ? route.query.tab : 'traffic')
watch(currentView, (tab) => {
    if (route.query.tab !== tab) {
        router.replace({ query: { ...route.query, tab } })
    }
})
watch(() => route.query.tab, (tab) => {
    if (validAnalyticsViews.includes(tab) && currentView.value !== tab) {
        currentView.value = tab
    }
})
const timeRange = ref('7d')
const presetRanges = [
    { value: '24h', label: '24H' },
    { value: 'yesterday', label: 'Yest' },
    { value: '7d', label: '7D' },
    { value: '30d', label: '30D' },
    { value: '3m', label: '3M' },
    { value: 'mtd', label: 'MTD' },
    { value: 'last_month', label: 'Last M' },
    { value: 'ytd', label: 'YTD' },
    { value: '1y', label: '1Y' },
    { value: 'all', label: 'All' },
]
const showCustomPicker = ref(false)
const customFrom = ref(DateTime.now().minus({ days: 7 }).toISODate())
const customTo = ref(DateTime.now().toISODate())
const isCustomActive = computed(() => typeof timeRange.value === 'string' && timeRange.value.startsWith('custom:'))

const selectPresetRange = (val) => {
    showCustomPicker.value = false
    timeRange.value = val
}

const applyCustomRange = () => {
    if (!customFrom.value || !customTo.value) return
    timeRange.value = `custom:${customFrom.value},${customTo.value}`
    showCustomPicker.value = false
}

const trafficTotals = ref({ download: 0, upload: 0, active_devices: 0 })
const topDevices = ref([])

const chartSeries = ref([])
const vendorSeries = ref([])
const categorySeries = ref([])
const typeSeries = ref([])

// getIcon is now imported from @/utils/icons

// ...

// Check Config
const checkConfig = async () => {
    try {
        const res = await api.get('/integrations/openwrt/config')
        configStatus.openwrt.enabled = res.data.enabled !== false
        configStatus.openwrt.verified = res.data.verified
        configStatus.openwrt.error = res.data.error
        localConfigured.value = configStatus.openwrt.verified && configStatus.openwrt.enabled
    } catch (e) {
        localConfigured.value = false
    }

    const [agRes, phRes] = await Promise.allSettled([
        api.get('/integrations/adguard/config'),
        api.get('/integrations/pihole/config'),
    ])
    let agOk = false
    if (agRes.status === 'fulfilled' && agRes.value.data) {
        configStatus.adguard.enabled = agRes.value.data.enabled !== false
        configStatus.adguard.verified = agRes.value.data.verified
        configStatus.adguard.error = agRes.value.data.error
        agOk = Boolean(configStatus.adguard.verified && configStatus.adguard.enabled)
    }
    const phOk = phRes.status === 'fulfilled' && Boolean(phRes.value.data?.verified && phRes.value.data?.enabled !== false)
    dnsConfigured.value = agOk || phOk
}

const usagePage = ref(1)
const usageTotalPages = ref(1)
const usageDevices = ref([])
const usageLoading = ref(false)

const fetchUsageDetails = async () => {
    usageLoading.value = true
    try {
        const res = await api.get(`/analytics/usage-details?range=${timeRange.value}&page=${usagePage.value}&limit=10`)
        usageDevices.value = res.data.items || []
        usageTotalPages.value = res.data.pages || 1
    } catch (e) {
        console.error("Failed to load usage details", e)
    } finally {
        usageLoading.value = false
    }
}

const changeUsagePage = (delta) => {
    const newPage = usagePage.value + delta
    if (newPage >= 1 && newPage <= usageTotalPages.value) {
        usagePage.value = newPage
        fetchUsageDetails()
    }
}

const fetchData = async () => {
    // Dispatch based on current view
    if (currentView.value === 'traffic') {
        if (localConfigured.value) await fetchTrafficData()
        else loading.value = false
    } else if (currentView.value === 'dns') {
        if (dnsConfigured.value) await fetchDnsData()
        else loading.value = false
    } else if (currentView.value === 'heatmaps' || currentView.value === 'wan') {
        loading.value = false
    }
}

const fetchTrafficData = async () => {
    // Renaming original fetchData to fetchTrafficData
    // Logic stays same mostly, just moving it here
    loading.value = true
    try {
        // Parallel Fetch (Top Consumers Limit reduced to 5)
        const [trafficRes, topRes, distRes, catRes] = await Promise.all([
            api.get(`/analytics/traffic?range=${timeRange.value}`),
            api.get(`/analytics/top-devices?range=${timeRange.value}&limit=5`),
            api.get(`/analytics/distribution?range=${timeRange.value}`),
            api.get(`/analytics/category-usage?range=${timeRange.value}`)
        ])

        // Process Traffic
        trafficTotals.value = trafficRes.data.totals
        const series = trafficRes.data.series
        chartSeries.value = [
            { name: 'Download', data: series.map(d => [parseUTC(d.timestamp).toJSDate().getTime(), d.download]) },
            { name: 'Upload', data: series.map(d => [parseUTC(d.timestamp).toJSDate().getTime(), d.upload]) }
        ]

        // Process Top Devices (Top 5 for widget)
        topDevices.value = topRes.data

        // Process Distribution
        vendorSeries.value = distRes.data.vendors.map(v => v.value)
        typeSeries.value = [{ name: 'Devices', data: distRes.data.types.map(t => t.value) }]

        // Process Category Usage
        categorySeries.value = catRes.data.map(c => c.total)

        // Update Options
        updateChartOptions(distRes.data, topRes.data, catRes.data)

        // Fetch paginated table
        await fetchUsageDetails()

    } catch (e) {
        console.error("Failed to load analytics", e)
    } finally {
        loading.value = false
    }
}

// Reactive refs for dynamic chart options
const vendorLabels = ref([])
const typeCategories = ref([])
const categoryLabels = ref([])
const dnsClientNames = ref([])
const queryTypeLabels = ref([])

// Chart Options
const commonOptions = computed(() => ({
    chart: { toolbar: { show: false }, fontFamily: 'inherit', background: 'transparent' },
    theme: { mode: isDark.value ? 'dark' : 'light' },
    stroke: { curve: 'smooth', width: 2 },
    xaxis: {
        type: 'datetime',
        tooltip: { enabled: false },
        axisBorder: { show: false },
        axisTicks: { show: false },
        labels: {
            datetimeUTC: false,
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px', fontWeight: 500 }
        }
    },
    yaxis: {
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px', fontWeight: 500 }
        }
    },
    grid: {
        borderColor: isDark.value ? 'rgba(148, 163, 184, 0.18)' : 'rgba(148, 163, 184, 0.35)',
        strokeDashArray: 4,
        xaxis: { lines: { show: true } },
        yaxis: { lines: { show: true } },
        padding: { top: 0, right: 0, bottom: 0, left: 10 }
    },
    colors: ['#10b981', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899'],
    dataLabels: { enabled: false },
    tooltip: { theme: isDark.value ? 'dark' : 'light' },
    legend: {
        position: 'top',
        labels: { colors: isDark.value ? '#94a3b8' : '#64748b' }
    }
}))

const chartOptions = computed(() => ({
    ...commonOptions.value,
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'dd MMM HH:mm' } },
    yaxis: {
        ...commonOptions.value.yaxis,
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px', fontWeight: 500 },
            formatter: (val) => formatBytes(val, 0)
        }
    },
    fill: { type: 'gradient', gradient: { opacityFrom: 0.4, opacityTo: 0.05 } }
}))

const dnsChartOptions = computed(() => ({
    ...commonOptions.value,
    tooltip: { theme: isDark.value ? 'dark' : 'light', x: { format: 'dd MMM HH:mm' } },
    yaxis: {
        ...commonOptions.value.yaxis,
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px', fontWeight: 500 },
            formatter: (val) => Math.round(val).toLocaleString()
        }
    },
    colors: ['#10b981', '#ef4444'], // Green for Passed, Red for Blocked
    fill: { type: 'gradient', gradient: { opacityFrom: 0.4, opacityTo: 0.05 } }
}))

const donutOptions = computed(() => ({
    ...commonOptions.value,
    chart: { type: 'donut', fontFamily: 'inherit', background: 'transparent' },
    plotOptions: { pie: { donut: { size: '65%' } } },
    stroke: { show: false },
    labels: vendorLabels.value,
    dataLabels: { enabled: false },
    legend: { position: 'bottom', labels: { colors: isDark.value ? '#94a3b8' : '#64748b' } }
}))

const categoryOptions = computed(() => ({
    ...commonOptions.value,
    chart: { type: 'donut', fontFamily: 'inherit', background: 'transparent' },
    plotOptions: { pie: { donut: { size: '65%' } } },
    stroke: { show: false },
    labels: categoryLabels.value,
    colors: ['#6366f1', '#8b5cf6', '#d946ef', '#f43f5e', '#f97316'],
    dataLabels: { enabled: false },
    legend: { position: 'bottom', labels: { colors: isDark.value ? '#94a3b8' : '#64748b' } },
    tooltip: {
        theme: isDark.value ? 'dark' : 'light',
        y: { formatter: (val) => formatBytes(val) }
    }
}))

const queryTypeOptions = computed(() => ({
    ...commonOptions.value,
    chart: { type: 'donut', fontFamily: 'inherit', background: 'transparent' },
    plotOptions: { pie: { donut: { size: '65%' } } },
    stroke: { show: false },
    labels: queryTypeLabels.value,
    colors: ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#06b6d4'],
    dataLabels: { enabled: false },
    legend: { position: 'bottom', labels: { colors: isDark.value ? '#94a3b8' : '#64748b' } },
    tooltip: {
        theme: isDark.value ? 'dark' : 'light',
        y: { formatter: (val) => val.toLocaleString() }
    }
}))

const barOptions = computed(() => ({
    ...commonOptions.value,
    chart: { type: 'bar', fontFamily: 'inherit', toolbar: { show: false }, background: 'transparent' },
    xaxis: {
        categories: typeCategories.value,
        axisBorder: { show: false },
        axisTicks: { show: false },
        labels: { style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' } }
    },
    yaxis: {
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' }
        }
    },
    plotOptions: { bar: { borderRadius: 4, columnWidth: '50%' } }
}))

const dnsBarOptions = computed(() => ({
    ...commonOptions.value,
    chart: { type: 'bar', fontFamily: 'inherit', toolbar: { show: false }, background: 'transparent' },
    plotOptions: { bar: { borderRadius: 4, columnWidth: '50%', distributed: true } },
    xaxis: {
        categories: dnsClientNames.value,
        axisBorder: { show: false },
        axisTicks: { show: false },
        labels: { style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' } }
    },
    yaxis: {
        labels: {
            style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' },
            formatter: (val) => Math.round(val).toLocaleString()
        }
    },
    legend: { show: false },
    tooltip: {
        theme: isDark.value ? 'dark' : 'light',
        x: {
            formatter: (_, { dataPointIndex }) => {
                const c = topClients.value[dataPointIndex]
                if (!c) return ''
                return c.ip && c.name && c.name !== c.ip ? `${c.name} (${c.ip})` : (c.name || c.ip || '')
            }
        }
    },
    colors: ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#6366f1', '#8b5cf6', '#d946ef', '#f43f5e']
}))

const updateChartOptions = (distData, topData, catData) => {
    vendorLabels.value = distData.vendors.map(v => v.label)
    typeCategories.value = distData.types.map(t => t.label)
    categoryLabels.value = catData.map(c => c.label)
}

const dnsStats = ref({
    total_queries: 0,
    blocked_queries: 0,
    block_percentage: 0,
    avg_response_time: 0
})

const dnsTrafficSeries = ref([])
const topBlockedDomains = ref([])
const topAllowedDomains = ref([])
const topClients = ref([])
const dnsClientsSeries = ref([])
const queryTypeSeries = ref([])
const riskyDevices = ref([])
const dnsPage = reactive({ blocked: 1, allowed: 1 })
const dnsLimit = 10

const changeDnsPage = (type, delta) => {
    if (type === 'blocked') {
        const newPage = dnsPage.blocked + delta
        if (newPage >= 1) {
            dnsPage.blocked = newPage
            fetchDnsData()
        }
    } else {
        const newPage = dnsPage.allowed + delta
        if (newPage >= 1) {
            dnsPage.allowed = newPage
            fetchDnsData()
        }
    }
}

const fetchDnsData = async () => {
    loading.value = true
    try {
        const blockedOffset = (dnsPage.blocked - 1) * dnsLimit
        const allowedOffset = (dnsPage.allowed - 1) * dnsLimit

        const [statsRes, trafficRes, blockedRes, allowedRes, clientsRes, qtypesRes, riskyRes] = await Promise.all([
            api.get(`/analytics/dns/stats?range=${timeRange.value}`),
            api.get(`/analytics/dns/traffic?range=${timeRange.value}`),
            api.get(`/analytics/dns/top-domains?range=${timeRange.value}&limit=${dnsLimit}&offset=${blockedOffset}&type=blocked`),
            api.get(`/analytics/dns/top-domains?range=${timeRange.value}&limit=${dnsLimit}&offset=${allowedOffset}&type=allowed`),
            api.get(`/analytics/dns/top-clients?range=${timeRange.value}&limit=10`),
            api.get(`/analytics/dns/query-types?range=${timeRange.value}`),
            api.get(`/analytics/dns/risky-devices?range=${timeRange.value}`)
        ])

        dnsStats.value = statsRes.data

        // Format Traffic Series
        const series = trafficRes.data
        dnsTrafficSeries.value = [
            { name: 'Passed', data: series.map(d => [parseUTC(d.timestamp).toJSDate().getTime(), d.total - d.blocked]) },
            { name: 'Blocked', data: series.map(d => [parseUTC(d.timestamp).toJSDate().getTime(), d.blocked]) }
        ]

        topBlockedDomains.value = blockedRes.data
        topAllowedDomains.value = allowedRes.data
        topClients.value = clientsRes.data

        // Format Top Clients Chart (two-line label: Name + IP)
        const clientNames = clientsRes.data.map(c =>
            c.ip && c.name && c.name !== c.ip ? [c.name, c.ip] : (c.name || c.ip)
        )
        const clientCounts = clientsRes.data.map(c => c.count)

        dnsClientNames.value = clientNames
        dnsClientsSeries.value = [{ name: 'Queries', data: clientCounts }]

        // Query Types
        queryTypeSeries.value = qtypesRes.data.map(q => q.value)
        queryTypeLabels.value = qtypesRes.data.map(q => q.label)

        riskyDevices.value = riskyRes.data

    } catch (e) {
        console.error("Failed to fetch DNS data", e)
    } finally {
        loading.value = false
    }
}

const getUsagePercent = (val) => {
    if (topDevices.value.length === 0) return 0
    const max = topDevices.value[0].total
    return max > 0 ? (val / max) * 100 : 0
}

const calculateAvgThroughput = () => {
    const total = trafficTotals.value.download + trafficTotals.value.upload
    if (total === 0) return '0 B/s'

    let seconds = 1
    const now = DateTime.now().toUTC()

    switch (timeRange.value) {
        case '24h':
        case 'yesterday':
            seconds = 24 * 3600
            break
        case '7d':
            seconds = 7 * 24 * 3600
            break
        case '30d':
            seconds = 30 * 24 * 3600
            break
        case '3m':
            seconds = 90 * 24 * 3600
            break
        case 'last_month':
            const thisMonth = now.startOf('month')
            const lastMonthEnd = thisMonth.minus({ milliseconds: 1 })
            const lastMonthStart = lastMonthEnd.startOf('month')
            seconds = Math.ceil(lastMonthEnd.diff(lastMonthStart, 'seconds').seconds)
            break
        case 'mtd':
            const mtdStart = now.startOf('month')
            seconds = Math.max(1, now.diff(mtdStart, 'seconds').seconds)
            break
        case 'ytd':
            const ytdStart = now.startOf('year')
            seconds = Math.max(1, now.diff(ytdStart, 'seconds').seconds)
            break
        case '1y':
            seconds = 365 * 24 * 3600
            break
        case 'all':
            // Try to find earliest data point, else default to 1y
            let earliest = now.toMillis()
            if (chartSeries.value.length > 0 && chartSeries.value[0].data.length > 0) {
                earliest = chartSeries.value[0].data[0][0]
            }
            const diff = (now.toMillis() - earliest) / 1000
            seconds = Math.max(24 * 3600, diff) // Min 1 day
            break
    }

    return formatBytes(total / seconds) + '/s'
}

onMounted(async () => {
    await checkConfig()
    if (localConfigured.value) {
        await fetchData()
    } else {
        loading.value = false
    }
})

watch(timeRange, () => {
    usagePage.value = 1
    fetchData()
})

watch(currentView, () => {
    fetchData()
})

</script>
