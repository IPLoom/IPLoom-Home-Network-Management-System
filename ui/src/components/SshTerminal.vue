<template>
  <div class="flex flex-col h-full min-h-0 bg-slate-50/50 dark:bg-slate-900/40">
    <!-- Session Toolbar (visible once connected/active) -->
    <div v-if="terminalActive"
      class="flex items-center justify-between gap-2 px-3 py-1.5 bg-white dark:bg-slate-800 border-b border-slate-200/80 dark:border-slate-700/80 shrink-0">
      <div class="flex items-center gap-2 min-w-0">
        <span v-if="connecting"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber-500/10 text-amber-600 dark:text-amber-400 text-[11px] font-semibold">
          <Loader2 class="w-3 h-3 animate-spin" /> Connecting
        </span>
        <span v-else-if="connected"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-[11px] font-semibold">
          <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span> Connected
        </span>
        <span v-else
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-red-500/10 text-red-600 dark:text-red-400 text-[11px] font-semibold">
          <span class="w-1.5 h-1.5 rounded-full bg-red-500"></span> Disconnected
        </span>
        <span class="text-xs font-mono text-slate-500 dark:text-slate-400 truncate">
          {{ form.username }}@{{ host.ip }}:{{ host.port }}
        </span>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <!-- WinSCP-Style Layout Preset Switcher -->
        <div v-if="sessionId" class="inline-flex items-center gap-0.5 p-0.5 rounded-lg bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700"
          role="group" aria-label="Workspace layout">
          <button v-for="p in layoutPresets" :key="p.id" type="button"
            @click="setLayout(p.id)"
            :aria-label="p.label" v-tooltip="p.label"
            class="p-1 rounded transition-colors"
            :class="layout === p.id
              ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 shadow-sm'
              : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'">
            <component :is="p.icon" class="w-3.5 h-3.5" />
          </button>
        </div>

        <div class="flex items-center gap-1">
          <button v-if="!connected && !connecting" type="button" @click="resetToForm" aria-label="Reconnect"
            v-tooltip="'Reconnect'" class="btn-action !p-1.5">
            <RefreshCw class="w-3.5 h-3.5" />
          </button>
          <button v-else type="button" @click="disconnect" aria-label="Disconnect" v-tooltip="'Disconnect'"
            class="p-1.5 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 hover:bg-red-100 dark:hover:bg-red-900/40 transition-colors">
            <Power class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>

    <!-- Connect Form -->
    <div v-if="!terminalActive" class="flex-1 flex items-center justify-center p-6 overflow-y-auto">
      <form @submit.prevent="connect"
        class="w-full max-w-sm card-base !p-5 space-y-4">
        <div class="flex items-center gap-3 pb-3 border-b border-slate-100 dark:border-slate-700/80">
          <div class="w-9 h-9 rounded-lg bg-slate-100 dark:bg-slate-700/80 flex items-center justify-center text-slate-700 dark:text-slate-200 shrink-0">
            <TerminalIcon class="w-4 h-4" />
          </div>
          <div class="min-w-0">
            <h3 class="text-sm font-semibold text-slate-900 dark:text-white truncate">{{ host.name }}</h3>
            <p class="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">{{ host.ip }}:{{ host.port }}</p>
          </div>
        </div>

        <div class="space-y-1.5">
          <label :for="`u-${uid}`" class="label-caps">Username</label>
          <input :id="`u-${uid}`" v-model="form.username" type="text" autocomplete="off" placeholder="e.g. root or pi"
            class="box-input h-9 font-mono" />
        </div>

        <div class="space-y-1.5">
          <span class="label-caps">Authentication</span>
          <div class="seg-tabs w-full !grid grid-cols-2">
            <button type="button" v-for="m in ['password', 'key']" :key="m" @click="form.auth = m"
              class="seg-tab justify-center" :class="form.auth === m ? 'seg-tab-active' : ''">
              {{ m === 'key' ? 'SSH Key' : 'Password' }}
            </button>
          </div>
        </div>

        <div v-if="form.auth === 'password'" class="space-y-1.5">
          <label :for="`p-${uid}`" class="label-caps">Password</label>
          <div class="relative">
            <input :id="`p-${uid}`" v-model="form.password" :type="showPw ? 'text' : 'password'" autocomplete="off"
              :placeholder="usingSavedPassword ? 'Using saved password' : '••••••••'"
              class="box-input h-9 !pr-9 font-mono" />
            <button type="button" @click="showPw = !showPw" :aria-label="showPw ? 'Hide password' : 'Show password'"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 transition-colors">
              <component :is="showPw ? EyeOff : Eye" class="w-4 h-4" />
            </button>
          </div>
        </div>

        <div v-else class="space-y-1.5">
          <div class="flex items-center justify-between">
            <label class="label-caps">SSH Key</label>
            <button type="button" @click="$emit('manage-keys')"
              class="text-[11px] font-medium text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white underline">
              Manage keys
            </button>
          </div>
          <Select
            v-model="form.key_id"
            :options="keyOptions"
            optionLabel="label"
            optionValue="value"
            placeholder="Select a saved key…"
            class="w-full text-xs"
            :pt="{
              root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300' }
            }"
          />
          <p v-if="!keys.length" class="text-[11px] text-slate-500 dark:text-slate-400">
            No keys saved yet. Click "Manage keys" to add one.
          </p>
        </div>

        <label class="flex items-center justify-between gap-3 pt-1 cursor-pointer">
          <span class="text-xs font-medium text-slate-600 dark:text-slate-300">Save credentials (encrypted)</span>
          <ToggleSwitch v-model="form.save" />
        </label>

        <div v-if="error" role="alert"
          class="p-2.5 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 text-xs font-medium">
          {{ error }}
        </div>

        <button type="submit" :disabled="connecting" class="btn-primary w-full h-9 !text-xs">
          <Loader2 v-if="connecting" class="w-3.5 h-3.5 animate-spin" />
          Connect Session
        </button>
      </form>
    </div>

    <!-- Active Workspace: Terminal + Rearrangeable & Resizable SFTP Panes -->
    <div v-show="terminalActive" ref="workspaceEl" class="flex-1 min-h-0 flex relative"
      :class="[effectiveLayout === 'bottom' ? 'flex-col' : 'flex-row', draggingSplit ? 'select-none' : '']">

      <!-- Terminal Pane -->
      <div v-show="effectiveLayout !== 'files'"
        class="min-w-0 min-h-0 flex flex-col bg-white dark:bg-slate-950 relative"
        :class="effectiveLayout === 'bottom' ? 'order-3' : 'order-1'"
        :style="terminalPaneStyle"
        @contextmenu.prevent="openCtxMenu">
        <!-- Terminal Pane Header Bar (matches Target/Local headers) -->
        <div class="px-2.5 py-1.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/90 flex items-center justify-between gap-2 shrink-0">
          <div class="flex items-center gap-2 min-w-0">
            <span class="px-1.5 py-0.5 rounded bg-slate-200/80 dark:bg-slate-800 text-slate-700 dark:text-slate-200 text-[10px] font-bold uppercase tracking-wider">
              Terminal
            </span>
            <span v-if="connected && elapsedLabel" class="text-[10px] font-mono text-emerald-600 dark:text-emerald-400 tabular-nums" :title="connectedAtTitle">
              ● {{ elapsedLabel }}
            </span>
            <button
              v-else-if="terminalActive && !connected && !connecting && form.username"
              type="button"
              @click="connect"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 hover:bg-amber-500/25 text-amber-700 dark:text-amber-400 border border-amber-500/30 transition-colors"
            >
              <RefreshCw class="w-3 h-3" />
              Reconnect
            </button>
          </div>
          <div class="flex items-center gap-0.5">
            <button type="button" @click="adjustFont(-1)" aria-label="Decrease terminal font size" v-tooltip="'Zoom out'"
              class="term-op-btn px-1.5 text-[10px] font-mono font-bold">A-</button>
            <button type="button" @click="adjustFont(1)" aria-label="Increase terminal font size" v-tooltip="'Zoom in'"
              class="term-op-btn px-1.5 text-[10px] font-mono font-bold">A+</button>
            <button type="button" @click="copyText" aria-label="Copy screen text" v-tooltip="'Copy screen text'"
              class="term-op-btn">
              <component :is="copied ? Check : Copy" class="w-3.5 h-3.5" :class="{ 'text-emerald-600 dark:text-emerald-400': copied }" />
            </button>
            <button type="button" @click="clearTerm" aria-label="Clear terminal" v-tooltip="'Clear terminal'"
              class="term-op-btn">
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div class="flex-1 min-h-0 p-3 relative">
          <div ref="termEl" class="h-full w-full custom-terminal"></div>
          <div v-if="clipboardNotice" role="status" aria-live="polite"
            class="absolute bottom-4 left-1/2 -translate-x-1/2 z-20 px-3 py-1.5 rounded-lg bg-slate-900/90 text-white dark:bg-white/95 dark:text-slate-900 text-xs font-medium shadow-lg pointer-events-none whitespace-nowrap">
            {{ clipboardNotice }}
          </div>
        </div>

        <!-- Terminal Right-Click Context Menu (with Quick Commands fan-out) -->
        <SshTerminalContextMenu
          ref="ctxMenuRef"
          :connected="connected"
          @copy="copySelection"
          @paste="pasteClipboard"
          @clear="clearTerm"
          @insert="insertSnippet"
        />

        <!-- TOFU Host-Key Verification Overlay -->
        <div v-if="hostKeyPrompt" class="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-6">
          <div class="w-full max-w-md p-5 rounded-lg border bg-white dark:bg-slate-900 shadow-2xl space-y-3"
            :class="hostKeyPrompt.status === 'mismatch' ? 'border-red-500/60' : 'border-amber-500/50'">
            <h4 class="text-sm font-bold" :class="hostKeyPrompt.status === 'mismatch' ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400'">
              {{ hostKeyPrompt.status === 'mismatch' ? 'WARNING: Host Key Changed!' : 'Verify SSH Host Key' }}
            </h4>
            <p class="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
              <template v-if="hostKeyPrompt.status === 'mismatch'">
                The host key for <span class="font-mono font-semibold text-slate-900 dark:text-white">{{ hostKeyPrompt.host }}</span> has changed. This could indicate a reinstall or a MITM attack.
              </template>
              <template v-else>
                First connection to <span class="font-mono font-semibold text-slate-900 dark:text-white">{{ hostKeyPrompt.host }}</span>. Confirm the fingerprint before trusting:
              </template>
            </p>
            <div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 font-mono text-[11px] break-all space-y-1">
              <div class="text-slate-500">Type: <span class="text-slate-900 dark:text-slate-200">{{ hostKeyPrompt.key_type }}</span></div>
              <div class="text-slate-500">Fingerprint: <span class="text-slate-900 dark:text-white font-semibold">{{ hostKeyPrompt.fingerprint }}</span></div>
              <div v-if="hostKeyPrompt.expected_fingerprint" class="text-red-600 dark:text-red-400">Previous: {{ hostKeyPrompt.expected_fingerprint }}</div>
            </div>
            <div class="flex justify-end gap-2 pt-1">
              <button type="button" @click="respondHostKey(false)" class="pagination-btn">Reject</button>
              <button type="button" @click="respondHostKey(true)"
                class="px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors"
                :class="hostKeyPrompt.status === 'mismatch' ? 'bg-red-600 hover:bg-red-700 text-white' : 'btn-primary'">
                Trust &amp; Connect
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Main Splitter (Terminal <-> Files) -->
      <div v-if="sessionId && (effectiveLayout === 'side' || effectiveLayout === 'bottom')"
        role="separator"
        :aria-orientation="effectiveLayout === 'side' ? 'vertical' : 'horizontal'"
        title="Drag to resize (double-click to reset)"
        @pointerdown="startDrag('main', $event)"
        @dblclick="resetSplit('main')"
        class="order-2 shrink-0 bg-slate-200 dark:bg-slate-700 hover:bg-slate-400 dark:hover:bg-slate-500 transition-colors z-10"
        :class="effectiveLayout === 'side' ? 'w-1.5 cursor-col-resize' : 'h-1.5 cursor-row-resize'">
      </div>

      <!-- SFTP Dual Panes (Target + Local) -->
      <div v-if="sessionId && effectiveLayout !== 'terminal'"
        ref="filesEl"
        class="min-w-0 min-h-0 flex"
        :class="[effectiveLayout === 'side' ? 'order-3 flex-col' : 'order-1 flex-row']"
        :style="filesContainerStyle">
        <div class="min-w-0 min-h-0" :class="effectiveLayout === 'side' ? 'order-1' : 'order-3'" :style="remotePaneStyle">
          <SshRemotePane ref="remotePaneRef" :sessionId="sessionId" :hostKey="hostKey" :saveToLocal="saveToLocal" />
        </div>

        <!-- Files Splitter (Target <-> Local) -->
        <div
          role="separator"
          :aria-orientation="effectiveLayout === 'side' ? 'horizontal' : 'vertical'"
          title="Drag to resize (double-click to reset)"
          @pointerdown="startDrag('files', $event)"
          @dblclick="resetSplit('files')"
          class="order-2 shrink-0 bg-slate-200 dark:bg-slate-700 hover:bg-slate-400 dark:hover:bg-slate-500 transition-colors z-10"
          :class="effectiveLayout === 'side' ? 'h-1.5 cursor-row-resize' : 'w-1.5 cursor-col-resize'">
        </div>

        <div class="min-w-0 min-h-0 flex-1" :class="effectiveLayout === 'side' ? 'order-3' : 'order-1'">
          <SshLocalPane ref="localPaneRef" :hostKey="hostKey" :targetCwd="remotePaneRef?.cwd || '.'"
            @upload="onLocalUpload" @upload-batch="onLocalUploadBatch" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { copyToClipboard } from '@/utils/clipboard'
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import {
  Loader2, Copy, Check, Trash2, Power, RefreshCw, Eye, EyeOff,
  Terminal as TerminalIcon, Columns2, Rows2, FolderKanban
} from 'lucide-vue-next'
import api from '@/utils/api'
import { useTheme } from '@/composables/useTheme'
import SshRemotePane from '@/components/SshRemotePane.vue'
import SshLocalPane from '@/components/SshLocalPane.vue'
import SshTerminalContextMenu from '@/components/SshTerminalContextMenu.vue'

