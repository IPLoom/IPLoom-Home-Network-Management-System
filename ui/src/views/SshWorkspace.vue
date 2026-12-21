<template>
  <div class="space-y-3 md:h-[calc(100vh-7.5rem)] flex flex-col md:overflow-hidden">
    <div class="page-header !mb-0 shrink-0">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">SSH</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Multi-session terminals with saved credentials and SSH keys</p>
      </div>
      <div class="flex items-center gap-1.5">
        <button type="button" @click="hostsVisible = !hostsVisible"
          :aria-label="hostsVisible ? 'Hide hosts panel' : 'Show hosts panel'"
          class="btn-action !px-2.5 h-8 flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-200">
          <PanelLeft class="w-3.5 h-3.5" />
          <span class="hidden sm:inline">{{ hostsVisible ? 'Hide Hosts' : 'Show Hosts' }}</span>
        </button>
        <button type="button" @click="keysOpen = true" class="btn-action !px-3 h-8 flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-200">
          <KeyRound class="w-3.5 h-3.5" /> SSH Keys
        </button>
      </div>
    </div>

    <ErrorBanner :message="loadError" @retry="loadAll" />

    <div class="flex-1 min-h-0 flex flex-col md:flex-row gap-3">
      <!-- Candidates Sidebar -->
      <aside v-show="hostsVisible" class="md:w-72 shrink-0 content-panel flex flex-col max-h-60 md:max-h-none">
        <div class="p-3 border-b border-slate-200/80 dark:border-slate-700/80 space-y-2">
          <div class="relative">
            <Search class="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
            <input v-model="search" type="text" aria-label="Filter SSH hosts" placeholder="Filter hosts…" class="input-base h-8 !text-xs" />
          </div>
          <form @submit.prevent="openCustom" class="flex gap-1.5">
            <input v-model="custom.ip" aria-label="Custom host IP" placeholder="Custom IP" class="box-input h-8 !text-xs flex-1 min-w-0 font-mono" />
            <input v-model.number="custom.port" aria-label="Custom port" type="number" min="1" max="65535" class="box-input h-8 !text-xs !w-16 font-mono tabular-nums" />
            <button type="submit" aria-label="Open custom host" class="btn-primary h-8 !px-2.5"><Plus class="w-3.5 h-3.5" /></button>
          </form>
        </div>

        <ul class="flex-1 min-h-0 overflow-y-auto custom-scrollbar divide-y divide-slate-100 dark:divide-slate-700/60">
          <li v-if="loading" class="p-3 space-y-2">
            <Skeleton v-for="i in 4" :key="i" height="2.75rem" borderRadius="8px" />
          </li>
          <li v-else-if="!candidates.length" class="p-6 text-center space-y-1">
            <p class="text-xs font-medium text-slate-600 dark:text-slate-300">No SSH hosts found</p>
            <p class="text-[11px] text-slate-400">Devices with port 22 open or saved credentials appear here.</p>
          </li>
          <li v-for="c in candidates" :key="c.ip + ':' + c.port" class="group flex items-center hover-row">
            <button type="button" @click="openHost(c)" class="flex-1 min-w-0 text-left px-3 py-2.5 flex items-center gap-2.5">
              <span class="h-2 w-2 rounded-full shrink-0" :class="c.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"></span>
              <span class="min-w-0 flex-1">
                <span class="block text-[13px] font-medium text-slate-900 dark:text-white truncate">{{ c.name }}</span>
                <span class="block text-[11px] font-mono text-slate-500 dark:text-slate-400 tabular-nums">{{ c.ip }}:{{ c.port }}</span>
              </span>
              <component v-if="c.profile" :is="c.profile.auth_type === 'key' ? KeyRound : Lock"
                class="w-3.5 h-3.5 text-slate-400 shrink-0" v-tooltip="'Saved credentials'" />
              <span v-if="sessionCount(c)"
                class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-900 text-white dark:bg-white dark:text-slate-900 tabular-nums">
                {{ sessionCount(c) }}
              </span>
            </button>
            <button v-if="c.profile" type="button" @click="forgetProfile(c.profile.id)"
              :aria-label="`Forget saved credentials for ${c.name}`" v-tooltip="'Forget saved credentials'"
              class="mr-2 p-1 rounded text-slate-400 hover:text-red-600 hover:bg-red-500/10 opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity shrink-0">
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </li>
        </ul>
        <div v-if="totalPages > 1"
          class="px-3 py-2 border-t border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 shrink-0">
          <span class="tabular-nums">{{ page }} / {{ totalPages }} ({{ totalCandidates }})</span>
          <div class="flex items-center gap-1">
            <button type="button" @click="goPage(page - 1)" :disabled="page <= 1" aria-label="Previous hosts page"
              class="pagination-btn !p-1 disabled:opacity-40">
              <ChevronLeft class="w-3.5 h-3.5" />
            </button>
            <button type="button" @click="goPage(page + 1)" :disabled="page >= totalPages" aria-label="Next hosts page"
              class="pagination-btn !p-1 disabled:opacity-40">
              <ChevronRight class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </aside>

      <!-- Multi-Tab Session Workspace -->
      <section class="flex-1 min-w-0 min-h-[18rem] md:min-h-0 content-panel flex flex-col">
        <!-- Tab Bar -->
        <div v-if="tabs.length"
          class="flex items-end gap-0.5 px-2 pt-1.5 pb-0 border-b border-slate-200 dark:border-slate-700/80 bg-slate-100/80 dark:bg-slate-900/60 overflow-x-auto shrink-0"
          role="tablist">
          <div v-for="t in tabs" :key="t.id" role="tab" :aria-selected="t.id === activeId"
            class="group flex items-center gap-1.5 pl-2.5 pr-1.5 py-1.5 rounded-t-md rounded-b-none text-xs cursor-pointer whitespace-nowrap transition-colors border relative"
            :class="t.id === activeId
              ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white border-slate-200 dark:border-slate-700/80 border-b-white dark:border-b-slate-800 -mb-px z-10 font-semibold'
              : 'border-transparent text-slate-500 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-white font-medium'"
            tabindex="0"
            @click="activeId = t.id"
            @keydown.enter="activeId = t.id"
            @contextmenu.prevent.stop="openTabCtx($event, t.id)">
            <span class="h-1.5 w-1.5 rounded-full shrink-0" :class="{
              'bg-emerald-500': t.status === 'online',
              'bg-amber-500 animate-pulse': t.status === 'connecting',
              'bg-red-500': t.status === 'offline',
              'bg-slate-400': t.status === 'idle'
            }"></span>
            <span class="font-mono">{{ t.host.name }}</span>
            <button type="button" @click.stop="closeTab(t.id)" :aria-label="`Close ${t.host.name}`"
              class="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-400 hover:text-slate-700 dark:hover:text-white transition-colors">
              <X class="w-3 h-3" />
            </button>
          </div>
        </div>

        <!-- Tab Context Menu -->
        <div
          v-if="tabCtx.open"
          v-click-outside="closeTabCtx"
          :style="{ top: tabCtx.y + 'px', left: tabCtx.x + 'px' }"
          class="fixed z-50 min-w-[168px] py-1 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-lg text-xs"
          role="menu"
          @keydown.esc="closeTabCtx"
        >
          <button type="button" role="menuitem"
            class="w-full text-left px-3 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-700/70 text-slate-700 dark:text-slate-200"
            @click="closeTab(tabCtx.tabId); closeTabCtx()">
            Close
          </button>
          <button type="button" role="menuitem" :disabled="tabs.length <= 1"
            class="w-full text-left px-3 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-700/70 text-slate-700 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed"
            @click="closeOtherTabs(tabCtx.tabId); closeTabCtx()">
            Close Others
          </button>
          <button type="button" role="menuitem" :disabled="tabCtxIndex <= 0"
            class="w-full text-left px-3 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-700/70 text-slate-700 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed"
            @click="closeTabsLeft(tabCtx.tabId); closeTabCtx()">
            Close to the Left
          </button>
          <button type="button" role="menuitem" :disabled="tabCtxIndex === -1 || tabCtxIndex >= tabs.length - 1"
            class="w-full text-left px-3 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-700/70 text-slate-700 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed"
            @click="closeTabsRight(tabCtx.tabId); closeTabCtx()">
            Close to the Right
          </button>
          <div class="my-1 border-t border-slate-100 dark:border-slate-700"></div>
          <button type="button" role="menuitem"
            class="w-full text-left px-3 py-1.5 hover:bg-red-50 dark:hover:bg-red-900/25 text-red-600 dark:text-red-400"
            @click="closeAllTabs(); closeTabCtx()">
            Close All
          </button>
        </div>

        <!-- Session Body / Empty State -->
        <div class="flex-1 min-h-0 relative bg-white dark:bg-slate-800">
          <div v-if="!tabs.length" class="absolute inset-0 flex flex-col items-center justify-center p-6 text-center space-y-2">
            <div class="w-11 h-11 rounded-lg bg-slate-100 dark:bg-slate-700/60 flex items-center justify-center text-slate-500 dark:text-slate-400">
              <TerminalIcon class="w-5 h-5" />
            </div>
            <p class="text-sm font-semibold text-slate-900 dark:text-white">No active SSH sessions</p>
            <p class="text-xs text-slate-500 dark:text-slate-400 max-w-xs">
              Select a host from the left panel or enter a custom IP and port to open a terminal tab.
            </p>
          </div>
          <SshTerminal v-for="t in tabs" :key="t.id" v-show="t.id === activeId" class="absolute inset-0"
            :host="t.host" :keys="keys" :active="t.id === activeId"
            @status="s => (t.status = s)" @manage-keys="keysOpen = true" @saved="loadCandidates" />
        </div>
      </section>
    </div>

    <!-- SSH Keys Modal (matches standard Dialog pattern) -->
    <Dialog
      v-model:visible="keysOpen"
      modal
      :draggable="false"
      :pt="{
        root: 'w-full max-w-lg max-h-[85vh] rounded-lg bg-white dark:bg-slate-900 p-5 text-left shadow-2xl border border-slate-200 dark:border-slate-800 flex flex-col overflow-hidden',
        header: 'hidden',
        content: 'p-0 flex flex-col gap-4 overflow-y-auto'
      }"
    >
      <div class="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800 shrink-0">
        <div>
          <h3 class="text-base font-semibold text-slate-900 dark:text-white leading-tight">SSH Keys</h3>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Store encrypted PEM/OpenSSH private keys and certificates</p>
        </div>
        <button type="button" aria-label="Close SSH keys modal" @click="keysOpen = false"
          class="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-white rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div class="space-y-4">
        <form @submit.prevent="addKey" class="space-y-3">
          <div class="space-y-1">
            <label for="ssh-key-name" class="label-caps">Key Name</label>
            <input id="ssh-key-name" v-model="keyForm.name" placeholder="e.g. homelab-ed25519" class="box-input h-9" required />
          </div>
          <div class="space-y-1">
            <div class="flex items-center justify-between">
              <label for="ssh-key-pem" class="label-caps">Private Key (PEM / OpenSSH)</label>
              <label class="text-[11px] font-medium underline cursor-pointer text-slate-500 hover:text-slate-900 dark:hover:text-white">
                Load file<input type="file" class="hidden" @change="e => readFile(e, 'private_key')" />
              </label>
            </div>
            <textarea id="ssh-key-pem" v-model="keyForm.private_key" rows="4" required spellcheck="false"
              class="box-input font-mono !text-[11px]" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----"></textarea>
          </div>
          <div class="space-y-1">
            <label for="ssh-key-pass" class="label-caps">Passphrase (Optional)</label>
            <input id="ssh-key-pass" v-model="keyForm.passphrase" type="password" autocomplete="off"
              placeholder="Leave blank if unencrypted" class="box-input h-9" />
          </div>
          <div class="space-y-1">
            <div class="flex items-center justify-between">
              <label for="ssh-key-cert" class="label-caps">Certificate (Optional, *-cert.pub)</label>
              <label class="text-[11px] font-medium underline cursor-pointer text-slate-500 hover:text-slate-900 dark:hover:text-white">
                Load file<input type="file" class="hidden" @change="e => readFile(e, 'certificate')" />
              </label>
            </div>
            <textarea id="ssh-key-cert" v-model="keyForm.certificate" rows="2" spellcheck="false"
              class="box-input font-mono !text-[11px]"></textarea>
          </div>
          <p v-if="keyError" role="alert" class="text-xs font-medium text-red-600 dark:text-red-400">{{ keyError }}</p>
          <button type="submit" :disabled="savingKey" class="btn-primary w-full h-9">Save Key (Encrypted)</button>
        </form>

        <div class="pt-3 border-t border-slate-200/80 dark:border-slate-700/80 space-y-2">
          <span class="label-caps">Saved Keys ({{ keys.length }})</span>
          <ul class="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden">
            <li v-if="!keys.length" class="p-4 text-xs text-slate-400 text-center">No saved keys yet.</li>
            <li v-for="k in keys" :key="k.id" class="p-2.5 bg-white dark:bg-slate-800/60 flex items-center gap-2.5">
              <div class="p-1.5 rounded-lg bg-slate-100 dark:bg-slate-700/80 text-slate-600 dark:text-slate-300 shrink-0">
                <KeyRound class="w-3.5 h-3.5" />
              </div>
              <div class="min-w-0 flex-1">
                <div class="text-[13px] font-medium text-slate-900 dark:text-white truncate">{{ k.name }}</div>
                <div class="text-[10px] font-mono text-slate-500 truncate">{{ k.key_type }} · {{ k.fingerprint }}{{ k.has_certificate ? ' · cert' : '' }}</div>
              </div>
              <button type="button" @click="removeKey(k)" :aria-label="`Delete key ${k.name}`"
                class="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-500/10 rounded-lg transition-colors">
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </li>
          </ul>
        </div>
      </div>
    </Dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Dialog from 'primevue/dialog'
