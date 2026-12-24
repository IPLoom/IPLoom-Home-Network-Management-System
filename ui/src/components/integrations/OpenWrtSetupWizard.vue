<template>
  <Dialog
    v-model:visible="open"
    modal
    :draggable="false"
    :dismissableMask="!running"
    :closable="!running"
    :pt="{
      root: 'w-full max-w-2xl max-h-[90vh] rounded-xl bg-white dark:bg-slate-900 p-0 text-left shadow-2xl border border-slate-200 dark:border-slate-800 flex flex-col overflow-hidden',
      header: 'hidden',
      content: 'p-0 flex flex-col min-h-0 overflow-hidden'
    }"
  >
    <!-- Header -->
    <div class="px-5 py-4 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-3 shrink-0">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="p-2 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 shrink-0">
          <Wand2 class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white leading-tight">OpenWrt Setup Wizard (SSH)</h3>
          <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 truncate">
            Safe, idempotent setup with dry-run inspection before any changes are made
          </p>
        </div>
      </div>
      <button type="button" :disabled="running" aria-label="Close setup wizard" @click="open = false"
        class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors">
        <X class="w-4 h-4" />
      </button>
    </div>

    <!-- Step Indicator -->
    <div class="px-5 py-2.5 bg-slate-50/80 dark:bg-slate-900/60 border-b border-slate-200/70 dark:border-slate-800 flex items-center gap-3 text-[11px] font-semibold shrink-0">
      <span v-for="(s, idx) in stepLabels" :key="s" class="flex items-center gap-2">
        <span class="w-5 h-5 rounded-full flex items-center justify-center text-[10px] tabular-nums"
          :class="step > idx + 1
            ? 'bg-emerald-500 text-white'
            : step === idx + 1
              ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900'
              : 'bg-slate-200 text-slate-500 dark:bg-slate-800 dark:text-slate-400'">
          <Check v-if="step > idx + 1" class="w-3 h-3" />
          <template v-else>{{ idx + 1 }}</template>
        </span>
        <span :class="step === idx + 1 ? 'text-slate-900 dark:text-white' : 'text-slate-400'">{{ s }}</span>
        <ChevronRight v-if="idx < stepLabels.length - 1" class="w-3.5 h-3.5 text-slate-300 dark:text-slate-600" />
      </span>
    </div>

    <!-- Body -->
    <div class="flex-1 min-h-0 overflow-y-auto p-5 space-y-4">
      <!-- Error Banner -->
      <div v-if="errorMsg" role="alert"
        class="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/60 text-red-700 dark:text-red-300 text-xs flex items-start gap-2">
        <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
        <div class="min-w-0 break-words">{{ errorMsg }}</div>
      </div>

      <!-- Inline TOFU Host Key Prompt -->
      <div v-if="hostKeyPrompt"
        class="p-4 rounded-lg border space-y-3"
        :class="hostKeyPrompt.status === 'mismatch'
          ? 'bg-red-50 dark:bg-red-950/30 border-red-400/60'
          : 'bg-amber-50 dark:bg-amber-950/20 border-amber-400/60'">
        <div class="flex items-start gap-2.5">
          <ShieldAlert class="w-4 h-4 shrink-0 mt-0.5"
            :class="hostKeyPrompt.status === 'mismatch' ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400'" />
          <div class="space-y-1 min-w-0">
            <h4 class="text-xs font-bold"
              :class="hostKeyPrompt.status === 'mismatch' ? 'text-red-700 dark:text-red-300' : 'text-amber-700 dark:text-amber-300'">
              {{ hostKeyPrompt.status === 'mismatch' ? 'WARNING: Router SSH Host Key Changed!' : 'Verify Router SSH Host Key' }}
            </h4>
            <p class="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
              <template v-if="hostKeyPrompt.status === 'mismatch'">
                The host key for <span class="font-mono font-semibold">{{ hostKeyPrompt.host }}</span> changed. Confirm this is expected (e.g. router reflash) before continuing.
              </template>
              <template v-else>
                First SSH connection to <span class="font-mono font-semibold">{{ hostKeyPrompt.host }}</span>. Confirm the fingerprint to trust it:
              </template>
            </p>
          </div>
        </div>
        <div class="p-2.5 rounded bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 font-mono text-[11px] break-all space-y-1">
          <div class="text-slate-500">Type: <span class="text-slate-900 dark:text-slate-100">{{ hostKeyPrompt.key_type }}</span></div>
          <div class="text-slate-500">Fingerprint: <span class="text-slate-900 dark:text-white font-semibold">{{ hostKeyPrompt.fingerprint }}</span></div>
          <div v-if="hostKeyPrompt.expected_fingerprint" class="text-red-600 dark:text-red-400">
            Previous: {{ hostKeyPrompt.expected_fingerprint }}
          </div>
        </div>
        <div class="flex justify-end gap-2">
          <button type="button" @click="hostKeyPrompt = null" class="pagination-btn">Cancel</button>
          <button type="button" @click="acceptHostKeyAndRetry"
            class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors"
            :class="hostKeyPrompt.status === 'mismatch' ? 'bg-red-600 hover:bg-red-700 text-white' : 'btn-primary'">
            Trust &amp; Continue
          </button>
        </div>
      </div>

      <!-- STEP 1: Connect -->
      <div v-if="step === 1" class="space-y-4">
        <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50 border border-slate-200/80 dark:border-slate-700/60 text-[11px] text-slate-600 dark:text-slate-300 space-y-1">
          <div class="font-semibold text-slate-900 dark:text-white">What this wizard sets up safely:</div>
          <ul class="list-disc pl-4 space-y-0.5">
            <li>Installs missing packages: <code class="font-mono">nlbwmon</code>, <code class="font-mono">rpcd-mod-file</code>, and <code class="font-mono">conntrack</code> (never runs upgrade).</li>
            <li>Enables <code class="font-mono">nlbwmon</code> and <code class="font-mono">net.netfilter.nf_conntrack_acct=1</code> (via <code class="font-mono">/etc/sysctl.d/99-iploom.conf</code>).</li>
            <li>Creates a validated drop-in ACL file <code class="font-mono">/usr/share/rpcd/acl.d/iploom.json</code> (never edits <code class="font-mono">luci-base.json</code>).</li>
          </ul>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div class="sm:col-span-2">
            <label for="ow-wiz-host" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Router Host / IP</label>
            <input id="ow-wiz-host" v-model="form.host" type="text" placeholder="192.168.1.1" class="box-input h-9 font-mono text-xs" />
          </div>
          <div>
            <label for="ow-wiz-port" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">SSH Port</label>
            <input id="ow-wiz-port" v-model.number="form.port" type="number" min="1" max="65535" class="box-input h-9 font-mono text-xs tabular-nums" />
          </div>
        </div>

        <div class="space-y-1.5">
          <span class="block text-xs font-medium text-slate-600 dark:text-slate-400">SSH Authentication</span>
          <div class="seg-tabs w-full !grid grid-cols-3">
            <button type="button" @click="form.authMode = 'password'" class="seg-tab justify-center text-xs"
              :class="form.authMode === 'password' ? 'seg-tab-active' : ''">Password</button>
            <button type="button" @click="form.authMode = 'key'" class="seg-tab justify-center text-xs"
              :class="form.authMode === 'key' ? 'seg-tab-active' : ''">Saved Key</button>
            <button type="button" @click="form.authMode = 'profile'" class="seg-tab justify-center text-xs"
              :class="form.authMode === 'profile' ? 'seg-tab-active' : ''">Saved Profile</button>
          </div>
        </div>

        <div v-if="form.authMode === 'password'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label for="ow-wiz-user" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username</label>
            <input id="ow-wiz-user" v-model="form.username" type="text" placeholder="root" autocomplete="off" class="box-input h-9 font-mono text-xs" />
          </div>
          <div>
            <label for="ow-wiz-pw" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password (optional, not stored)</label>
            <div class="relative">
              <input id="ow-wiz-pw" v-model="form.password" :type="showPw ? 'text' : 'password'" placeholder="Leave blank if no password" autocomplete="off"
                class="box-input h-9 !pr-9 font-mono text-xs" />
              <button type="button" @click="showPw = !showPw" :aria-label="showPw ? 'Hide password' : 'Show password'"
                class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                <EyeOff v-if="showPw" class="w-3.5 h-3.5" />
                <Eye v-else class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <div v-else-if="form.authMode === 'key'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label for="ow-wiz-kuser" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username</label>
            <input id="ow-wiz-kuser" v-model="form.username" type="text" placeholder="root" class="box-input h-9 font-mono text-xs" />
          </div>
          <div>
            <label for="ow-wiz-key" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Saved SSH Key</label>
            <select id="ow-wiz-key" v-model="form.key_id" class="box-input h-9 text-xs">
              <option value="" disabled>Select a saved key…</option>
              <option v-for="k in sshKeys" :key="k.id" :value="k.id">{{ k.name }} ({{ k.key_type }})</option>
            </select>
            <p v-if="!sshKeys.length" class="text-[11px] text-slate-400 mt-1">No SSH keys saved yet (add one in the SSH tab).</p>
          </div>
        </div>

        <div v-else>
          <label for="ow-wiz-prof" class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Saved SSH Profile</label>
          <select id="ow-wiz-prof" v-model="form.profile_id" @change="onSelectProfile" class="box-input h-9 text-xs">
            <option value="" disabled>Select a saved profile…</option>
            <option v-for="p in sshProfiles" :key="p.id" :value="p.id">{{ p.username }}@{{ p.ip }}:{{ p.port }} ({{ p.auth_type }})</option>
          </select>
          <p v-if="!sshProfiles.length" class="text-[11px] text-slate-400 mt-1">No saved SSH profiles yet.</p>
        </div>

        <label class="flex items-center justify-between gap-3 p-3 rounded-lg border border-slate-200/80 dark:border-slate-700/70 cursor-pointer">
          <div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white">Also install <code class="font-mono">luci-app-nlbwmon</code></div>
            <div class="text-[11px] text-slate-500">Optional web page in OpenWrt LuCI for viewing bandwidth directly on the router</div>
          </div>
          <ToggleSwitch v-model="form.include_luci_app" />
        </label>
      </div>

      <!-- STEP 2: Review Dry-Run Plan -->
      <div v-else-if="step === 2 && result" class="space-y-4">
        <!-- Router Info Strip -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] uppercase font-bold text-slate-400">OpenWrt</div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white truncate">{{ result.router?.release || 'Unknown' }}</div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] uppercase font-bold text-slate-400">Model</div>
            <div class="text-xs font-semibold text-slate-900 dark:text-white truncate">{{ result.router?.model || result.router?.hostname || '—' }}</div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] uppercase font-bold text-slate-400">Pkg Manager</div>
            <div class="text-xs font-mono font-semibold text-slate-900 dark:text-white">{{ result.router?.pkg_manager || 'unknown' }}</div>
          </div>
          <div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700/60">
            <div class="text-[10px] uppercase font-bold text-slate-400">Free Flash</div>
            <div class="text-xs font-mono font-semibold"
              :class="(result.router?.free_kb ?? 99999) < 2048 ? 'text-amber-600 dark:text-amber-400' : 'text-slate-900 dark:text-white'">
              {{ result.router?.free_kb != null ? `${(result.router.free_kb / 1024).toFixed(1)} MB` : '—' }}
            </div>
          </div>
        </div>

        <!-- Ready / Changes Summary Banner -->
        <div v-if="result.changes_needed === 0"
          class="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800/50 text-emerald-700 dark:text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 class="w-4 h-4 shrink-0" />
          <span class="font-medium">All checks passed — your router is already configured for IPLoom. Nothing to change.</span>
        </div>
        <div v-else
          class="p-3 rounded-lg bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/50 text-amber-800 dark:text-amber-300 text-xs flex items-center gap-2">
          <Info class="w-4 h-4 shrink-0" />
          <span>Dry-run complete (no changes made). <strong>{{ result.changes_needed }}</strong> command{{ result.changes_needed === 1 ? '' : 's' }} planned to finish setup.</span>
        </div>

        <!-- Checks Checklist -->
        <div class="border border-slate-200 dark:border-slate-700/80 rounded-lg divide-y divide-slate-100 dark:divide-slate-800 overflow-hidden">
          <div v-for="chk in result.checks" :key="chk.id" class="px-3.5 py-2.5 flex items-start gap-2.5 bg-white dark:bg-slate-900">
            <CheckCircle2 v-if="chk.status === 'ok'" class="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
            <Clock v-else-if="chk.status === 'pending'" class="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
            <AlertTriangle v-else-if="chk.status === 'warning'" class="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
            <XCircle v-else class="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
            <div class="flex-1 min-w-0">
              <div class="flex items-center justify-between gap-2">
                <span class="text-xs font-semibold text-slate-900 dark:text-white">{{ chk.title }}</span>
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider shrink-0"
                  :class="{
                    'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400': chk.status === 'ok',
                    'bg-amber-500/10 text-amber-600 dark:text-amber-400': chk.status === 'pending' || chk.status === 'warning',
                    'bg-red-500/10 text-red-600 dark:text-red-400': chk.status === 'error'
                  }">
                  {{ chk.status === 'ok' ? 'OK' : chk.status === 'pending' ? 'Will Apply' : chk.status }}
                </span>
              </div>
              <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 break-words">{{ chk.detail }}</p>
            </div>
          </div>
        </div>

        <!-- Preview Commands -->
        <div v-if="result.commands_preview?.length" class="border border-slate-200 dark:border-slate-700/80 rounded-lg overflow-hidden">
          <button type="button" @click="showPreview = !showPreview"
            class="w-full px-3.5 py-2 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
            <span>Preview exact commands ({{ result.commands_preview.length }})</span>
            <ChevronDown class="w-3.5 h-3.5 transition-transform" :class="{ 'rotate-180': showPreview }" />
          </button>
          <pre v-if="showPreview"
            class="p-3 bg-slate-950 text-slate-200 text-[11px] font-mono overflow-x-auto leading-relaxed">{{ result.commands_preview.join('\n') }}</pre>
        </div>
      </div>

      <!-- STEP 3: Execution Result & Verify -->
      <div v-else-if="step === 3 && result" class="space-y-4">
        <div class="p-3.5 rounded-lg border text-xs flex items-start gap-2.5"
          :class="result.status === 'ok'
            ? 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800/60 text-emerald-800 dark:text-emerald-300'
            : result.status === 'partial'
              ? 'bg-amber-50 dark:bg-amber-900/20 border-amber-200 dark:border-amber-800/60 text-amber-800 dark:text-amber-300'
              : 'bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800/60 text-red-700 dark:text-red-300'">
          <CheckCircle2 v-if="result.status === 'ok'" class="w-4 h-4 shrink-0 mt-0.5" />
          <AlertTriangle v-else class="w-4 h-4 shrink-0 mt-0.5" />
          <div>
            <div class="font-semibold">
              {{ result.status === 'ok'
                ? 'OpenWrt router setup complete!'
                : result.status === 'partial'
                  ? 'Setup partially applied — review remaining checks below'
                  : 'Setup encountered an error' }}
            </div>
            <p class="mt-0.5 opacity-90">
              <template v-if="verifyStatus === 'checking'">Verifying RPC connection from IPLoom…</template>
              <template v-else-if="verifyStatus === 'ok'">IPLoom RPC connection verified successfully.</template>
              <template v-else-if="verifyStatus === 'failed'">{{ verifyMessage }}</template>
              <template v-else>Save your OpenWrt URL and RPC credentials in Settings and click Test to verify.</template>
            </p>
          </div>
        </div>

        <!-- Execution Logs -->
        <div v-if="result.logs?.length" class="space-y-2">
          <div class="text-xs font-semibold text-slate-700 dark:text-slate-200">Command Execution Log</div>
          <div v-for="log in result.logs" :key="log.id"
            class="border border-slate-200 dark:border-slate-700/80 rounded-lg overflow-hidden">
            <div class="px-3 py-2 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between gap-2 text-xs">
              <span class="flex items-center gap-2 font-medium text-slate-800 dark:text-slate-100">
                <CheckCircle2 v-if="log.ok" class="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                <XCircle v-else class="w-3.5 h-3.5 text-red-500 shrink-0" />
                {{ log.title }}
              </span>
              <span class="font-mono text-[10px] px-1.5 py-0.5 rounded"
                :class="log.ok ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/10 text-red-600 dark:text-red-400'">
                exit {{ log.exit_code }}
              </span>
            </div>
            <pre v-if="log.output" class="p-2.5 bg-slate-950 text-slate-300 text-[10px] font-mono max-h-36 overflow-auto whitespace-pre-wrap">{{ log.output }}</pre>
          </div>
        </div>

        <!-- Post-Apply Checklist -->
        <div v-if="result.checks?.length" class="border border-slate-200 dark:border-slate-700/80 rounded-lg divide-y divide-slate-100 dark:divide-slate-800 overflow-hidden">
          <div v-for="chk in result.checks" :key="chk.id" class="px-3.5 py-2 flex items-center justify-between gap-2 text-xs bg-white dark:bg-slate-900">
            <span class="flex items-center gap-2 text-slate-700 dark:text-slate-200">
              <CheckCircle2 v-if="chk.status === 'ok'" class="w-3.5 h-3.5 text-emerald-500 shrink-0" />
              <AlertTriangle v-else class="w-3.5 h-3.5 text-amber-500 shrink-0" />
              {{ chk.title }}
            </span>
            <span class="text-[11px] text-slate-500 truncate max-w-[55%]">{{ chk.detail }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Footer Actions -->
    <div class="px-5 py-3.5 border-t border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 flex items-center justify-between gap-2 shrink-0">
      <div>
        <button v-if="step === 2" type="button" :disabled="running" @click="step = 1" class="pagination-btn">
          Back
        </button>
        <button v-else-if="step === 3" type="button" :disabled="running" @click="runProvision('dry_run')" class="pagination-btn">
          Re-check Router
        </button>
      </div>
      <div class="flex items-center gap-2">
        <button type="button" :disabled="running" @click="open = false" class="pagination-btn">
          {{ step === 3 ? 'Done' : 'Cancel' }}
        </button>
        <button v-if="step === 1" type="button" :disabled="running || !canConnect" @click="runProvision('dry_run')"
          class="btn-primary h-8 !px-3.5 !text-xs">
          <Loader2 v-if="running" class="w-3.5 h-3.5 animate-spin" />
          <span>{{ running ? 'Inspecting…' : 'Run Dry-Run Check' }}</span>
        </button>
        <template v-else-if="step === 2">
          <button type="button" :disabled="running" @click="runProvision('dry_run')" class="pagination-btn h-8 flex items-center gap-1.5">
            <RefreshCw class="w-3 h-3" :class="{ 'animate-spin': running && lastMode === 'dry_run' }" />
            Re-run
          </button>
          <button v-if="result?.changes_needed > 0" type="button" :disabled="running || hasBlockingError"
            @click="runProvision('apply')" class="btn-primary h-8 !px-3.5 !text-xs">
            <Loader2 v-if="running && lastMode === 'apply'" class="w-3.5 h-3.5 animate-spin" />
            <span>{{ running && lastMode === 'apply' ? 'Applying…' : `Apply Changes (${result.changes_needed})` }}</span>
          </button>
        </template>
      </div>
    </div>
  </Dialog>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import Dialog from 'primevue/dialog'
import ToggleSwitch from 'primevue/toggleswitch'
import {
  Wand2, X, Check, ChevronRight, ChevronDown, AlertTriangle, ShieldAlert,
  Loader2, CheckCircle2, XCircle, Clock, Info, RefreshCw, Eye, EyeOff
} from 'lucide-vue-next'
import api from '@/utils/api'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  routerUrl: { type: String, default: '' },
  rpcUsername: { type: String, default: 'root' },
  rpcPassword: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'verified'])

