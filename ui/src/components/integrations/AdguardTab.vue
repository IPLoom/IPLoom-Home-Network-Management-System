<template>
  <div class="space-y-6">
    <!-- Header Card -->
    <div class="card-base !p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <span>AdGuard Home DNS Blocker</span>
          <span :class="[
            'px-2 py-0.5 text-xs font-semibold rounded-full uppercase tracking-wider',
            isConfigured && isVerified
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-400'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-400'
          ]">
            {{ isConfigured && isVerified ? 'Connected' : (isConfigured ? 'Not Verified' : 'Not Configured') }}
          </span>
        </h2>
        <p v-if="url" class="text-xs font-mono text-slate-400 dark:text-slate-500 mt-1 truncate max-w-sm sm:max-w-md">
          Instance URL: {{ url }}
        </p>
      </div>

      <div class="flex items-center gap-3">
        <button v-if="isConfigured && isVerified"
          @click="handleProtectionClick"
          :disabled="togglingProtection"
          :class="['!px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer shadow-sm flex items-center gap-2 border-none', protectionEnabled ? 'bg-amber-500 hover:bg-amber-600 text-white' : 'bg-emerald-500 hover:bg-emerald-600 text-white']"
        >
          <ShieldAlert v-if="protectionEnabled" class="h-4 w-4" />
          <ShieldCheck v-else class="h-4 w-4" />
          <span>{{ togglingProtection ? 'Updating...' : (protectionEnabled ? 'Disable Protection' : 'Enable Protection') }}</span>
        </button>
        <button 
          @click="syncAdguard" 
          :disabled="syncing || !isConfigured"
          class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer shadow-sm flex items-center gap-2 border-none"
        >
          <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': syncing }" />
          <span>{{ syncing ? 'Syncing...' : 'Sync Now' }}</span>
        </button>
      </div>
    </div>

    <!-- Protection Disabled Warning -->
    <div v-if="isConfigured && isVerified && !protectionEnabled && !loading" class="bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg p-4 text-red-700 dark:text-red-400 text-sm flex items-start gap-3 shadow-sm">
      <ShieldAlert class="h-5 w-5 mt-0.5 shrink-0 text-red-600 dark:text-red-400" />
      <div>
        <h4 class="font-bold text-base">Protection Disabled</h4>
        <p class="mt-1 text-red-600/80 dark:text-red-400/80">
          AdGuard protection is currently turned off. Your network devices are not being shielded against ads, trackers, or malicious domains. It is highly recommended to keep protection enabled.
        </p>
      </div>
    </div>

    <!-- Error State -->
    <div v-if="error" class="bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg p-4 text-red-700 dark:text-red-400 text-sm flex items-start gap-3">
      <ShieldAlert class="h-5 w-5 mt-0.5 shrink-0 text-red-600 dark:text-red-400" />
      <div>
        <h4 class="font-semibold">Integration Error</h4>
        <p class="mt-0.5">{{ error }}</p>
      </div>
    </div>

    <div v-if="loading" class="grid grid-cols-1 md:grid-cols-4 gap-4">
      <div v-for="i in 4" :key="i" class="card-stat min-h-[104px] space-y-3">
        <div class="flex items-center justify-between">
          <Skeleton width="6rem" height="0.75rem" />
          <Skeleton width="2rem" height="2rem" borderRadius="8px" />
        </div>
        <Skeleton width="4.5rem" height="1.5rem" />
        <Skeleton width="7rem" height="0.65rem" />
      </div>
    </div>

    <template v-else-if="isConfigured && isVerified">
      <!-- 24h DNS Stats Overview -->
      <div v-if="stats" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <!-- Total Queries -->
        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Total Queries (24h)</span>
            <div class="p-2 rounded-lg bg-blue-50 dark:bg-blue-500/10 text-blue-600 dark:text-blue-400">
              <Search class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.total_queries_24h.toLocaleString() }}</div>
            <p class="text-xs text-slate-400 mt-1">Processed DNS lookups</p>
          </div>
        </div>

        <!-- Blocked Queries -->
        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Blocked Queries (24h)</span>
            <div class="p-2 rounded-lg bg-red-50 dark:bg-red-500/10 text-red-600 dark:text-red-400">
              <ShieldAlert class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-red-600 dark:text-red-400">{{ stats.blocked_queries_24h.toLocaleString() }}</div>
            <p class="text-xs text-slate-400 mt-1">Threats & trackers filtered</p>
          </div>
        </div>

        <!-- Block Rate -->
        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Blocking Ratio</span>
            <div class="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <Activity class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.block_percentage_24h }}%</div>
            <p class="text-xs text-slate-400 mt-1">Percent of traffic blocked</p>
          </div>
        </div>

        <!-- Latency -->
        <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-5 shadow-sm">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium text-slate-500 dark:text-slate-400">Avg Resolution Latency</span>
            <div class="p-2 rounded-lg bg-amber-50 dark:bg-amber-500/10 text-amber-600 dark:text-amber-400">
              <Clock class="h-5 w-5" />
            </div>
          </div>
          <div class="mt-2">
            <div class="text-2xl font-bold text-slate-800 dark:text-slate-100">{{ stats.avg_response_time_ms }} ms</div>
            <p class="text-xs text-slate-400 mt-1">Response time speed</p>
          </div>
        </div>
      </div>

      <!-- Domain Filter Test Tool -->
      <div class="card-base !p-5 space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 class="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <Search class="h-4 w-4 text-blue-500" />
              <span>Test Domain Filtering</span>
            </h3>
            <p class="text-xs text-slate-400 mt-0.5">Check how AdGuard Home evaluates any domain, which filter list or allowlist rule matches, and why</p>
          </div>
          <form @submit.prevent="runDomainCheck" class="flex items-center gap-2 w-full sm:w-auto">
            <input
              v-model="testDomain"
              type="text"
              placeholder="e.g. doubleclick.net"
              class="h-8 px-3 rounded-lg text-xs font-mono bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 flex-1 sm:w-64 focus:outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20"
            />
            <button type="submit" :disabled="testingDomain || !testDomain.trim()"
              class="h-8 px-3.5 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 transition-colors shrink-0">
              {{ testingDomain ? 'Testing...' : 'Test' }}
            </button>
          </form>
        </div>

        <!-- Detailed Result -->
        <div v-if="testResult" class="rounded-lg border border-slate-200/80 dark:border-slate-700/80 bg-slate-50/70 dark:bg-slate-900/50 p-4 space-y-3 text-xs">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="px-2 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider"
                :class="testResult.action === 'blocked'
                  ? 'bg-red-500/15 text-red-600 dark:text-red-400'
                  : (testResult.action === 'rewritten'
                    ? 'bg-blue-500/15 text-blue-600 dark:text-blue-400'
                    : 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400')">
                {{ testResult.action }}
              </span>
              <span class="font-mono font-semibold text-slate-900 dark:text-white">{{ testResult.domain }}</span>
              <span class="px-1.5 py-0.5 rounded bg-slate-200/70 dark:bg-slate-800 text-slate-600 dark:text-slate-300 text-[10px]">
                {{ testResult.category }}
              </span>
            </div>
            <div class="flex items-center gap-2">
              <button v-if="testResult.action === 'blocked'" @click="quickAllowAndRetest(testResult.domain)"
                class="px-2.5 py-1 rounded-md text-[11px] font-medium border border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10">
                Add to Allowlist & Re-test
              </button>
              <button v-else-if="testResult.reason === 'NotFilteredWhiteList'" @click="removeAllowAndRetest(testResult.domain)"
                class="px-2.5 py-1 rounded-md text-[11px] font-medium border border-red-500/40 text-red-600 dark:text-red-400 hover:bg-red-500/10">
                Remove from Allowlist & Re-test
              </button>
            </div>
          </div>

          <div class="text-slate-700 dark:text-slate-200 font-medium">{{ testResult.summary }}</div>

          <!-- Matched Rules -->
          <div v-if="testResult.matched_rules?.length" class="space-y-1">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Matched Rules</div>
            <div v-for="(mr, i) in testResult.matched_rules" :key="i"
              class="flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5 rounded bg-white dark:bg-slate-800 border border-slate-200/70 dark:border-slate-700/70">
              <code class="font-mono text-slate-800 dark:text-slate-100">{{ mr.rule }}</code>
              <span class="text-[11px] text-slate-500">{{ mr.filter_name }} (ID {{ mr.filter_id }})</span>
            </div>
          </div>

          <!-- Step-by-step Trace -->
          <div class="space-y-1">
            <div class="text-[10px] uppercase font-semibold text-slate-400">Evaluation Trace</div>
            <ol class="list-decimal list-inside space-y-1 text-slate-600 dark:text-slate-300 font-mono text-[11px]">
              <li v-for="(step, idx) in testResult.steps" :key="idx">{{ step }}</li>
            </ol>
          </div>
        </div>
      </div>

      <!-- Exclusive Allowlist (CRUD + Server-side Search & Pagination) -->
      <div class="space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <ShieldCheck class="h-5 w-5 text-emerald-500" />
            <span>Exclusive Allowlist ({{ allowTotal.toLocaleString() }})</span>
          </h3>
          <div class="flex flex-wrap items-center gap-2">
            <div class="relative">
              <Search class="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                v-model="allowSearch"
                type="text"
                placeholder="Search allowlist..."
                class="h-8 pl-8 pr-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20"
              />
            </div>
            <button @click="openAllowModal()"
              class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors flex items-center gap-1.5">
              <Plus class="h-3.5 w-3.5" />
              <span>Add Domain</span>
            </button>
          </div>
        </div>

        <div class="bg-white dark:bg-slate-800 border border-slate-200/60 dark:border-slate-700/60 rounded-lg overflow-hidden shadow-sm">
          <div class="overflow-x-auto">
            <table class="w-full table-fixed divide-y divide-slate-100 dark:divide-slate-800/70">
              <thead class="bg-transparent">
                <tr class="border-b border-slate-100 dark:border-slate-800/70">
                  <th class="table-header-cell text-left px-5 py-3.5">Domain</th>
                  <th class="table-header-cell text-left px-5 py-3.5 w-56 hidden md:table-cell">Rule</th>
                  <th class="table-header-cell text-center px-5 py-3.5 w-28">Priority</th>
                  <th class="table-header-cell text-right px-5 py-3.5 w-32">Actions</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 dark:divide-slate-800/70 text-xs">
                <tr v-for="entry in allowlist" :key="entry.domain" class="hover-row">
                  <td class="px-5 py-3 font-mono font-semibold text-slate-800 dark:text-slate-100 truncate" :title="entry.domain">
                    {{ entry.domain }}
                  </td>
                  <td class="px-5 py-3 font-mono text-slate-400 truncate hidden md:table-cell" :title="entry.rule">
                    {{ entry.rule }}
                  </td>
                  <td class="px-5 py-3 text-center">
                    <span v-if="entry.important" class="px-2 py-0.5 text-[10px] font-bold rounded bg-amber-500/15 text-amber-600 dark:text-amber-400">
                      $important
                    </span>
                    <span v-else class="text-[11px] text-slate-400">Standard</span>
                  </td>
                  <td class="px-5 py-3 text-right">
                    <div class="inline-flex items-center gap-1.5">
                      <button @click="openAllowModal(entry)" aria-label="Edit allowlist rule"
                        class="p-1.5 rounded-md text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors">
                        <Pencil class="h-3.5 w-3.5" />
                      </button>
                      <button @click="deleteAllowEntry(entry.domain)" aria-label="Delete allowlist rule"
                        class="p-1.5 rounded-md text-red-500 hover:bg-red-500/10 transition-colors">
                        <Trash2 class="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
                <tr v-if="!allowLoading && allowlist.length === 0">
                  <td colspan="4" class="px-5 py-8 text-center text-slate-400 dark:text-slate-500 italic">
                    {{ allowSearch ? 'No allowlist rules match your search.' : 'No exclusive allowlist rules configured in AdGuard.' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="allowTotalPages > 1" class="flex justify-between items-center gap-2 px-5 py-3 border-t border-slate-100 dark:border-slate-700/50 bg-slate-50/50 dark:bg-slate-900/30">
            <span class="text-xs text-slate-500">{{ allowTotal.toLocaleString() }} total rules</span>
            <div class="flex items-center gap-2">
              <button @click="changeAllowPage(allowPage - 1)" :disabled="allowPage <= 1" class="pagination-btn">Previous</button>
              <div class="px-3 py-1 bg-slate-900 dark:bg-white rounded-lg text-xs font-semibold text-white dark:text-slate-900 tabular-nums">
                {{ allowPage }} / {{ allowTotalPages }}
              </div>
              <button @click="changeAllowPage(allowPage + 1)" :disabled="allowPage >= allowTotalPages" class="pagination-btn">Next</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Local DNS Rewrites -->
      <div class="space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <Activity class="h-5 w-5 text-blue-500" />
            <span>Local DNS Rewrites ({{ rewrites.length }})</span>
          </h3>
          <form @submit.prevent="addRewrite" class="flex flex-wrap items-center gap-2">
            <input v-model="rewriteForm.domain" type="text" placeholder="nas.lan"
              class="h-8 px-2.5 rounded-lg text-xs font-mono bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 w-36" />
            <input v-model="rewriteForm.answer" type="text" placeholder="192.168.1.10"
              class="h-8 px-2.5 rounded-lg text-xs font-mono bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 w-36" />
            <button type="submit" :disabled="rewriteSaving || !rewriteForm.domain.trim() || !rewriteForm.answer.trim()"
              class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 flex items-center gap-1">
              <Plus class="h-3.5 w-3.5" />
              <span>Add</span>
            </button>
          </form>
        </div>

        <div class="bg-white dark:bg-slate-800 border border-slate-200/60 dark:border-slate-700/60 rounded-lg overflow-hidden shadow-sm">
          <table class="w-full text-xs">
            <thead>
              <tr class="text-left text-[10px] uppercase text-slate-400 border-b border-slate-100 dark:border-slate-800">
                <th class="px-5 py-3">Domain</th>
                <th class="px-5 py-3">Answer (IP / CNAME)</th>
                <th class="px-5 py-3 text-right w-24">Action</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
              <tr v-for="(rw, i) in rewrites" :key="`${rw.domain}-${rw.answer}-${i}`" class="hover-row">
                <td class="px-5 py-2.5 font-mono font-semibold text-slate-800 dark:text-slate-100">{{ rw.domain }}</td>
                <td class="px-5 py-2.5 font-mono text-slate-600 dark:text-slate-300">{{ rw.answer }}</td>
                <td class="px-5 py-2.5 text-right">
                  <button @click="deleteRewrite(rw)" aria-label="Delete rewrite"
                    class="p-1.5 rounded-md text-red-500 hover:bg-red-500/10 transition-colors">
                    <Trash2 class="h-3.5 w-3.5" />
                  </button>
                </td>
              </tr>
              <tr v-if="rewrites.length === 0">
                <td colspan="3" class="px-5 py-6 text-center text-slate-400 italic">No local DNS rewrites configured.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Recent Blocked Log (Server-side Search & Pagination) -->
      <div class="space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <Ban class="h-5 w-5 text-red-500" />
            <span>Recently Blocked Queries ({{ blockedTotal.toLocaleString() }})</span>
          </h3>
          <div class="relative">
            <Search class="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model="blockedSearch"
              type="text"
              placeholder="Search domain, IP, reason..."
              class="h-8 pl-8 pr-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20 w-full sm:w-64"
            />
          </div>
        </div>

        <div class="bg-white dark:bg-slate-800 border border-slate-200/60 dark:border-slate-700/60 rounded-lg overflow-hidden shadow-sm">
          <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-slate-100 dark:divide-slate-800/70">
              <thead class="bg-transparent">
                <tr class="border-b border-slate-100 dark:border-slate-800/70">
                  <th class="table-header-cell text-left px-5 py-3.5">Timestamp</th>
                  <th class="table-header-cell text-left px-5 py-3.5">Domain Name</th>
                  <th class="table-header-cell text-left px-5 py-3.5">Client</th>
                  <th class="table-header-cell text-center px-5 py-3.5">Type</th>
                  <th class="table-header-cell text-left px-5 py-3.5">Category</th>
                  <th class="table-header-cell text-right px-5 py-3.5">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 dark:divide-slate-800/70">
                <tr 
                  v-for="(log, idx) in blockedItems" 
                  :key="idx"
                  class="hover-row group"
                >
                  <td class="px-5 py-3 text-xs font-mono text-slate-400 truncate max-w-[150px]">
                    {{ formatDate(log.timestamp) }}
                  </td>
                  <td class="px-5 py-3 text-xs font-semibold text-slate-700 dark:text-slate-300 font-mono truncate max-w-sm" :title="log.domain">
                    {{ log.domain }}
                  </td>
                  <td class="px-5 py-3 text-xs">
                    <router-link v-if="log.device_id" :to="`/devices/${log.device_id}`" class="flex items-center gap-2.5 group min-w-0">
                      <div class="icon-box-sm shrink-0">
                        <component :is="getIcon(log.device_icon || log.device_type)" class="w-3.5 h-3.5" />
                      </div>
                      <div class="min-w-0">
                        <div class="font-semibold text-slate-800 dark:text-slate-100 truncate group-hover:underline">
                          {{ log.device_name || log.client_ip }}
                        </div>
                        <div v-if="log.client_ip" class="text-[10px] font-mono text-slate-400 truncate">{{ log.client_ip }}</div>
                      </div>
                    </router-link>
                    <span v-else class="font-mono text-slate-500">{{ log.client_ip || 'Unknown' }}</span>
                  </td>
                  <td class="px-5 py-3 text-center">
                    <span class="px-2 py-0.5 text-[10px] font-bold bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-400 rounded">
                      {{ log.query_type }}
                    </span>
                  </td>
                  <td class="px-5 py-3">
                    <span class="text-xs font-semibold text-slate-500 dark:text-slate-400">
                      {{ log.category || 'Blocklist' }}
                    </span>
                  </td>
                  <td class="px-5 py-3 text-right">
                    <button @click="quickAllowDomain(log.domain)"
                      class="px-2.5 py-1 rounded-md text-[11px] font-medium border border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10 transition-colors">
                      Allow
                    </button>
                  </td>
                </tr>

                <tr v-if="!blockedLoading && blockedItems.length === 0">
                  <td colspan="6" class="px-6 py-8 text-center text-slate-400 dark:text-slate-500 italic">
                    {{ blockedSearch ? 'No blocked queries match your search.' : 'No blocked queries found in local database.' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Server-side Pagination -->
          <div v-if="blockedTotalPages > 1" class="flex justify-between items-center gap-2 px-5 py-3 border-t border-slate-100 dark:border-slate-700/50 bg-slate-50/50 dark:bg-slate-900/30">
            <span class="text-xs text-slate-500">{{ blockedTotal.toLocaleString() }} total blocked</span>
            <div class="flex items-center gap-2">
              <button @click="changeBlockedPage(blockedPage - 1)" :disabled="blockedPage <= 1" class="pagination-btn">
                Previous
              </button>
              <div class="px-3 py-1 bg-slate-900 dark:bg-white rounded-lg text-xs font-semibold text-white dark:text-slate-900 tabular-nums">
                {{ blockedPage }} / {{ blockedTotalPages }}
              </div>
              <button @click="changeBlockedPage(blockedPage + 1)" :disabled="blockedPage >= blockedTotalPages" class="pagination-btn">
                Next
              </button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <div v-else class="bg-white dark:bg-slate-800 rounded-lg p-8 border border-slate-200/60 dark:border-slate-700/60 text-center shadow-sm">
      <div class="max-w-md mx-auto space-y-4">
        <div class="w-16 h-16 bg-amber-50 dark:bg-amber-500/10 text-amber-600 dark:text-amber-400 rounded-full flex items-center justify-center mx-auto">
          <ShieldAlert class="h-8 w-8 text-amber-600 dark:text-amber-400" />
        </div>
        <div>
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-100">AdGuard Home integration is inactive</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Please make sure that the integration is enabled and credentials are verified in Settings page.
          </p>
        </div>
        <div>
          <router-link 
            to="/settings?tab=integrations&provider=adguard" 
            class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 shadow-sm inline-flex items-center justify-center cursor-pointer border-none"
          >
            Go to Settings
          </router-link>
        </div>
      </div>
    </div>

    <ConfirmationModal
      :is-open="showDisableConfirm"
      title="Disable AdGuard Protection?"
      message="This will turn off network-wide DNS ad and malware blocking for all devices until re-enabled."
      confirm-text="Disable Protection"
      type="danger"
      :loading="togglingProtection"
      @close="showDisableConfirm = false"
      @confirm="confirmDisableProtection"
    />

    <!-- Add / Edit Allowlist Rule Modal -->
    <Dialog v-model:visible="showAllowModal" modal :draggable="false"
      :style="{ width: '28rem', maxWidth: '92vw' }"
      :header="allowForm.editing ? 'Edit Allowlist Domain' : 'Add to Exclusive Allowlist'">
      <div class="space-y-4 text-xs">
        <div>
          <label class="block font-medium text-slate-600 dark:text-slate-300 mb-1">Domain</label>
          <input v-model="allowForm.domain" type="text" placeholder="example.com"
            class="w-full h-9 px-3 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 font-mono text-xs" />
          <p class="text-[11px] text-slate-400 mt-1">
            Saved as <code class="font-mono">{{ allowForm.important ? `@@||${allowForm.domain || 'example.com'}^$important` : `@@||${allowForm.domain || 'example.com'}^` }}</code>
          </p>
        </div>
        <label class="inline-flex items-center gap-2 cursor-pointer select-none text-slate-600 dark:text-slate-300">
          <input type="checkbox" v-model="allowForm.important" class="rounded" />
          <span>Override blocklists (<code class="font-mono">$important</code>)</span>
        </label>
        <div class="flex justify-end gap-2 pt-2">
          <button @click="showAllowModal = false"
            class="h-8 px-3 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800">
            Cancel
          </button>
          <button @click="saveAllowEntry" :disabled="allowSaving"
            class="h-8 px-4 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40">
            {{ allowSaving ? 'Saving...' : (allowForm.editing ? 'Save Changes' : 'Add Rule') }}
          </button>
        </div>
      </div>
    </Dialog>
  </div>
</template>

<script setup>
import { ref, reactive, watch, onMounted } from 'vue'
import Skeleton from 'primevue/skeleton'
import Dialog from 'primevue/dialog'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'
import { formatDate as formatDateUtil } from '@/utils/date'
import { getIcon } from '@/utils/icons'
import ConfirmationModal from '@/components/ConfirmationModal.vue'

import {
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Search,
  Activity,
  Clock,
  Ban,
  Plus,
  Pencil,
  Trash2
} from 'lucide-vue-next'

const { notifySuccess, notifyError } = useNotifications()

const loading = ref(true)
const syncing = ref(false)
const error = ref(null)

const isConfigured = ref(false)
const isVerified = ref(false)
const url = ref('')
const stats = ref(null)

const protectionEnabled = ref(false)
const togglingProtection = ref(false)

// Server-side paginated Blocked Queries
const blockedItems = ref([])
const blockedPage = ref(1)
const blockedTotal = ref(0)
const blockedTotalPages = ref(1)
const blockedSearch = ref('')
const blockedLoading = ref(false)
const blockedLimit = 15

const fetchBlocked = async () => {
  blockedLoading.value = true
  try {
    const res = await api.get('/integrations/adguard/blocked', {
      params: { page: blockedPage.value, limit: blockedLimit, search: blockedSearch.value || undefined }
    })
    blockedItems.value = res.data.items || []
    blockedTotal.value = res.data.total || 0
    blockedTotalPages.value = res.data.total_pages || 1
  } catch (err) {
    console.error('Error fetching blocked queries:', err)
  } finally {
    blockedLoading.value = false
  }
}

const changeBlockedPage = (p) => {
  if (p >= 1 && p <= blockedTotalPages.value) {
    blockedPage.value = p
    fetchBlocked()
  }
}

let blockedTimer = null
watch(blockedSearch, () => {
  clearTimeout(blockedTimer)
  blockedTimer = setTimeout(() => {
    blockedPage.value = 1
    fetchBlocked()
  }, 250)
})

// Server-side paginated Exclusive Allowlist CRUD
const allowlist = ref([])
const allowPage = ref(1)
const allowTotal = ref(0)
const allowTotalPages = ref(1)
const allowSearch = ref('')
const allowLoading = ref(false)
const allowLimit = 10

const showAllowModal = ref(false)
const allowSaving = ref(false)
const allowForm = reactive({ editing: false, oldDomain: '', domain: '', important: false })

const fetchAllowlist = async () => {
  allowLoading.value = true
  try {
    const res = await api.get('/integrations/adguard/allowlist', {
      params: { page: allowPage.value, limit: allowLimit, search: allowSearch.value || undefined }
    })
    allowlist.value = res.data.items || []
    allowTotal.value = res.data.total || 0
    allowTotalPages.value = res.data.total_pages || 1
  } catch (err) {
    console.error('Error fetching allowlist:', err)
  } finally {
    allowLoading.value = false
  }
}

const changeAllowPage = (p) => {
  if (p >= 1 && p <= allowTotalPages.value) {
    allowPage.value = p
    fetchAllowlist()
  }
}

let allowTimer = null
watch(allowSearch, () => {
  clearTimeout(allowTimer)
  allowTimer = setTimeout(() => {
    allowPage.value = 1
    fetchAllowlist()
  }, 250)
})

const openAllowModal = (entry = null) => {
  if (entry) {
    allowForm.editing = true
    allowForm.oldDomain = entry.domain
    allowForm.domain = entry.domain
    allowForm.important = Boolean(entry.important)
  } else {
    allowForm.editing = false
    allowForm.oldDomain = ''
    allowForm.domain = ''
    allowForm.important = false
  }
  showAllowModal.value = true
}

const saveAllowEntry = async () => {
  const domain = allowForm.domain.trim()
  if (!domain) {
    notifyError('Domain is required')
    return
  }
  allowSaving.value = true
  try {
    if (allowForm.editing) {
      await api.put('/integrations/adguard/allowlist', {
        old_domain: allowForm.oldDomain,
        new_domain: domain,
        important: allowForm.important
      })
      notifySuccess(`Updated allowlist rule for ${domain}`)
    } else {
      await api.post('/integrations/adguard/allowlist', {
        domain,
        important: allowForm.important
      })
      notifySuccess(`Added ${domain} to Exclusive Allowlist`)
    }
    showAllowModal.value = false
    await fetchAllowlist()
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Failed to save allowlist rule')
  } finally {
    allowSaving.value = false
  }
}

const deleteAllowEntry = async (domain) => {
  try {
    await api.delete('/integrations/adguard/allowlist', { params: { domain } })
    notifySuccess(`Removed ${domain} from allowlist`)
    await fetchAllowlist()
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Failed to remove allowlist rule')
  }
}

const quickAllowDomain = async (domain) => {
  try {
    await api.post('/integrations/adguard/allowlist', { domain, important: false })
    notifySuccess(`Added ${domain} to Exclusive Allowlist`)
    await fetchAllowlist()
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Failed to allow domain')
  }
}

// Domain Filter Test Tool
const testDomain = ref('')
const testingDomain = ref(false)
const testResult = ref(null)

const runDomainCheck = async () => {
  const dom = testDomain.value.trim()
  if (!dom) return
  testingDomain.value = true
  try {
    const res = await api.post('/integrations/adguard/check-host', { domain: dom })
    testResult.value = res.data
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Domain check failed')
  } finally {
    testingDomain.value = false
  }
}

const quickAllowAndRetest = async (domain) => {
  await quickAllowDomain(domain)
  testDomain.value = domain
  await runDomainCheck()
}

const removeAllowAndRetest = async (domain) => {
  await deleteAllowEntry(domain)
  testDomain.value = domain
  await runDomainCheck()
}

// Local DNS Rewrites CRUD
const rewrites = ref([])
const rewriteSaving = ref(false)
const rewriteForm = reactive({ domain: '', answer: '' })

const fetchRewrites = async () => {
  try {
    const res = await api.get('/integrations/adguard/rewrites')
    rewrites.value = res.data || []
  } catch {
    rewrites.value = []
  }
}

const addRewrite = async () => {
  if (!rewriteForm.domain.trim() || !rewriteForm.answer.trim()) return
  rewriteSaving.value = true
  try {
    await api.post('/integrations/adguard/rewrites', {
      domain: rewriteForm.domain.trim(),
      answer: rewriteForm.answer.trim()
    })
    notifySuccess(`Added rewrite ${rewriteForm.domain.trim()} -> ${rewriteForm.answer.trim()}`)
    rewriteForm.domain = ''
    rewriteForm.answer = ''
    await fetchRewrites()
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Failed to add rewrite')
  } finally {
    rewriteSaving.value = false
  }
}

const deleteRewrite = async (rw) => {
  try {
    await api.delete('/integrations/adguard/rewrites', { data: { domain: rw.domain, answer: rw.answer } })
    notifySuccess(`Deleted rewrite ${rw.domain}`)
    await fetchRewrites()
  } catch (err) {
    notifyError(err.response?.data?.detail || 'Failed to delete rewrite')
  }
}

const fetchAdguardData = async () => {
  loading.value = true
  error.value = null
  try {
    const res = await api.get('/integrations/adguard/data')
    isConfigured.value = res.data.enabled
    isVerified.value = res.data.verified
    url.value = res.data.url || ''
    stats.value = res.data.stats
    protectionEnabled.value = res.data.protection_enabled || false
    if (isConfigured.value && isVerified.value) {
      await Promise.all([fetchBlocked(), fetchAllowlist(), fetchRewrites()])
    }
  } catch (err) {
    console.error('Error fetching adguard data:', err)
    error.value = err.response?.data?.detail || 'Failed to load AdGuard integration details.'
  } finally {
    loading.value = false
  }
}

const syncAdguard = async () => {
  syncing.value = true
  try {
    await api.post('/integrations/adguard/sync')
    notifySuccess('AdGuard synchronization queued in background')
    setTimeout(fetchAdguardData, 2000)
  } catch (err) {
    console.error('Failed to trigger adguard sync:', err)
    notifyError(err.response?.data?.detail || 'Failed to start AdGuard synchronization.')
  } finally {
    syncing.value = false
  }
}

const showDisableConfirm = ref(false)

const handleProtectionClick = () => {
  if (protectionEnabled.value) {
    showDisableConfirm.value = true
  } else {
    toggleProtection()
  }
}

const confirmDisableProtection = async () => {
  await toggleProtection()
  showDisableConfirm.value = false
}

const toggleProtection = async () => {
  togglingProtection.value = true
  try {
    const newState = !protectionEnabled.value
    await api.post('/integrations/adguard/protection', { enabled: newState })
    protectionEnabled.value = newState
    notifySuccess(newState ? 'AdGuard protection enabled' : 'AdGuard protection disabled')
  } catch (err) {
    console.error('Failed to toggle Adguard protection:', err)
    notifyError(err.response?.data?.detail || 'Failed to toggle protection state.')
  } finally {
    togglingProtection.value = false
  }
}

const formatDate = (val) => formatDateUtil(val)

onMounted(() => {
  fetchAdguardData()
})
</script>
