<template>
  <div
    class="flex flex-col h-full min-h-0 bg-white dark:bg-slate-800/90 relative"
    @dragover.prevent="dragging = true"
    @dragleave.self="dragging = false"
    @drop.prevent="onDrop"
  >
    <!-- Header & Operations Toolbar -->
    <div class="px-2.5 py-1.5 border-b border-slate-200/80 dark:border-slate-700/80 bg-slate-50/80 dark:bg-slate-900/50 flex items-center justify-between gap-2 shrink-0">
      <div class="flex items-center gap-1.5 min-w-0 flex-1">
        <span class="px-1.5 py-0.5 rounded bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-[10px] font-bold uppercase tracking-wider shrink-0">
          Target
        </span>

        <!-- Editable Path Bar with Autocomplete or Breadcrumbs -->
        <form v-if="editingPath" @submit.prevent="acceptPathSuggestion" class="relative flex items-center gap-1 flex-1 min-w-0">
          <input ref="pathInput" v-model="pathDraft" type="text" aria-label="Remote path" autocomplete="off"
            @input="onPathInput"
            @keydown.tab.prevent="acceptPathSuggestion"
            @keydown.enter.prevent="acceptPathSuggestion"
            @keydown.down.prevent="movePathIdx(1)"
            @keydown.up.prevent="movePathIdx(-1)"
            @keydown.esc="closePathEdit"
            class="box-input h-6 !py-0 !px-2 !text-xs font-mono flex-1 min-w-0" />
          <button type="button" @click="submitPath" class="btn-primary h-6 !px-2 !text-[10px]">Go</button>
          <button type="button" @click="closePathEdit" aria-label="Cancel path edit" class="op-btn"><X class="w-3 h-3" /></button>

          <!-- Path Autocomplete Dropdown -->
          <div v-if="pathSuggestions.length"
            class="absolute left-0 right-0 top-full mt-1 z-30 max-h-56 overflow-y-auto rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-2xl py-1 text-xs font-mono">
            <button v-for="(s, idx) in pathSuggestions" :key="s.path" type="button"
              @mousedown.prevent="pickSuggestion(s)"
              class="w-full px-2.5 py-1.5 text-left flex items-center justify-between gap-2 transition-colors"
              :class="idx === pathSugIdx
                ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900'
                : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60'">
              <span class="flex items-center gap-1.5 min-w-0">
                <Folder class="w-3.5 h-3.5 text-amber-500 shrink-0" />
                <span class="font-semibold truncate">{{ s.name }}/</span>
              </span>
              <span class="text-[10px] opacity-60 truncate max-w-[45%] shrink-0" dir="rtl">{{ s.path }}</span>
            </button>
          </div>
        </form>
        <nav v-else class="flex items-center gap-0.5 text-xs font-mono text-slate-600 dark:text-slate-300 overflow-x-auto whitespace-nowrap flex-1 min-w-0" aria-label="Remote path">
          <button type="button" @click="navigate('/')" class="px-1 rounded hover:bg-slate-200 dark:hover:bg-slate-700 font-semibold">/</button>
          <template v-for="(seg, idx) in breadcrumbs" :key="seg.path">
            <span class="text-slate-400">/</span>
            <button type="button" @click="navigate(seg.path)"
              class="px-1 rounded hover:bg-slate-200 dark:hover:bg-slate-700 truncate max-w-[110px]"
              :class="idx === breadcrumbs.length - 1 ? 'font-semibold text-slate-900 dark:text-white' : ''">
              {{ seg.name }}
            </button>
          </template>
          <button type="button" @click="startPathEdit" aria-label="Edit path" v-tooltip="'Jump to path'" class="op-btn ml-0.5 shrink-0">
            <Pencil class="w-3 h-3" />
          </button>
        </nav>
      </div>

      <div v-if="!editingPath" class="flex items-center gap-0.5 shrink-0">
        <button type="button" @click="goUp" :disabled="cwd === '/'" aria-label="Parent folder" v-tooltip="'Up'" class="op-btn">
          <CornerLeftUp class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="navigate('.')" aria-label="Home directory" v-tooltip="'Home'" class="op-btn">
          <Home class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="showHidden = !showHidden" :aria-label="showHidden ? 'Hide dotfiles' : 'Show dotfiles'"
          v-tooltip="showHidden ? 'Hide dotfiles' : 'Show dotfiles'" class="op-btn" :class="showHidden ? 'bg-slate-200 dark:bg-slate-700 text-slate-900 dark:text-white' : ''">
          <component :is="showHidden ? Eye : EyeOff" class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="startPrompt('newfile')" aria-label="New file" v-tooltip="'New file'" class="op-btn">
          <FilePlus class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="startPrompt('mkdir')" aria-label="New folder" v-tooltip="'New folder'" class="op-btn">
          <FolderPlus class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="fileInput?.click()" aria-label="Upload files" v-tooltip="'Upload files'" class="op-btn">
          <Upload class="w-3.5 h-3.5" />
        </button>
        <input ref="fileInput" type="file" multiple class="hidden" @change="onFilePick" />
        <button type="button" @click="refresh" :disabled="loading" aria-label="Refresh remote files" v-tooltip="'Refresh'" class="op-btn">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div v-if="sessionId" class="px-2.5 py-1 border-b border-slate-100 dark:border-slate-700/60 flex items-center gap-2 shrink-0">
      <div class="relative flex-1 min-w-0">
        <Search class="w-3 h-3 text-slate-400 absolute left-2 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input v-model="filter" type="text" aria-label="Filter remote files" placeholder="Filter files…"
          class="w-full h-6 pl-6 pr-6 bg-slate-50 dark:bg-slate-900/50 border border-slate-200/80 dark:border-slate-700/80 rounded text-[11px] text-slate-800 dark:text-slate-200 placeholder-slate-400 outline-none focus:border-slate-900 dark:focus:border-slate-300" />
        <button v-if="filter" type="button" @click="filter = ''" aria-label="Clear filter"
          class="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:hover:text-white">
          <X class="w-3 h-3" />
        </button>
      </div>
      <span class="text-[10px] font-mono text-slate-400 tabular-nums shrink-0">{{ visibleEntries.length }} items</span>
    </div>

    <!-- Inline Mkdir / New File / Rename / Chmod Prompt -->
    <form v-if="promptMode" @submit.prevent="submitPrompt"
      class="px-2.5 py-1.5 border-b border-slate-200/80 dark:border-slate-700/80 bg-slate-50 dark:bg-slate-900/70 flex flex-wrap items-center gap-1.5 shrink-0">
      <span class="text-[11px] font-semibold text-slate-500 uppercase shrink-0">{{ promptLabel }}</span>
      <input ref="promptInput" v-model="promptValue" type="text"
        :placeholder="promptMode === 'chmod' ? '0644' : 'name'"
        class="box-input h-7 !py-0.5 !text-xs font-mono flex-1 min-w-[90px]" required />
      <template v-if="promptMode === 'chmod'">
        <button v-for="preset in ['644', '755', '600']" :key="preset" type="button" @click="promptValue = preset"
          class="px-1.5 h-7 rounded border border-slate-200 dark:border-slate-700 text-[10px] font-mono text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700">
          {{ preset }}
        </button>
      </template>
      <button type="submit" class="btn-primary h-7 !px-2.5 !text-[11px]">OK</button>
      <button type="button" @click="promptMode = null" class="pagination-btn h-7 !py-0 !px-2">Cancel</button>
    </form>

    <!-- Error Bar -->
    <div v-if="error" role="alert"
      class="px-2.5 py-1.5 bg-red-50 dark:bg-red-900/20 border-b border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 text-[11px] flex items-center justify-between gap-2 shrink-0">
      <span class="truncate">{{ error }}</span>
      <button type="button" @click="error = ''" aria-label="Dismiss error" class="p-0.5"><X class="w-3 h-3" /></button>
    </div>

    <!-- File List -->
    <div class="flex-1 overflow-y-auto min-h-0" @contextmenu.prevent="openCtx($event, null)">
      <div v-if="!sessionId" class="p-6 text-center text-xs text-slate-400">Waiting for SSH session…</div>
      <div v-else-if="loading && !entries.length" class="p-3 space-y-1.5">
        <Skeleton v-for="i in 5" :key="i" height="1.75rem" borderRadius="6px" />
      </div>
      <div v-else-if="!visibleEntries.length" class="p-6 text-center text-xs text-slate-400">
        {{ filter ? 'No matching files' : 'Empty directory' }}
      </div>
      <table v-else class="w-full text-left border-collapse">
        <thead class="sticky top-0 bg-white dark:bg-slate-800 border-b border-slate-100 dark:border-slate-700/70 z-10">
          <tr class="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            <th class="py-1.5 pl-2.5 pr-2">
              <button type="button" @click="toggleSort('name')" class="inline-flex items-center gap-0.5 hover:text-slate-900 dark:hover:text-white">
                Name <component :is="sortIcon('name')" class="w-3 h-3" />
              </button>
            </th>
            <th class="py-1.5 px-2 text-right w-16">
              <button type="button" @click="toggleSort('size')" class="inline-flex items-center gap-0.5 hover:text-slate-900 dark:hover:text-white">
                Size <component :is="sortIcon('size')" class="w-3 h-3" />
              </button>
            </th>
            <th class="py-1.5 px-2 hidden xl:table-cell w-24">Perms</th>
            <th class="py-1.5 pl-1 pr-2.5 text-right w-32">Actions</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50 text-xs">
          <tr v-for="e in visibleEntries" :key="e.path" class="hover-row group" @contextmenu.prevent.stop="openCtx($event, e)">
            <td class="py-1.5 pl-2.5 pr-2 min-w-0">
              <button v-if="e.is_dir" type="button" @click="navigate(e.path)"
                class="flex items-center gap-1.5 text-left font-medium text-slate-900 dark:text-white hover:underline truncate max-w-full">
                <Folder class="w-3.5 h-3.5 text-amber-500 shrink-0" />
                <span class="truncate font-mono text-[12px]">{{ e.name }}</span>
                <Link2 v-if="e.is_link" class="w-3 h-3 text-slate-400 shrink-0" v-tooltip="'Symlink'" />
              </button>
              <button v-else type="button" @dblclick="editingFile = e"
                class="flex items-center gap-1.5 text-left text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white truncate max-w-full cursor-pointer"
                title="Double-click to edit">
                <FileText class="w-3.5 h-3.5 text-slate-400 shrink-0" />
                <span class="truncate font-mono text-[12px]">{{ e.name }}</span>
                <Link2 v-if="e.is_link" class="w-3 h-3 text-slate-400 shrink-0" v-tooltip="'Symlink'" />
              </button>
            </td>
            <td class="py-1.5 px-2 text-right font-mono text-[11px] text-slate-500 tabular-nums whitespace-nowrap">
              {{ e.is_dir ? '—' : formatBytes(e.size, 1) }}
            </td>
            <td class="py-1.5 px-2 hidden xl:table-cell font-mono text-[10px] text-slate-400 whitespace-nowrap">
              {{ e.mode }}
            </td>
            <td class="py-1.5 pl-1 pr-2 text-right whitespace-nowrap">
              <div class="inline-flex items-center gap-0.5">
                <button v-if="!e.is_dir" type="button" @click="editingFile = e" :aria-label="`Edit ${e.name}`" v-tooltip="'Edit file'" class="op-btn">
                  <FileCode class="w-3 h-3" />
                </button>
                <button type="button" @click="downloadEntry(e)" :aria-label="`Download ${e.name}`"
                  v-tooltip="e.is_dir ? 'Download as ZIP' : 'Download'" class="op-btn">
                  <Download class="w-3 h-3" />
                </button>
                <button type="button" @click="startPrompt('chmod', e)" :aria-label="`Permissions ${e.name}`" v-tooltip="'Permissions (chmod)'" class="op-btn">
                  <Shield class="w-3 h-3" />
                </button>
                <button type="button" @click="startPrompt('rename', e)" :aria-label="`Rename ${e.name}`" v-tooltip="'Rename'" class="op-btn">
                  <Pencil class="w-3 h-3" />
                </button>
                <button type="button" @click="copyPath(e.path)" :aria-label="`Copy path ${e.name}`" v-tooltip="'Copy path'" class="op-btn">
                  <Copy class="w-3 h-3" />
                </button>
                <button type="button" @click="pendingDelete = e" :aria-label="`Delete ${e.name}`" v-tooltip="'Delete'"
                  class="op-btn hover:!text-red-600 dark:hover:!text-red-400">
                  <Trash2 class="w-3 h-3" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Transfer Status Strip -->
    <div v-if="transfer" class="px-2.5 py-1.5 border-t border-slate-200/80 dark:border-slate-700/80 bg-slate-50 dark:bg-slate-900/60 flex items-center gap-2 text-[11px] shrink-0">
      <Loader2 class="w-3 h-3 animate-spin text-slate-500 shrink-0" />
      <span class="truncate text-slate-700 dark:text-slate-300 font-mono flex-1">{{ transfer.label }}</span>
      <span v-if="transfer.pct != null" class="font-mono font-semibold tabular-nums text-slate-900 dark:text-white">{{ transfer.pct }}%</span>
    </div>

    <!-- Drop Overlay -->
    <div v-if="dragging"
      class="absolute inset-0 z-20 bg-slate-900/10 dark:bg-white/10 backdrop-blur-[1px] border-2 border-dashed border-slate-900 dark:border-white rounded-lg flex items-center justify-center pointer-events-none">
      <span class="px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-xs font-semibold shadow-lg">
        Drop files to upload to {{ cwd }}
      </span>
    </div>

    <!-- Right-Click Context Menu -->
    <div v-if="ctx.open" v-click-outside="closeCtx"
      :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }"
      role="menu"
      class="fixed z-50 w-48 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-2xl py-1 text-xs">
      <template v-if="ctx.entry">
        <template v-if="ctx.entry.is_dir">
          <button type="button" role="menuitem" @click="navigate(ctx.entry.path); closeCtx()" class="ctx-item">
            <Folder class="w-3.5 h-3.5 text-amber-500" /> <span>Open Folder</span>
          </button>
          <button type="button" role="menuitem" @click="downloadEntry(ctx.entry); closeCtx()" class="ctx-item">
            <Download class="w-3.5 h-3.5 text-slate-400" /> <span>Download as ZIP</span>
          </button>
        </template>
        <template v-else>
          <button type="button" role="menuitem" @click="editingFile = ctx.entry; closeCtx()" class="ctx-item">
            <FileCode class="w-3.5 h-3.5 text-slate-400" /> <span>Edit File</span>
          </button>
          <button type="button" role="menuitem" @click="downloadEntry(ctx.entry); closeCtx()" class="ctx-item">
            <Download class="w-3.5 h-3.5 text-slate-400" /> <span>Download</span>
          </button>
        </template>
        <button type="button" role="menuitem" @click="startPrompt('chmod', ctx.entry); closeCtx()" class="ctx-item">
          <Shield class="w-3.5 h-3.5 text-slate-400" /> <span>Permissions (chmod)</span>
        </button>
        <button type="button" role="menuitem" @click="startPrompt('rename', ctx.entry); closeCtx()" class="ctx-item">
          <Pencil class="w-3.5 h-3.5 text-slate-400" /> <span>Rename</span>
        </button>
        <button type="button" role="menuitem" @click="copyPath(ctx.entry.path); closeCtx()" class="ctx-item">
          <Copy class="w-3.5 h-3.5 text-slate-400" /> <span>Copy Path</span>
        </button>
        <div class="my-1 border-t border-slate-100 dark:border-slate-700/70"></div>
        <button type="button" role="menuitem" @click="pendingDelete = ctx.entry; closeCtx()"
          class="ctx-item !text-red-600 dark:!text-red-400 hover:!bg-red-50 dark:hover:!bg-red-900/20">
          <Trash2 class="w-3.5 h-3.5" /> <span>Delete</span>
        </button>
      </template>
      <template v-else>
        <button type="button" role="menuitem" @click="startPrompt('newfile'); closeCtx()" class="ctx-item">
          <FilePlus class="w-3.5 h-3.5 text-slate-400" /> <span>New File</span>
        </button>
        <button type="button" role="menuitem" @click="startPrompt('mkdir'); closeCtx()" class="ctx-item">
          <FolderPlus class="w-3.5 h-3.5 text-slate-400" /> <span>New Folder</span>
        </button>
        <button type="button" role="menuitem" @click="fileInput?.click(); closeCtx()" class="ctx-item">
          <Upload class="w-3.5 h-3.5 text-slate-400" /> <span>Upload Files</span>
        </button>
        <div class="my-1 border-t border-slate-100 dark:border-slate-700/70"></div>
        <button type="button" role="menuitem" @click="refresh(); closeCtx()" class="ctx-item">
          <RefreshCw class="w-3.5 h-3.5 text-slate-400" /> <span>Refresh</span>
        </button>
      </template>
    </div>

    <SshFileEditorModal
      :sessionId="sessionId"
      :file="editingFile"
      @close="editingFile = null"
      @saved="refresh"
    />

    <ConfirmationModal
      :isOpen="!!pendingDelete"
      :title="`Delete ${pendingDelete?.is_dir ? 'folder' : 'file'}?`"
      :message="pendingDelete ? `Permanently delete '${pendingDelete.name}' on the remote host?` : ''"
      confirmText="Delete"
      type="danger"
      :loading="deleting"
      @close="pendingDelete = null"
      @confirm="confirmDelete"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import Skeleton from 'primevue/skeleton'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import SshFileEditorModal from '@/components/SshFileEditorModal.vue'
