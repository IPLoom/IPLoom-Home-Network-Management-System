<template>
    <div class="space-y-4 min-w-0 overflow-x-clip">
        <!-- Header -->
        <div class="page-header flex-col lg:flex-row lg:items-center">
            <div>
                <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Network Analytics</h1>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Traffic insights and device distribution
                </p>
            </div>

            <div class="flex flex-wrap items-center gap-2 w-full lg:w-auto">
                <!-- Time Range Picker (Monochrome Standard) -->
                <div class="seg-tabs max-w-full custom-scrollbar"
                    v-if="(localConfigured && currentView === 'traffic') || (dnsConfigured && currentView === 'dns')">
                    <button
                        v-for="r in ['24h', 'yesterday', '7d', '30d', '3m', 'mtd', 'last_month', 'ytd', '1y', 'all']"
                        :key="r" @click="timeRange = r"
                        class="seg-tab !px-2.5 !py-1 !text-[11px]"
                        :class="{ 'seg-tab-active': timeRange === r }">
                        {{ {
                            '24h': '24H', 'yesterday': 'Yest', '7d': '7D', '30d': '30D', '3m': '3M', 'mtd': 'MTD',
                            'last_month': 'Last M', 'ytd': 'YTD', '1y': '1Y', 'all': 'All'
                        }[r] }}
                    </button>
                </div>

                <!-- View Switcher (Monochrome Standard) -->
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
                    <button @click="currentView = 'security'"
                        class="seg-tab"
                        :class="{ 'seg-tab-active': currentView === 'security' }">
                        <ShieldAlert class="w-3.5 h-3.5" />
                        Security
                    </button>
                </div>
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

        <div v-else-if="currentView === 'traffic'" class="space-y-4">
            <!-- WAN & Gateway Health (always available, independent of OpenWrt) -->
            <WanHealthPanel />
            <ServiceMonitorsPanel />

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
            <div v-else-if="!loading" class="space-y-6">

                <!-- Key Metrics -->
                <!-- Active Devices Count Fix -->
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
                    <!-- Total Download -->
                    <div class="card-base group">
                        <div class="flex items-start justify-between mb-4">
                            <div class="p-2.5 bg-emerald-500/10 rounded-lg">
                                <Download class="h-4 w-4 text-emerald-500" />
                            </div>
                            <span class="text-[10px] font-bold uppercase tracking-[0.2em] text-emerald-500/80 bg-emerald-500/10 px-2 py-1 rounded-lg">Download</span>
                        </div>
                        <div class="text-3xl font-bold text-slate-900 dark:text-white tabular-nums">{{ formatBytes(trafficTotals.download) }}</div>
                        <div class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mt-1">Total Download</div>
                    </div>

                    <!-- Total Upload -->
                    <div class="card-base group">
                        <div class="flex items-start justify-between mb-4">
                            <div class="p-2.5 bg-blue-500/10 rounded-lg">
                                <Upload class="h-4 w-4 text-blue-500" />
                            </div>
                            <span class="text-[10px] font-bold uppercase tracking-[0.2em] text-blue-500/80 bg-blue-500/10 px-2 py-1 rounded-lg">Upload</span>
                        </div>
                        <div class="text-3xl font-bold text-slate-900 dark:text-white tabular-nums">{{ formatBytes(trafficTotals.upload) }}</div>
                        <div class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mt-1">Total Upload</div>
                    </div>

                    <!-- Active Devices -->
                    <div class="card-base group">
                        <div class="flex items-start justify-between mb-4">
                            <div class="p-2.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
                                <Users class="h-4 w-4 text-slate-700 dark:text-slate-300" />
                            </div>
                            <span class="text-[10px] font-bold uppercase tracking-[0.2em] text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2 py-1 rounded-lg">Active</span>
                        </div>
                        <div class="text-3xl font-bold text-slate-900 dark:text-white tabular-nums">{{ trafficTotals.active_devices }}</div>
                        <div class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mt-1">Active Devices</div>
                    </div>

                    <!-- Avg Throughput -->
                    <div class="card-base group">
                        <div class="flex items-start justify-between mb-4">
                            <div class="p-2.5 bg-amber-500/10 rounded-lg">
                                <Activity class="h-4 w-4 text-amber-500" />
                            </div>
                            <span class="text-[10px] font-bold uppercase tracking-[0.2em] text-amber-500/80 bg-amber-500/10 px-2 py-1 rounded-lg">Throughput</span>
                        </div>
                        <div class="text-3xl font-bold text-slate-900 dark:text-white tabular-nums">{{ calculateAvgThroughput() }}</div>
                        <div class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mt-1">Avg Throughput</div>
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

                    <!-- Usage Heatmap -->
                    <div
                        class="lg:col-span-3 card-base !p-6 shadow-sm">
                        <h3 class="text-base font-semibold text-slate-900 dark:text-white mb-2">Usage Patterns</h3>
                        <p class="text-sm text-slate-500 dark:text-slate-400 mb-6">Intensity of data consumption by Day
                            and
                            Hour</p>
                        <div class="h-[350px]">
                            <apexchart type="heatmap" height="100%" :options="heatmapOptions" :series="heatmapSeries" />
                        </div>
                        <!-- Custom Gradient Legend -->
                        <div
                            class="mt-4 flex items-center justify-center gap-4 text-xs text-slate-500 dark:text-slate-400">
                            <span>Low (Green)</span>
                            <div
                                class="w-64 h-3 rounded-full bg-gradient-to-r from-[#10b981] via-[#f59e0b] to-[#ef4444] relative shadow-sm border border-slate-200 dark:border-slate-700">
                            </div>
                            <span>High (Red)</span>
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

        <div v-else-if="currentView === 'security'" class="space-y-4">
            <SecurityHealthScoreCard />
            <div v-if="loading" class="space-y-4">
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
                    <div v-for="i in 4" :key="i" class="card-stat space-y-2.5">
                        <Skeleton width="55%" height="0.85rem" borderRadius="4px" />
                        <Skeleton width="35%" height="1.75rem" borderRadius="6px" />
                    </div>
                </div>
                <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <div v-for="i in 2" :key="i" class="card-base !p-5 space-y-3">
                        <Skeleton width="40%" height="1.1rem" borderRadius="6px" />
                        <Skeleton width="100%" height="12rem" borderRadius="8px" />
                    </div>
                </div>
            </div>
            <div v-else class="space-y-4">
                <!-- Security KPIs (Monochrome Standard) -->
                <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Untrusted Online</span>
                            <div class="p-1.5 bg-amber-500/10 rounded-lg">
                                <ShieldAlert class="h-3.5 w-3.5 text-amber-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2" :class="secCount.untrusted > 0 ? '!text-amber-600 dark:!text-amber-400' : ''">
                            {{ secCount.untrusted }}
                        </div>
                    </div>

                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Risky Open Ports</span>
                            <div class="p-1.5 bg-red-500/10 rounded-lg">
                                <Unlock class="h-3.5 w-3.5 text-red-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2" :class="secCount.riskyPorts > 0 ? '!text-red-600 dark:!text-red-400' : ''">
                            {{ secCount.riskyPorts }}
                        </div>
                    </div>

                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Blocked Devices</span>
                            <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
                                <Lock class="h-3.5 w-3.5 text-slate-600 dark:text-slate-300" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2">{{ secCount.blocked }}</div>
                    </div>

                    <div class="card-stat">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">New Devices (7d)</span>
                            <div class="p-1.5 bg-blue-500/10 rounded-lg">
                                <Clock class="h-3.5 w-3.5 text-blue-500" />
                            </div>
                        </div>
                        <div class="heading-xl mt-2">{{ secCount.newDevices }}</div>
                    </div>
                </div>

                <!-- 2x2 Security Panels -->
                <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <!-- Untrusted Devices -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
                            <div>
                                <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                                    <ShieldAlert class="w-4 h-4 text-amber-500" />
                                    Untrusted Devices
                                </h3>
                                <p class="text-[11px] text-slate-400 mt-0.5">Online devices not yet approved</p>
                            </div>
                            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {{ secCount.untrusted }}
                            </span>
                        </div>
                        <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
                            <div v-for="dev in securityData.untrusted_devices" :key="dev.id"
                                class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors">
                                <router-link :to="`/devices/${dev.id}`" class="flex items-center gap-3 min-w-0 flex-1 group">
                                    <div class="icon-box-sm shrink-0">
                                        <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                                    </div>
                                    <div class="min-w-0">
                                        <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                                            {{ dev.display_name || dev.name }}
                                        </div>
                                        <div class="text-[11px] text-slate-400 font-mono truncate">
                                            {{ dev.ip }}<span v-if="dev.mac"> · {{ dev.mac }}</span>
                                        </div>
                                    </div>
                                </router-link>
                                <button @click="triggerApprove(dev.id)"
                                    class="shrink-0 px-2.5 py-1 rounded-md text-xs font-medium border border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10 transition-colors flex items-center gap-1">
                                    <CheckCircle class="w-3.5 h-3.5" /> Approve
                                </button>
                            </div>
                            <div v-if="securityData.untrusted_devices.length === 0" class="py-10 text-center text-xs text-slate-400">
                                <ShieldCheck class="w-6 h-6 mx-auto mb-1.5 text-emerald-500/60" />
                                All online devices are trusted
                            </div>
                        </div>
                        <div v-if="secTotal.untrusted > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                            <span>Page {{ secPage.untrusted }} of {{ secTotal.untrusted }}</span>
                            <div class="flex items-center gap-1.5">
                                <button aria-label="Previous page" @click="changeSecPage('untrusted', -1)" :disabled="secPage.untrusted === 1" class="pagination-btn !p-1">
                                    <ChevronLeft class="w-3.5 h-3.5" />
                                </button>
                                <button aria-label="Next page" @click="changeSecPage('untrusted', 1)" :disabled="secPage.untrusted >= secTotal.untrusted" class="pagination-btn !p-1">
                                    <ChevronRight class="w-3.5 h-3.5" />
                                </button>
                            </div>
                        </div>
                    </div>

                    <!-- Risky Open Ports -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
                            <div>
                                <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                                    <Unlock class="w-4 h-4 text-red-500" />
                                    Risky Open Ports
                                </h3>
                                <p class="text-[11px] text-slate-400 mt-0.5">FTP, SSH, Telnet, SMB, and RDP exposures</p>
                            </div>
                            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {{ secCount.riskyPorts }}
                            </span>
                        </div>
                        <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
                            <router-link v-for="(port, idx) in securityData.risky_ports" :key="idx" :to="`/devices/${port.id}`"
                                class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
                                <div class="flex items-center gap-3 min-w-0 flex-1">
                                    <div class="icon-box-sm shrink-0">
                                        <component :is="getIcon(port.icon)" class="w-4 h-4" />
                                    </div>
                                    <div class="min-w-0">
                                        <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                                            {{ port.display_name || port.name }}
                                        </div>
                                        <div class="text-[11px] text-slate-400 font-mono truncate">{{ port.ip }}</div>
                                    </div>
                                </div>
                                <div class="flex items-center gap-2 shrink-0">
                                    <span class="text-[10px] uppercase text-slate-400 font-medium">{{ port.service || 'unknown' }}</span>
                                    <span class="text-xs font-mono font-semibold text-red-600 dark:text-red-400 bg-red-500/10 border border-red-500/20 px-2 py-0.5 rounded-md">
                                        :{{ port.port }}
                                    </span>
                                </div>
                            </router-link>
                            <div v-if="securityData.risky_ports.length === 0" class="py-10 text-center text-xs text-slate-400">
                                <ShieldCheck class="w-6 h-6 mx-auto mb-1.5 text-emerald-500/60" />
                                No risky open ports detected
                            </div>
                        </div>
                        <div v-if="secTotal.riskyPorts > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                            <span>Page {{ secPage.riskyPorts }} of {{ secTotal.riskyPorts }}</span>
                            <div class="flex items-center gap-1.5">
                                <button aria-label="Previous page" @click="changeSecPage('riskyPorts', -1)" :disabled="secPage.riskyPorts === 1" class="pagination-btn !p-1">
                                    <ChevronLeft class="w-3.5 h-3.5" />
                                </button>
                                <button aria-label="Next page" @click="changeSecPage('riskyPorts', 1)" :disabled="secPage.riskyPorts >= secTotal.riskyPorts" class="pagination-btn !p-1">
                                    <ChevronRight class="w-3.5 h-3.5" />
                                </button>
                            </div>
                        </div>
                    </div>

                    <!-- Blocked Devices -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
                            <div>
                                <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                                    <Lock class="w-4 h-4 text-slate-600 dark:text-slate-300" />
                                    Blocked Devices
                                </h3>
                                <p class="text-[11px] text-slate-400 mt-0.5">Active manual, quota, or scheduled restrictions</p>
                            </div>
                            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {{ secCount.blocked }}
                            </span>
                        </div>
                        <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
                            <router-link v-for="dev in securityData.blocked_devices" :key="dev.id" :to="`/devices/${dev.id}`"
                                class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
                                <div class="flex items-center gap-3 min-w-0 flex-1">
                                    <div class="icon-box-sm shrink-0">
                                        <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                                    </div>
                                    <div class="min-w-0">
                                        <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                                            {{ dev.display_name || dev.name }}
                                        </div>
                                        <div class="text-[11px] text-slate-400 font-mono truncate">{{ dev.ip }}</div>
                                    </div>
                                </div>
                                <div class="flex items-center gap-1.5 shrink-0">
                                    <span v-if="dev.is_manual_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-red-500/10 text-red-600 dark:text-red-400">Manual</span>
                                    <span v-if="dev.is_quota_exceeded" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-purple-500/10 text-purple-600 dark:text-purple-400">Quota</span>
                                    <span v-if="dev.is_scheduled_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-500/10 text-amber-600 dark:text-amber-400">Schedule</span>
                                    <span v-if="dev.is_blocked && !dev.is_manual_block && !dev.is_quota_exceeded && !dev.is_scheduled_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300">System</span>
                                    <ChevronRight class="w-3.5 h-3.5 text-slate-400" />
                                </div>
                            </router-link>
                            <div v-if="securityData.blocked_devices.length === 0" class="py-10 text-center text-xs text-slate-400">
                                No devices are currently blocked
                            </div>
                        </div>
                        <div v-if="secTotal.blocked > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                            <span>Page {{ secPage.blocked }} of {{ secTotal.blocked }}</span>
                            <div class="flex items-center gap-1.5">
                                <button aria-label="Previous page" @click="changeSecPage('blocked', -1)" :disabled="secPage.blocked === 1" class="pagination-btn !p-1">
                                    <ChevronLeft class="w-3.5 h-3.5" />
                                </button>
                                <button aria-label="Next page" @click="changeSecPage('blocked', 1)" :disabled="secPage.blocked >= secTotal.blocked" class="pagination-btn !p-1">
                                    <ChevronRight class="w-3.5 h-3.5" />
                                </button>
                            </div>
                        </div>
                    </div>

                    <!-- New Devices (7 Days) -->
                    <div class="card-base !p-0 shadow-sm flex flex-col">
                        <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
                            <div>
                                <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                                    <Clock class="w-4 h-4 text-blue-500" />
                                    New Devices (Last 7 Days)
                                </h3>
                                <p class="text-[11px] text-slate-400 mt-0.5">Recently discovered on your network</p>
                            </div>
                            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {{ secCount.newDevices }}
                            </span>
                        </div>
                        <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
                            <router-link v-for="dev in securityData.new_devices_7d" :key="dev.id" :to="`/devices/${dev.id}`"
                                class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
                                <div class="flex items-center gap-3 min-w-0 flex-1">
                                    <div class="icon-box-sm shrink-0">
                                        <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                                    </div>
                                    <div class="min-w-0">
                                        <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                                            {{ dev.display_name || dev.name }}
                                        </div>
                                        <div class="text-[11px] text-slate-400 truncate">
                                            {{ dev.vendor || 'Unknown Vendor' }}<span v-if="dev.ip" class="font-mono"> · {{ dev.ip }}</span>
                                        </div>
                                    </div>
                                </div>
                                <span class="text-[11px] text-slate-400 font-mono shrink-0">
                                    {{ parseUTC(dev.first_seen).toLocal().toFormat('dd/MM/yyyy') }}
                                </span>
                            </router-link>
                            <div v-if="securityData.new_devices_7d.length === 0" class="py-10 text-center text-xs text-slate-400">
                                No new devices discovered in the last 7 days
                            </div>
                        </div>
                        <div v-if="secTotal.newDevices > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                            <span>Page {{ secPage.newDevices }} of {{ secTotal.newDevices }}</span>
                            <div class="flex items-center gap-1.5">
                                <button aria-label="Previous page" @click="changeSecPage('newDevices', -1)" :disabled="secPage.newDevices === 1" class="pagination-btn !p-1">
                                    <ChevronLeft class="w-3.5 h-3.5" />
                                </button>
                                <button aria-label="Next page" @click="changeSecPage('newDevices', 1)" :disabled="secPage.newDevices >= secTotal.newDevices" class="pagination-btn !p-1">
                                    <ChevronRight class="w-3.5 h-3.5" />
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <ConfirmationModal
            :isOpen="showApproveModal"
            title="Approve Device"
            message="Are you sure you want to mark this device as trusted? This will remove it from the untrusted list."
            confirmText="Approve"
            type="primary"
            :loading="approving"
            @close="showApproveModal = false"
            @confirm="confirmApproveDevice"
        />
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
    CheckCircle, Unlock, Lock, Clock
} from 'lucide-vue-next'
import { formatBytes } from '@/utils/format'
import Skeleton from 'primevue/skeleton'
import DnsHealthPanel from '@/components/analytics/DnsHealthPanel.vue'
import DnsAnomaliesPanel from '@/components/analytics/DnsAnomaliesPanel.vue'
import DnsRootDomainsTable from '@/components/analytics/DnsRootDomainsTable.vue'
import WanHealthPanel from '@/components/analytics/WanHealthPanel.vue'
import ServiceMonitorsPanel from '@/components/analytics/ServiceMonitorsPanel.vue'
import SecurityHealthScoreCard from '@/components/analytics/SecurityHealthScoreCard.vue'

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
const validAnalyticsViews = ['traffic', 'dns', 'security']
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

