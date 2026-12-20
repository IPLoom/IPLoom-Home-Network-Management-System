<template>
  <div class="space-y-4">
    <!-- Header -->
    <div class="page-header flex-col sm:flex-row sm:items-center">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Device Lifecycle</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          <template v-if="staleDays > 0">
            Track newly discovered arrivals and clean up devices offline for {{ staleDays }}+ days
          </template>
          <template v-else>
            Track newly discovered arrivals · Stale device alerts are currently disabled
          </template>
        </p>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <router-link :to="{ path: '/settings', query: { tab: 'general' } }"
          class="btn-action h-8 px-2.5 flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-200">
          <SlidersHorizontal class="w-3.5 h-3.5" />
          <span>Threshold: {{ staleDays > 0 ? `${staleDays}d` : 'Off' }}</span>
        </router-link>
        <button type="button" @click="fetchLifecycle" :disabled="loading" aria-label="Refresh lifecycle data"
          class="btn-action h-8 w-8 flex items-center justify-center disabled:opacity-50" v-tooltip="'Refresh'">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        </button>
      </div>
    </div>

    <ErrorBanner :message="fetchError" @retry="fetchLifecycle" />

    <!-- KPI Row -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <template v-if="loading && !loaded">
        <div v-for="i in 4" :key="'lc-skel-' + i" class="card-stat">
          <Skeleton width="1.75rem" height="1.75rem" borderRadius="8px" />
          <div class="mt-2 space-y-1.5">
            <Skeleton width="3.5rem" height="1.5rem" />
            <Skeleton width="5.5rem" height="0.65rem" />
          </div>
        </div>
      </template>
      <template v-else>
        <button type="button" @click="activeTab = 'new'" class="card-stat text-left cursor-pointer hover:border-emerald-500/40 transition-colors">
          <div class="flex items-center justify-between w-full">
            <div class="p-1.5 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <Sparkles class="w-4 h-4" />
            </div>
            <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 tabular-nums">
              {{ summary.new_7d }} in 7d
            </span>
          </div>
          <div class="mt-2">
            <p class="heading-xl tabular-nums">{{ summary.new_24h }}</p>
            <p class="subtext-caps">New (Last 24h)</p>
          </div>
        </button>

        <button type="button" @click="activeTab = 'stale'" class="card-stat text-left cursor-pointer hover:border-amber-500/40 transition-colors">
          <div class="flex items-center justify-between w-full">
            <div class="p-1.5 rounded-lg bg-amber-500/10 text-amber-600 dark:text-amber-400">
              <Clock class="w-4 h-4" />
            </div>
            <span v-if="staleDays > 0" class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-600 dark:text-amber-400 tabular-nums">
              ≥ {{ staleDays }}d offline
            </span>
          </div>
          <div class="mt-2">
            <p class="heading-xl tabular-nums">{{ summary.stale_count }}</p>
            <p class="subtext-caps">Stale Devices</p>
          </div>
        </button>

        <div class="card-stat">
          <div class="flex items-center justify-between w-full">
            <div class="p-1.5 rounded-lg bg-slate-100 dark:bg-slate-700/70 text-slate-600 dark:text-slate-300">
              <Shuffle class="w-4 h-4" />
            </div>
            <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300 tabular-nums">
              {{ summary.randomized_stale_count }} stale
            </span>
          </div>
          <div class="mt-2">
            <p class="heading-xl tabular-nums">{{ summary.randomized_mac_count }}</p>
            <p class="subtext-caps">Randomized MACs</p>
          </div>
        </div>

        <div class="card-stat">
          <div class="flex items-center justify-between w-full">
            <div class="p-1.5 rounded-lg bg-slate-100 dark:bg-slate-700/70 text-slate-600 dark:text-slate-300">
              <Calendar class="w-4 h-4" />
            </div>
            <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300 tabular-nums">
              {{ trustRatio }}% trusted
            </span>
          </div>
          <div class="mt-2">
            <p class="heading-xl tabular-nums">{{ summary.avg_fleet_age_days }}d</p>
            <p class="subtext-caps">Avg Fleet Age</p>
          </div>
        </div>
      </template>
    </div>

    <!-- Interesting Facts & Fleet Age Distribution -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <!-- Fleet Highlights & Facts -->
      <div class="lg:col-span-7 card-base !p-4 space-y-3">
        <div class="flex items-center justify-between">
          <div>
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Fleet Facts &amp; Highlights</h2>
            <p class="text-[11px] text-slate-500 dark:text-slate-400">Notable patterns across {{ summary.total }} tracked devices</p>
          </div>
          <span class="text-[11px] font-mono text-slate-500 tabular-nums">
            {{ summary.online }} online · {{ summary.offline }} offline
          </span>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <!-- Oldest Veteran -->
          <button v-if="facts.oldest_device" type="button" @click="goToDevice(facts.oldest_device.id)"
            class="p-3 rounded-lg border border-slate-200/80 dark:border-slate-700/70 bg-slate-50/70 dark:bg-slate-900/40 hover:border-slate-400 dark:hover:border-slate-500 transition-colors text-left">
            <div class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              <Award class="w-3.5 h-3.5 text-slate-500" /> Network Veteran
            </div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white truncate mt-1">{{ facts.oldest_device.name }}</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
              Known for <strong class="text-slate-800 dark:text-slate-200">{{ facts.oldest_device.age_days }}d</strong> · {{ facts.oldest_device.ip }}
            </div>
          </button>

          <!-- Latest Arrival -->
          <button v-if="facts.newest_device" type="button" @click="goToDevice(facts.newest_device.id)"
            class="p-3 rounded-lg border border-slate-200/80 dark:border-slate-700/70 bg-slate-50/70 dark:bg-slate-900/40 hover:border-emerald-500/40 transition-colors text-left">
            <div class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
              <Radar class="w-3.5 h-3.5" /> Latest Arrival
            </div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white truncate mt-1">{{ facts.newest_device.name }}</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
              Joined <strong class="text-slate-800 dark:text-slate-200">{{ formatRelativeTime(facts.newest_device.first_seen) }}</strong> · {{ facts.newest_device.ip }}
            </div>
          </button>

          <!-- Longest Offline Ghost -->
          <button v-if="facts.longest_offline" type="button" @click="goToDevice(facts.longest_offline.id)"
            class="p-3 rounded-lg border border-amber-500/25 bg-amber-500/5 hover:border-amber-500/50 transition-colors text-left">
            <div class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-amber-600 dark:text-amber-400">
              <Ghost class="w-3.5 h-3.5" /> Longest Ghost
            </div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white truncate mt-1">{{ facts.longest_offline.name }}</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
              Offline <strong class="text-amber-700 dark:text-amber-400">{{ facts.longest_offline.offline_days }} days</strong> · {{ facts.longest_offline.ip }}
            </div>
          </button>
          <div v-else class="p-3 rounded-lg border border-emerald-500/20 bg-emerald-500/5">
            <div class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
              <CheckCircle2 class="w-3.5 h-3.5" /> Clean Fleet
            </div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white mt-1">No stale ghosts</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
              Every offline device was seen within the last {{ staleDays }}d.
            </div>
          </div>

          <!-- Top Stale Sources -->
          <div class="p-3 rounded-lg border border-slate-200/80 dark:border-slate-700/70 bg-slate-50/70 dark:bg-slate-900/40">
            <div class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              <Info class="w-3.5 h-3.5" /> Top Stale Sources
            </div>
            <div v-if="facts.top_stale_vendors?.length" class="mt-1.5 flex flex-wrap gap-1">
              <span v-for="v in facts.top_stale_vendors" :key="v.vendor"
                class="px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-[10px] font-medium text-slate-700 dark:text-slate-300 tabular-nums">
                {{ v.vendor }} ({{ v.count }})
              </span>
            </div>
            <p v-else class="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              Private/randomized phone MACs often show up here as stale guests.
            </p>
          </div>
        </div>
      </div>

      <!-- Fleet Age Distribution -->
      <div class="lg:col-span-5 card-base !p-4 flex flex-col justify-between gap-3">
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Fleet Age Distribution</h2>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">How long devices have been known on your LAN</p>
        </div>

        <div class="space-y-2.5">
          <div v-for="b in facts.age_buckets" :key="b.label" class="space-y-1">
            <div class="flex items-center justify-between text-[11px]">
              <span class="font-medium text-slate-600 dark:text-slate-300 font-mono">{{ b.label }}</span>
              <span class="font-mono text-slate-500 tabular-nums">
                {{ b.count }} <span class="text-slate-400">({{ pctOfTotal(b.count) }}%)</span>
              </span>
            </div>
            <div class="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-700/70 overflow-hidden">
              <div class="h-full rounded-full bg-slate-900 dark:bg-white transition-all duration-300"
                :style="{ width: `${pctOfTotal(b.count)}%` }"></div>
            </div>
          </div>
        </div>

        <div class="pt-2 border-t border-slate-100 dark:border-slate-700/60 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
          <span>Active Ratio</span>
          <span class="font-semibold text-slate-900 dark:text-white tabular-nums">
            {{ pctOfTotal(summary.online) }}% online ({{ summary.online }}/{{ summary.total }})
          </span>
        </div>
      </div>
    </div>

    <!-- Possible Duplicates (Smart Randomized-MAC Merge Suggestions) -->
    <div v-if="mergeSuggestions.length > 0" class="card-base !p-4 space-y-3">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Possible Duplicate Devices ({{ mergeSuggestions.length }})</h2>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Likely rotated/randomized MAC pairs — merge to preserve unified history</p>
        </div>
      </div>
      <div class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200/80 dark:border-slate-700/70 rounded-lg overflow-hidden">
        <div v-for="s in mergeSuggestions" :key="s.source.id + '->' + s.target.id"
          class="p-3 bg-white dark:bg-slate-800/60 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div class="min-w-0 space-y-0.5">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="font-semibold text-slate-900 dark:text-white">{{ s.source.name }}</span>
              <span class="font-mono text-[10px] text-slate-400">({{ s.source.mac }})</span>
              <span class="text-slate-400">→</span>
              <span class="font-semibold text-emerald-600 dark:text-emerald-400">{{ s.target.name }}</span>
              <span class="font-mono text-[10px] text-slate-400">({{ s.target.mac }})</span>
              <span class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[10px] font-semibold tabular-nums">{{ s.confidence }}% match</span>
            </div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400">{{ s.reasons.join(' · ') }}</div>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" @click="mergeSuggested(s)" :disabled="mergingId === s.source.id"
              class="btn-primary h-7 !px-2.5 !text-[11px]">
              {{ mergingId === s.source.id ? 'Merging…' : 'Merge' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Actionable New & Stale Lists -->
    <div class="content-panel">
      <!-- Tabs & Bulk Actions -->
      <div class="px-4 py-3 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
        <div class="seg-tabs">
          <button type="button" @click="activeTab = 'stale'" class="seg-tab" :class="activeTab === 'stale' ? 'seg-tab-active' : ''">
            <Clock class="w-3.5 h-3.5" />
            <span>Stale ({{ staleDevices.length }})</span>
          </button>
          <button type="button" @click="activeTab = 'new'" class="seg-tab" :class="activeTab === 'new' ? 'seg-tab-active' : ''">
            <Sparkles class="w-3.5 h-3.5" />
            <span>New · 7d ({{ newDevices.length }})</span>
          </button>
        </div>

        <div v-if="activeTab === 'stale' && staleDevices.length > 0" class="flex items-center gap-2">
          <button type="button" @click="toggleSelectAllStale" class="pagination-btn h-8 text-xs">
            {{ allStaleSelected ? 'Clear Selection' : `Select All (${staleDevices.length})` }}
          </button>
          <button v-if="selectedStaleIds.length > 0" type="button" @click="confirmBulkDelete"
            class="h-8 px-3 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors">
            <Trash2 class="w-3.5 h-3.5" />
            <span>Remove Selected ({{ selectedStaleIds.length }})</span>
          </button>
        </div>
      </div>

      <!-- Stale Devices Table -->
      <div v-if="activeTab === 'stale'" class="overflow-x-auto">
        <div v-if="loading && !loaded" class="p-4 space-y-2">
          <Skeleton v-for="i in 4" :key="'st-sk-' + i" height="2.75rem" borderRadius="8px" />
        </div>
        <div v-else-if="staleDevices.length === 0" class="p-10 text-center space-y-1.5">
          <CheckCircle2 class="w-8 h-8 text-emerald-500 mx-auto" />
          <p class="text-sm font-semibold text-slate-900 dark:text-white">No stale devices to clean up</p>
          <p class="text-xs text-slate-500 dark:text-slate-400">
            {{ staleDays > 0 ? `No offline devices have been unseen for ${staleDays}+ days.` : 'Stale device alerts are disabled in Settings.' }}
          </p>
        </div>
        <table v-else class="w-full text-left border-collapse">
          <thead class="bg-slate-50/80 dark:bg-slate-900/40 border-b border-slate-200/80 dark:border-slate-700/80">
            <tr class="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <th class="py-2.5 pl-4 pr-2 w-8">
                <input type="checkbox" :checked="allStaleSelected" @change="toggleSelectAllStale"
                  aria-label="Select all stale devices" class="rounded border-slate-300 dark:border-slate-600 cursor-pointer" />
              </th>
              <th class="py-2.5 px-3">Device</th>
              <th class="py-2.5 px-3">Network</th>
              <th class="py-2.5 px-3">Vendor / Type</th>
              <th class="py-2.5 px-3">Offline For</th>
              <th class="py-2.5 pl-3 pr-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50 text-xs">
            <tr v-for="d in staleDevices" :key="d.id" class="hover-row">
              <td class="py-2.5 pl-4 pr-2">
                <input type="checkbox" :value="d.id" v-model="selectedStaleIds"
                  :aria-label="`Select ${d.display_name || d.name || d.ip}`"
                  class="rounded border-slate-300 dark:border-slate-600 cursor-pointer" />
              </td>
              <td class="py-2.5 px-3">
                <button type="button" @click="goToDevice(d.id)" class="flex items-center gap-2.5 text-left group">
                  <div class="p-1.5 rounded-lg bg-slate-100 dark:bg-slate-700/70 text-slate-500 dark:text-slate-300">
                    <component :is="getIcon(d.icon || 'help-circle')" class="w-4 h-4" />
                  </div>
                  <div class="min-w-0">
                    <div class="font-semibold text-slate-900 dark:text-white group-hover:underline truncate max-w-[220px]">
                      {{ d.display_name || d.name || d.ip }}
                    </div>
                    <div class="flex items-center gap-1.5 mt-0.5">
                      <span v-if="d.is_trusted" class="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">Trusted</span>
                      <span v-else class="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-700 text-slate-500">Untrusted</span>
                      <span v-if="d.is_randomized_mac" class="text-[10px] font-medium px-1.5 py-0.2 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400">Randomized MAC</span>
                    </div>
                  </div>
                </button>
              </td>
              <td class="py-2.5 px-3 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                <div>{{ d.ip }}</div>
                <div class="text-[10px] text-slate-400">{{ d.mac || 'No MAC' }}</div>
              </td>
              <td class="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                <div class="truncate max-w-[160px]">{{ d.vendor || 'Unknown' }}</div>
                <div class="text-[10px] text-slate-400 capitalize">{{ d.device_type || 'Unclassified' }}</div>
              </td>
              <td class="py-2.5 px-3">
                <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400 font-semibold text-[11px] tabular-nums">
                  {{ d.offline_days }} days
                </span>
                <div class="text-[10px] text-slate-400 mt-0.5">Last seen {{ formatRelativeTime(d.last_seen) }}</div>
              </td>
              <td class="py-2.5 pl-3 pr-4 text-right whitespace-nowrap">
                <div class="inline-flex items-center gap-1">
                  <button type="button" @click="goToDevice(d.id)" class="pagination-btn h-7 !px-2 text-[11px]">Inspect</button>
                  <button type="button" @click="confirmSingleDelete(d)" :aria-label="`Remove ${d.display_name || d.name || d.ip}`"
                    class="h-7 px-2 rounded-lg text-[11px] font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors inline-flex items-center gap-1">
                    <Trash2 class="w-3.5 h-3.5" /> Remove
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- New Devices Table -->
      <div v-else class="overflow-x-auto">
        <div v-if="loading && !loaded" class="p-4 space-y-2">
          <Skeleton v-for="i in 4" :key="'nw-sk-' + i" height="2.75rem" borderRadius="8px" />
        </div>
        <div v-else-if="newDevices.length === 0" class="p-10 text-center space-y-1.5">
          <Radar class="w-8 h-8 text-slate-400 mx-auto" />
          <p class="text-sm font-semibold text-slate-900 dark:text-white">No new devices in the last 7 days</p>
          <p class="text-xs text-slate-500 dark:text-slate-400">Your network has been steady with no unfamiliar arrivals.</p>
        </div>
        <table v-else class="w-full text-left border-collapse">
          <thead class="bg-slate-50/80 dark:bg-slate-900/40 border-b border-slate-200/80 dark:border-slate-700/80">
            <tr class="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <th class="py-2.5 pl-4 pr-3">Device</th>
              <th class="py-2.5 px-3">Network</th>
              <th class="py-2.5 px-3">Vendor / Type</th>
              <th class="py-2.5 px-3">First Seen</th>
              <th class="py-2.5 pl-3 pr-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50 text-xs">
            <tr v-for="d in newDevices" :key="d.id" class="hover-row">
              <td class="py-2.5 pl-4 pr-3">
                <button type="button" @click="goToDevice(d.id)" class="flex items-center gap-2.5 text-left group">
                  <div class="relative p-1.5 rounded-lg bg-slate-100 dark:bg-slate-700/70 text-slate-600 dark:text-slate-300">
                    <component :is="getIcon(d.icon || 'help-circle')" class="w-4 h-4" />
                    <span class="absolute -bottom-0.5 -right-0.5 h-2 w-2 rounded-full border border-white dark:border-slate-800"
                      :class="d.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"></span>
                  </div>
                  <div class="min-w-0">
                    <div class="font-semibold text-slate-900 dark:text-white group-hover:underline truncate max-w-[220px]">
                      {{ d.display_name || d.name || d.ip }}
                    </div>
                    <div class="flex items-center gap-1.5 mt-0.5">
                      <span v-if="d.is_new_24h" class="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">Last 24h</span>
                      <span v-if="d.is_trusted" class="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300">Trusted</span>
                      <span v-else class="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400">Untrusted</span>
                      <span v-if="d.is_randomized_mac" class="text-[10px] font-medium px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-700 text-slate-500">Randomized MAC</span>
                    </div>
                  </div>
                </button>
              </td>
              <td class="py-2.5 px-3 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                <div>{{ d.ip }}</div>
                <div class="text-[10px] text-slate-400">{{ d.mac || 'No MAC' }}</div>
              </td>
              <td class="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                <div class="truncate max-w-[160px]">{{ d.vendor || 'Unknown' }}</div>
                <div class="text-[10px] text-slate-400 capitalize">{{ d.device_type || 'Unclassified' }}</div>
              </td>
              <td class="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                <div class="font-medium">{{ formatRelativeTime(d.first_seen) }}</div>
                <div class="text-[10px] text-slate-400">{{ d.status === 'online' ? 'Currently online' : 'Offline' }}</div>
              </td>
              <td class="py-2.5 pl-3 pr-4 text-right whitespace-nowrap">
                <div class="inline-flex items-center gap-1">
                  <button v-if="!d.is_trusted" type="button" @click="trustDevice(d)"
                    class="h-7 px-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 text-[11px] font-semibold inline-flex items-center gap-1 transition-colors">
                    <ShieldCheck class="w-3.5 h-3.5" /> Trust
                  </button>
                  <button type="button" @click="goToDevice(d.id)" class="pagination-btn h-7 !px-2 text-[11px]">Inspect</button>
                  <button type="button" @click="confirmSingleDelete(d)" :aria-label="`Remove ${d.display_name || d.name || d.ip}`"
                    class="h-7 px-2 rounded-lg text-[11px] font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors">
                    <Trash2 class="w-3.5 h-3.5" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <ConfirmationModal
      :isOpen="deleteModal.open"
      :title="deleteModal.title"
      :message="deleteModal.message"
      confirmText="Remove"
      type="danger"
      :loading="deleting"
      @close="deleteModal.open = false"
      @confirm="executeDelete"
    />
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Skeleton from 'primevue/skeleton'
import {
  RefreshCw, SlidersHorizontal, Sparkles, Clock, Shuffle, Calendar,
  Award, Radar, Ghost, CheckCircle2, Info, Trash2, ShieldCheck
} from 'lucide-vue-next'
import api from '@/utils/api'
import { getIcon } from '@/utils/icons'
import { formatRelativeTime } from '@/utils/date'
import { useDeviceStore } from '@/stores/devices'
import { useNotifications } from '@/composables/useNotifications'
import ErrorBanner from '@/components/ErrorBanner.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'

const route = useRoute()
const router = useRouter()
const deviceStore = useDeviceStore()
const { notifySuccess, notifyError } = useNotifications()

const loading = ref(true)
const loaded = ref(false)
const fetchError = ref('')
const activeTab = ref(route.query.tab === 'new' ? 'new' : 'stale')

const staleDays = ref(20)
const summary = ref({
  total: 0, online: 0, offline: 0, trusted: 0, untrusted: 0,
  new_24h: 0, new_7d: 0, stale_count: 0,
  randomized_mac_count: 0, randomized_stale_count: 0, avg_fleet_age_days: 0
})
const newDevices = ref([])
const staleDevices = ref([])
const facts = ref({
  oldest_device: null,
  newest_device: null,
  longest_offline: null,
  age_buckets: [],
  top_stale_vendors: []
})

const selectedStaleIds = ref([])
const mergeSuggestions = ref([])
const mergingId = ref('')
const deleting = ref(false)
const deleteModal = reactive({ open: false, title: '', message: '', ids: [] })

const trustRatio = computed(() =>
  summary.value.total > 0 ? Math.round((summary.value.trusted / summary.value.total) * 100) : 0
)

const pctOfTotal = (count) =>
  summary.value.total > 0 ? Math.round((count / summary.value.total) * 100) : 0

const allStaleSelected = computed(() =>
  staleDevices.value.length > 0 && selectedStaleIds.value.length === staleDevices.value.length
)

const toggleSelectAllStale = () => {
  if (allStaleSelected.value) selectedStaleIds.value = []
  else selectedStaleIds.value = staleDevices.value.map(d => d.id)
}

const fetchLifecycle = async () => {
  loading.value = true
  fetchError.value = ''
  try {
    const [res, sugRes] = await Promise.allSettled([
      api.get('/devices/lifecycle'),
      api.get('/devices/merge-suggestions')
    ])
    if (res.status !== 'fulfilled') throw res.reason
    const data = res.value.data || {}
    mergeSuggestions.value = sugRes.status === 'fulfilled' ? (sugRes.value.data?.suggestions || []) : []
    staleDays.value = data.stale_days ?? 20
    summary.value = data.summary || summary.value
    newDevices.value = data.new_devices || []
    staleDevices.value = data.stale_devices || []
    facts.value = data.facts || facts.value
    selectedStaleIds.value = selectedStaleIds.value.filter(id => staleDevices.value.some(d => d.id === id))
    if (!loaded.value && !route.query.tab && staleDevices.value.length === 0 && newDevices.value.length > 0) {
      activeTab.value = 'new'
    }
    loaded.value = true
  } catch (e) {
    fetchError.value = e.response?.data?.detail || 'Failed to load device lifecycle data.'
  } finally {
    loading.value = false
  }
}

const goToDevice = (id) => router.push({ name: 'DeviceDetails', params: { id } })

const trustDevice = async (device) => {
  try {
    await api.patch(`/devices/${device.id}`, { is_trusted: true })
    notifySuccess(`Marked ${device.display_name || device.name || device.ip} as trusted`)
    await Promise.all([fetchLifecycle(), deviceStore.fetchStats()])
  } catch {
    notifyError('Failed to trust device')
  }
}

const mergeSuggested = async (s) => {
  mergingId.value = s.source.id
  try {
    await api.post(`/devices/${s.target.id}/merge`, { source_id: s.source.id })
    notifySuccess(`Merged ${s.source.name} into ${s.target.name}`)
    await Promise.all([fetchLifecycle(), deviceStore.fetchStats()])
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to merge devices')
  } finally {
    mergingId.value = ''
  }
}

const confirmSingleDelete = (device) => {
  const label = device.display_name || device.name || device.ip
  deleteModal.title = 'Remove device?'
  deleteModal.message = `Permanently remove "${label}" (${device.ip}) and its history from IPLoom?`
  deleteModal.ids = [device.id]
  deleteModal.open = true
}

const confirmBulkDelete = () => {
  const n = selectedStaleIds.value.length
  deleteModal.title = `Remove ${n} stale device${n === 1 ? '' : 's'}?`
  deleteModal.message = `Permanently remove ${n} selected offline device${n === 1 ? '' : 's'} and their history from IPLoom?`
  deleteModal.ids = [...selectedStaleIds.value]
  deleteModal.open = true
}

const executeDelete = async () => {
  if (!deleteModal.ids.length) return
  deleting.value = true
  try {
    let removed = 0
    for (const id of deleteModal.ids) {
      await api.delete(`/devices/${id}`)
      removed++
    }
    deleteModal.open = false
    selectedStaleIds.value = []
    notifySuccess(`Removed ${removed} device${removed === 1 ? '' : 's'}`)
    await Promise.all([fetchLifecycle(), deviceStore.fetchStats()])
  } catch {
    notifyError('Failed to remove one or more devices')
  } finally {
    deleting.value = false
  }
}

onMounted(fetchLifecycle)
</script>