import {
  CornerLeftUp, Home, RefreshCw, Eye, EyeOff, FolderPlus, FilePlus, Upload, Download,
  Folder, FileText, FileCode, Pencil, Shield, Copy, Trash2, Loader2, X, Search, Link2,
  ArrowUpDown, ChevronUp, ChevronDown
} from 'lucide-vue-next'
import api from '@/utils/api'
import { copyToClipboard } from '@/utils/clipboard'
import { formatBytes } from '@/utils/format'
import { getSavedRemoteDir, setSavedRemoteDir } from '@/utils/sshFolderStore'

const props = defineProps({
  sessionId: { type: String, default: '' },
  hostKey: { type: String, default: '' },
  saveToLocal: { type: Function, default: null }
})

const cwd = ref('.')
const entries = ref([])
const loading = ref(false)
const error = ref('')
const showHidden = ref(false)
const filter = ref('')
const sortBy = ref('name')
const sortAsc = ref(true)
const dragging = ref(false)
const transfer = ref(null)
const fileInput = ref(null)

const editingPath = ref(false)
const pathDraft = ref('')
const pathInput = ref(null)
const pathSuggestions = ref([])
const pathSugIdx = ref(0)
const dirCache = new Map()
let pathTimer = null

const promptMode = ref(null) // 'mkdir' | 'newfile' | 'rename' | 'chmod'
const promptTarget = ref(null)
const promptValue = ref('')
const promptInput = ref(null)