const props = defineProps({
  host: { type: Object, required: true }, // { ip, port, name, profile }
  keys: { type: Array, default: () => [] },
  active: { type: Boolean, default: false }
})
const emit = defineEmits(['status', 'manage-keys', 'saved'])

const layoutPresets = [
  { id: 'side', label: 'Side Split (Terminal left, Target/Local right)', icon: Columns2 },
  { id: 'bottom', label: 'WinSCP Split (Dual files top, Terminal bottom)', icon: Rows2 },
  { id: 'terminal', label: 'Terminal Only', icon: TerminalIcon },
  { id: 'files', label: 'Files Only (Dual Pane)', icon: FolderKanban }
]
const layout = ref(localStorage.getItem('sshLayoutPreset') || 'side')
const setLayout = async (id) => {
  layout.value = id
  localStorage.setItem('sshLayoutPreset', id)
  await nextTick()
  setTimeout(doFit, 50)
}

const uid = Math.random().toString(36).slice(2, 8)
const profile = props.host.profile
const form = reactive({
  username: profile?.username || '',
  auth: profile?.auth_type || 'password',
  password: '',
  key_id: profile?.key_id || '',
  save: !!profile
})
const keyOptions = computed(() =>
  props.keys.map(k => ({
    value: k.id,
    label: `${k.name} (${k.key_type}${k.has_certificate ? ' + cert' : ''})`
  }))
)
const usingSavedPassword = computed(() => profile?.auth_type === 'password' && !form.password)
const showPw = ref(false)
const connecting = ref(false)
const connected = ref(false)
const terminalActive = ref(false)
const sessionId = ref('')
const error = ref('')
const copied = ref(false)
const clipboardNotice = ref('')
let clipboardNoticeTimer = null
const showClipboardNotice = (msg) => {
  clipboardNotice.value = msg
  if (clipboardNoticeTimer) clearTimeout(clipboardNoticeTimer)
  clipboardNoticeTimer = setTimeout(() => { clipboardNotice.value = '' }, 2600)
}
const hostKeyPrompt = ref(null)
const termEl = ref(null)
const workspaceEl = ref(null)
const filesEl = ref(null)
const remotePaneRef = ref(null)
const localPaneRef = ref(null)