import Skeleton from 'primevue/skeleton'
import { Search, Plus, X, KeyRound, Lock, Trash2, Terminal as TerminalIcon, PanelLeft, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import api from '@/utils/api'
import ErrorBanner from '@/components/ErrorBanner.vue'
import SshTerminal from '@/components/SshTerminal.vue'

const route = useRoute()
const router = useRouter()

const candidates = ref([])
const keys = ref([])
const profiles = ref([])
const loading = ref(true)
const loadError = ref('')
const search = ref('')
const page = ref(1)
const limit = 10
const totalCandidates = ref(0)
const totalPages = ref(1)
let searchTimer = null
const custom = reactive({ ip: '', port: 22 })
const tabs = ref([])
const activeId = ref(null)
const keysOpen = ref(false)
const hostsVisible = ref(true)
const keyForm = reactive({ name: '', private_key: '', passphrase: '', certificate: '' })
const keyError = ref('')
const savingKey = ref(false)
let seq = 0

const sessionCount = (c) => tabs.value.filter(t => t.host.ip === c.ip && t.host.port === c.port).length

const profileFor = (ip, port) => profiles.value.find(p => p.ip === ip && p.port === port) || null

const loadCandidates = async () => {
  const params = { page: page.value, limit }
  if (search.value.trim()) params.search = search.value.trim()
  const [c, p] = await Promise.all([api.get('/ssh/candidates', { params }), api.get('/ssh/profiles')])
  if (Array.isArray(c.data)) {
    candidates.value = c.data
    totalCandidates.value = c.data.length
    totalPages.value = 1
  } else {
    candidates.value = c.data.items || []
    totalCandidates.value = c.data.total || 0
    totalPages.value = c.data.total_pages || 1
  }
  profiles.value = p.data
}

const goPage = async (nextPage) => {
  if (nextPage < 1 || nextPage > totalPages.value || nextPage === page.value) return
  page.value = nextPage
  try { await loadCandidates() }
  catch { loadError.value = 'Failed to load SSH hosts.' }
}

watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    loadCandidates().catch(() => { loadError.value = 'Failed to load SSH hosts.' })
  }, 200)
})