const pendingDelete = ref(null)
const deleting = ref(false)
const editingFile = ref(null)
const ctx = ref({ open: false, x: 0, y: 0, entry: null })

const openCtx = (ev, entry) => {
  if (!props.sessionId) return
  ctx.value = {
    open: true,
    x: Math.min(ev.clientX, window.innerWidth - 200),
    y: Math.min(ev.clientY, window.innerHeight - 240),
    entry
  }
}
const closeCtx = () => { ctx.value.open = false }

const promptLabel = computed(() => ({
  mkdir: 'New folder:',
  newfile: 'New file:',
  rename: 'Rename:',
  chmod: `chmod (${promptTarget.value?.name || ''}):`
}[promptMode.value] || ''))

const toggleSort = (col) => {
  if (sortBy.value === col) sortAsc.value = !sortAsc.value
  else { sortBy.value = col; sortAsc.value = true }
}
const sortIcon = (col) => (sortBy.value !== col ? ArrowUpDown : sortAsc.value ? ChevronUp : ChevronDown)

const visibleEntries = computed(() => {
  const q = filter.value.trim().toLowerCase()
  const list = entries.value.filter(e => {
    if (!showHidden.value && e.name.startsWith('.')) return false
    if (q && !e.name.toLowerCase().includes(q)) return false
    return true
  })
  const dir = sortAsc.value ? 1 : -1
  return [...list].sort((a, b) => {
    if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1
    if (sortBy.value === 'size') return (a.size - b.size) * dir
    return a.name.localeCompare(b.name) * dir
  })
})