// Before session_ready, show full terminal so TOFU & connect output are clear
const effectiveLayout = computed(() => (sessionId.value ? layout.value : 'terminal'))

// Draggable splitter percentages (clamped 20..80, persisted in localStorage)
const mainSplit = ref(Number(localStorage.getItem('sshMainSplit')) || 52)
const filesSplit = ref(Number(localStorage.getItem('sshFilesSplit')) || 55)
const draggingSplit = ref(null)

const terminalPaneStyle = computed(() => {
  if (effectiveLayout.value === 'side') return { width: `${mainSplit.value}%` }
  if (effectiveLayout.value === 'bottom') return { height: `${100 - mainSplit.value}%` }
  return { flex: '1 1 0%' }
})

const filesContainerStyle = computed(() => {
  if (effectiveLayout.value === 'side') return { flex: '1 1 0%' }
  if (effectiveLayout.value === 'bottom') return { height: `${mainSplit.value}%` }
  return { flex: '1 1 0%' }
})

const remotePaneStyle = computed(() => {
  if (effectiveLayout.value === 'side') return { height: `${filesSplit.value}%` }
  return { width: `${100 - filesSplit.value}%` }
})

const resetSplit = (kind) => {
  if (kind === 'main') { mainSplit.value = 50; localStorage.setItem('sshMainSplit', '50') }
  else { filesSplit.value = 50; localStorage.setItem('sshFilesSplit', '50') }
}

