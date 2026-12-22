<template>
    <div class="space-y-4">
        <!-- Header -->
        <div class="page-header">
            <div>
                <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Logs & Activity</h1>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    {{ currentTab === 'scans' ? 'Discovery activity log and network scans.' : currentTab === 'connectivity' ? 'Device connectivity events and network activity trends.' : 'View backend system events and monitoring.' }}
                </p>
            </div>
            <!-- Tab Switcher (Monochrome Standard) -->
            <div class="seg-tabs shrink-0">
                <button @click="currentTab = 'all'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'all' }">
                    <Activity class="w-3.5 h-3.5" />
                    <span>System</span>
                </button>
                <button @click="currentTab = 'connectivity'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'connectivity' }">
                    <Wifi class="w-3.5 h-3.5" />
                    <span>Connectivity</span>
                    <span v-if="pendingOffline.length > 0"
                        class="ml-1 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/20 text-amber-700 dark:text-amber-300 tabular-nums">
                        {{ pendingOffline.length }}
                    </span>
                </button>
                <button @click="currentTab = 'tasks'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'tasks' }">
                    <Cog class="w-3.5 h-3.5" />
                    <span>Tasks</span>
                </button>
                <button @click="currentTab = 'dns'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'dns' }">
                    <ShieldCheck class="w-3.5 h-3.5" />
                    <span>DNS Queries</span>
                </button>
                <button @click="currentTab = 'scans'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'scans' }">
                    <Radar class="w-3.5 h-3.5" />
                    <span>Scans</span>
                </button>
                <button @click="currentTab = 'mqtt'" class="seg-tab" :class="{ 'seg-tab-active': currentTab === 'mqtt' }">
                    <Radio class="w-3.5 h-3.5" />
                    <span>MQTT</span>
                </button>
            </div>
        </div>

        <template v-if="currentTab === 'connectivity'">
            <div v-if="pendingOffline.length > 0"
                class="card-base !p-4 shadow-sm border-amber-200/80 dark:border-amber-800/60 bg-amber-50/40 dark:bg-amber-950/20 space-y-2.5">
                <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex items-center gap-2">
                        <span class="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></span>
                        <h3 class="text-xs font-semibold text-slate-900 dark:text-white">Offline Grace Queue ({{ pendingOffline.length }})</h3>
                        <span class="text-[11px] text-slate-500 dark:text-slate-400">· Monitoring via ARP/ping before confirming offline ({{ pendingGraceMinutes }}m grace)</span>
                    </div>
                </div>
                <div class="divide-y divide-amber-200/60 dark:divide-amber-900/40 rounded-lg border border-amber-200/70 dark:border-amber-900/50 bg-white dark:bg-slate-900/60 overflow-hidden">
                    <div v-for="item in pendingOffline" :key="item.device_id"
                        class="px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div class="flex items-center gap-2 min-w-0">
                            <router-link :to="`/devices/${item.device_id}`"
                                class="font-medium text-slate-900 dark:text-white hover:text-blue-600 dark:hover:text-blue-400 truncate">
                                {{ item.name }}
                            </router-link>
                            <span class="text-[11px] font-mono text-slate-400">{{ item.ip || '—' }}</span>
                        </div>
                        <div class="flex items-center gap-3 text-[11px] tabular-nums shrink-0">
                            <span class="text-slate-500 dark:text-slate-400">Queued {{ formatDate(item.first_seen_offline) }}</span>
                            <span class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 font-semibold">
                                {{ item.remaining_seconds > 0 ? `Confirming in ${formatCountdown(item.remaining_seconds)}` : 'Confirming...' }}
                            </span>
                        </div>
                    </div>
                </div>
            </div>
            <ConnectivityEventsTab />
        </template>
        <template v-else-if="currentTab === 'scans'">
            <!-- Scan Specific Toolbar -->
            <div class="glass-panel flex flex-col md:flex-row gap-3 items-center justify-between">
                <div class="flex items-center gap-2 text-slate-500 text-xs">
                    <Activity class="w-4 h-4" />
                    <span>Recent scans and discovery history</span>
                </div>
                <div class="flex items-center gap-2">
                    <button @click="scanTabRef?.runDiscovery()" :disabled="scanTabRef?.isScanning" class="btn-primary h-8" v-tooltip="'Start Network Discovery'">
                        <component :is="scanTabRef?.isScanning ? RefreshCw : Radar" class="w-3.5 h-3.5" :class="{ 'animate-spin': scanTabRef?.isScanning }" />
                        Run Discovery
                    </button>
                    <button aria-label="Clear scan queue" @click="scanTabRef?.clearQueue()" class="btn-action hover:!text-red-500 dark:hover:!text-red-400"
                        v-tooltip="'Clear Scan Queue'">
                        <Trash2 class="w-4 h-4" />
                    </button>
                    <button aria-label="Refresh scans" @click="scanTabRef?.fetchScans()" class="btn-action" v-tooltip="'Refresh Scan History'">
                        <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': scanTabRef?.isRefreshing }" />
                    </button>
                </div>
            </div>
            <ScanHistoryTab ref="scanTabRef" />
        </template>
        <template v-else-if="currentTab === 'mqtt'">
            <div class="glass-panel !p-2.5 flex flex-col sm:flex-row gap-2 items-center justify-between">
                <div class="relative flex-1 w-full">
                    <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400 pointer-events-none z-10" />
                    <InputText v-model="mqttSearch" @input="debounceMqttFetch" type="text" placeholder="Search topic or payload..."
                        class="w-full !pl-8 h-7 border border-slate-200 dark:border-slate-700/60 bg-white dark:bg-slate-800 rounded-md text-xs outline-none" />
                </div>
                <div class="flex items-center gap-2 shrink-0">
                    <span class="text-[11px] text-slate-400 tabular-nums">{{ mqttMessages.length }} buffered (last 200)</span>
                    <button aria-label="Clear MQTT buffer" @click="clearMqttMessages" class="btn-action h-7 w-7 hover:!text-red-500" v-tooltip="'Clear Buffer'">
                        <Trash2 class="w-3.5 h-3.5" />
                    </button>
                    <button aria-label="Refresh MQTT messages" @click="fetchMqttMessages" class="btn-action h-7 w-7" v-tooltip="'Refresh'">
                        <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': mqttLoading }" />
                    </button>
                </div>
            </div>
            <div class="card-base !p-0 overflow-hidden shadow-sm">
                <div v-if="mqttMessages.length === 0" class="py-12 text-center text-xs text-slate-400 italic">
                    No broadcasted MQTT messages captured since server start.
                </div>
                <div v-else class="overflow-x-auto">
                    <table class="w-full text-xs">
                        <thead class="bg-slate-50 dark:bg-slate-900/40 text-[10px] uppercase tracking-wider text-slate-400">
                            <tr>
                                <th class="px-3 py-2 text-left whitespace-nowrap">Time</th>
                                <th class="px-3 py-2 text-left">Topic</th>
                                <th class="px-3 py-2 text-center">Retain</th>
                                <th class="px-3 py-2 text-left">Payload</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-100 dark:divide-slate-700/60">
                            <tr v-for="(m, idx) in mqttMessages" :key="idx" class="hover:bg-slate-50 dark:hover:bg-slate-800/40 align-top">
                                <td class="px-3 py-2 font-mono text-[11px] text-slate-500 whitespace-nowrap tabular-nums">{{ formatDate(m.timestamp) }}</td>
                                <td class="px-3 py-2 font-mono text-[11px] text-slate-900 dark:text-white break-all max-w-[320px]">{{ m.topic }}</td>
                                <td class="px-3 py-2 text-center">
                                    <span v-if="m.retain" class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 text-[10px] font-semibold">Yes</span>
                                    <span v-else class="text-[10px] text-slate-400">—</span>
                                </td>
                                <td class="px-3 py-2 font-mono text-[11px] text-slate-600 dark:text-slate-300 break-all">{{ m.payload }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </template>
        <template v-else>
            <!-- Filters & Search Toolbar (Compact) -->
            <div class="glass-panel !p-2.5 flex flex-col gap-2">
                <div class="flex flex-col md:flex-row gap-2 items-center">
                    <div class="relative flex-1 w-full">
                        <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400 pointer-events-none z-10" />
                        <InputText v-model="search" @input="debounceSearch" type="text" :placeholder="currentTab === 'dns' ? 'Search domains...' : 'Search logs...'"
                            class="w-full !pl-8 h-7 border border-slate-200 dark:border-slate-700/60 bg-white dark:bg-slate-800 rounded-md text-xs focus:ring-2 focus:ring-slate-900/10 dark:focus:ring-white/20 focus:border-slate-400 dark:focus:border-slate-300 outline-none" />
                    </div>
                    <div class="flex flex-col sm:flex-row items-center gap-1.5 w-full md:w-auto">
                        <!-- Task Type Filter -->
                        <Select v-if="currentTab === 'tasks'"
                            v-model="taskTypeFilter"
                            :options="taskTypeOptions"
                            optionLabel="label"
                            optionValue="value"
                            @change="fetchLogs"
                            placeholder="All Types"
                            class="w-full md:w-44"
                            :pt="{
                                root: { class: 'h-7 px-2 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700/60 rounded-md flex items-center justify-between text-xs outline-none focus:ring-2 focus:ring-slate-900/10 dark:focus:ring-white/20' },
                                label: { class: 'text-xs py-0 px-0 truncate' },
                                dropdown: { class: 'w-5' }
                            }"
                        />

                        <!-- DNS Block Filter -->
                        <Select v-else-if="currentTab === 'dns'"
                            v-model="dnsBlockedFilter"
                            :options="dnsBlockedOptions"
                            optionLabel="label"
                            optionValue="value"
                            @change="fetchLogs"
                            placeholder="All Queries"
                            class="w-full md:w-36"
                            :pt="{
                                root: { class: 'h-7 px-2 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700/60 rounded-md flex items-center justify-between text-xs outline-none focus:ring-2 focus:ring-slate-900/10 dark:focus:ring-white/20' },
                                label: { class: 'text-xs py-0 px-0 truncate' },
                                dropdown: { class: 'w-5' }
                            }"
                        />

                        <!-- Level Filter -->
                        <Select v-else
                            v-model="levelFilter"
                            :options="levelOptions"
                            optionLabel="label"
                            optionValue="value"
                            @change="fetchLogs"
                            placeholder="All Levels"
                            class="w-full md:w-32"
                            :pt="{
                                root: { class: 'h-7 px-2 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700/60 rounded-md flex items-center justify-between text-xs outline-none focus:ring-2 focus:ring-slate-900/10 dark:focus:ring-white/20' },
                                label: { class: 'text-xs py-0 px-0 truncate' },
                                dropdown: { class: 'w-5' }
                            }"
                        />

                        <!-- Rows Limit Filter -->
                        <Select
                            v-model="limit"
                            :options="[20, 50, 100, 200]"
                            @change="fetchLogs"
                            placeholder="Limit"
                            class="w-full md:w-20"
                            :pt="{
                                root: { class: 'h-7 px-2 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700/60 rounded-md flex items-center justify-between text-xs outline-none focus:ring-2 focus:ring-slate-900/10 dark:focus:ring-white/20' },
                                label: { class: 'text-xs py-0 px-0 truncate' },
                                dropdown: { class: 'w-5' }
                            }"
                        />

                        <!-- Grouped / Ungrouped Toggle (system logs) -->
                        <div v-if="currentTab === 'all'" class="inline-flex items-center p-0.5 rounded-md border border-slate-200 dark:border-slate-700/60 bg-slate-100 dark:bg-slate-800/80 h-7 shrink-0" role="group" aria-label="Log grouping">
                            <button type="button" @click="groupLogs = true"
                                class="px-2 h-6 rounded text-[11px] font-medium transition-colors"
                                :class="groupLogs ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm font-semibold' : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'">
                                Grouped
                            </button>
                            <button type="button" @click="groupLogs = false"
                                class="px-2 h-6 rounded text-[11px] font-medium transition-colors"
                                :class="!groupLogs ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm font-semibold' : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'">
                                Raw
                            </button>
                        </div>

                        <!-- Toolbar Actions -->
                        <div class="flex items-center gap-1">
                            <button aria-label="Refresh logs" @click="fetchLogs" class="btn-action h-7 w-7 !p-0 flex items-center justify-center" v-tooltip="'Refresh Logs'">
                                <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
                            </button>
                            <button v-if="currentTab !== 'dns'" @click.stop="promptClearLogs"
                                class="btn-action h-7 w-7 !p-0 flex items-center justify-center hover:!text-red-500 hover:!bg-red-50 dark:hover:!bg-red-900/20"
                                v-tooltip="'Clear All Logs'">
                                <Trash2 class="w-3.5 h-3.5" />
                            </button>
                        </div>
                    </div>
                </div>

                <!-- Display Info Line -->
                <div
                    class="px-1 flex flex-wrap items-center justify-between gap-2 text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    <div class="flex items-center gap-1.5">
                        <Activity class="h-3.5 w-3.5 text-blue-500" />
                        <span v-if="currentTab === 'all' && groupLogs && groupedLogs.length !== logs.length">
                            Showing <b>{{ displayedLogs.length }}</b> groups (<b>{{ logs.length }}</b> loaded of <b>{{ displayTotal }}</b>)
                        </span>
                        <span v-else>
                            Showing <b>{{ displayedLogs.length }}</b> of <b>{{ displayTotal }}</b> logs matching current filters
                        </span>
                    </div>
                    <div class="flex items-center gap-3">
                        <button type="button" @click="showChart = !showChart"
                            class="text-[11px] font-medium text-slate-500 hover:text-slate-900 dark:hover:text-white underline-offset-2 hover:underline">
                            {{ showChart ? 'Hide chart' : 'Show chart' }}
                        </button>
                        <div v-if="['tasks', 'dns'].includes(currentTab)" class="flex items-center gap-1.5">
                            <span class="text-[11px] font-medium text-slate-500 dark:text-slate-400">Auto-refresh (5s)</span>
                            <ToggleSwitch v-model="autoRefresh" />
                        </div>
                    </div>
                </div>

                <!-- Compact Volume / Severity Histogram -->
                <div v-if="showChart && logs.length > 0" class="pt-1 border-t border-slate-100 dark:border-slate-800/70">
                    <div class="h-[135px] w-full">
                        <apexchart type="bar" height="100%" :options="logChartOptions" :series="logChartSeries" />
                    </div>
                </div>
            </div>

            <!-- Logs Table -->
            <div class="content-panel">
                <div class="overflow-x-auto">
                    <table class="w-full table-fixed divide-y divide-slate-100 dark:divide-slate-800/70">
                        <thead class="bg-transparent">
                            <tr class="border-b border-slate-100 dark:border-slate-800/70">
                                <th scope="col" class="table-header-cell w-40 text-left px-4 py-3.5">Timestamp</th>
                                <template v-if="currentTab === 'dns'">
                                    <th scope="col" class="table-header-cell w-24 text-left px-4 py-3.5">Status</th>
                                    <th scope="col" class="table-header-cell text-left px-4 py-3.5">Domain</th>
                                    <th scope="col" class="table-header-cell w-44 text-left px-4 py-3.5">Client</th>
                                    <th scope="col" class="table-header-cell w-24 text-left px-4 py-3.5">Latency</th>
                                    <th scope="col" class="table-header-cell w-28 text-right px-4 py-3.5">Actions</th>
                                </template>
                                <template v-else>
                                    <th scope="col" class="table-header-cell w-36 text-left px-4 py-3.5">
                                        {{ currentTab === 'tasks' ? 'Type' : 'Level' }}
                                    </th>
                                    <th scope="col" class="table-header-cell w-44 text-left px-4 py-3.5">
                                        {{ currentTab === 'tasks' ? 'Target' : 'Module' }}
                                    </th>
                                    <th scope="col" class="table-header-cell text-left px-4 py-3.5">Message</th>
                                </template>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-100 dark:divide-slate-800/70">
                            <tr v-if="loading && logs.length === 0">
                                <td :colspan="currentTab === 'dns' ? 6 : 4" class="px-6 py-20 text-center">
                                    <RefreshCw class="h-8 w-8 mx-auto animate-spin mb-2 text-slate-400" />
                                    <p class="text-slate-500 dark:text-slate-400">Loading logs...</p>
                                </td>
                            </tr>
                            <tr v-else-if="logs.length === 0">
                                <td :colspan="currentTab === 'dns' ? 6 : 4" class="px-6 py-20 text-center">
                                    <p class="text-slate-500 dark:text-slate-400 italic">No logs found matching your
                                        criteria.</p>
                                </td>
                            </tr>
                            <template v-else-if="currentTab === 'dns'">
                                <tr v-for="(log, idx) in displayedLogs" :key="idx" class="hover-row">
                                    <td class="table-data-cell font-mono text-xs opacity-70">
                                        {{ formatTime(log.timestamp) }}
                                    </td>
                                    <td class="table-data-cell">
                                        <span v-if="log.is_blocked"
                                            class="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300">
                                            Blocked
                                        </span>
                                        <span v-else
                                            class="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300">
                                            Allowed
                                        </span>
                                    </td>
                                    <td class="table-data-cell font-mono text-sm break-all font-bold text-slate-700 dark:text-slate-200">
                                        <div>{{ log.domain }}</div>
                                        <div v-if="log.category" class="text-[10px] uppercase tracking-wider text-slate-400 dark:text-slate-500">{{ log.category }}</div>
                                    </td>
                                    <td class="table-data-cell font-mono text-xs opacity-80">
                                        <div class="font-bold">{{ log.device_name || 'Unknown' }}</div>
                                        <div class="text-[10px] text-slate-400">{{ log.client_ip }}</div>
                                    </td>
                                    <td class="table-data-cell font-mono text-xs opacity-70">
                                        {{ log.response_time }}ms
                                    </td>
                                    <td class="table-data-cell text-right">
                                        <button v-if="log.is_blocked" @click="toggleAdGuardRule(log.domain, 'allow')"
                                            class="h-8 px-3 inline-flex items-center justify-center gap-1.5 bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500 hover:text-white rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all border-none cursor-pointer">
                                            <ShieldCheck class="w-3.5 h-3.5" />
                                            Allow
                                        </button>
                                        <button v-else @click="toggleAdGuardRule(log.domain, 'block')"
                                            class="h-8 px-3 inline-flex items-center justify-center gap-1.5 bg-red-500/10 text-red-600 hover:bg-red-500 hover:text-white rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all border-none cursor-pointer">
                                            <X class="w-3.5 h-3.5" />
                                            Block
                                        </button>
                                    </td>
                                </tr>
                            </template>
                            <template v-else>
                                <tr v-for="(log, idx) in displayedLogs" :key="idx"
                                    @click="openLogModal(log)"
                                    class="hover-row cursor-pointer">
                                    <td class="table-data-cell !px-4 font-mono text-xs opacity-70 !whitespace-normal break-words">
                                        {{ formatTime(log.timestamp) }}
                                    </td>

                                    <!-- Task Type or Level -->
                                    <td class="table-data-cell !px-4 !whitespace-normal">
                                        <span v-if="currentTab === 'tasks'" :class="[
                                            'inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider',
                                            getTaskColor(log.task_type)
                                        ]">
                                            <component :is="getTaskIcon(log.task_type)" class="w-3 h-3 shrink-0" />
                                            <span class="truncate">{{ getTaskLabel(log.task_type) }}</span>
                                        </span>
                                        <span v-else :class="[
                                            'inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider',
                                            levelColors[log.level] || 'bg-slate-100 text-slate-800 dark:bg-slate-700 dark:text-slate-300'
                                        ]">
                                            {{ log.level }}
                                        </span>
                                    </td>

                                    <!-- Target or Module -->
                                    <td class="table-data-cell !px-4 font-mono text-xs opacity-80 !whitespace-normal break-all">
                                        <div v-if="currentTab === 'tasks'" class="flex flex-col min-w-0">
                                            <span class="font-bold text-slate-700 dark:text-slate-300 truncate" :title="log.target || '-'">{{ log.target || '-' }}</span>
                                            <span v-if="log.event_type" class="text-[10px] uppercase tracking-wide"
                                                :class="{ 'text-emerald-600': log.event_type === 'completed', 'text-blue-600': log.event_type === 'started', 'text-red-600': log.event_type === 'failed' }">
                                                {{ log.event_type }}
                                            </span>
                                        </div>
                                        <span v-else class="block truncate" :title="log.path">{{ log.module }}:{{ log.line }}</span>
                                    </td>

                                    <!-- Message and Details (wrapped by default; click row for full modal) -->
                                    <td class="table-data-cell !px-4 font-mono text-xs !whitespace-normal break-words">
                                        <div class="flex items-start justify-between gap-2">
                                            <div class="min-w-0 flex-1">
                                                <div class="flex items-start gap-1.5">
                                                    <div class="line-clamp-2 text-slate-800 dark:text-slate-200 flex-1 min-w-0">{{ log.message }}</div>
                                                    <span v-if="log._count && log._count > 1"
                                                        class="shrink-0 px-1.5 py-0.5 rounded bg-slate-200/80 dark:bg-slate-700 text-slate-700 dark:text-slate-200 text-[10px] font-bold tabular-nums"
                                                        :title="`${log._count} occurrences (${formatTime(log._firstTs)} → ${formatTime(log.timestamp)})`">
                                                        ×{{ log._count }}
                                                    </span>
                                                </div>
                                                <div v-if="log.details" class="mt-1 text-[11px] text-slate-500 dark:text-slate-400 flex flex-wrap gap-x-3 gap-y-0.5">
                                                    <span v-for="(val, key) in log.details" :key="key" class="break-all">
                                                        <span class="opacity-70">{{ key }}:</span> <span class="font-medium">{{ val }}</span>
                                                    </span>
                                                </div>
                                                <div v-if="log.exception"
                                                    class="mt-1.5 px-2 py-1 bg-red-50/70 dark:bg-red-950/20 rounded border border-red-100 dark:border-red-900/30 text-[11px] text-red-600 dark:text-red-400 line-clamp-2 break-words">
                                                    {{ log.exception }}
                                                </div>
                                            </div>
                                            <span v-if="log.duration_ms"
                                                class="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
                                                <Clock class="w-3 h-3" />
                                                <span>{{ log.duration_ms }}ms</span>
                                            </span>
                                        </div>
                                    </td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>

                <!-- Pagination -->
                <div v-if="effectiveTotalPages > 1 || (currentTab === 'all' && groupLogs && groupedLogs.length > 0)"
                    class="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-t border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-900/30 text-[11px] text-slate-500 dark:text-slate-400">
                    <span class="tabular-nums">
                        <template v-if="currentTab === 'all' && groupLogs">
                            Showing <b>{{ groupedPageStart }}–{{ groupedPageEnd }}</b> of <b>{{ groupedLogs.length }}</b> groups
                            <span class="opacity-70">({{ logs.length }} loaded of {{ total }})</span>
                        </template>
                        <template v-else>
                            Page <b>{{ page }}</b> of <b>{{ effectiveTotalPages }}</b> · <b>{{ total }}</b> logs
                        </template>
                    </span>
                    <div v-if="effectiveTotalPages > 1" class="flex items-center gap-1">
                        <button @click="changePage(page - 1)" :disabled="page <= 1"
                            class="h-7 px-2.5 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
                            Prev
                        </button>
                        <span class="h-7 px-2.5 inline-flex items-center rounded-md bg-slate-100 dark:bg-slate-800 border border-slate-200/80 dark:border-slate-700/80 text-xs font-semibold text-slate-800 dark:text-slate-100 tabular-nums">
                            {{ page }} / {{ effectiveTotalPages }}
                        </span>
                        <button @click="changePage(page + 1)" :disabled="page >= effectiveTotalPages"
                            class="h-7 px-2.5 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
                            Next
                        </button>
                    </div>
                </div>
            </div>
        </template>
    </div>

    <ConfirmationModal :isOpen="showClearConfirm" title="Clear All Logs"
        message="Are you sure you want to delete all system logs? This action cannot be undone and you will lose all historical event data."
        confirmText="Yes, Clear Logs" type="danger" :loading="isClearing" @close="showClearConfirm = false"
        @confirm="confirmClearLogs" />

    <!-- Log Detail Modal (wrapped by default) -->
    <Dialog v-model:visible="showLogModal" modal :draggable="false"
        :style="{ width: '46rem', maxWidth: '94vw' }"
        :header="selectedLog?.task_type ? `${getTaskLabel(selectedLog.task_type)} Event` : 'Log Entry Details'">
        <div v-if="selectedLog" class="space-y-4 text-xs">
            <!-- Metadata Grid -->
            <div class="grid grid-cols-2 sm:grid-cols-3 gap-2.5 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-700/60">
                <div>
                    <div class="text-[10px] uppercase text-slate-400 font-semibold">Timestamp</div>
                    <div class="font-mono text-slate-800 dark:text-slate-100 mt-0.5">{{ formatTime(selectedLog.timestamp) }}</div>
                </div>
                <div v-if="selectedLog.task_type">
                    <div class="text-[10px] uppercase text-slate-400 font-semibold">Type / Status</div>
                    <div class="mt-0.5 flex items-center gap-1.5">
                        <span :class="['inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold uppercase', getTaskColor(selectedLog.task_type)]">
                            {{ getTaskLabel(selectedLog.task_type) }}
                        </span>
                        <span v-if="selectedLog.event_type" class="uppercase text-[10px] font-semibold text-slate-500">{{ selectedLog.event_type }}</span>
                    </div>
                </div>
                <div v-else>
                    <div class="text-[10px] uppercase text-slate-400 font-semibold">Level</div>
                    <div class="mt-0.5">
                        <span :class="['inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase', levelColors[selectedLog.level] || 'bg-slate-100 text-slate-800']">
                            {{ selectedLog.level }}
                        </span>
                    </div>
                </div>
                <div v-if="selectedLog.target || selectedLog.module">
                    <div class="text-[10px] uppercase text-slate-400 font-semibold">{{ selectedLog.task_type ? 'Target' : 'Module' }}</div>
                    <div class="font-mono text-slate-800 dark:text-slate-100 mt-0.5 break-all">
                        {{ selectedLog.task_type ? (selectedLog.target || '-') : `${selectedLog.module}:${selectedLog.line}` }}
                    </div>
                </div>
                <div v-if="selectedLog.duration_ms">
                    <div class="text-[10px] uppercase text-slate-400 font-semibold">Duration</div>
                    <div class="font-mono text-slate-800 dark:text-slate-100 mt-0.5">{{ selectedLog.duration_ms }} ms</div>
                </div>
            </div>

            <!-- Controls -->
            <div class="flex items-center justify-between">
                <label class="inline-flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 cursor-pointer select-none">
                    <input type="checkbox" v-model="modalWrapLines" class="rounded border-slate-300 dark:border-slate-600" />
                    Wrap lines
                </label>
                <button @click="copySelectedLog"
                    class="px-2.5 py-1 rounded-md text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
                    Copy JSON
                </button>
            </div>

            <!-- Message -->
            <div>
                <div class="text-[10px] uppercase text-slate-400 font-semibold mb-1">Message</div>
                <pre class="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-700/80 font-mono text-xs text-slate-800 dark:text-slate-100 max-h-60 overflow-y-auto"
                    :class="modalWrapLines ? 'whitespace-pre-wrap break-words' : 'whitespace-pre overflow-x-auto'">{{ selectedLog.message }}</pre>
            </div>

            <!-- Details JSON -->
            <div v-if="selectedLog.details">
                <div class="text-[10px] uppercase text-slate-400 font-semibold mb-1">Details</div>
                <pre class="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-700/80 font-mono text-xs text-slate-700 dark:text-slate-200 max-h-60 overflow-y-auto"
                    :class="modalWrapLines ? 'whitespace-pre-wrap break-words' : 'whitespace-pre overflow-x-auto'">{{ JSON.stringify(selectedLog.details, null, 2) }}</pre>
            </div>

            <!-- Exception -->
            <div v-if="selectedLog.exception">
                <div class="text-[10px] uppercase text-red-500 font-semibold mb-1">Exception / Traceback</div>
                <pre class="p-3 rounded-lg bg-red-50/70 dark:bg-red-950/20 border border-red-200 dark:border-red-900/40 font-mono text-xs text-red-700 dark:text-red-300 max-h-72 overflow-y-auto"
                    :class="modalWrapLines ? 'whitespace-pre-wrap break-words' : 'whitespace-pre overflow-x-auto'">{{ selectedLog.exception }}</pre>
            </div>
        </div>
    </Dialog>