const breadcrumbs = computed(() => {
  const parts = (cwd.value || '/').split('/').filter(Boolean)
  let acc = ''
  return parts.map(name => {
    acc += '/' + name
    return { name, path: acc }
  })
})

const scrollPathInputToEnd = async () => {
  await nextTick()
  const el = pathInput.value
  if (!el) return
  el.focus()
  const len = el.value.length
  try { el.setSelectionRange(len, len) } catch { /* ignore */ }
  el.scrollLeft = el.scrollWidth
}

const startPathEdit = async () => {
  pathDraft.value = cwd.value === '/' ? '/' : cwd.value + '/'
  editingPath.value = true
  pathSuggestions.value = []
  pathSugIdx.value = 0
  await scrollPathInputToEnd()
  onPathInput()
}

const closePathEdit = () => {
  editingPath.value = false
  pathSuggestions.value = []
}

const fetchDirsFor = async (parentDir) => {
  if (dirCache.has(parentDir)) return dirCache.get(parentDir)
  try {
    const res = await api.get(`/ssh/sftp/${props.sessionId}/list`, { params: { path: parentDir } })
    const dirs = (res.data.entries || []).filter(e => e.is_dir)
    dirCache.set(parentDir, dirs)
    return dirs
  } catch {
    return []
  }
}

