<template>
  <div class="space-y-4">
    <!-- Header (no global save button) -->
    <div class="page-header">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Settings</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">System configuration, integrations, and maintenance</p>
      </div>
    </div>

    <!-- Modern 2-Pane Settings Shell -->
    <div class="grid grid-cols-1 lg:grid-cols-[200px_1fr] gap-5 items-start">
      <!-- Left Navigation Rail -->
      <nav class="flex lg:flex-col gap-1 overflow-x-auto pb-1 lg:pb-0 lg:sticky lg:top-4">
        <button
          v-for="section in settingsSections"
          :key="section.id"
          @click="activeSection = section.id"
          class="flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-[13px] font-medium whitespace-nowrap transition-colors text-left"
          :class="activeSection === section.id
            ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold shadow-sm'
            : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'"
        >
          <span class="flex items-center gap-2.5">
            <component :is="section.icon" class="w-4 h-4 shrink-0" />
            <span>{{ section.label }}</span>
          </span>
          <span v-if="sectionHasDirty(section.id)" class="w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0" v-tooltip="'Unsaved changes'"></span>
        </button>
      </nav>

      <!-- Right Content Area -->
      <div class="min-w-0 space-y-4">

        <!-- ==================== GENERAL ==================== -->
        <template v-if="activeSection === 'monitoring'">
          <!-- Automated Discovery -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-blue-500/10 rounded-lg text-blue-600 dark:text-blue-400">
                  <Clock class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Automated Discovery</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Configure background network scanning and target subnets</p>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <router-link to="/logs?tab=scans"
                  aria-label="Open Scan History"
                  v-tooltip="'Open Scan History'"
                  class="h-8 w-8 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors inline-flex items-center justify-center">
                  <ExternalLink class="w-3.5 h-3.5" />
                </router-link>
                <button v-if="isDirty('discovery')" @click="discardSection('discovery')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveCoreSection('discovery', 'Discovery settings')"
                  :disabled="savingSection.discovery === 'saving' || (!isDirty('discovery') && savingSection.discovery === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.discovery === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.discovery === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.discovery === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.discovery === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>

            <div class="p-5 space-y-4">
              <!-- Compact Discovery Metrics Strip -->
              <div v-if="gist" class="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div class="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-700/60">
                  <div class="text-[11px] text-slate-500 dark:text-slate-400">Total Scans</div>
                  <div class="text-base font-semibold text-slate-900 dark:text-white tabular-nums mt-0.5">{{ gist.total_scans }}</div>
                </div>
                <div class="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-700/60">
                  <div class="text-[11px] text-slate-500 dark:text-slate-400">Completed</div>
                  <div class="text-base font-semibold text-emerald-600 dark:text-emerald-400 tabular-nums mt-0.5">{{ gist.scans_done }}</div>
                </div>
                <div class="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-700/60">
                  <div class="text-[11px] text-slate-500 dark:text-slate-400">Active Jobs</div>
                  <div class="text-base font-semibold text-blue-600 dark:text-blue-400 tabular-nums mt-0.5 flex items-center gap-1.5">
                    <span v-if="gist.scans_running > 0" class="h-2 w-2 rounded-full bg-blue-500 animate-pulse"></span>
                    {{ gist.scans_running }}
                  </div>
                </div>
                <div class="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-700/60">
                  <div class="text-[11px] text-slate-500 dark:text-slate-400">Last Discovery Run</div>
                  <div class="text-xs font-semibold text-slate-800 dark:text-slate-200 tabular-nums mt-1.5 flex items-center gap-1.5 truncate">
                    <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0"></span>
                    <span class="truncate">{{ formatLastRun(settings.last_discovery_run_at) }}</span>
                  </div>
                </div>
              </div>

              <!-- Balanced Schedule & Grace Row -->
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Scan Interval</label>
                  <Select v-model="settings.scan_interval"
                    :options="scanIntervalOptions"
                    optionLabel="label"
                    optionValue="value"
                    class="w-full text-sm"
                    :pt="{
                      root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' }
                    }"
                  />
                </div>
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Offline Grace Period (min)</label>
                  <input type="number" min="0" max="60" v-model.number="settings.offline_grace_minutes" class="box-input h-9 font-mono tabular-nums" />
                  <p class="text-[11px] text-slate-400">Missed ARP/ping hosts wait in queue before going offline (<code class="font-mono">0</code> = immediate).</p>
                </div>
              </div>

              <!-- Target Subnets Row -->
              <div class="space-y-2 pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Target Subnets</label>
                  <div class="flex gap-2 w-full sm:w-auto sm:min-w-[260px]">
                    <InputText v-model="newSubnet" @keyup.enter="addSubnet" placeholder="e.g. 192.168.1.0/24"
                      class="box-input h-8 font-mono text-xs" :class="{ '!border-red-500': subnetError }" />
                    <button aria-label="Add subnet" @click="addSubnet"
                      class="h-8 px-2.5 bg-slate-900 dark:bg-white text-white dark:text-slate-900 rounded-lg hover:opacity-90 transition-opacity shrink-0"
                      v-tooltip="'Add Subnet'">
                      <Plus class="w-4 h-4" />
                    </button>
                  </div>
                </div>
                <p v-if="subnetError" class="text-xs text-red-500 font-medium">{{ subnetError }}</p>
                <div class="flex flex-wrap gap-1.5">
                  <div v-for="s in subnetList" :key="s"
                    class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-mono text-slate-700 dark:text-slate-200">
                    <span>{{ s }}</span>
                    <button aria-label="Remove subnet" @click="removeSubnet(s)" class="text-slate-400 hover:text-red-500 transition-colors" v-tooltip="'Remove Subnet'">
                      <X class="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div v-if="subnetList.length === 0" class="text-xs text-slate-400 italic">
                    No subnets configured
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- WAN Monitoring & Auto Speedtest -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-emerald-500/10 rounded-lg text-emerald-600 dark:text-emerald-400">
                  <Globe class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">WAN Monitoring &amp; Auto Speedtest</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Automatic background uplink checks and scheduled speedtests</p>
                </div>
              </div>
              <div class="flex flex-wrap items-center gap-2 shrink-0">
                <button @click="probeWanNow" :disabled="wanProbing"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors">
                  {{ wanProbing ? 'Probing...' : 'Probe Now' }}
                </button>
                <button @click="runWanSpeedtestNow" :disabled="wanTestingSpeed"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors">
                  {{ wanTestingSpeed ? 'Testing...' : 'Run Speedtest' }}
                </button>
                <router-link to="/analytics?tab=wan"
                  aria-label="Open WAN Analytics"
                  v-tooltip="'Open WAN Analytics'"
                  class="h-8 w-8 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors inline-flex items-center justify-center">
                  <ExternalLink class="w-3.5 h-3.5" />
                </router-link>
                <button @click="saveWanConfig"
                  :disabled="wanSaving === 'saving'"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="wanSaving === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="wanSaving === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="wanSaving === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ wanSaving === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
                <div class="space-y-1.5">
                  <label class="inline-flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-200 cursor-pointer">
                    <input type="checkbox" v-model="wanConfig.enabled" class="rounded border-slate-300 dark:border-slate-600" />
                    <span>Enable Background Probing</span>
                  </label>
                  <label class="inline-flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-200 cursor-pointer sm:ml-4">
                    <input type="checkbox" v-model="wanConfig.check_public_ip" :disabled="!wanConfig.enabled" class="rounded border-slate-300 dark:border-slate-600 disabled:opacity-50" />
                    <span>Track Public IP</span>
                  </label>
                  <p class="text-[11px] text-slate-500 dark:text-slate-400">
                    TCP-probes WAN &amp; gateway for latency, loss, and outage alerts. Public IP checks every 30m via ipify.
                  </p>
                </div>
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Probe Interval</label>
                  <select v-model.number="wanConfig.interval_seconds" :disabled="!wanConfig.enabled"
                    class="box-input h-9 disabled:opacity-50">
                    <option :value="15">Every 15 seconds</option>
                    <option :value="30">Every 30 seconds</option>
                    <option :value="60">Every 1 minute</option>
                    <option :value="120">Every 2 minutes</option>
                    <option :value="300">Every 5 minutes</option>
                    <option :value="600">Every 10 minutes</option>
                    <option :value="1800">Every 30 minutes</option>
                    <option :value="3600">Every 1 hour</option>
                  </select>
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">WAN Target Host / IP</label>
                  <input type="text" v-model.trim="wanConfig.wan_target" :disabled="!wanConfig.enabled" placeholder="1.1.1.1" class="box-input h-9 font-mono disabled:opacity-50" />
                </div>
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">WAN Target Port</label>
                  <input type="number" min="1" max="65535" v-model.number="wanConfig.wan_port" :disabled="!wanConfig.enabled" class="box-input h-9 font-mono tabular-nums disabled:opacity-50" />
                </div>
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Gateway IP (optional)</label>
                  <input type="text" v-model.trim="wanConfig.gateway_ip" :disabled="!wanConfig.enabled" placeholder="Auto-detect" class="box-input h-9 font-mono disabled:opacity-50" />
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div class="space-y-1.5">
                  <label class="inline-flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-200 cursor-pointer">
                    <input type="checkbox" v-model="wanConfig.speedtest_enabled" class="rounded border-slate-300 dark:border-slate-600" />
                    <span>Enable Automatic Speedtest</span>
                  </label>
                  <p class="text-[11px] text-slate-500 dark:text-slate-400">
                    Periodically measures download, upload, latency, and jitter and logs history on Analytics → WAN.
                  </p>
                </div>
                <div class="space-y-1.5">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Speedtest Interval</label>
                  <select v-model.number="wanConfig.speedtest_interval_hours" :disabled="!wanConfig.speedtest_enabled"
                    class="box-input h-9 disabled:opacity-50">
                    <option :value="1">Every 1 hour</option>
                    <option :value="3">Every 3 hours</option>
                    <option :value="6">Every 6 hours</option>
                    <option :value="12">Every 12 hours</option>
                    <option :value="24">Every 24 hours</option>
                  </select>
                </div>
              </div>
            </div>
          </div>

          <!-- Homelab Service & TLS Monitors -->
          <ServiceMonitorsPanel config-mode />

          <!-- Public Status Page -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5 min-w-0">
                <div class="p-1.5 bg-teal-500/10 rounded-lg text-teal-600 dark:text-teal-400">
                  <Globe class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Public Status Page</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">
                    Allow unauthenticated access to <code class="font-mono">/status</code> (internal targets stay hidden when signed out)
                  </p>
                </div>
              </div>
              <div class="flex items-center gap-3 shrink-0">
                <ToggleSwitch v-model="statusPagePublic" :disabled="statusPageSaving" @update:modelValue="saveStatusPageConfig" />
                <a href="/status" target="_blank" rel="noopener"
                  aria-label="Open Status Page"
                  v-tooltip="'Open /status'"
                  class="h-8 w-8 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors inline-flex items-center justify-center">
                  <ExternalLink class="w-3.5 h-3.5" />
                </a>
              </div>
            </div>
          </div>
        </template>

        <template v-if="activeSection === 'general'">
          <!-- Device Lifecycle -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-amber-500/10 rounded-lg text-amber-600 dark:text-amber-400">
                  <Clock class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Device Lifecycle</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Flag offline devices for cleanup in the top bar and Lifecycle page</p>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <router-link to="/devices/lifecycle"
                  aria-label="Open Device Lifecycle"
                  v-tooltip="'Open Device Lifecycle'"
                  class="h-8 w-8 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors inline-flex items-center justify-center">
                  <ExternalLink class="w-3.5 h-3.5" />
                </router-link>
                <button v-if="isDirty('lifecycle')" @click="discardSection('lifecycle')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveCoreSection('lifecycle', 'Device lifecycle settings')"
                  :disabled="savingSection.lifecycle === 'saving' || (!isDirty('lifecycle') && savingSection.lifecycle === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.lifecycle === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.lifecycle === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.lifecycle === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.lifecycle === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5">
              <div class="space-y-1.5">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Stale Device Threshold (Days Offline)</label>
                <input type="number" min="0" v-model.number="settings.stale_device_days" class="box-input max-w-xs tabular-nums" />
                <p class="text-[11px] text-slate-500 dark:text-slate-400">
                  Devices offline longer than this are highlighted for review. Set to <code class="font-mono">0</code> to disable.
                </p>
                <p v-if="validationErrors.lifecycle" class="text-xs text-red-500 font-medium">{{ validationErrors.lifecycle }}</p>
              </div>
            </div>
          </div>

          <!-- System Timezone -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-indigo-500/10 rounded-lg text-indigo-600 dark:text-indigo-400">
                  <Globe class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">System Timezone</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Used for access schedules and nightly maintenance (00:00 local time)</p>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <button v-if="isDirty('timezone')" @click="discardSection('timezone')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveCoreSection('timezone', 'Timezone settings')"
                  :disabled="savingSection.timezone === 'saving' || (!isDirty('timezone') && savingSection.timezone === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.timezone === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.timezone === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.timezone === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.timezone === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-3">
              <div class="flex flex-col sm:flex-row gap-2.5 items-stretch sm:items-center">
                <Select
                  v-model="settings.timezone"
                  :options="timezoneOptions"
                  optionLabel="label"
                  optionValue="value"
                  filter
                  filterPlaceholder="Search timezone (e.g. Asia/Kolkata)…"
                  placeholder="Server default (TZ env / UTC)"
                  class="flex-1 text-sm"
                  :pt="{
                    root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' }
                  }"
                />
                <button type="button" @click="useBrowserTimezone"
                  class="h-9 px-3 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-600 hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors shrink-0">
                  Use Browser ({{ browserTimezone }})
                </button>
              </div>
              <p class="text-[11px] text-slate-500 dark:text-slate-400">
                Current setting: <span class="font-mono text-slate-700 dark:text-slate-200">{{ settings.timezone || 'Server default (TZ env)' }}</span>. Takes effect immediately for schedules and next maintenance cycle.
              </p>
            </div>
          </div>

          <!-- UI Appearance (Auto-saves on toggle) -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-emerald-500/10 rounded-lg text-emerald-600 dark:text-emerald-400">
                  <Layout class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">UI Appearance</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Display preferences (saved automatically)</p>
                </div>
              </div>
            </div>
            <div class="p-5">
              <div class="flex items-center justify-between gap-4">
                <div>
                  <div class="text-sm font-medium text-slate-900 dark:text-white">Hide Offline Devices</div>
                  <div class="text-xs text-slate-500 dark:text-slate-400">Only show currently active network nodes in device views</div>
                </div>
                <ToggleSwitch v-model="settings.hide_offline" trueValue="true" falseValue="false" @update:modelValue="saveAppearance" />
              </div>
            </div>
          </div>
        </template>

        <!-- ==================== INTEGRATIONS ==================== -->
        <template v-if="activeSection === 'integrations'">
          <!-- Integration Selector Pills -->
          <div class="flex flex-wrap items-center gap-1.5 p-1 bg-white dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700/80 rounded-lg">
            <button
              v-for="tab in integrationTabs"
              :key="tab.id"
              @click="activeIntegration = tab.id"
              class="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
              :class="activeIntegration === tab.id
                ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700/60 hover:text-slate-900 dark:hover:text-white'"
            >
              <span class="w-1.5 h-1.5 rounded-full shrink-0" :class="tab.status === 'online' ? 'bg-emerald-500' : (tab.status === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
              <component :is="tab.icon" class="w-3.5 h-3.5" />
              <span>{{ tab.label }}</span>
              <span v-if="isDirty(tab.id)" class="w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0" v-tooltip="'Unsaved changes'"></span>
            </button>
          </div>

          <!-- MQTT -->
          <div v-if="activeIntegration === 'mqtt'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-purple-500/10 rounded-lg text-purple-600 dark:text-purple-400">
                  <Radio class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">MQTT Broker</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Home Assistant discovery & presence publishing</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="mqttStatus" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="mqttStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/10 text-red-600 dark:text-red-400'">
                  <span class="w-1.5 h-1.5 rounded-full" :class="mqttStatus === 'online' ? 'bg-emerald-500' : 'bg-red-500'"></span>
                  {{ mqttStatus === 'online' ? 'Online' : 'Offline' }}
                </span>
                <ToggleSwitch v-model="settings.mqtt_enabled" />
                <button @click="openMqttDetails" type="button"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 transition-colors">
                  Status
                </button>
                <button @click="testMqtt" :disabled="testLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('mqtt')" @click="discardSection('mqtt')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveCoreSection('mqtt', 'MQTT settings')"
                  :disabled="savingSection.mqtt === 'saving' || (!isDirty('mqtt') && savingSection.mqtt === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.mqtt === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.mqtt === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.mqtt === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.mqtt === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <p v-if="validationErrors.mqtt" class="text-xs text-red-500 font-medium">{{ validationErrors.mqtt }}</p>
              <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="md:col-span-2">
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Broker Address</label>
                  <InputText v-model="settings.mqtt_broker" placeholder="localhost" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Port</label>
                  <InputText v-model="settings.mqtt_port" placeholder="1883" class="box-input tabular-nums" />
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-3 gap-4 pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username (Optional)</label>
                  <InputText v-model="settings.mqtt_username" placeholder="mqtt_user" autocomplete="off" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password (Optional)</label>
                  <div class="relative">
                    <InputText v-model="settings.mqtt_password" :type="showSecret.mqtt ? 'text' : 'password'" placeholder="••••••••" autocomplete="new-password" class="box-input !pr-9" />
                    <button type="button" aria-label="Toggle MQTT password visibility" @click="showSecret.mqtt = !showSecret.mqtt"
                      class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <EyeOff v-if="showSecret.mqtt" class="w-3.5 h-3.5" />
                      <Eye v-else class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Base Topic</label>
                  <InputText v-model="settings.mqtt_base_topic" placeholder="network_scanner" class="box-input" />
                </div>
              </div>
            </div>
          </div>

          <!-- OpenWRT -->
          <div v-if="activeIntegration === 'openwrt'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-slate-100 dark:bg-slate-700 rounded-lg text-slate-600 dark:text-slate-300">
                  <Router class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">OpenWRT Router</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Sync DHCP leases, traffic stats, and firewall controls</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="settings.openwrt_url" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="openWrtStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : (openWrtStatus === 'error' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500')">
                  <span class="w-1.5 h-1.5 rounded-full" :class="openWrtStatus === 'online' ? 'bg-emerald-500' : (openWrtStatus === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
                  {{ openWrtStatus === 'online' ? 'Connected' : (openWrtStatus === 'error' ? 'Error' : 'Not Verified') }}
                </span>
                <ToggleSwitch v-model="settings.openwrt_enabled" />
                <button type="button" @click="openWrtWizardOpen = true"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors">
                  <Wand2 class="w-3.5 h-3.5" />
                  <span>Setup Wizard</span>
                </button>
                <button @click="syncOpenWRT" :disabled="syncOpenWrtLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': syncOpenWrtLoading }" />
                  <span>Sync</span>
                </button>
                <button @click="testOpenWRT" :disabled="testOpenWrtLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testOpenWrtLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('openwrt')" @click="discardSection('openwrt')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveOpenWRT"
                  :disabled="savingSection.openwrt === 'saving' || (!isDirty('openwrt') && savingSection.openwrt === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.openwrt === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.openwrt === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.openwrt === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.openwrt === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <p v-if="validationErrors.openwrt" class="text-xs text-red-500 font-medium">{{ validationErrors.openwrt }}</p>
              <div class="flex items-center justify-between p-3 bg-slate-50 dark:bg-slate-900/60 rounded-lg border border-slate-200/80 dark:border-slate-700/60">
                <div>
                  <div class="text-xs font-semibold text-slate-900 dark:text-white">Use as Wireless Access Point</div>
                  <div class="text-[11px] text-slate-500">Query OpenWRT radios for Wi-Fi client details, RSSI signals, and bands</div>
                </div>
                <ToggleSwitch v-model="settings.openwrt_is_access_point" />
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Router URL</label>
                  <InputText v-model="settings.openwrt_url" placeholder="http://192.168.1.1" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Sync Interval</label>
                  <Select v-model="settings.openwrt_interval" :options="openWrtIntervalOptions" optionLabel="label" optionValue="value" class="w-full text-sm"
                    :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' } }" />
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">RPC Username</label>
                  <InputText v-model="settings.openwrt_username" placeholder="root" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">RPC Password (Optional)</label>
                  <div class="relative">
                    <InputText v-model="settings.openwrt_password" :type="showSecret.openwrt ? 'text' : 'password'" placeholder="••••••••" class="box-input !pr-9" />
                    <button type="button" aria-label="Toggle OpenWrt password visibility" @click="showSecret.openwrt = !showSecret.openwrt"
                      class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <EyeOff v-if="showSecret.openwrt" class="w-3.5 h-3.5" />
                      <Eye v-else class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <OpenWrtSetupWizard
            v-if="activeIntegration === 'openwrt'"
            v-model="openWrtWizardOpen"
            :routerUrl="settings.openwrt_url"
            :rpcUsername="settings.openwrt_username"
            :rpcPassword="settings.openwrt_password"
            @verified="openWrtStatus = 'online'"
          />

          <!-- AdGuard Home -->
          <div v-if="activeIntegration === 'adguard'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-emerald-500/10 rounded-lg text-emerald-600 dark:text-emerald-400">
                  <ShieldCheck class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">AdGuard Home</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Sync blocked domains and DNS query analytics</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="settings.adguard_url" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="adguardStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : (adguardStatus === 'error' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500')">
                  <span class="w-1.5 h-1.5 rounded-full" :class="adguardStatus === 'online' ? 'bg-emerald-500' : (adguardStatus === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
                  {{ adguardStatus === 'online' ? 'Connected' : (adguardStatus === 'error' ? 'Error' : 'Not Verified') }}
                </span>
                <ToggleSwitch v-model="settings.adguard_enabled" />
                <button @click="syncAdguard" :disabled="syncAdguardLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': syncAdguardLoading }" />
                  <span>Sync</span>
                </button>
                <button @click="testAdguard" :disabled="testAdguardLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testAdguardLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('adguard')" @click="discardSection('adguard')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveAdguard"
                  :disabled="savingSection.adguard === 'saving' || (!isDirty('adguard') && savingSection.adguard === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.adguard === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.adguard === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.adguard === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.adguard === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <p v-if="validationErrors.adguard" class="text-xs text-red-500 font-medium">{{ validationErrors.adguard }}</p>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">AdGuard URL</label>
                  <InputText v-model="settings.adguard_url" placeholder="http://192.168.1.50:80" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Sync Interval</label>
                  <Select v-model="settings.adguard_interval" :options="openWrtIntervalOptions" optionLabel="label" optionValue="value" class="w-full text-sm"
                    :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' } }" />
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username</label>
                  <InputText v-model="settings.adguard_username" placeholder="admin" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password</label>
                  <div class="relative">
                    <InputText v-model="settings.adguard_password" :type="showSecret.adguard ? 'text' : 'password'" placeholder="••••••••" class="box-input !pr-9" />
                    <button type="button" aria-label="Toggle AdGuard password visibility" @click="showSecret.adguard = !showSecret.adguard"
                      class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <EyeOff v-if="showSecret.adguard" class="w-3.5 h-3.5" />
                      <Eye v-else class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Pi-hole v6 -->
          <div v-if="activeIntegration === 'pihole'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-red-500/10 rounded-lg text-red-600 dark:text-red-400">
                  <ShieldCheck class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Pi-hole v6</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Sync DNS queries and blocking stats into Deep DNS Analytics</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="settings.pihole_url" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="piholeStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : (piholeStatus === 'error' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500')">
                  <span class="w-1.5 h-1.5 rounded-full" :class="piholeStatus === 'online' ? 'bg-emerald-500' : (piholeStatus === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
                  {{ piholeStatus === 'online' ? 'Connected' : (piholeStatus === 'error' ? 'Error' : 'Not Verified') }}
                </span>
                <ToggleSwitch v-model="settings.pihole_enabled" />
                <button @click="syncPihole" :disabled="syncPiholeLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': syncPiholeLoading }" />
                  <span>Sync</span>
                </button>
                <button @click="testPihole" :disabled="testPiholeLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testPiholeLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('pihole')" @click="discardSection('pihole')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="savePihole"
                  :disabled="savingSection.pihole === 'saving' || (!isDirty('pihole') && savingSection.pihole === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.pihole === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.pihole === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.pihole === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.pihole === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <p v-if="validationErrors.pihole" class="text-xs text-red-500 font-medium">{{ validationErrors.pihole }}</p>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Pi-hole URL</label>
                  <InputText v-model="settings.pihole_url" placeholder="http://192.168.1.50" class="box-input" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Sync Interval</label>
                  <Select v-model="settings.pihole_interval" :options="openWrtIntervalOptions" optionLabel="label" optionValue="value" class="w-full text-sm"
                    :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' } }" />
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">App Password</label>
                  <div class="relative">
                    <InputText v-model="settings.pihole_password" :type="showSecret.pihole ? 'text' : 'password'" placeholder="••••••••" class="box-input !pr-9" />
                    <button type="button" aria-label="Toggle Pi-hole password visibility" @click="showSecret.pihole = !showSecret.pihole"
                      class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <EyeOff v-if="showSecret.pihole" class="w-3.5 h-3.5" />
                      <Eye v-else class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- TP-Link Deco -->
          <div v-if="activeIntegration === 'deco'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-teal-500/10 rounded-lg text-teal-600 dark:text-teal-400">
                  <Wifi class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">TP-Link Deco Mesh</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Sync signal strength (RSSI), mesh nodes, and bands</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="settings.deco_host" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="decoStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : (decoStatus === 'error' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500')">
                  <span class="w-1.5 h-1.5 rounded-full" :class="decoStatus === 'online' ? 'bg-emerald-500' : (decoStatus === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
                  {{ decoStatus === 'online' ? 'Connected' : (decoStatus === 'error' ? 'Error' : 'Not Verified') }}
                </span>
                <ToggleSwitch v-model="settings.deco_enabled" />
                <button @click="syncDeco" :disabled="syncDecoLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': syncDecoLoading }" />
                  <span>Sync</span>
                </button>
                <button @click="testDeco" :disabled="testDecoLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testDecoLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('deco')" @click="discardSection('deco')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveDeco"
                  :disabled="savingSection.deco === 'saving' || (!isDirty('deco') && savingSection.deco === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.deco === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.deco === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.deco === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.deco === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <div class="p-3 bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/50 rounded-lg flex items-start gap-2.5">
                <AlertTriangle class="w-4 h-4 text-amber-600 dark:text-amber-500 shrink-0 mt-0.5" />
                <div class="text-xs text-amber-800 dark:text-amber-300 leading-normal">
                  <strong>Admin Session Restriction:</strong> TP-Link Deco only supports a single active administrator session. Background syncs may temporarily sign you out of the Deco mobile app.
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Deco Host / IP</label>
                  <InputText v-model="settings.deco_host" placeholder="192.168.1.1" class="box-input" />
                  <p class="text-[11px] text-slate-400 mt-1">Must be the IP of your Main/Master Deco router.</p>
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Sync Interval</label>
                  <Select v-model="settings.deco_interval" :options="openWrtIntervalOptions" optionLabel="label" optionValue="value" class="w-full text-sm"
                    :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' } }" />
                </div>
              </div>
              <div>
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password</label>
                <div class="relative">
                  <InputText v-model="settings.deco_password" :type="showSecret.deco ? 'text' : 'password'" placeholder="••••••••" class="box-input !pr-9" />
                  <button type="button" aria-label="Toggle Deco password visibility" @click="showSecret.deco = !showSecret.deco"
                    class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                    <EyeOff v-if="showSecret.deco" class="w-3.5 h-3.5" />
                    <Eye v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- Tailscale -->
          <div v-if="activeIntegration === 'tailscale'" class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-blue-500/10 rounded-lg text-blue-600 dark:text-blue-400">
                  <Cloud class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Tailscale VPN</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Sync Tailnet nodes and overlay topology</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="settings.tailscale_api_key" class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
                  :class="tailscaleStatus === 'online' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : (tailscaleStatus === 'error' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500')">
                  <span class="w-1.5 h-1.5 rounded-full" :class="tailscaleStatus === 'online' ? 'bg-emerald-500' : (tailscaleStatus === 'error' ? 'bg-red-500' : 'bg-slate-400')"></span>
                  {{ tailscaleStatus === 'online' ? 'Connected' : (tailscaleStatus === 'error' ? 'Error' : 'Not Verified') }}
                </span>
                <ToggleSwitch v-model="settings.tailscale_enabled" />
                <button @click="syncTailscale" :disabled="syncTailscaleLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': syncTailscaleLoading }" />
                  <span>Sync</span>
                </button>
                <button @click="testTailscale" :disabled="testTailscaleLoading"
                  class="h-8 px-2.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-medium text-slate-600 dark:text-slate-300 flex items-center gap-1.5 transition-colors">
                  <Loader2 v-if="testTailscaleLoading" class="w-3.5 h-3.5 animate-spin" />
                  <Zap v-else class="w-3.5 h-3.5" />
                  <span>Test</span>
                </button>
                <button v-if="isDirty('tailscale')" @click="discardSection('tailscale')"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveTailscale"
                  :disabled="savingSection.tailscale === 'saving' || (!isDirty('tailscale') && savingSection.tailscale === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.tailscale === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.tailscale === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.tailscale === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.tailscale === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Tailscale API Key</label>
                  <div class="relative">
                    <InputText v-model="settings.tailscale_api_key" :type="showSecret.tailscale ? 'text' : 'password'" placeholder="tskey-api-..." class="box-input !pr-9" />
                    <button type="button" aria-label="Toggle Tailscale API key visibility" @click="showSecret.tailscale = !showSecret.tailscale"
                      class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <EyeOff v-if="showSecret.tailscale" class="w-3.5 h-3.5" />
                      <Eye v-else class="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Sync Interval</label>
                  <Select v-model="settings.tailscale_interval" :options="openWrtIntervalOptions" optionLabel="label" optionValue="value" class="w-full text-sm"
                    :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/30 dark:focus:ring-white/30' } }" />
                </div>
              </div>
              <div>
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Tailnet Name (Optional)</label>
                <InputText v-model="settings.tailscale_tailnet" placeholder="example.ts.net (Leave empty for default)" class="box-input" />
              </div>
            </div>
          </div>

          <IntegrationSetupGuide :integration="activeIntegration" />
        </template>

        <!-- ==================== PORT LOOKUP ==================== -->
        <LookupRulesTab v-if="activeSection === 'lookup'" />

        <!-- ==================== ASSETS ==================== -->
        <AssetsTab v-if="activeSection === 'assets'" />

        <!-- ==================== ALERTS ==================== -->
        <AlertsTab v-if="activeSection === 'alerts'" />

        <!-- ==================== MCP & API KEYS ==================== -->
        <McpTab v-if="activeSection === 'mcp'" />

        <!-- ==================== STORAGE & MAINTENANCE ==================== -->
        <template v-if="activeSection === 'storage'">
          <!-- Data Retention -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <div class="p-1.5 bg-amber-500/10 rounded-lg text-amber-600 dark:text-amber-400">
                  <Database class="w-4 h-4" />
                </div>
                <div>
                  <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Data Retention</h2>
                  <p class="text-xs text-slate-500 dark:text-slate-400">Runs nightly at 00:00 · Telemetry rolls to hourly after 7d (0 = keep forever)</p>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <button v-if="isDirty('retention') || wanRetentionDirty" @click="discardRetention"
                  class="h-8 px-2.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
                  Discard
                </button>
                <button @click="saveRetentionAll"
                  :disabled="savingSection.retention === 'saving' || (!isDirty('retention') && !wanRetentionDirty && savingSection.retention === 'idle')"
                  class="h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                  :class="savingSection.retention === 'saved'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    : 'bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed'">
                  <Loader2 v-if="savingSection.retention === 'saving'" class="w-3.5 h-3.5 animate-spin" />
                  <Check v-else-if="savingSection.retention === 'saved'" class="w-3.5 h-3.5" />
                  <Save v-else class="w-3.5 h-3.5" />
                  <span>{{ savingSection.retention === 'saved' ? 'Saved' : 'Save' }}</span>
                </button>
              </div>
            </div>
            <div class="p-5 space-y-4">
              <p v-if="validationErrors.retention" class="text-xs text-red-500 font-medium">{{ validationErrors.retention }}</p>
              <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3">
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Scan History (d)</label>
                  <input type="number" min="0" v-model.number="settings.retention_scans_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1" v-tooltip="'Device online/offline status history'">Device Status (d)</label>
                  <input type="number" min="0" v-model.number="settings.retention_status_history_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1" v-tooltip="'Traffic & Wi-Fi signal history'">Telemetry (d)</label>
                  <input type="number" min="0" v-model.number="settings.retention_history_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">DNS Logs (d)</label>
                  <input type="number" min="0" v-model.number="settings.retention_dns_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Notifications (d)</label>
                  <input type="number" min="0" v-model.number="settings.retention_notifications_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1" v-tooltip="'WAN & gateway probe history (1–365d)'">WAN Probes (d)</label>
                  <input type="number" min="1" max="365" v-model.number="wanConfig.probe_retention_days" class="box-input tabular-nums" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1" v-tooltip="'WAN speedtest history (1–730d)'">Speedtests (d)</label>
                  <input type="number" min="1" max="730" v-model.number="wanConfig.speedtest_retention_days" class="box-input tabular-nums" />
                </div>
              </div>

              <div class="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100 dark:border-slate-700/60">
                <div v-if="storageStats" class="flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                  <span>Main: <strong class="text-slate-800 dark:text-slate-200">{{ formatStorageBytes(storageStats.main_bytes) }}</strong></span>
                  <span v-if="storageStats.dns_bytes > 0">DNS: <strong class="text-slate-800 dark:text-slate-200">{{ formatStorageBytes(storageStats.dns_bytes) }}</strong></span>
                  <span>Free: <strong class="text-slate-800 dark:text-slate-200">{{ formatStorageBytes(storageStats.free_bytes) }}</strong></span>
                </div>
                <div v-if="pruningData || compactingDb" class="ml-auto w-56 flex flex-col justify-center gap-1 h-8">
                  <div class="flex items-center justify-between text-[11px] font-medium text-slate-600 dark:text-slate-300 tabular-nums">
                    <span class="flex items-center gap-1.5 truncate">
                      <Loader2 class="w-3 h-3 animate-spin text-blue-600 dark:text-blue-400 shrink-0" />
                      <span class="truncate">{{ pruningData ? 'Cleaning...' : 'Compacting...' }}</span>
                    </span>
                    <span class="font-semibold text-slate-800 dark:text-slate-100 shrink-0">{{ maintenancePercent }}%</span>
                  </div>
                  <div class="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
                    <div class="h-full bg-blue-600 dark:bg-blue-500 rounded-full transition-all duration-300" :style="{ width: `${maintenancePercent}%` }"></div>
                  </div>
                </div>
                <div v-else class="flex items-center gap-2 ml-auto">
                  <button @click="openConfirmation('cleanup')"
                    class="h-8 px-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors">
                    <Trash2 class="w-3.5 h-3.5" />
                    <span>Run Cleanup</span>
                  </button>
                  <button @click="runCompactDb"
                    class="h-8 px-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors"
                    v-tooltip="'Rebuild DuckDB files to reclaim unused disk space'">
                    <Database class="w-3.5 h-3.5" />
                    <span>Compact DB</span>
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- Nightly Off-Site Backup -->
          <OffsiteBackupCard />

          <!-- Database Backup & Restore -->
          <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center gap-2.5">
              <div class="p-1.5 bg-blue-500/10 rounded-lg text-blue-600 dark:text-blue-400">
                <Download class="w-4 h-4" />
              </div>
              <div>
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Backup & Restore</h2>
                <p class="text-xs text-slate-500 dark:text-slate-400">Export or restore the complete DuckDB database file</p>
              </div>
            </div>
            <div class="p-5 flex flex-wrap items-center gap-3">
              <button @click="downloadBackup" :disabled="isDownloading || isRestoring || pruningData || compactingDb"
                class="h-8 px-3.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors disabled:opacity-50">
                <Download class="w-3.5 h-3.5" />
                <span>Download Backup</span>
              </button>
              <button @click="triggerRestore" :disabled="isDownloading || isRestoring || pruningData || compactingDb"
                class="h-8 px-3.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors disabled:opacity-50">
                <Upload class="w-3.5 h-3.5" />
                <span>Restore Database</span>
              </button>
              <input type="file" ref="restoreFileInput" @change="handleRestoreUpload" accept=".duckdb" class="hidden" />
            </div>
          </div>

          <!-- Danger Zone -->
          <div class="card-base !p-0 !border-red-200 dark:!border-red-900/40">
            <div class="px-5 py-3.5 border-b border-red-100 dark:border-red-900/30 flex items-center gap-2.5">
              <div class="p-1.5 bg-red-500/10 rounded-lg text-red-600 dark:text-red-400">
                <AlertTriangle class="w-4 h-4" />
              </div>
              <div>
                <h2 class="text-sm font-semibold text-red-600 dark:text-red-400">Danger Zone</h2>
                <p class="text-xs text-slate-500 dark:text-slate-400">Irreversible configuration resets and factory cleanup</p>
              </div>
            </div>
            <div class="p-5 flex flex-wrap items-center gap-3">
              <button @click="resetConfig" :disabled="resettingConfig"
                class="h-8 px-3.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 flex items-center gap-1.5 transition-colors disabled:opacity-50">
                <RotateCcw class="w-3.5 h-3.5" :class="{ 'animate-spin': resettingConfig }" />
                <span>Restore Default Config</span>
              </button>
              <button @click="clearAllData" :disabled="factoryResetting || pruningData || compactingDb"
                class="h-8 px-3.5 bg-red-500/10 hover:bg-red-600 text-red-600 dark:text-red-400 hover:text-white border border-red-500/20 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors disabled:opacity-50">
                <Loader2 v-if="factoryResetting" class="w-3.5 h-3.5 animate-spin" />
                <Trash2 v-else class="w-3.5 h-3.5" />
                <span>{{ factoryResetting ? 'Resetting...' : 'Factory Reset' }}</span>
              </button>
            </div>
          </div>
        </template>

      </div>
    </div>
  </div>


  <ConfirmationModal
    :is-open="leaveGuard.isOpen"
    title="Unsaved Changes"
    message="You have unsaved settings changes. Leave this page and discard them?"
    confirm-text="Discard & Leave"
    type="danger"
    @close="settleLeaveGuard(false)"
    @confirm="settleLeaveGuard(true)"
  />

  <ConfirmationModal
    :is-open="confirmModal.isOpen"
    :title="confirmModal.title"
    :message="confirmModal.message"
    :confirm-text="confirmModal.confirmText"
    :type="confirmModal.type === 'delete' || confirmModal.type === 'restore' || confirmModal.type === 'cleanup' ? 'danger' : 'primary'"
    :loading="resettingConfig || factoryResetting"
    @close="closeConfirmation"
    @confirm="confirmAction"
  />

  <!-- Maintenance Progress Modal (PrimeVue Dialog) -->
  <Dialog
    :visible="isRestoring || isDownloading"
    modal
    :closable="false"
    :draggable="false"
    :pt="{
      root: 'modal-container-sm !max-w-md !p-8 mx-4 text-center',
      header: 'hidden',
      content: 'p-0'
    }"
  >
    <div class="flex flex-col items-center">
      <div class="relative mb-6">
        <div class="absolute inset-0 bg-blue-500/20 rounded-full blur-xl animate-pulse"></div>
        <div class="relative h-16 w-16 rounded-full bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center"
          :class="{ 'bg-emerald-50 dark:bg-emerald-900/30': maintenanceSuccess }">
          <Check v-if="maintenanceSuccess" class="h-8 w-8 text-emerald-600 dark:text-emerald-400" />
          <Loader2 v-else class="h-8 w-8 text-blue-600 dark:text-blue-400 animate-spin" />
        </div>
      </div>

      <h3 class="text-xl font-bold text-slate-900 dark:text-white mb-2">
        {{ maintenanceSuccess ? 'Operation Successful' : (isRestoring ? 'System Restore' : 'Preparing Backup') }}
      </h3>

      <p class="text-sm text-slate-500 dark:text-slate-400 mb-6 leading-relaxed">
        {{ maintenanceStatus }}
      </p>

      <div v-if="!maintenanceSuccess"
        class="w-full bg-slate-200 dark:bg-slate-700 h-2 rounded-full overflow-hidden relative">
        <div class="absolute top-0 bottom-0 left-0 bg-blue-500 animate-progress-indeterminate w-1/2">
        </div>
      </div>

      <p class="text-[11px] text-slate-400 mt-6 uppercase tracking-wider font-semibold italic">
        {{ maintenanceSuccess ? 'The page will reload automatically' : 'Please DO NOT close this window' }}
      </p>
    </div>
  </Dialog>

  <!-- MQTT Details Modal (PrimeVue Dialog) -->
  <Dialog
    v-model:visible="isMqttDetailsOpen"
    modal
    dismissableMask
    :closable="false"
    :draggable="false"
    :pt="{
      root: 'modal-container-sm !max-w-lg bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-800 shadow-2xl p-5 mx-4',
      header: 'hidden',
      content: 'p-0'
    }"
  >
        <!-- Modal Header -->
        <div class="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800 mb-4">
          <div class="flex items-center gap-2.5">
            <div class="p-1.5 bg-purple-500/10 rounded-lg text-purple-600 dark:text-purple-400">
              <Radio class="w-4 h-4" />
            </div>
            <div>
              <h3 class="text-base font-semibold text-slate-900 dark:text-white">MQTT Broker Status</h3>
              <p class="text-xs text-slate-500 dark:text-slate-400">Live connection diagnostics</p>
            </div>
          </div>

          <button @click="isMqttDetailsOpen = false" aria-label="Close modal" class="p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg text-slate-400 transition-colors">
            <X class="h-4 w-4" />
          </button>
        </div>

        <!-- Loading state -->
        <div v-if="mqttDetailsLoading" class="flex flex-col items-center justify-center py-10 space-y-2.5">
          <Loader2 class="h-6 w-6 animate-spin text-purple-500" />
          <p class="text-xs text-slate-500 dark:text-slate-400">Fetching live MQTT status...</p>
        </div>

        <div v-else-if="mqttDetails" class="space-y-4">
          <!-- Connection Status -->
          <div class="flex items-center justify-between p-3 bg-slate-50 dark:bg-slate-800/60 rounded-lg border border-slate-200/70 dark:border-slate-700/60">
            <div>
              <span class="text-[11px] font-medium text-slate-500 dark:text-slate-400">Broker</span>
              <p class="text-xs font-mono text-slate-800 dark:text-slate-200 mt-0.5 tabular-nums">
                {{ mqttDetails.broker || 'localhost' }}:{{ mqttDetails.port || 1883 }}
              </p>
            </div>
            <span :class="[
              'px-2 py-0.5 text-[11px] font-semibold rounded',
              mqttDetails.reachable
                ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                : 'bg-red-500/15 text-red-600 dark:text-red-400'
            ]">
              {{ mqttDetails.reachable ? 'Connected' : 'Disconnected' }}
            </span>
          </div>

          <!-- Error State -->
          <div v-if="mqttDetails.error" class="bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg p-3 text-red-700 dark:text-red-400 text-xs flex items-start gap-2.5">
            <AlertTriangle class="h-4 w-4 mt-0.5 shrink-0" />
            <div>
              <h4 class="font-semibold">Connection Error</h4>
              <p class="mt-0.5 font-mono text-[11px]">{{ mqttDetails.error }}</p>
            </div>
          </div>

          <!-- Detailed Grid -->
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <!-- Technical Specs -->
            <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-4 space-y-3">
              <h4 class="text-xs font-bold text-slate-400 uppercase tracking-wider">Specifications</h4>
              <div class="space-y-2.5 text-xs">
                <div class="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/40 font-semibold text-slate-700 dark:text-slate-300">
                  <span class="text-slate-400 font-medium">Client ID</span>
                  <span class="font-mono truncate max-w-[130px]" :title="mqttDetails.client_id">{{ mqttDetails.client_id || 'hnms-backend' }}</span>
                </div>
                <div class="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/40 font-semibold text-slate-700 dark:text-slate-300">
                  <span class="text-slate-400 font-medium">Clean Session</span>
                  <span>True</span>
                </div>
                <div class="flex justify-between py-1 font-semibold text-slate-700 dark:text-slate-300">
                  <span class="text-slate-400 font-medium">Subscriptions</span>
                  <span :class="mqttDetails.reachable ? 'text-emerald-600' : 'text-slate-400'">
                    {{ mqttDetails.reachable ? 'Active' : 'Inactive' }}
                  </span>
                </div>
              </div>
            </div>

            <!-- Topics -->
            <div class="bg-white dark:bg-slate-800 rounded-lg border border-slate-200/60 dark:border-slate-700/60 p-4 space-y-3">
              <h4 class="text-xs font-bold text-slate-400 uppercase tracking-wider">Subscribed Topics</h4>
              <div class="space-y-1.5">
                <div v-for="topic in ['device/status', 'device/telemetry', 'network/events']" :key="topic" class="flex items-center justify-between text-[11px] py-1 px-2 bg-slate-50 dark:bg-slate-900 rounded-lg border border-slate-100 dark:border-slate-800">
                  <span class="font-mono text-slate-600 dark:text-slate-400">{{ topic }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Close Action -->
        <div class="mt-6 flex justify-end">
          <button @click="isMqttDetailsOpen = false" class="btn-primary px-5 py-2">
            Close
          </button>
        </div>
  </Dialog>
</template>

<script setup>
import { ref, reactive, onMounted, watch, onUnmounted, computed } from 'vue'
import Dialog from 'primevue/dialog'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import api from '@/utils/api'
import { getIcon as getIconComponent } from '@/utils/icons'
import {
  Save, RotateCcw, Trash2, AlertTriangle, Loader2, Plus, Fingerprint, Pencil, Trash, X, Check,
  Search, ShieldCheck, Tag, Layout, ChevronDown, Download, Upload, Database, Wifi, Cloud,
  Clock, Radio, Router, Zap, RefreshCw, SlidersHorizontal, Blocks, HardDrive, Eye, EyeOff, Globe, ExternalLink, Radar, Plug, Wand2
} from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()

const validSections = ['general', 'monitoring', 'integrations', 'alerts', 'mcp', 'lookup', 'assets', 'storage']
const validProviders = ['mqtt', 'openwrt', 'adguard', 'pihole', 'deco', 'tailscale']

const activeSection = ref(validSections.includes(route.query.tab) ? route.query.tab : 'general')
const activeIntegration = ref(validProviders.includes(route.query.provider) ? route.query.provider : 'mqtt')

watch(() => route.query, (q) => {
  if (q.tab && validSections.includes(q.tab) && q.tab !== activeSection.value) {
    activeSection.value = q.tab
  }
  if (q.provider && validProviders.includes(q.provider) && q.provider !== activeIntegration.value) {
    activeIntegration.value = q.provider
  }
})

watch([activeSection, activeIntegration], ([sec, prov]) => {
  const nextQuery = sec === 'integrations' ? { tab: sec, provider: prov } : { tab: sec }
  if (route.query.tab !== nextQuery.tab || route.query.provider !== nextQuery.provider) {
    router.replace({ query: nextQuery })
  }
})

const settingsSections = [
  { id: 'general', label: 'General', icon: SlidersHorizontal },
  { id: 'monitoring', label: 'Discovery & Monitoring', icon: Radar },
  { id: 'integrations', label: 'Integrations', icon: Blocks },
  { id: 'alerts', label: 'Alert Channels', icon: Radio },
  { id: 'mcp', label: 'MCP & API Keys', icon: Plug },
  { id: 'lookup', label: 'Port Lookup', icon: Fingerprint },
  { id: 'assets', label: 'Assets', icon: Tag },
  { id: 'storage', label: 'Storage & Data', icon: HardDrive }
]

const showSecret = reactive({
  mqtt: false,
  openwrt: false,
  adguard: false,
  pihole: false,
  deco: false,
  tailscale: false
})

const validationErrors = reactive({
  mqtt: '',
  openwrt: '',
  adguard: '',
  pihole: '',
  retention: '',
  lifecycle: ''
})

const sectionFields = {
  discovery: ['scan_subnets', 'scan_interval', 'offline_grace_minutes'],
  lifecycle: ['stale_device_days'],
  timezone: ['timezone'],
  mqtt: ['mqtt_broker', 'mqtt_port', 'mqtt_base_topic', 'mqtt_username', 'mqtt_password', 'mqtt_enabled'],
  openwrt: ['openwrt_url', 'openwrt_username', 'openwrt_password', 'openwrt_interval', 'openwrt_enabled', 'openwrt_is_access_point'],
  adguard: ['adguard_url', 'adguard_username', 'adguard_password', 'adguard_interval', 'adguard_enabled'],
  pihole: ['pihole_url', 'pihole_password', 'pihole_interval', 'pihole_enabled'],
  deco: ['deco_host', 'deco_password', 'deco_interval', 'deco_enabled'],
  tailscale: ['tailscale_api_key', 'tailscale_tailnet', 'tailscale_interval', 'tailscale_enabled'],
  retention: ['retention_scans_days', 'retention_status_history_days', 'retention_history_days', 'retention_dns_days', 'retention_notifications_days']
}

const savedSnapshot = reactive({})
const snapshotReady = ref(false)

const snapshotSection = (key) => {
  for (const field of sectionFields[key]) {
    savedSnapshot[field] = settings[field]
  }
}

const snapshotAll = () => {
  Object.keys(sectionFields).forEach(snapshotSection)
  snapshotReady.value = true
}

const isDirty = (key) => {
  if (!snapshotReady.value) return false
  return sectionFields[key].some(f => String(settings[f] ?? '') !== String(savedSnapshot[f] ?? ''))
}

const sectionHasDirty = (tabId) => {
  if (tabId === 'general') return isDirty('lifecycle') || isDirty('timezone')
  if (tabId === 'monitoring') return isDirty('discovery')
  if (tabId === 'integrations') return ['mqtt', 'openwrt', 'adguard', 'pihole', 'deco', 'tailscale'].some(isDirty)
  if (tabId === 'storage') return isDirty('retention')
  return false
}

const hasAnyDirty = computed(() =>
  ['discovery', 'lifecycle', 'timezone', 'mqtt', 'openwrt', 'adguard', 'pihole', 'deco', 'tailscale', 'retention'].some(isDirty)
)

const handleBeforeUnload = (e) => {
  if (hasAnyDirty.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}

const leaveGuard = reactive({ isOpen: false, resolve: null })
onBeforeRouteLeave(() => {
  if (!hasAnyDirty.value) return true
  return new Promise((resolve) => {
    leaveGuard.resolve = resolve
    leaveGuard.isOpen = true
  })
})
const settleLeaveGuard = (allow) => {
  leaveGuard.isOpen = false
  leaveGuard.resolve?.(allow)
  leaveGuard.resolve = null
}

const discardSection = (key) => {
  for (const field of sectionFields[key]) {
    settings[field] = savedSnapshot[field]
  }
  if (key === 'discovery') {
    try {
      subnetList.value = JSON.parse(settings.scan_subnets || '[]')
    } catch {
      subnetList.value = []
    }
    subnetError.value = ''
  }
  if (key in validationErrors) validationErrors[key] = ''
}

import { useNotifications } from '@/composables/useNotifications'
import { useDeviceStore } from '@/stores/devices'
import { formatDate } from '@/utils/date'
import AssetsTab from '@/components/settings/AssetsTab.vue'
import LookupRulesTab from '@/components/settings/LookupRulesTab.vue'
import AlertsTab from '@/components/settings/AlertsTab.vue'
import McpTab from '@/components/settings/McpTab.vue'
import OffsiteBackupCard from '@/components/settings/OffsiteBackupCard.vue'
import IntegrationSetupGuide from '@/components/integrations/IntegrationSetupGuide.vue'
import OpenWrtSetupWizard from '@/components/integrations/OpenWrtSetupWizard.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import ServiceMonitorsPanel from '@/components/analytics/ServiceMonitorsPanel.vue'

// PrimeVue components
import Select from 'primevue/select'
import InputText from 'primevue/inputtext'
import ToggleSwitch from 'primevue/toggleswitch'

const scanIntervalOptions = [
  { value: '300', label: 'Every 5 minutes' },
  { value: '600', label: 'Every 10 minutes' },
  { value: '1800', label: 'Every 30 minutes' },
  { value: '3600', label: 'Every hour' },
  { value: '86400', label: 'Once per day' }
]

const intervalOptions = [
  { value: 10, label: 'Every 10 seconds' },
  { value: 30, label: 'Every 30 seconds' },
  { value: 60, label: 'Every minute' },
  { value: 300, label: 'Every 5 minutes' },
  { value: 900, label: 'Every 15 minutes' }
]

const tailscaleIntervalOptions = [
  { value: 30, label: 'Every 30 seconds' },
  { value: 60, label: 'Every minute' },
  { value: 300, label: 'Every 5 minutes' },
  { value: 900, label: 'Every 15 minutes' }
]

const openWrtIntervalOptions = [
  { value: 1, label: 'Every 1 minute' },
  { value: 5, label: 'Every 5 minutes' },
  { value: 10, label: 'Every 10 minutes' },
  { value: 15, label: 'Every 15 minutes' },
  { value: 30, label: 'Every 30 minutes' },
  { value: 60, label: 'Every hour' }
]

const settings = reactive({
  scan_subnets: '[]',
  scan_interval: '300',
  offline_grace_minutes: 5,
  last_discovery_run_at: '',
  timezone: '',
  hide_offline: 'false',
  mqtt_broker: 'localhost',
  mqtt_port: '1883',
  mqtt_base_topic: 'network_scanner',
  mqtt_username: '',
  mqtt_password: '',
  mqtt_enabled: true,
  openwrt_url: '',
  openwrt_username: '',
  openwrt_password: '',
  openwrt_interval: 15,
  openwrt_enabled: true,
  openwrt_is_access_point: true,
  adguard_url: '',
  adguard_username: '',
  adguard_password: '',
  adguard_interval: 5,
  adguard_enabled: true,
  pihole_url: '',
  pihole_password: '',
  pihole_interval: 5,
  pihole_enabled: true,
  deco_host: '',
  deco_password: '',
  deco_interval: 15,
  deco_enabled: true,
  tailscale_api_key: '',
  tailscale_tailnet: '',
  tailscale_interval: 15,
  tailscale_enabled: true,
  retention_scans_days: 30,
  retention_status_history_days: 90,
  retention_history_days: 30,
  retention_dns_days: 10,
  retention_notifications_days: 30,
  stale_device_days: 20
})

const deviceStore = useDeviceStore()

const openWrtStatus = ref(null)
const decoStatus = ref(null)
const tailscaleStatus = ref(null)
const testDecoLoading = ref(false)
const syncDecoLoading = ref(false)
const testTailscaleLoading = ref(false)
const syncTailscaleLoading = ref(false)
// ... (rest)

// ... inside fetchSettings ...
const fetchSettings = async () => {
  try {
    const res = await api.get('/config/')
    if (res.data) {
      const mapping = {}
      res.data.forEach(item => {
        mapping[item.key] = item.value
      })

      settings.scan_subnets = mapping.scan_subnets || '[]'
      settings.scan_interval = String(mapping.scan_interval || 300)
      settings.timezone = mapping.timezone || ''
      settings.hide_offline = String(mapping.hide_offline || 'false')
      settings.mqtt_broker = mapping.mqtt_broker || ''
      settings.mqtt_port = String(mapping.mqtt_port || 1883)
      settings.mqtt_base_topic = mapping.mqtt_base_topic || 'network_scanner'
      settings.mqtt_username = mapping.mqtt_username || ''
      settings.mqtt_password = mapping.mqtt_password || ''
      settings.mqtt_enabled = mapping.mqtt_enabled !== 'false'
      settings.last_discovery_run_at = mapping.last_discovery_run_at || ''
      const parseDays = (v, fallback) => {
        if (v === undefined || v === null || v === '') return fallback
        const n = parseInt(v, 10)
        return Number.isNaN(n) ? fallback : Math.max(0, n)
      }
      settings.offline_grace_minutes = parseDays(mapping.offline_grace_minutes, 5)
      settings.retention_scans_days = parseDays(mapping.retention_scans_days, 30)
      settings.retention_status_history_days = parseDays(mapping.retention_status_history_days, 90)
      settings.retention_history_days = parseDays(mapping.retention_history_days, 30)
      settings.retention_dns_days = parseDays(mapping.retention_dns_days, 10)
      settings.retention_notifications_days = parseDays(mapping.retention_notifications_days, 30)
      settings.stale_device_days = parseDays(mapping.stale_device_days, 20)

      try {
        subnetList.value = JSON.parse(settings.scan_subnets)
      } catch {
        subnetList.value = []
      }
    }

    // Fetch OpenWRT specific config
    try {
      const owRes = await api.get('/integrations/openwrt/config')
      if (owRes.data) {
        settings.openwrt_url = owRes.data.url
        settings.openwrt_username = owRes.data.username
        settings.openwrt_password = owRes.data.password
        settings.openwrt_interval = owRes.data.interval
        settings.openwrt_enabled = owRes.data.enabled !== false
        settings.openwrt_is_access_point = owRes.data.is_access_point !== false
        openWrtStatus.value = owRes.data.verified ? 'online' : null
      }
    } catch { }

    // Fetch AdGuard config
    try {
      const agRes = await api.get('/integrations/adguard/config')
      if (agRes.data) {
        settings.adguard_url = agRes.data.url
        settings.adguard_username = agRes.data.username
        settings.adguard_password = agRes.data.password
        settings.adguard_interval = agRes.data.interval
        settings.adguard_enabled = agRes.data.enabled !== false
        adguardStatus.value = agRes.data.verified ? 'online' : null
      }
    } catch (e) {
      console.error("AdGuard config error", e)
    }

    // Fetch Pi-hole config
    try {
      const phRes = await api.get('/integrations/pihole/config')
      if (phRes.data) {
        settings.pihole_url = phRes.data.url || ''
        settings.pihole_password = phRes.data.password || ''
        settings.pihole_interval = parseInt(phRes.data.interval) || 5
        settings.pihole_enabled = phRes.data.enabled !== false
        piholeStatus.value = phRes.data.verified ? 'online' : null
      }
    } catch (e) {
      console.error("Pi-hole config error", e)
    }

    // Fetch Deco config
    try {
      const decoRes = await api.get('/integrations/deco/config')
      if (decoRes.data) {
        settings.deco_host = decoRes.data.host
        settings.deco_password = decoRes.data.password
        settings.deco_interval = decoRes.data.interval
        settings.deco_enabled = decoRes.data.enabled !== false
        decoStatus.value = decoRes.data.verified ? 'online' : null
      }
    } catch (e) {
      console.error("Deco config error", e)
    }

    // Fetch Tailscale config
    try {
      const tsRes = await api.get('/integrations/tailscale/config')
      if (tsRes.data) {
        settings.tailscale_api_key = tsRes.data.api_key
        settings.tailscale_tailnet = tsRes.data.tailnet
        settings.tailscale_interval = tsRes.data.interval
        settings.tailscale_enabled = tsRes.data.enabled !== false
        tailscaleStatus.value = tsRes.data.verified ? 'online' : null
      }
    } catch (e) {
      console.error("Tailscale config error", e)
    }

    snapshotAll()
  } catch (e) {
    console.error("Failed to fetch settings:", e)
  }
}

const testOpenWrtLoading = ref(false)
const syncOpenWrtLoading = ref(false)
const openWrtWizardOpen = ref(false)

const subnetList = ref([])
const newSubnet = ref('')
const gist = ref(null)
const savingSection = reactive({
  discovery: 'idle',
  lifecycle: 'idle',
  timezone: 'idle',
  mqtt: 'idle',
  openwrt: 'idle',
  adguard: 'idle',
  pihole: 'idle',
  deco: 'idle',
  tailscale: 'idle',
  retention: 'idle'
})

const browserTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
const timezoneOptions = computed(() => {
  let zones = []
  try {
    if (typeof Intl.supportedValuesOf === 'function') {
      zones = Intl.supportedValuesOf('timeZone')
    }
  } catch { }
  if (!zones.length) {
    zones = ['UTC', 'Asia/Kolkata', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Europe/London', 'Europe/Berlin', 'Asia/Tokyo', 'Australia/Sydney']
  }
  const set = new Set(['UTC', browserTimezone, ...zones])
  if (settings.timezone) set.add(settings.timezone)
  return [
    { label: 'Server Default (TZ env / UTC)', value: '' },
    ...Array.from(set).sort().map(tz => ({ label: tz, value: tz }))
  ]
})

const useBrowserTimezone = () => {
  settings.timezone = browserTimezone
}

const markSaved = (key) => {
  savingSection[key] = 'saved'
  setTimeout(() => { savingSection[key] = 'idle' }, 2000)
}

const integrationTabs = computed(() => [
  { id: 'mqtt', label: 'MQTT', icon: Radio, status: mqttStatus.value },
  { id: 'openwrt', label: 'OpenWRT', icon: Router, status: openWrtStatus.value },
  { id: 'adguard', label: 'AdGuard Home', icon: ShieldCheck, status: adguardStatus.value },
  { id: 'pihole', label: 'Pi-hole v6', icon: ShieldCheck, status: piholeStatus.value },
  { id: 'deco', label: 'TP-Link Deco', icon: Wifi, status: decoStatus.value },
  { id: 'tailscale', label: 'Tailscale', icon: Cloud, status: tailscaleStatus.value }
])
const resettingConfig = ref(false)
const factoryResetting = ref(false)
const testLoading = ref(false)
const mqttStatus = ref(null)
const isMqttDetailsOpen = ref(false)
const mqttDetails = ref(null)
const mqttDetailsLoading = ref(false)
const subnetError = ref('')
let mqttPollTimer = null
const restoreFileInput = ref(null)
const isRestoring = ref(false)
const isDownloading = ref(false)
const maintenanceStatus = ref('')
const maintenanceSuccess = ref(false)


const { notifySuccess, notifyError } = useNotifications()

// Clear error when user types
watch(newSubnet, () => {
  if (subnetError.value) subnetError.value = ''
})

// Confirmation Modal State
const confirmModal = reactive({
  isOpen: false,
  type: '', // 'delete' or 'reset'
  title: '',
  message: '',
  confirmText: '',
  confirmClass: ''
})

const addSubnet = () => {
  const s = newSubnet.value.trim()
  if (!s) {
    subnetError.value = 'Subnet range cannot be empty'
    return
  }
  if (subnetList.value.includes(s)) {
    subnetError.value = 'Subnet already exists'
    return
  }

  subnetList.value.push(s)
  settings.scan_subnets = JSON.stringify(subnetList.value)
  newSubnet.value = ''
  subnetError.value = ''
}

const removeSubnet = (s) => {
  subnetList.value = subnetList.value.filter(item => item !== s)
  settings.scan_subnets = JSON.stringify(subnetList.value)
}




const fetchGist = async () => {
  try {
    const res = await api.get('/scans/gist')
    gist.value = res.data
  } catch (e) {
    console.error(e)
  }
}

const testOpenWRT = async () => {
  testOpenWrtLoading.value = true
  try {
    await api.post('/integrations/openwrt/verify', {
      url: settings.openwrt_url,
      username: settings.openwrt_username,
      password: settings.openwrt_password
    })
    notifySuccess("OpenWRT Connection Successful!")
    openWrtStatus.value = 'online'
  } catch (e) {
    notifyError("Connection Failed: " + (e.response?.data?.detail || e.message))
    openWrtStatus.value = 'error'
  } finally {
    testOpenWrtLoading.value = false
  }
}

const syncOpenWRT = async () => {
  syncOpenWrtLoading.value = true
  try {
    await api.post('/integrations/openwrt/sync')
    notifySuccess("Sync started! Check device list shortly.")
  } catch (e) {
    notifyError("Sync Failed: " + (e.response?.data?.detail || e.message))
  } finally {
    syncOpenWrtLoading.value = false
  }
}

// Pi-hole v6 logic
const piholeStatus = ref(null)
const testPiholeLoading = ref(false)
const syncPiholeLoading = ref(false)

const testPihole = async () => {
  testPiholeLoading.value = true
  try {
    await api.post('/integrations/pihole/verify', {
      url: settings.pihole_url,
      password: settings.pihole_password,
      interval: parseInt(settings.pihole_interval) || 5,
      enabled: settings.pihole_enabled
    })
    notifySuccess('Pi-hole Connection Successful!')
    piholeStatus.value = 'online'
  } catch (e) {
    notifyError('Connection Failed: ' + (e.response?.data?.detail || e.message))
    piholeStatus.value = 'error'
  } finally {
    testPiholeLoading.value = false
  }
}

const syncPihole = async () => {
  syncPiholeLoading.value = true
  try {
    await api.post('/integrations/pihole/sync')
    notifySuccess('Pi-hole sync started in background')
  } catch (e) {
    notifyError('Sync failed: ' + (e.response?.data?.detail || e.message))
  } finally {
    syncPiholeLoading.value = false
  }
}

// AdGuard logic
const adguardStatus = ref(null)
const testAdguardLoading = ref(false)
const syncAdguardLoading = ref(false)

const testAdguard = async () => {
  testAdguardLoading.value = true
  try {
    await api.post('/integrations/adguard/verify', {
      url: settings.adguard_url,
      username: settings.adguard_username,
      password: settings.adguard_password
    })
    notifySuccess("AdGuard Connection Successful!")
    adguardStatus.value = 'online'
  } catch (e) {
    notifyError("Connection Failed: " + (e.response?.data?.detail || e.message))
    adguardStatus.value = 'error'
  } finally {
    testAdguardLoading.value = false
  }
}

const syncAdguard = async () => {
  syncAdguardLoading.value = true
  try {
    await api.post('/integrations/adguard/sync')
    notifySuccess("AdGuard Sync started!")
  } catch (e) {
    notifyError("Sync Failed: " + (e.response?.data?.detail || e.message))
  } finally {
    syncAdguardLoading.value = false
  }
}

// Deco logic
const testDeco = async () => {
  testDecoLoading.value = true
  try {
    await api.post('/integrations/deco/verify', {
      host: settings.deco_host,
      password: settings.deco_password
    })
    notifySuccess("TP-Link Deco Connection Successful!")
    decoStatus.value = 'online'
  } catch (e) {
    notifyError("Connection Failed: " + (e.response?.data?.detail || e.message))
    decoStatus.value = 'error'
  } finally {
    testDecoLoading.value = false
  }
}

const syncDeco = async () => {
  syncDecoLoading.value = true
  try {
    await api.post('/integrations/deco/sync')
    notifySuccess("TP-Link Deco Sync started!")
  } catch (e) {
    notifyError("Sync Failed: " + (e.response?.data?.detail || e.message))
  } finally {
    syncDecoLoading.value = false
  }
}

// Tailscale logic
const testTailscale = async () => {
  if (!settings.tailscale_api_key) {
    notifyError("Please enter a Tailscale API Key first")
    return
  }
  
  testTailscaleLoading.value = true
  try {
    await api.post('/integrations/tailscale/verify', {
      api_key: settings.tailscale_api_key,
      tailnet: settings.tailscale_tailnet || "-"
    })
    notifySuccess("Tailscale Connection Successful!")
    tailscaleStatus.value = 'online'
  } catch (e) {
    const detail = e.response?.data?.detail
    const msg = Array.isArray(detail) ? detail[0]?.msg : detail
    notifyError("Connection Failed: " + (msg || e.message))
    tailscaleStatus.value = 'error'
  } finally {
    testTailscaleLoading.value = false
  }
}

const syncTailscale = async () => {
  if (!settings.tailscale_api_key) {
    notifyError("Please enter a Tailscale API Key first")
    return
  }
  
  syncTailscaleLoading.value = true
  try {
    await api.post('/integrations/tailscale/sync')
    notifySuccess("Tailscale Sync started!")
  } catch (e) {
    const detail = e.response?.data?.detail
    const msg = Array.isArray(detail) ? detail[0]?.msg : detail
    notifyError("Sync Failed: " + (msg || e.message))
  } finally {
    syncTailscaleLoading.value = false
  }
}

const saveCoreSection = async (key, label) => {
  if (key === 'mqtt') {
    const portNum = Number(settings.mqtt_port)
    if (settings.mqtt_port && (!Number.isInteger(portNum) || portNum < 1 || portNum > 65535)) {
      validationErrors.mqtt = 'Port must be a valid number between 1 and 65535'
      return
    }
    validationErrors.mqtt = ''
  }
  if (key === 'retention') {
    const invalid = sectionFields.retention.some(f => Number(settings[f]) < 0 || Number.isNaN(Number(settings[f])))
    if (invalid) {
      validationErrors.retention = 'Retention days must be 0 or greater'
      return
    }
    validationErrors.retention = ''
  }

  if (key === 'lifecycle') {
    const days = Number(settings.stale_device_days)
    if (days < 0 || Number.isNaN(days) || !Number.isInteger(days)) {
      validationErrors.lifecycle = 'Threshold must be a whole number (0 or greater)'
      return
    }
    validationErrors.lifecycle = ''
  }

  savingSection[key] = 'saving'
  try {
    await api.post('/config/', settings)
    snapshotSection(key)
    markSaved(key)
    notifySuccess(`${label} saved`)
    if (key === 'mqtt') {
      setTimeout(fetchMqttStatus, 1000)
    } else if (key === 'lifecycle') {
      deviceStore.fetchStats()
    }
  } catch (e) {
    notifyError(`Failed to save ${label.toLowerCase()}`)
    savingSection[key] = 'idle'
  }
}

const saveAppearance = async () => {
  try {
    await api.post('/config/', { hide_offline: settings.hide_offline })
    notifySuccess('Appearance updated')
  } catch (e) {
    notifyError('Failed to save appearance')
  }
}

const saveOpenWRT = async () => {
  if (settings.openwrt_url && !/^https?:\/\/.+/i.test(settings.openwrt_url.trim())) {
    validationErrors.openwrt = 'Router URL must start with http:// or https://'
    return
  }
  validationErrors.openwrt = ''
  savingSection.openwrt = 'saving'
  try {
    const owRes = await api.post('/integrations/openwrt/config', {
      url: settings.openwrt_url,
      username: settings.openwrt_username,
      password: settings.openwrt_password,
      interval: parseInt(settings.openwrt_interval) || 15,
      enabled: settings.openwrt_enabled,
      is_access_point: settings.openwrt_is_access_point
    })
    openWrtStatus.value = owRes.data.verified ? 'online' : null
    snapshotSection('openwrt')
    markSaved('openwrt')
    notifySuccess('OpenWRT settings saved')
  } catch (e) {
    notifyError('Failed to save OpenWRT settings')
    savingSection.openwrt = 'idle'
  }
}

const saveAdguard = async () => {
  if (settings.adguard_url && !/^https?:\/\/.+/i.test(settings.adguard_url.trim())) {
    validationErrors.adguard = 'AdGuard URL must start with http:// or https://'
    return
  }
  validationErrors.adguard = ''
  savingSection.adguard = 'saving'
  try {
    const agRes = await api.post('/integrations/adguard/config', {
      url: settings.adguard_url,
      username: settings.adguard_username,
      password: settings.adguard_password,
      interval: parseInt(settings.adguard_interval) || 5,
      enabled: settings.adguard_enabled
    })
    adguardStatus.value = agRes.data.verified ? 'online' : null
    snapshotSection('adguard')
    markSaved('adguard')
    notifySuccess('AdGuard Home settings saved')
  } catch (e) {
    notifyError('Failed to save AdGuard Home settings')
    savingSection.adguard = 'idle'
  }
}

const savePihole = async () => {
  if (settings.pihole_url && !/^https?:\/\/.+/i.test(settings.pihole_url.trim())) {
    validationErrors.pihole = 'Pi-hole URL must start with http:// or https://'
    return
  }
  validationErrors.pihole = ''
  savingSection.pihole = 'saving'
  try {
    const phRes = await api.post('/integrations/pihole/config', {
      url: settings.pihole_url,
      password: settings.pihole_password,
      interval: parseInt(settings.pihole_interval) || 5,
      enabled: settings.pihole_enabled
    })
    piholeStatus.value = phRes.data.verified ? 'online' : null
    snapshotSection('pihole')
    markSaved('pihole')
    notifySuccess('Pi-hole v6 settings saved')
  } catch (e) {
    notifyError('Failed to save Pi-hole v6 settings')
    savingSection.pihole = 'idle'
  }
}

const saveDeco = async () => {
  savingSection.deco = 'saving'
  try {
    const decoRes = await api.post('/integrations/deco/config', {
      host: settings.deco_host,
      password: settings.deco_password,
      interval: parseInt(settings.deco_interval) || 15,
      enabled: settings.deco_enabled
    })
    decoStatus.value = decoRes.data.verified ? 'online' : null
    snapshotSection('deco')
    markSaved('deco')
    notifySuccess('TP-Link Deco settings saved')
  } catch (e) {
    notifyError('Failed to save TP-Link Deco settings')
    savingSection.deco = 'idle'
  }
}

const saveTailscale = async () => {
  savingSection.tailscale = 'saving'
  try {
    const tsRes = await api.post('/integrations/tailscale/config', {
      api_key: settings.tailscale_api_key,
      tailnet: settings.tailscale_tailnet,
      interval: parseInt(settings.tailscale_interval) || 15,
      enabled: settings.tailscale_enabled
    })
    tailscaleStatus.value = tsRes.data.verified ? 'online' : null
    snapshotSection('tailscale')
    markSaved('tailscale')
    notifySuccess('Tailscale settings saved')
  } catch (e) {
    notifyError('Failed to save Tailscale settings')
    savingSection.tailscale = 'idle'
  }
}

const fetchMqttStatus = async () => {
  try {
    const res = await api.get('/mqtt/status')
    mqttStatus.value = res.data.status
  } catch (e) {
    console.error("Failed to fetch MQTT status")
  }
}

const openMqttDetails = async () => {
  isMqttDetailsOpen.value = true
  mqttDetailsLoading.value = true
  try {
    const res = await api.get('/mqtt/status')
    mqttDetails.value = res.data
  } catch (err) {
    console.error('Failed to get MQTT status:', err)
    mqttDetails.value = {
      reachable: false,
      broker: settings.mqtt_broker || 'localhost',
      port: parseInt(settings.mqtt_port) || 1883,
      error: err.response?.data?.detail || 'MQTT broker is offline.'
    }
  } finally {
    mqttDetailsLoading.value = false
  }
}

const testMqtt = async () => {
  testLoading.value = true
  try {
    const res = await api.post('/mqtt/test', {
      broker: settings.mqtt_broker,
      port: parseInt(settings.mqtt_port),
      username: settings.mqtt_username,
      password: settings.mqtt_password
    })
    if (res.data.success) {
      notifySuccess("MQTT Connection Successful!")
      mqttStatus.value = 'online'
    } else {
      notifyError("Connection Failed: " + (res.data.message || "Unknown error"))
      mqttStatus.value = 'offline'
    }
  } catch (e) {
    console.error(e)
    notifyError("Request failed: " + (e.response?.data?.detail || e.message))
    mqttStatus.value = 'offline'
  } finally {
    testLoading.value = false
  }
}

const openConfirmation = (type) => {
  confirmModal.type = type
  confirmModal.isOpen = true

  if (type === 'delete') {
    confirmModal.title = 'Factory Reset?'
    confirmModal.message = 'This will permanently delete all discovered devices, scan history, and metrics. This action cannot be undone.'
    confirmModal.confirmText = 'Yes, Delete Everything'
    confirmModal.confirmClass = 'bg-red-600 hover:bg-red-700 focus:ring-red-500'
  } else if (type === 'reset') {
    confirmModal.title = 'Restore Defaults?'
    confirmModal.message = 'This will revert all settings (scan intervals, subnets, UI preferences) to their default values. Your data will be preserved.'
    confirmModal.confirmText = 'Restore Defaults'
    confirmModal.confirmClass = 'bg-blue-600 hover:bg-blue-700 focus:ring-slate-900/30 dark:focus:ring-white/30'
  } else if (type === 'restore') {
    confirmModal.title = 'Restore Database?'
    confirmModal.message = 'This will replace your current database with the selected backup. The application will restart and current unsaved progress will be lost.'
    confirmModal.confirmText = 'Yes, Restore and Restart'
    confirmModal.confirmClass = 'bg-amber-600 hover:bg-amber-700 focus:ring-amber-500'
  } else if (type === 'cleanup') {
    confirmModal.title = 'Run Retention Cleanup?'
    confirmModal.message = 'This will save your current retention periods and permanently prune older records from the database.'
    confirmModal.confirmText = 'Run Cleanup'
    confirmModal.confirmClass = 'bg-red-600 hover:bg-red-700 focus:ring-red-500'
  }
}


const closeConfirmation = () => {
  confirmModal.isOpen = false
}

const confirmAction = async () => {
  const actionType = confirmModal.type

  if (actionType === 'cleanup') {
    closeConfirmation()
    await runRetentionCleanup()
    return
  }

  if (actionType === 'restore') {
    closeConfirmation()
    const file = restoreFileInput.value.files[0]
    if (!file) return

    isRestoring.value = true
    maintenanceStatus.value = 'Uploading database backup...'

    try {
      const formData = new FormData()
      formData.append('file', file)

      await api.post('/system/restore', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 0
      })

      maintenanceSuccess.value = true
      maintenanceStatus.value = 'Database restored! Re-initializing system...'
      notifySuccess('Database restored successfully')

      setTimeout(() => {
        window.location.reload()
      }, 3000)
    } catch (err) {
      isRestoring.value = false
      maintenanceSuccess.value = false
      const detail = err.response?.data?.detail || err.message
      notifyError(`Restore failed: ${detail}`)
      // Reset file input so user can try again
      if (restoreFileInput.value) restoreFileInput.value.value = ''
    }
    return
  }

  if (actionType === 'delete') {
    factoryResetting.value = true
    try {
      await api.delete('/devices/', { timeout: 0 })
      await api.delete('/scans/', { timeout: 0 })
      closeConfirmation()
      window.location.reload()
    } catch (e) {
      console.error(e)
      notifyError(`Action failed: ${e.response?.data?.detail || e.message}`)
    } finally {
      factoryResetting.value = false
    }
    return
  }

  if (actionType === 'reset') {
    resettingConfig.value = true
    try {
      // Reset local state to defaults
      settings.scan_interval = '300'
      settings.scan_subnets = '[]'
      settings.hide_offline = 'false'
      settings.mqtt_broker = 'localhost'
      settings.mqtt_port = '1883'
      settings.mqtt_base_topic = 'network_scanner'
      settings.mqtt_username = ''
      settings.mqtt_password = ''
      settings.retention_scans_days = 30
      settings.retention_status_history_days = 90
      settings.retention_history_days = 30
      settings.retention_dns_days = 10
      settings.retention_notifications_days = 30
      settings.stale_device_days = 20
      subnetList.value = []

      // Save these defaults
      await api.post('/config/', settings)

      // Re-fetch to confirm
      await fetchSettings()
      closeConfirmation()
      notifySuccess('Default configuration restored')
    } catch (e) {
      console.error(e)
      notifyError(`Action failed: ${e.response?.data?.detail || e.message}`)
    } finally {
      resettingConfig.value = false
    }
  }
}

// Wrappers for buttons
const clearAllData = () => openConfirmation('delete')
const resetConfig = () => openConfirmation('reset')

const downloadBackup = async () => {
  isDownloading.value = true
  maintenanceStatus.value = 'Generating database checkpoint...'

  try {
    const response = await api.get('/system/backup', {
      responseType: 'blob',
      timeout: 0
    })

    maintenanceStatus.value = 'Download starting...'
    maintenanceSuccess.value = true

    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', 'network_scanner.duckdb')
    document.body.appendChild(link)
    link.click()
    link.remove()
    notifySuccess('Backup download started')

    setTimeout(() => {
      isDownloading.value = false
      maintenanceSuccess.value = false
    }, 2000)
  } catch (e) {
    isDownloading.value = false
    maintenanceSuccess.value = false
    const detail = e.response?.data?.detail || e.message
    notifyError(`Failed to download backup: ${detail}`)
  }
}

const pruningData = ref(false)
const compactingDb = ref(false)
const storageStats = ref(null)
const maintenancePercent = ref(0)
let prunePollTimer = null
let compactPollTimer = null
let prunePollErrors = 0
let compactPollErrors = 0

const stopPrunePolling = () => {
  if (prunePollTimer) {
    clearTimeout(prunePollTimer)
    prunePollTimer = null
  }
}

const stopCompactPolling = () => {
  if (compactPollTimer) {
    clearTimeout(compactPollTimer)
    compactPollTimer = null
  }
}

const pollPruneStatus = async () => {
  stopPrunePolling()
  if (!pruningData.value) return
  try {
    const res = await api.get('/system/prune/status')
    prunePollErrors = 0
    const data = res.data
    if (!data || !pruningData.value) return
    maintenancePercent.value = data.percent ?? 0
    if (!data.running) {
      pruningData.value = false
      if (!data.started_at) {
        notifyError('Cleanup interrupted: backend restarted')
      } else if (data.error) {
        notifyError(data.error)
      } else {
        const total = data.total_deleted ?? 0
        notifySuccess(total > 0 ? `Cleanup complete: removed ${total.toLocaleString()} expired records` : 'Cleanup complete: no expired records found')
      }
      await fetchStorageStats()
      return
    }
  } catch (e) {
    prunePollErrors += 1
    if (prunePollErrors >= 15) {
      pruningData.value = false
      notifyError('Cleanup status lost: backend unreachable')
      return
    }
  }
  if (pruningData.value) {
    prunePollTimer = setTimeout(pollPruneStatus, 1000)
  }
}

const pollCompactStatus = async () => {
  stopCompactPolling()
  if (!compactingDb.value) return
  try {
    const res = await api.get('/system/compact/status')
    compactPollErrors = 0
    const data = res.data
    if (!data || !compactingDb.value) return
    maintenancePercent.value = data.percent ?? 0
    if (!data.running) {
      compactingDb.value = false
      if (!data.started_at) {
        notifyError('Compaction interrupted: backend restarted')
      } else if (data.error) {
        notifyError(data.error)
      } else {
        const mainReclaimed = data.main?.reclaimed_bytes ?? 0
        const dnsReclaimed = data.dns?.reclaimed_bytes ?? 0
        const totalBytes = mainReclaimed + dnsReclaimed
        notifySuccess(totalBytes > 0 ? `Compaction complete: reclaimed ${formatStorageBytes(totalBytes)}` : 'Compaction complete: databases already compact')
      }
      await fetchStorageStats()
      return
    }
  } catch (e) {
    compactPollErrors += 1
    if (compactPollErrors >= 15) {
      compactingDb.value = false
      notifyError('Compaction status lost: backend unreachable')
      return
    }
  }
  if (compactingDb.value) {
    compactPollTimer = setTimeout(pollCompactStatus, 1000)
  }
}

const checkActiveMaintenance = async () => {
  try {
    const [pruneRes, compactRes] = await Promise.all([
      api.get('/system/prune/status'),
      api.get('/system/compact/status')
    ])
    if (pruneRes.data?.running) {
      pruningData.value = true
      maintenancePercent.value = pruneRes.data.percent ?? 0
      prunePollTimer = setTimeout(pollPruneStatus, 1000)
    } else if (compactRes.data?.running) {
      compactingDb.value = true
      maintenancePercent.value = compactRes.data.percent ?? 0
      compactPollTimer = setTimeout(pollCompactStatus, 1000)
    }
  } catch (e) {
    // non-fatal
  }
}

const formatStorageBytes = (bytes) => {
  if (!bytes || bytes <= 0) return '0 KB'
  if (bytes >= 1073741824) return `${(bytes / 1073741824).toFixed(2)} GB`
  if (bytes >= 1048576) return `${(bytes / 1048576).toFixed(2)} MB`
  return `${(bytes / 1024).toFixed(1)} KB`
}

const fetchStorageStats = async () => {
  try {
    const res = await api.get('/system/storage')
    if (res.data) storageStats.value = res.data
  } catch (e) {
    // non-fatal
  }
}

const runRetentionCleanup = async () => {
  pruningData.value = true
  prunePollErrors = 0
  maintenancePercent.value = 2
  try {
    await api.post('/config/', {
      retention_scans_days: Math.max(0, parseInt(settings.retention_scans_days, 10) || 0),
      retention_status_history_days: Math.max(0, parseInt(settings.retention_status_history_days, 10) || 0),
      retention_history_days: Math.max(0, parseInt(settings.retention_history_days, 10) || 0),
      retention_dns_days: Math.max(0, parseInt(settings.retention_dns_days, 10) || 0),
      retention_notifications_days: Math.max(0, parseInt(settings.retention_notifications_days, 10) || 0)
    })
    await api.post('/system/prune')
    await pollPruneStatus()
  } catch (e) {
    stopPrunePolling()
    pruningData.value = false
    const detail = e.response?.data?.detail || e.message
    notifyError(`Cleanup failed: ${detail}`)
  }
}

const runCompactDb = async () => {
  compactingDb.value = true
  compactPollErrors = 0
  maintenancePercent.value = 5
  try {
    await api.post('/system/compact')
    await pollCompactStatus()
  } catch (e) {
    stopCompactPolling()
    compactingDb.value = false
    const detail = e.response?.data?.detail || e.message
    notifyError(`Compaction failed: ${detail}`)
  }
}

const triggerRestore = () => {
  restoreFileInput.value.click()
}

const handleRestoreUpload = (event) => {
  const file = event.target.files[0]
  if (!file) return
  if (!file.name.endsWith('.duckdb')) {
    notifyError('Please select a .duckdb file')
    return
  }
  openConfirmation('restore')
}


const formatLastRun = (dateStr) => {
  return formatDate(dateStr)
}

const wanConfig = ref({
  enabled: true,
  interval_seconds: 60,
  gateway_ip: '',
  wan_target: '1.1.1.1',
  wan_port: 443,
  check_public_ip: true,
  speedtest_enabled: true,
  speedtest_interval_hours: 1,
  probe_retention_days: 30,
  speedtest_retention_days: 90,
})
const wanRetentionBaseline = ref({ probe_retention_days: 30, speedtest_retention_days: 90 })
const wanRetentionDirty = computed(() =>
  wanConfig.value.probe_retention_days !== wanRetentionBaseline.value.probe_retention_days ||
  wanConfig.value.speedtest_retention_days !== wanRetentionBaseline.value.speedtest_retention_days
)

const discardRetention = () => {
  discardSection('retention')
  wanConfig.value.probe_retention_days = wanRetentionBaseline.value.probe_retention_days
  wanConfig.value.speedtest_retention_days = wanRetentionBaseline.value.speedtest_retention_days
}

const saveRetentionAll = async () => {
  if (isDirty('retention')) {
    await saveCoreSection('retention', 'Retention settings')
  }
  if (wanRetentionDirty.value) {
    await saveWanConfig()
  }
}

const wanSaving = ref('idle')
const wanProbing = ref(false)
const wanTestingSpeed = ref(false)

const probeWanNow = async () => {
  wanProbing.value = true
  try {
    await api.post('/wan/probe')
    notifySuccess('WAN probe completed')
  } catch (e) {
    notifyError('WAN probe failed')
  } finally {
    wanProbing.value = false
  }
}

const runWanSpeedtestNow = async () => {
  wanTestingSpeed.value = true
  try {
    const res = await api.post('/wan/speedtest')
    const d = res.data
    notifySuccess(d ? `Speedtest: ${d.down_mbps} ↓ / ${d.up_mbps} ↑ Mbps` : 'Speedtest completed')
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Speedtest failed')
  } finally {
    wanTestingSpeed.value = false
  }
}

const fetchWanConfig = async () => {
  try {
    const res = await api.get('/wan/config')
    if (res.data) {
      wanConfig.value = { ...wanConfig.value, ...res.data }
      wanRetentionBaseline.value = {
        probe_retention_days: wanConfig.value.probe_retention_days,
        speedtest_retention_days: wanConfig.value.speedtest_retention_days,
      }
    }
  } catch (e) {
    console.error('Failed to fetch WAN config:', e)
  }
}

const saveWanConfig = async () => {
  wanSaving.value = 'saving'
  try {
    const res = await api.put('/wan/config', wanConfig.value)
    if (res.data) {
      wanConfig.value = { ...wanConfig.value, ...res.data }
      wanRetentionBaseline.value = {
        probe_retention_days: wanConfig.value.probe_retention_days,
        speedtest_retention_days: wanConfig.value.speedtest_retention_days,
      }
    }
    wanSaving.value = 'saved'
    notifySuccess('WAN settings saved')
    setTimeout(() => { if (wanSaving.value === 'saved') wanSaving.value = 'idle' }, 2000)
  } catch (e) {
    wanSaving.value = 'idle'
    notifyError('Failed to save WAN settings')
  }
}

const statusPagePublic = ref(false)
const statusPageSaving = ref(false)

const fetchStatusPageConfig = async () => {
  try {
    const res = await api.get('/status-page/config')
    statusPagePublic.value = Boolean(res.data?.public)
  } catch (e) {
    console.error('Failed to fetch status page config:', e)
  }
}

const saveStatusPageConfig = async (val) => {
  statusPageSaving.value = true
  try {
    const res = await api.put('/status-page/config', { public: Boolean(val) })
    statusPagePublic.value = Boolean(res.data?.public)
    notifySuccess(statusPagePublic.value ? 'Public status page enabled' : 'Public status page disabled')
  } catch (e) {
    statusPagePublic.value = !val
    notifyError('Failed to update status page setting')
  } finally {
    statusPageSaving.value = false
  }
}

onMounted(async () => {
  window.addEventListener('beforeunload', handleBeforeUnload)
  await Promise.all([
    fetchSettings(),
    fetchWanConfig(),
    fetchStatusPageConfig(),
    fetchStorageStats(),
    fetchGist(),
    fetchMqttStatus(),
    checkActiveMaintenance()
  ])

  // Start polling MQTT status every 10 seconds (paused during DB maintenance)
  mqttPollTimer = setInterval(() => {
    if (!pruningData.value && !compactingDb.value) fetchMqttStatus()
  }, 10000)
})

onUnmounted(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload)
  if (mqttPollTimer) clearInterval(mqttPollTimer)
  stopPrunePolling()
  stopCompactPolling()
})
</script>