</template>

<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { ref, onMounted, watch, computed, onUnmounted } from 'vue'
import api from '@/utils/api'
import { copyToClipboard } from '@/utils/clipboard'
import { RefreshCw, Search, Activity, Trash2, Cog, ShieldCheck, Router, Network, Radar, X, Clock, Wifi, Radio } from 'lucide-vue-next'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import ScanHistoryTab from '@/components/ScanHistoryTab.vue'
import ConnectivityEventsTab from '@/components/ConnectivityEventsTab.vue'
import { useNotifications } from '@/composables/useNotifications'
import { useWebSockets } from '@/composables/useWebSockets'
import { formatDate, parseUTC } from '@/utils/date'

// PrimeVue components
import Select from 'primevue/select'
import InputText from 'primevue/inputtext'
import ToggleSwitch from 'primevue/toggleswitch'
import Dialog from 'primevue/dialog'

const { notifySuccess, notifyError } = useNotifications()
const { lastNotification } = useWebSockets()

watch(lastNotification, (notif) => {
    if (notif && (
        currentTab.value === 'tasks' || 
        notif.level === 'ERROR' || 
        notif.level === 'WARNING' ||
        ['started', 'completed', 'failed'].includes(notif.event_type)
    )) {
        fetchLogs()
    }
})