const loadPathSuggestions = async () => {
  const raw = pathDraft.value.trim()
  if (!raw || !raw.startsWith('/') || !props.sessionId) {
    pathSuggestions.value = []
    return
  }
  const lastSlash = raw.lastIndexOf('/')
  const parent = lastSlash <= 0 ? '/' : raw.slice(0, lastSlash)
  const prefix = raw.slice(lastSlash + 1).toLowerCase()
  const dirs = await fetchDirsFor(parent)
  pathSuggestions.value = dirs
    .filter(d => d.name.toLowerCase().startsWith(prefix))
    .slice(0, 12)
  pathSugIdx.value = 0
}

const onPathInput = () => {
  if (pathTimer) clearTimeout(pathTimer)
  pathTimer = setTimeout(loadPathSuggestions, 150)
}

const movePathIdx = (delta) => {
  const n = pathSuggestions.value.length
  if (!n) return
  pathSugIdx.value = (pathSugIdx.value + delta + n) % n
}

const drillIntoSuggestion = async (sel) => {
  if (!sel) return
  pathDraft.value = sel.path === '/' ? '/' : sel.path + '/'
  await scrollPathInputToEnd()
  await loadPathSuggestions()
}

const acceptPathSuggestion = async () => {
  const sel = pathSuggestions.value[pathSugIdx.value]
  if (!sel) return
  await drillIntoSuggestion(sel)
}