const trafficTotals = ref({ download: 0, upload: 0, active_devices: 0 })
const topDevices = ref([])

const chartSeries = ref([])
const vendorSeries = ref([])
const categorySeries = ref([])
const typeSeries = ref([])
const heatmapSeries = ref([])
const maxTrafficVal = ref(0)

const securityData = reactive({
    untrusted_devices: [],
    blocked_devices: [],
    new_devices_7d: [],
    risky_ports: [],
})

const { notify } = useNotifications()

import ConfirmationModal from '@/components/ConfirmationModal.vue'

const showApproveModal = ref(false)
const pendingApproveId = ref(null)
const approving = ref(false)

const secPage = reactive({ untrusted: 1, blocked: 1, newDevices: 1, riskyPorts: 1 })
const secTotal = reactive({ untrusted: 1, blocked: 1, newDevices: 1, riskyPorts: 1 })
const secCount = reactive({ untrusted: 0, blocked: 0, newDevices: 0, riskyPorts: 0 })

const fetchUntrusted = async () => {
    try {
        const res = await api.get(`/analytics/security/untrusted?page=${secPage.untrusted}&limit=5`)
        securityData.untrusted_devices = res.data.items || []
        secTotal.untrusted = res.data.pages || 1
        secCount.untrusted = res.data.total ?? securityData.untrusted_devices.length
        
        if (securityData.untrusted_devices.length === 0 && secPage.untrusted > 1) {
            secPage.untrusted--
            await fetchUntrusted()
        }
    } catch (e) { console.error(e) }
}