const scanTabRef = ref<any>(null)
const pendingOffline = ref<any[]>([])
const pendingGraceMinutes = ref(5)
let pendingOfflineTimer: ReturnType<typeof setInterval> | null = null

const mqttMessages = ref<any[]>([])
const mqttSearch = ref('')
const mqttLoading = ref(false)
let mqttDebounce: ReturnType<typeof setTimeout> | null = null

const fetchMqttMessages = async () => {
    mqttLoading.value = true
    try {
        const params: any = { limit: 150 }
        if (mqttSearch.value.trim()) params.search = mqttSearch.value.trim()
        const res = await api.get('/mqtt/messages', { params })
        mqttMessages.value = Array.isArray(res.data?.items) ? res.data.items : []
    } catch {
        // non-fatal
    } finally {
        mqttLoading.value = false
    }
}

const debounceMqttFetch = () => {
    if (mqttDebounce) clearTimeout(mqttDebounce)
    mqttDebounce = setTimeout(fetchMqttMessages, 250)
}

const clearMqttMessages = async () => {
    try {
        await api.delete('/mqtt/messages')
        mqttMessages.value = []
        notifySuccess('MQTT message buffer cleared')
    } catch {
        notifyError('Failed to clear MQTT messages')
    }
}

const fetchPendingOffline = async () => {
    try {
        const res = await api.get('/devices/pending-offline')
        if (res.data) {
            pendingOffline.value = Array.isArray(res.data.items) ? res.data.items : []
            pendingGraceMinutes.value = res.data.grace_minutes ?? 5
        }
    } catch {
        // non-fatal
    }
}