const pickSuggestion = async (s) => {
  await drillIntoSuggestion(s)
}

const submitPath = () => {
  const p = pathDraft.value.trim()
  closePathEdit()
  if (p) navigate(p)
}

const navigate = async (path, { silentError = false } = {}) => {
  if (!props.sessionId) return false
  loading.value = true
  error.value = ''
  try {
    const res = await api.get(`/ssh/sftp/${props.sessionId}/list`, { params: { path } })
    cwd.value = res.data.cwd
    entries.value = res.data.entries
    if (props.hostKey && res.data.cwd) setSavedRemoteDir(props.hostKey, res.data.cwd)
    return true
  } catch (e) {
    if (!silentError) error.value = e.response?.data?.detail || 'Failed to list directory'
    return false
  } finally {
    loading.value = false
  }
}

const refresh = () => navigate(cwd.value)
const goUp = () => {
  if (cwd.value === '/') return
  const parent = cwd.value.replace(/\/[^/]+$/, '') || '/'
  navigate(parent)
}

const uploadFile = async (file, { targetDir = null, skipRefresh = false, progressPrefix = '', rethrow = false } = {}) => {
  if (!props.sessionId || !file) return
  error.value = ''
  const dest = targetDir || cwd.value
  const label = progressPrefix ? `${progressPrefix} ${file.name}…` : `Uploading ${file.name}…`
  transfer.value = { label, pct: 0 }
  try {
    const formData = new FormData()
    formData.append('file', file)
    await api.post(`/ssh/sftp/${props.sessionId}/upload`, formData, {
      params: { path: dest },
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (ev) => {
        if (ev.total) transfer.value = { label, pct: Math.round((ev.loaded * 100) / ev.total) }
      }
    })
    if (!skipRefresh) await refresh()
  } catch (e) {
    error.value = e.response?.data?.detail || `Failed to upload ${file.name}`
    if (rethrow) throw e
  } finally {
    if (!skipRefresh) transfer.value = null
  }
}