<style scoped>
@keyframes progress-indeterminate {
  0% {
    transform: translateX(-150%);
  }

  50% {
    transform: translateX(0);
  }

  100% {
    transform: translateX(150%);
  }
}

.animate-progress-indeterminate {
  animation: progress-indeterminate 2.5s infinite ease-in-out;
}

.premium-switch {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  cursor: pointer;
  padding: 0.25rem 0.5rem;
  border-radius: 0.5rem;
  transition: background-color 0.2s;
}

.premium-switch:hover {
  background-color: rgba(248, 250, 252, 0.5);
}

.dark .premium-switch:hover {
  background-color: rgba(15, 23, 42, 0.3);
}

.premium-switch-label {
  font-size: 10px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #94a3b8; /* slate-400 */
  transition: color 0.2s;
}

.premium-switch:hover .premium-switch-label {
  color: #475569; /* slate-600 */
}

.dark .premium-switch:hover .premium-switch-label {
  color: #cbd5e1; /* slate-300 */
}

.premium-switch-slider {
  width: 2.25rem; /* 36px */
  height: 1.25rem; /* 20px */
  background-color: #e2e8f0; /* slate-200 */
  border-radius: 9999px;
  position: relative;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.dark .premium-switch-slider {
  background-color: #334155; /* slate-700 */
}

.premium-switch-slider::after {
  content: '';
  position: absolute;
  top: 2px;
  left: 2px;
  width: 1rem; /* 16px */
  height: 1rem; /* 16px */
  background-color: white;
  border-radius: 9999px;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.1);
}

input:checked + .premium-switch-slider::after {
  transform: translateX(1rem);
}

/* Custom Thin Scrollbar */
.custom-scrollbar::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}

.custom-scrollbar::-webkit-scrollbar-track {
  background: transparent;
}

.custom-scrollbar::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 9999px;
}

.dark .custom-scrollbar::-webkit-scrollbar-thumb {
  background: #475569;
}

.custom-scrollbar::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

.dark .custom-scrollbar::-webkit-scrollbar-thumb:hover {
  background: #334155;
}
</style>