const open = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const stepLabels = ['Connect', 'Review Plan', 'Apply & Verify']
const step = ref(1)
const running = ref(false)
const lastMode = ref('dry_run')
const showPw = ref(false)
const showPreview = ref(true)
const errorMsg = ref('')
const hostKeyPrompt = ref(null)
const pendingMode = ref('dry_run')
const trustFingerprint = ref('')
const result = ref(null)
const verifyStatus = ref('idle') // idle | checking | ok | failed
const verifyMessage = ref('')

const sshKeys = ref([])
const sshProfiles = ref([])

const form = reactive({
  host: '',
  port: 22,
  authMode: 'password',
  username: 'root',
  password: '',
  key_id: '',
  profile_id: '',
  include_luci_app: false,
})

const extractHost = (url) => {
  if (!url) return ''
  try {
    return new URL(url.includes('://') ? url : `http://${url}`).hostname
  } catch {
    return url.replace(/^https?:\/\//, '').split(/[/:]/)[0]
  }
}

const loadSshAssets = async () => {
  try {
    const [kRes, pRes] = await Promise.all([api.get('/ssh/keys'), api.get('/ssh/profiles')])
    sshKeys.value = Array.isArray(kRes.data) ? kRes.data : []
    sshProfiles.value = Array.isArray(pRes.data) ? pRes.data : []
  } catch {
    // Non-fatal: user can still enter password manually
  }
}

const onSelectProfile = () => {
  const p = sshProfiles.value.find(x => x.id === form.profile_id)
  if (p) {
    form.host = p.ip
    form.port = p.port || 22
    form.username = p.username
  }
}

watch(open, (val) => {
  if (val) {
    step.value = 1
    errorMsg.value = ''
    hostKeyPrompt.value = null
    trustFingerprint.value = ''
    result.value = null
    verifyStatus.value = 'idle'
    verifyMessage.value = ''
    form.host = extractHost(props.routerUrl) || form.host || '192.168.1.1'
    form.username = props.rpcUsername || 'root'
    form.password = ''
    loadSshAssets()
  }
})

const canConnect = computed(() => {
  if (!form.host.trim()) return false
  if (form.authMode === 'password') return !!form.username.trim()
  if (form.authMode === 'key') return !!form.username.trim() && !!form.key_id
  return !!form.profile_id
})

const hasBlockingError = computed(() => {
  if (!result.value?.checks) return false
  return result.value.checks.some(c => c.status === 'error')
})

const acceptHostKeyAndRetry = () => {
  if (!hostKeyPrompt.value) return
  trustFingerprint.value = hostKeyPrompt.value.fingerprint
  hostKeyPrompt.value = null
  runProvision(pendingMode.value)
}

const verifyRpc = async () => {
  if (!props.routerUrl) return
  verifyStatus.value = 'checking'
  try {
    const res = await api.post('/integrations/openwrt/verify', {
      url: props.routerUrl,
      username: props.rpcUsername || form.username || 'root',
      password: props.rpcPassword || form.password || '*****',
    })
    if (res.data?.verified) {
      verifyStatus.value = 'ok'
      emit('verified', true)
    } else {
      verifyStatus.value = 'failed'
      verifyMessage.value = res.data?.message || 'RPC verification failed.'
    }
  } catch (e) {
    verifyStatus.value = 'failed'
    verifyMessage.value = e.response?.data?.detail || 'Could not verify OpenWrt RPC connection.'
  }
}

const runProvision = async (mode) => {
  errorMsg.value = ''
  hostKeyPrompt.value = null
  lastMode.value = mode
  pendingMode.value = mode
  running.value = true

  const payload = {
    host: form.host.trim(),
    port: Number(form.port) || 22,
    mode,
    include_luci_app: !!form.include_luci_app,
  }
  if (trustFingerprint.value) payload.trust_fingerprint = trustFingerprint.value

  if (form.authMode === 'password') {
    payload.username = form.username.trim()
    payload.password = form.password
  } else if (form.authMode === 'key') {
    payload.username = form.username.trim()
    payload.key_id = form.key_id
  } else {
    payload.profile_id = form.profile_id
  }

  try {
    const { data } = await api.post('/integrations/openwrt/provision', payload)
    if (data?.status === 'host_key_verify' && data.host_key) {
      hostKeyPrompt.value = data.host_key
      return
    }
    result.value = data
    if (mode === 'dry_run') {
      step.value = 2
    } else {
      step.value = 3
      if (data.status === 'ok') {
        await verifyRpc()
      }
    }
  } catch (e) {
    errorMsg.value = e.response?.data?.detail || e.message || 'Provisioning request failed.'
  } finally {
    running.value = false
  }
}
</script>