const startDrag = (kind, ev) => {
  ev.preventDefault()
  draggingSplit.value = kind
  const onMove = (e) => {
    const el = kind === 'main' ? workspaceEl.value : filesEl.value
    if (!el) return
    const rect = el.getBoundingClientRect()
    const horizontal = (kind === 'main' && effectiveLayout.value === 'side') || (kind === 'files' && effectiveLayout.value !== 'side')
    const raw = horizontal
      ? ((e.clientX - rect.left) / rect.width) * 100
      : ((e.clientY - rect.top) / rect.height) * 100
    const clamped = Math.round(Math.max(20, Math.min(80, raw)))
    if (kind === 'main') {
      mainSplit.value = clamped
      localStorage.setItem('sshMainSplit', String(clamped))
    } else {
      filesSplit.value = clamped
      localStorage.setItem('sshFilesSplit', String(clamped))
    }
  }
  const onUp = () => {
    draggingSplit.value = null
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    doFit()
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

const hostKey = computed(() => `${props.host.ip}:${props.host.port}`)
const onLocalUpload = (file) => remotePaneRef.value?.uploadFile(file)
const onLocalUploadBatch = (payload) => remotePaneRef.value?.uploadBatch(payload)
const saveToLocal = (name, blob) => localPaneRef.value?.saveBlob?.(name, blob) ?? false

let term = null
let fit = null
let ws = null
let resizeObs = null
let lastSize = ''

const sendResize = () => {
  if (!term || !ws || ws.readyState !== WebSocket.OPEN || !connected.value) return
  const key = `${term.cols}x${term.rows}`
  if (key === lastSize) return
  lastSize = key
  ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
}

const setStatus = () => emit('status', connecting.value ? 'connecting' : connected.value ? 'online' : terminalActive.value ? 'offline' : 'idle')
watch([connecting, connected, terminalActive], setStatus)

const fontSize = ref(Number(localStorage.getItem('sshFontSize')) || 13)
const adjustFont = (delta) => {
  fontSize.value = Math.max(10, Math.min(20, fontSize.value + delta))
  localStorage.setItem('sshFontSize', String(fontSize.value))
  if (term) {
    term.options.fontSize = fontSize.value
    doFit()
  }
}

const { isDark } = useTheme()

const TERM_THEMES = {
  light: {
    background: '#ffffff',
    foreground: '#0f172a',
    cursor: '#0f172a',
    cursorAccent: '#ffffff',
    selectionBackground: 'rgba(15, 23, 42, 0.16)',
    black: '#0f172a',
    red: '#dc2626',
    green: '#15803d',
    yellow: '#a16207',
    blue: '#1d4ed8',
    magenta: '#7e22ce',
    cyan: '#0e7490',
    white: '#475569',
    brightBlack: '#64748b',
    brightRed: '#ef4444',
    brightGreen: '#16a34a',
    brightYellow: '#ca8a04',
    brightBlue: '#2563eb',
    brightMagenta: '#9333ea',
    brightCyan: '#0891b2',
    brightWhite: '#1e293b',
  },
  dark: {
    background: '#020617',
    foreground: '#e2e8f0',
    cursor: '#f8fafc',
    cursorAccent: '#020617',
    selectionBackground: 'rgba(248, 250, 252, 0.25)',
  },
}

const connectedAt = ref(null)
const elapsedSec = ref(0)
let elapsedTimer = null

const startElapsedTimer = () => {
  stopElapsedTimer()
  connectedAt.value = Date.now()
  elapsedSec.value = 0
  elapsedTimer = setInterval(() => {
    if (connectedAt.value) elapsedSec.value = Math.floor((Date.now() - connectedAt.value) / 1000)
  }, 1000)
}
const stopElapsedTimer = () => {
  if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
}
const elapsedLabel = computed(() => {
  if (!connected.value || !connectedAt.value) return ''
  const s = elapsedSec.value
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
  return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
})
const connectedAtTitle = computed(() => connectedAt.value ? `Connected at ${new Date(connectedAt.value).toLocaleTimeString()}` : '')

watch(isDark, (dark) => {
  if (term) term.options.theme = dark ? TERM_THEMES.dark : TERM_THEMES.light
})

const initTerm = () => {
  if (term) return
  term = new Terminal({
    cursorBlink: true,
    fontSize: fontSize.value,
    fontFamily: 'Fira Code, JetBrains Mono, Menlo, Monaco, "Courier New", monospace',
    theme: isDark.value ? TERM_THEMES.dark : TERM_THEMES.light,
    allowProposedApi: true
  })
  fit = new FitAddon()
  term.loadAddon(fit)
  term.open(termEl.value)
  fit.fit()
  term.attachCustomKeyEventHandler((ev) => {
    if (ev.type !== 'keydown') return true
    const key = ev.key.toLowerCase()
    const mod = ev.ctrlKey || ev.metaKey
    // Ctrl+C / Cmd+C (with selection) or Ctrl+Shift+C: copy instead of sending SIGINT
    if (mod && !ev.altKey && key === 'c' && term.hasSelection()) {
      ev.preventDefault()
      copySelection()
      return false
    }
    // Ctrl+V / Cmd+V: let the browser fire the native paste event (works over HTTP)
    if (mod && !ev.altKey && key === 'v') {
      return false
    }
    return true
  })
  term.onData(d => {
    if (ws && ws.readyState === WebSocket.OPEN && connected.value && !hostKeyPrompt.value) ws.send(d)
  })
}

const doFit = () => {
  if (fit && props.active && terminalActive.value && effectiveLayout.value !== 'files') {
    try {
      fit.fit()
      sendResize()
    } catch { /* ignore hidden container */ }
  }
}

const connect = async () => {
  error.value = ''
  if (!form.username) { error.value = 'Username required'; return }
  const payload = { username: form.username, port: props.host.port }
  if (form.auth === 'password') {
    if (form.password) payload.password = form.password
    else if (profile?.auth_type === 'password') payload.profile_id = profile.id
    else { error.value = 'Password required'; return }
  } else {
    if (!form.key_id) { error.value = 'Select an SSH key'; return }
    payload.key_id = form.key_id
  }

  const unchangedSavedPassword =
    form.auth === 'password' && !form.password && profile?.auth_type === 'password' && profile?.username === form.username
  if (form.save && !unchangedSavedPassword) {
    try {
      await api.put('/ssh/profiles', {
        ip: props.host.ip, port: props.host.port, username: form.username, auth_type: form.auth,
        password: form.auth === 'password' && form.password ? form.password : undefined,
        key_id: form.auth === 'key' ? form.key_id : undefined
      })
      emit('saved')
    } catch (e) {
      if (form.password || form.auth === 'key') { error.value = e.response?.data?.detail || 'Failed to save credentials'; return }
    }
  }

  connecting.value = true
  terminalActive.value = true
  sessionId.value = ''
  await nextTick()
  initTerm()
  term.write(`\x1b[33mConnecting to ${props.host.ip}:${props.host.port}...\x1b[0m\r\n`)

  const token = localStorage.getItem('token')
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  ws = new WebSocket(`${proto}//${window.location.host}/api/v1/ssh/ws/${props.host.ip}?token=${token}`)
  ws.binaryType = 'arraybuffer'
  ws.onopen = () => ws.send(JSON.stringify(payload))
  ws.onmessage = (ev) => {
    const text = typeof ev.data === 'string' ? ev.data : ''
    if (text.startsWith('{')) {
      try {
        const msg = JSON.parse(text)
        if (msg?.type === 'host_key_verify') { hostKeyPrompt.value = msg; return }
        if (msg?.type === 'session_ready' && msg.session_id) {
          sessionId.value = msg.session_id
          nextTick(() => setTimeout(doFit, 60))
          return
        }
      } catch { /* plain terminal text */ }
    }
    if (text.includes('*** Connected to')) {
      hostKeyPrompt.value = null; connected.value = true; connecting.value = false
      startElapsedTimer()
      lastSize = ''
      nextTick(() => doFit())
    }
    else if (text.includes('*** Connection Failed ***')) {
      hostKeyPrompt.value = null; connected.value = false; connecting.value = false
      stopElapsedTimer()
    }
    if (ev.data instanceof ArrayBuffer) {
      term.write(new Uint8Array(ev.data))
    } else if (ev.data instanceof Blob) {
      const r = new FileReader()
      r.onload = () => term.write(new Uint8Array(r.result))
      r.readAsArrayBuffer(ev.data)
    } else term.write(ev.data)
  }
  ws.onclose = (e) => {
    term?.write(`\r\n\x1b[31m*** Connection Closed (${e.code}) ***\x1b[0m\r\n`)
    stopElapsedTimer()
    hostKeyPrompt.value = null; connected.value = false; connecting.value = false; sessionId.value = ''
  }
  ws.onerror = () => { term?.write('\r\n\x1b[31m*** WebSocket Error ***\x1b[0m\r\n'); connecting.value = false }
}

const respondHostKey = (accept) => {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'host_key_response', accept }))
  hostKeyPrompt.value = null
}
const resetToForm = () => {
  if (ws) {
    ws.onclose = null
    ws.onerror = null
    ws.close()
    ws = null
  }
  stopElapsedTimer()
  connectedAt.value = null
  elapsedSec.value = 0
  hostKeyPrompt.value = null
  terminalActive.value = false
  connected.value = false
  connecting.value = false
  sessionId.value = ''
  term?.clear()
}
const disconnect = () => resetToForm()
const clearTerm = () => { term?.clear(); term?.focus() }
const insertSnippet = (cmd) => {
  if (ws && ws.readyState === WebSocket.OPEN && connected.value) {
    ws.send(cmd)
    term?.focus()
  }
}