const joinRemote = (base, rel) => {
  if (!rel) return base
  return base === '/' ? `/${rel}` : `${base.replace(/\/+$/, '')}/${rel}`
}

const uploadBatch = async ({ dirs = [], files = [] } = {}) => {
  if (!props.sessionId) return
  error.value = ''
  const baseCwd = cwd.value
  try {
    // Create subdirectories parent-first (ignore already-exists errors)
    const sortedDirs = [...dirs].sort((a, b) => a.split('/').length - b.split('/').length)
    for (const relDir of sortedDirs) {
      transfer.value = { label: `Creating folder ${relDir}…`, pct: null }
      try {
        await api.post(`/ssh/sftp/${props.sessionId}/mkdir`, { path: joinRemote(baseCwd, relDir) })
      } catch {
        /* directory may already exist */
      }
    }
    const total = files.length
    for (let i = 0; i < total; i++) {
      const { relDir, file } = files[i]
      await uploadFile(file, {
        targetDir: joinRemote(baseCwd, relDir),
        skipRefresh: true,
        progressPrefix: `Uploading (${i + 1}/${total})`,
        rethrow: true
      })
    }
  } catch {
    /* error already surfaced by uploadFile */
  } finally {
    transfer.value = null
    await refresh()
  }
}

const onFilePick = async (ev) => {
  const files = Array.from(ev.target.files || [])
  ev.target.value = ''
  for (const f of files) await uploadFile(f)
}

const onDrop = async (ev) => {
  dragging.value = false
  const files = Array.from(ev.dataTransfer?.files || [])
  for (const f of files) await uploadFile(f)
}