const formatCountdown = (seconds: number) => {
    const s = Math.max(0, Math.floor(seconds))
    const m = Math.floor(s / 60)
    const r = s % 60
    return m > 0 ? `${m}m ${String(r).padStart(2, '0')}s` : `${r}s`
}

interface LogRecord {
    timestamp: string
    level: string
    message: string
    module: string
    funcName: string
    line: number
    path: string
    exception?: string
    // Task Event Fields
    task_type?: string
    event_type?: string
    target?: string
    duration_ms?: number
    details?: Record<string, any>
    // DNS Fields
    domain?: string
    status?: string
    response_time?: number
    is_blocked?: boolean
    category?: string
    client_ip?: string
    device_id?: string
    device_name?: string
}

const logs = ref<LogRecord[]>([])
const loading = ref(false)
const limit = ref(20)
const page = ref(1)
const total = ref(0)
const totalPages = ref(1)
const search = ref('')
const levelFilter = ref('WARNING')
const taskTypeFilter = ref('')
const dnsBlockedFilter = ref<any>(null)

const levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']

const levelOptions = [
    { value: '', label: 'All Levels' },
    { value: 'DEBUG', label: 'DEBUG' },
    { value: 'INFO', label: 'INFO' },
    { value: 'WARNING', label: 'WARNING' },
    { value: 'ERROR', label: 'ERROR' },
    { value: 'CRITICAL', label: 'CRITICAL' }
]