const fetchBlocked = async () => {
    try {
        const res = await api.get(`/analytics/security/blocked?page=${secPage.blocked}&limit=5`)
        securityData.blocked_devices = res.data.items || []
        secTotal.blocked = res.data.pages || 1
        secCount.blocked = res.data.total ?? securityData.blocked_devices.length
    } catch (e) { console.error(e) }
}

const fetchNewDevices = async () => {
    try {
        const res = await api.get(`/analytics/security/new-devices?page=${secPage.newDevices}&limit=5`)
        securityData.new_devices_7d = res.data.items || []
        secTotal.newDevices = res.data.pages || 1
        secCount.newDevices = res.data.total ?? securityData.new_devices_7d.length
    } catch (e) { console.error(e) }
}

const fetchRiskyPorts = async () => {
    try {
        const res = await api.get(`/analytics/security/risky-ports?page=${secPage.riskyPorts}&limit=5`)
        securityData.risky_ports = res.data.items || []
        secTotal.riskyPorts = res.data.pages || 1
        secCount.riskyPorts = res.data.total ?? securityData.risky_ports.length
    } catch (e) { console.error(e) }
}

const changeSecPage = (type, delta) => {
    const newPage = secPage[type] + delta
    if (newPage >= 1 && newPage <= secTotal[type]) {
        secPage[type] = newPage
        if (type === 'untrusted') fetchUntrusted()
        else if (type === 'blocked') fetchBlocked()
        else if (type === 'newDevices') fetchNewDevices()
        else if (type === 'riskyPorts') fetchRiskyPorts()
    }
}