const downloadEntry = async (entry) => {
  if (!props.sessionId) return
  error.value = ''
  const isDir = !!entry.is_dir
  const outName = isDir ? `${entry.name}.zip` : entry.name
  const endpoint = isDir ? 'download-zip' : 'download'
  transfer.value = { label: isDir ? `Zipping & downloading ${entry.name}…` : `Downloading ${entry.name}…`, pct: null }
  try {
    const res = await api.get(`/ssh/sftp/${props.sessionId}/${endpoint}`, {
      params: { path: entry.path },
      responseType: 'blob'
    })
    const savedDirectly = props.saveToLocal ? await props.saveToLocal(outName, res.data) : false
    if (!savedDirectly) {
      const url = URL.createObjectURL(res.data)
      const a = document.createElement('a')
      a.href = url
      a.download = outName
      a.click()
      URL.revokeObjectURL(url)
    }
  } catch (e) {
    error.value = e.response?.data?.detail || `Failed to download ${entry.name}`
  } finally {
    transfer.value = null
  }
}

const startPrompt = async (mode, entry = null) => {
  promptMode.value = mode
  promptTarget.value = entry
  promptValue.value = mode === 'rename' ? (entry?.name || '') : mode === 'chmod' ? '644' : ''
  await nextTick()
  promptInput.value?.focus()
  promptInput.value?.select?.()
}

const submitPrompt = async () => {
  const val = promptValue.value.trim()
  if (!val || !props.sessionId) return
  error.value = ''
  try {
    if (promptMode.value === 'chmod' && promptTarget.value) {
      if (!/^0?[0-7]{3,4}$/.test(val)) {
        error.value = 'Enter octal mode like 644 or 0755.'
        return
      }
      await api.post(`/ssh/sftp/${props.sessionId}/chmod`, { path: promptTarget.value.path, mode: val })
      promptMode.value = null
      await refresh()
      return
    }
    if (val.includes('/') || val === '.' || val === '..') {
      error.value = 'Name cannot contain slashes or relative path segments.'
      return
    }
    const base = cwd.value === '/' ? '' : cwd.value
    if (promptMode.value === 'mkdir') {
      await api.post(`/ssh/sftp/${props.sessionId}/mkdir`, { path: `${base}/${val}` })
    } else if (promptMode.value === 'newfile') {
      const formData = new FormData()
      formData.append('file', new File([''], val, { type: 'text/plain' }))
      await api.post(`/ssh/sftp/${props.sessionId}/upload`, formData, {
        params: { path: cwd.value },
        headers: { 'Content-Type': 'multipart/form-data' }
      })
      promptMode.value = null
      await refresh()
      editingFile.value = { name: val, path: `${base}/${val}`, size: 0 }
      return
    } else if (promptMode.value === 'rename' && promptTarget.value) {
      await api.post(`/ssh/sftp/${props.sessionId}/rename`, {
        old_path: promptTarget.value.path,
        new_path: `${base}/${val}`
      })
    }
    promptMode.value = null
    await refresh()
  } catch (e) {
    error.value = e.response?.data?.detail || 'Operation failed'
  }
}

const confirmDelete = async () => {
  if (!pendingDelete.value || !props.sessionId) return
  deleting.value = true
  error.value = ''
  try {
    await api.delete(`/ssh/sftp/${props.sessionId}`, { params: { path: pendingDelete.value.path } })
    pendingDelete.value = null
    await refresh()
  } catch (e) {
    error.value = e.response?.data?.detail || 'Delete failed'
  } finally {
    deleting.value = false
  }
}

const copyPath = (p) => copyToClipboard(p).catch(() => {})

watch(() => props.sessionId, async (sid) => {
  if (!sid) {
    entries.value = []
    cwd.value = '.'
    return
  }
  const saved = getSavedRemoteDir(props.hostKey)
  if (saved) {
    const ok = await navigate(saved, { silentError: true })
    if (ok) return
  }
  await navigate('.')
}, { immediate: true })

defineExpose({ uploadFile, uploadBatch, refresh, cwd })
</script>

<style scoped>
.op-btn {
  @apply p-1 rounded hover:bg-slate-200/80 dark:hover:bg-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed;
}
.ctx-item {
  @apply w-full px-3 py-1.5 flex items-center gap-2 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 transition-colors;
}
</style>