const taskTypes = [
    { value: 'scan', label: 'Network Scan', icon: Network },
    { value: 'adguard_sync', label: 'AdGuard Sync', icon: ShieldCheck },
    { value: 'openwrt_sync', label: 'OpenWRT Sync', icon: Router },
]

const taskTypeOptions = [
    { value: '', label: 'All Types' },
    { value: 'scan', label: 'Network Scan' },
    { value: 'adguard_sync', label: 'AdGuard Sync' },
    { value: 'openwrt_sync', label: 'OpenWRT Sync' }
]

const dnsBlockedOptions = [
    { value: null, label: 'All Queries' },
    { value: true, label: 'Blocked Only' },
    { value: false, label: 'Allowed Only' }
]

// Tab and Auto-refresh State
const route = useRoute()
const router = useRouter()
const validLogTabs = ['all', 'connectivity', 'tasks', 'dns', 'scans']
const initialTab = typeof route.query.tab === 'string' && validLogTabs.includes(route.query.tab) ? route.query.tab : 'all'
const currentTab = ref(initialTab)
watch(currentTab, (tab) => {
    if (route.query.tab !== tab) {
        router.replace({ query: { ...route.query, tab } })
    }
})
watch(() => route.query.tab, (tab) => {
    if (typeof tab === 'string' && validLogTabs.includes(tab) && currentTab.value !== tab) {
        currentTab.value = tab
    }
})
const autoRefresh = ref(false)
let autoRefreshInterval: any = null