onUnmounted(() => clearTimeout(searchTimer))
const loadKeys = async () => { keys.value = (await api.get('/ssh/keys')).data }

const loadAll = async () => {
  loading.value = true
  loadError.value = ''
  try { await Promise.all([loadCandidates(), loadKeys()]) }
  catch { loadError.value = 'Failed to load SSH hosts and keys.' }
  finally { loading.value = false }
}

const openHost = (h) => {
  const host = { ip: h.ip, port: h.port || 22, name: h.name || h.ip, profile: h.profile || profileFor(h.ip, h.port || 22) }
  const id = ++seq
  tabs.value.push({ id, host, status: 'idle' })
  activeId.value = id
}
const openCustom = () => {
  if (!custom.ip.trim()) return
  openHost({ ip: custom.ip.trim(), port: custom.port || 22, name: custom.ip.trim() })
  custom.ip = ''
}
const closeTab = (id) => {
  const i = tabs.value.findIndex(t => t.id === id)
  if (i === -1) return
  tabs.value.splice(i, 1)
  if (activeId.value === id) activeId.value = tabs.value[Math.max(0, i - 1)]?.id ?? null
}

// Tab context menu
const tabCtx = reactive({ open: false, x: 0, y: 0, tabId: null })
const tabCtxIndex = computed(() => tabs.value.findIndex(t => t.id === tabCtx.tabId))
const openTabCtx = (e, id) => {
  tabCtx.tabId = id
  tabCtx.x = Math.min(e.clientX, window.innerWidth - 180)
  tabCtx.y = Math.min(e.clientY, window.innerHeight - 190)
  tabCtx.open = true
}
const closeTabCtx = () => { tabCtx.open = false }
const closeOtherTabs = (id) => {
  tabs.value = tabs.value.filter(t => t.id === id)
  activeId.value = tabs.value[0]?.id ?? null
}
const closeTabsLeft = (id) => {
  const i = tabs.value.findIndex(t => t.id === id)
  if (i <= 0) return
  tabs.value = tabs.value.slice(i)
  if (!tabs.value.some(t => t.id === activeId.value)) activeId.value = tabs.value[0]?.id ?? null
}
const closeTabsRight = (id) => {
  const i = tabs.value.findIndex(t => t.id === id)
  if (i === -1 || i >= tabs.value.length - 1) return
  tabs.value = tabs.value.slice(0, i + 1)
  if (!tabs.value.some(t => t.id === activeId.value)) activeId.value = tabs.value[tabs.value.length - 1]?.id ?? null
}
const closeAllTabs = () => {
  tabs.value = []
  activeId.value = null
}
const onTabKeydown = (e) => {
  if (e.key === 'Escape' && tabCtx.open) closeTabCtx()
}
onMounted(() => window.addEventListener('keydown', onTabKeydown))
onUnmounted(() => window.removeEventListener('keydown', onTabKeydown))