const ctxMenuRef = ref(null)
const openCtxMenu = (ev) => ctxMenuRef.value?.show(ev, term?.getSelection() || '')

const copySelection = async () => {
  const sel = term?.getSelection()
  if (sel) {
    try {
      await copyToClipboard(sel)
      copied.value = true
      setTimeout(() => (copied.value = false), 1500)
    } catch {
      showClipboardNotice('Copy failed — browser blocked clipboard access')
    }
  }
  term?.focus()
}

const pasteClipboard = async () => {
  if (!ws || ws.readyState !== WebSocket.OPEN || !connected.value) return
  term?.focus()
  if (navigator.clipboard?.readText && window.isSecureContext) {
    try {
      const text = await navigator.clipboard.readText()
      if (text) term?.paste(text)
      return
    } catch {
      // Fall through to hint below
    }
  }
  const isMac = /mac/i.test(navigator.platform || '')
  showClipboardNotice(`Press ${isMac ? '⌘V' : 'Ctrl+V'} to paste (HTTPS required for menu paste)`)
}
const copyText = async () => {
  if (!term) return
  term.selectAll(); const t = term.getSelection(); term.clearSelection()
  if (!t) return
  try {
    await copyToClipboard(t)
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch { /* clipboard unavailable */ }
}

watch(() => props.active, async (a) => { if (a) { await nextTick(); doFit(); term?.focus() } })
onMounted(() => {
  window.addEventListener('resize', doFit)
  if (typeof ResizeObserver !== 'undefined' && termEl.value) {
    resizeObs = new ResizeObserver(() => doFit())
    resizeObs.observe(termEl.value)
  }
})
onBeforeUnmount(() => {
  stopElapsedTimer()
  if (clipboardNoticeTimer) clearTimeout(clipboardNoticeTimer)
  window.removeEventListener('resize', doFit)
  resizeObs?.disconnect()
  ws?.close()
  term?.dispose()
})
</script>

<style scoped>
.term-op-btn {
  @apply p-1 rounded text-slate-500 hover:text-slate-900 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800 transition-colors;
}
.custom-terminal :deep(.xterm-viewport)::-webkit-scrollbar { width: 8px; height: 8px; }
.custom-terminal :deep(.xterm-viewport)::-webkit-scrollbar-track { background: #f8fafc; }
.custom-terminal :deep(.xterm-viewport)::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 4px; }
:global(.dark) .custom-terminal :deep(.xterm-viewport)::-webkit-scrollbar-track { background: #020617; }
:global(.dark) .custom-terminal :deep(.xterm-viewport)::-webkit-scrollbar-thumb { background: #1e293b; border-radius: 4px; }
</style>