// Confirmation Modal State
const showClearConfirm = ref(false)
const isClearing = ref(false)

// Log Detail Modal State
const showLogModal = ref(false)
const selectedLog = ref<LogRecord | null>(null)
const modalWrapLines = ref(true)

const openLogModal = (log: LogRecord) => {
    selectedLog.value = log
    showLogModal.value = true
}

const copySelectedLog = async () => {
    if (!selectedLog.value) return
    try {
        await copyToClipboard(JSON.stringify(selectedLog.value, null, 2))
        notifySuccess('Log copied to clipboard')
    } catch {
        notifyError('Failed to copy log')
    }
}

const levelColors: Record<string, string> = {
    'INFO': 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
    'WARNING': 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
    'ERROR': 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
    'CRITICAL': 'bg-red-200 text-red-900 dark:bg-red-900/50 dark:text-red-100 animate-pulse',
    'DEBUG': 'bg-slate-100 text-slate-800 dark:bg-slate-700 dark:text-slate-300'
}

// Task Helper Functions
const getTaskColor = (type?: string) => {
    switch (type) {
        case 'scan': return 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300'
        case 'adguard_sync': return 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
        case 'openwrt_sync': return 'bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-300'
        default: return 'bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-300'
    }
}

const getTaskIcon = (type?: string) => {
    switch (type) {
        case 'scan': return Network
        case 'adguard_sync': return ShieldCheck
        case 'openwrt_sync': return Router
        default: return Activity
    }
}