const readFile = async (e, field) => {
  const f = e.target.files?.[0]
  if (f && f.size <= 32 * 1024) keyForm[field] = await f.text()
  e.target.value = ''
}
const addKey = async () => {
  savingKey.value = true
  keyError.value = ''
  try {
    await api.post('/ssh/keys', { ...keyForm, passphrase: keyForm.passphrase || null, certificate: keyForm.certificate || null })
    Object.assign(keyForm, { name: '', private_key: '', passphrase: '', certificate: '' })
    await loadKeys()
  } catch (e) {
    keyError.value = e.response?.data?.detail || 'Failed to save key'
  } finally { savingKey.value = false }
}
const removeKey = async (k) => {
  try { await api.delete(`/ssh/keys/${k.id}`); await loadKeys() }
  catch (e) { keyError.value = e.response?.data?.detail || 'Failed to delete key' }
}
const forgetProfile = async (profileId) => {
  try { await api.delete(`/ssh/profiles/${profileId}`); await loadCandidates() }
  catch { loadError.value = 'Failed to remove saved credentials.' }
}

onMounted(async () => {
  await loadAll()
  const { ip, port, name } = route.query
  if (ip) {
    const p = Number(port) || 22
    const known = candidates.value.find(c => c.ip === ip && c.port === p)
    openHost(known || { ip, port: p, name: name || ip })
    router.replace({ path: '/ssh' })
  }
})
</script>