const fetchSecurityData = async () => {
    loading.value = true
    try {
        await Promise.all([
            fetchUntrusted(),
            fetchBlocked(),
            fetchNewDevices(),
            fetchRiskyPorts()
        ])
    } catch (e) {
        notify('Failed to load network security data', 'error')
    } finally {
        loading.value = false
    }
}

const triggerApprove = (deviceId) => {
    pendingApproveId.value = deviceId
    showApproveModal.value = true
}

const confirmApproveDevice = async () => {
    if (!pendingApproveId.value) return
    approving.value = true
    try {
        await api.patch(`/devices/${pendingApproveId.value}`, { is_trusted: true })
        notify('Device approved and trusted', 'success')
        await fetchUntrusted()
        showApproveModal.value = false
    } catch (e) {
        notify('Failed to approve device', 'error')
    } finally {
        approving.value = false
        pendingApproveId.value = null
    }
}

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
    } else if (currentView.value === 'security') {
        await fetchSecurityData()
    }
}

const fetchTrafficData = async () => {
    // Renaming original fetchData to fetchTrafficData
    // Logic stays same mostly, just moving it here
    loading.value = true
    try {
        // Parallel Fetch (Top Consumers Limit reduced to 5)
        const tzOffsetMinutes = Math.trunc(DateTime.now().offset)
        const [trafficRes, topRes, distRes, catRes, heatRes] = await Promise.all([
            api.get(`/analytics/traffic?range=${timeRange.value}`),
            api.get(`/analytics/top-devices?range=${timeRange.value}&limit=5`),
            api.get(`/analytics/distribution?range=${timeRange.value}`),
            api.get(`/analytics/category-usage?range=${timeRange.value}`),
            api.get(`/analytics/heatmap?range=${timeRange.value}&tz_offset=${tzOffsetMinutes}`)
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

        // Process Heatmap (already bucketed in local timezone by backend via tz_offset)
        heatmapSeries.value = heatRes.data

        // Dynamic Color Scale Logic
        let maxVal = 0
        heatRes.data.forEach(d => {
            d.data.forEach(p => {
                if (p.y > maxVal) maxVal = p.y
            })
        })
        maxTrafficVal.value = maxVal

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

const heatmapOptions = computed(() => {
    const ranges = []
    const zeroColor = isDark.value ? '#1e293b' : '#f1f5f9'
    ranges.push({ from: 0, to: 0, color: zeroColor, name: '0 B' })

    if (maxTrafficVal.value > 0) {
        // Smooth color progression for dark mode (deeper richer tones) vs light mode
        const colors = isDark.value ? [
            '#064e3b', '#065f46', '#0f766e', 
            '#115e59', '#78350f', '#9a3412', 
            '#991b1b', '#c2410c', '#991b1b', '#7f1d1d'
        ] : [
            '#a7f3d0', '#6ee7b7', '#34d399', 
            '#059669', '#fef08a', '#fde047', 
            '#facc15', '#f87171', '#ef4444', '#b91c1c'
        ]
        
        const step = maxTrafficVal.value / 10
        for (let i = 0; i < 10; i++) {
            ranges.push({
                from: (i * step) + (i === 0 ? 0.000001 : 0),
                to: (i + 1) * step,
                color: colors[i],
                name: i < 3 ? 'Low' : (i < 7 ? 'Med' : 'High')
            })
        }
    }

    return {
        ...commonOptions.value,
        chart: { type: 'heatmap', fontFamily: 'inherit', toolbar: { show: false }, background: 'transparent' },
        dataLabels: { enabled: false },
        legend: { position: 'right', offsetY: 50, labels: { colors: isDark.value ? '#94a3b8' : '#64748b' } },
        plotOptions: {
            heatmap: {
                shadeIntensity: 0.5,
                radius: 4,
                useFillColorAsStroke: false,
                colorScale: {
                    ranges: ranges
                }
            }
        },
        stroke: { show: true, width: 1, colors: [isDark.value ? '#1e293b' : '#fff'] },
        xaxis: {
            type: 'category',
            tooltip: { enabled: false },
            labels: {
                rotate: -45,
                style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' },
                formatter: (val) => {
                    // Show label only every 3 hours (00, 03, 06...)
                    if (typeof val === 'string') {
                        const h = parseInt(val.split(':')[0])
                        if (!isNaN(h) && h % 3 === 0) return val
                        return ''
                    }
                    return val
                }
            },
            axisTicks: { show: false },
            axisBorder: { show: false }
        },
        yaxis: {
            labels: {
                style: { colors: isDark.value ? '#94a3b8' : '#64748b', fontSize: '10px' }
            }
        },
        tooltip: {
            custom: ({ series, seriesIndex, dataPointIndex, w }) => {
                try {
                    if (!w.config.series || !w.config.series[seriesIndex] || !w.config.series[seriesIndex].data[dataPointIndex]) {
                        return ''
                    }
                    const data = w.config.series[seriesIndex].data[dataPointIndex]
                    if (typeof data !== 'object' || data === null) {
                        return `<div class="px-2 py-1 bg-slate-800 text-white text-xs">${data}</div>`
                    }
                    const val = formatBytes(data.y || 0)
                    const top = data.top || []
                    const activeTop = Array.isArray(top) ? top.filter(t => (t.value || 0) > 0) : []
                    let html = `
                        <div class="px-3 py-2 bg-slate-800 text-white rounded shadow-lg border border-slate-700 text-xs font-sans z-50">
                            <div class="font-bold mb-1 border-b border-slate-600 pb-1 flex justify-between gap-4">
                                <span>${w.globals.seriesNames[seriesIndex]} ${data.x}</span>
                                <span class="text-blue-400">${val}</span>
                            </div>
                    `
                    if (activeTop.length > 0) {
                        html += `<div class="space-y-1 mt-1">`
                        activeTop.forEach(t => {
                            html += `
                                <div class="flex justify-between gap-3 text-[10px] text-slate-300">
                                    <span class="truncate max-w-[100px]">${t.name || 'Unknown'}</span>
                                    <span class="font-mono">${formatBytes(t.value || 0)}</span>
                                </div>
                            `
                        })
                        html += `</div>`
                    } else {
                        html += `<div class="italic text-slate-500 text-[10px]">No activity</div>`
                    }
                    html += `</div>`
                    return html
                } catch (e) {
                    console.error("Tooltip error", e)
                    return ''
                }
            }
        }
    }
})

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