const getTaskLabel = (type?: string) => {
    switch (type) {
        case 'scan': return 'Network Scan'
        case 'adguard_sync': return 'AdGuard Sync'
        case 'openwrt_sync': return 'OpenWRT Sync'
        default: return type || 'Unknown'
    }
}

const formatTime = (ts: string) => {
    return formatDate(ts)
}

let debounceTimer: any = null
const debounceSearch = () => {
    clearTimeout(debounceTimer)
    debounceTimer = setTimeout(() => {
        page.value = 1
        fetchLogs()
    }, 400)
}

const changePage = (newPage: number) => {
    if (newPage < 1 || newPage > effectiveTotalPages.value) return
    page.value = newPage
    if (!(currentTab.value === 'all' && groupLogs.value)) {
        fetchLogs()
    }
    window.scrollTo({ top: 0, behavior: 'smooth' })
}

const dnsTrafficBuckets = ref<{ label: string; a: number; b: number; c: number }[]>([])

const fetchDnsTraffic = async () => {
    try {
        const res = await api.get('/analytics/dns/traffic', { params: { range: '24h' } })
        const items = Array.isArray(res.data?.series) ? res.data.series : (Array.isArray(res.data) ? res.data : [])
        dnsTrafficBuckets.value = items.map((row: any) => {
            const dt = parseUTC(row.timestamp)
            const blocked = Number(row.blocked || 0)
            const totalCnt = Number(row.total ?? (Number(row.allowed || 0) + blocked))
            const allowed = row.allowed != null ? Number(row.allowed) : Math.max(0, totalCnt - blocked)
            return {
                label: dt.isValid ? dt.toLocal().toFormat('dd/MM HH:mm') : String(row.timestamp || '').slice(5, 16),
                a: blocked,
                b: 0,
                c: allowed,
            }
        })
    } catch {
        dnsTrafficBuckets.value = []
    }
}

const fetchLogs = async () => {
    if (currentTab.value === 'scans' || currentTab.value === 'connectivity') return
    loading.value = true
    try {
        let endpoint = '/logs/'
        if (currentTab.value === 'tasks') {
            endpoint = '/task-events/'
        } else if (currentTab.value === 'dns') {
            endpoint = '/analytics/dns/logs'
        }

        const isGroupedSystem = currentTab.value === 'all' && groupLogs.value
        const params: any = {
            limit: isGroupedSystem ? 500 : limit.value,
            page: isGroupedSystem ? 1 : page.value
        }

        if (currentTab.value === 'all') {
            if (search.value) params.search = search.value
            if (levelFilter.value) params.level = levelFilter.value
        } else if (currentTab.value === 'tasks') {
            if (taskTypeFilter.value) params.task_type = taskTypeFilter.value
        } else if (currentTab.value === 'dns') {
            if (search.value) params.search = search.value
            if (dnsBlockedFilter.value !== null) params.is_blocked = dnsBlockedFilter.value
        }

        if (currentTab.value === 'dns') {
            fetchDnsTraffic()
        }
        const res = await api.get(endpoint, { params })

        logs.value = res.data.items
        total.value = res.data.total
        totalPages.value = res.data.total_pages
        if (!isGroupedSystem) {
            page.value = res.data.page
        } else {
            const maxP = Math.max(1, Math.ceil(groupedLogs.value.length / limit.value))
            if (page.value > maxP) page.value = 1
        }
    } catch (e) {
        notifyError('Failed to fetch logs')
        console.error('Error fetching logs:', e)
    } finally {
        loading.value = false
    }
}

const toggleAdGuardRule = async (domain: string, action: 'block' | 'allow') => {
    try {
        await api.post('/integrations/adguard/rules', { domain, action })
        notifySuccess(`Domain ${domain} enqueued for ${action} rule list sync.`)
        // Optimistic toggle locally
        logs.value.forEach(l => {
            if (l.domain === domain) {
                l.is_blocked = action === 'block'
            }
        })
    } catch (e: any) {
        notifyError(`Failed to update rules: ${e.message}`)
    }
}

const promptClearLogs = () => {
    showClearConfirm.value = true
}

const confirmClearLogs = async () => {
    isClearing.value = true
    try {
        await api.delete('/logs/')
        notifySuccess('All logs cleared successfully')
        logs.value = []
        total.value = 0
        totalPages.value = 1
        page.value = 1
        showClearConfirm.value = false
        // Refresh to ensure empty state
        await fetchLogs()
    } catch (e) {
        notifyError('Failed to clear logs')
        console.error('Error clearing logs:', e)
    } finally {
        isClearing.value = false
    }
}

onMounted(() => {
    fetchLogs()
})

onUnmounted(() => {
    if (autoRefreshInterval) clearInterval(autoRefreshInterval)
})

// Computed property for filtered logs based on current tab
// Since API handles filtering, we just return logs
const groupLogs = ref(true)
const showChart = ref(true)

const groupedLogs = computed(() => {
    const map = new Map<string, LogRecord & { _count: number; _firstTs: string }>()
    for (const log of logs.value) {
        const key = `${log.level || ''}|${log.module || ''}|${log.line || ''}|${log.message || ''}`
        const existing = map.get(key)
        if (existing) {
            existing._count += 1
            if (log.timestamp < existing._firstTs) existing._firstTs = log.timestamp
        } else {
            map.set(key, { ...log, _count: 1, _firstTs: log.timestamp })
        }
    }
    return Array.from(map.values())
})

const effectiveTotalPages = computed(() =>
    currentTab.value === 'all' && groupLogs.value
        ? Math.max(1, Math.ceil(groupedLogs.value.length / limit.value))
        : totalPages.value
)

const groupedPageStart = computed(() =>
    groupedLogs.value.length === 0 ? 0 : (page.value - 1) * limit.value + 1
)
const groupedPageEnd = computed(() =>
    Math.min(page.value * limit.value, groupedLogs.value.length)
)

const displayedLogs = computed(() => {
    if (currentTab.value === 'all' && groupLogs.value) {
        const start = (page.value - 1) * limit.value
        return groupedLogs.value.slice(start, start + limit.value)
    }
    return logs.value
})

const displayTotal = computed(() => total.value)

watch(groupLogs, () => {
    page.value = 1
    if (currentTab.value === 'all') fetchLogs()
})

// Compact log volume / severity histogram (24h real series for DNS, adaptive UTC-safe buckets for other tabs)
const logChartBuckets = computed(() => {
    if (currentTab.value === 'dns' && dnsTrafficBuckets.value.length > 0) {
        return dnsTrafficBuckets.value
    }
    const parsed = logs.value
        .map(log => ({ log, dt: parseUTC(log.timestamp) }))
        .filter(x => x.dt.isValid)
        .sort((x, y) => x.dt.toMillis() - y.dt.toMillis())

    if (!parsed.length) return []

    const spanMs = parsed[parsed.length - 1].dt.toMillis() - parsed[0].dt.toMillis()
    const bucketKey = (dt: any) => {
        const local = dt.toLocal()
        if (spanMs <= 2 * 60 * 1000) return local.toFormat('dd/MM HH:mm:ss')
        if (spanMs <= 3 * 60 * 60 * 1000) return local.toFormat('dd/MM HH:mm')
        if (spanMs <= 48 * 60 * 60 * 1000) return local.toFormat('dd/MM HH:00')
        return local.toFormat('dd/MM')
    }

    const buckets = new Map<string, { label: string; a: number; b: number; c: number }>()
    for (const { log, dt } of parsed) {
        const label = bucketKey(dt)
        let bucket = buckets.get(label)
        if (!bucket) {
            bucket = { label, a: 0, b: 0, c: 0 }
            buckets.set(label, bucket)
        }
        if (currentTab.value === 'dns') {
            if (log.is_blocked) bucket.a += 1
            else bucket.c += 1
        } else if (currentTab.value === 'tasks') {
            bucket.c += 1
        } else {
            const lvl = (log.level || '').toUpperCase()
            if (lvl === 'ERROR' || lvl === 'CRITICAL') bucket.a += 1
            else if (lvl === 'WARNING') bucket.b += 1
            else bucket.c += 1
        }
    }
    return Array.from(buckets.values())
})

const logChartSeries = computed(() => {
    const bs = logChartBuckets.value
    if (currentTab.value === 'dns') {
        return [
            { name: 'Allowed', data: bs.map(b => b.c) },
            { name: 'Blocked', data: bs.map(b => b.a) }
        ]
    }
    if (currentTab.value === 'tasks') {
        return [{ name: 'Tasks', data: bs.map(b => b.c) }]
    }
    return [
        { name: 'Error/Critical', data: bs.map(b => b.a) },
        { name: 'Warning', data: bs.map(b => b.b) },
        { name: 'Info/Debug', data: bs.map(b => b.c) }
    ]
})

const logChartOptions = computed(() => ({
    chart: {
        id: 'logs-histogram',
        stacked: true,
        toolbar: { show: false },
        background: 'transparent',
        fontFamily: 'inherit',
        sparkline: { enabled: false },
        animations: { enabled: false }
    },
    colors: currentTab.value === 'dns'
        ? ['#10b981', '#ef4444']
        : currentTab.value === 'tasks'
            ? ['#3b82f6']
            : ['#ef4444', '#f59e0b', '#64748b'],
    plotOptions: {
        bar: { columnWidth: '60%', borderRadius: 2 }
    },
    dataLabels: { enabled: false },
    legend: {
        show: true,
        position: 'top',
        horizontalAlign: 'right',
        fontSize: '10px',
        markers: { size: 5 }
    },
    xaxis: {
        categories: logChartBuckets.value.map(b => b.label),
        labels: { style: { fontSize: '9px', colors: '#94a3b8' } },
        axisBorder: { show: false },
        axisTicks: { show: false }
    },
    yaxis: {
        tickAmount: 3,
        labels: {
            style: { fontSize: '9px', colors: '#94a3b8' },
            formatter: (v: number) => Math.round(v)
        }
    },
    grid: {
        borderColor: 'rgba(148, 163, 184, 0.2)',
        strokeDashArray: 3
    },
    tooltip: {
        shared: true,
        intersect: false
    }
}))

// Auto-refresh watcher
watch(autoRefresh, (enabled) => {
    if (enabled) {
        // Start auto-refresh
        autoRefreshInterval = setInterval(() => {
            if (['tasks', 'dns'].includes(currentTab.value)) {
                fetchLogs()
            }
        }, 5000)
    } else {
        // Stop auto-refresh
        if (autoRefreshInterval) {
            clearInterval(autoRefreshInterval)
            autoRefreshInterval = null
        }
    }
})

// Stop auto-refresh when switching away from tasks tab
watch(currentTab, (newTab, oldTab) => {
    if (!['tasks', 'dns'].includes(newTab) && autoRefresh.value) {
        autoRefresh.value = false
    }

    if (newTab === 'connectivity') {
        fetchPendingOffline()
    }
    if (newTab === 'mqtt') {
        fetchMqttMessages()
        return
    }

    if (newTab === 'scans') return

    // Reset page and filters when switching tabs
    page.value = 1
    search.value = ''
    if (newTab === 'tasks') {
        taskTypeFilter.value = ''
    } else if (newTab === 'dns') {
        dnsBlockedFilter.value = null
    } else {
        levelFilter.value = 'WARNING'
    }

    fetchLogs()
})

onMounted(() => {
    fetchPendingOffline()
    pendingOfflineTimer = setInterval(fetchPendingOffline, 10000)
})

onUnmounted(() => {
    if (pendingOfflineTimer) clearInterval(pendingOfflineTimer)
})
</script>
