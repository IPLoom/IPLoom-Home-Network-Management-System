<template>
  <div
    class="flex flex-col h-full min-h-0 bg-white dark:bg-slate-800/90 relative"
    @dragover.prevent="dragging = true"
    @dragleave.self="dragging = false"
    @drop.prevent="onDrop"
  >
    <!-- Header & Operations Toolbar -->
    <div class="px-2.5 py-1.5 border-b border-slate-200/80 dark:border-slate-700/80 bg-slate-50/80 dark:bg-slate-900/50 flex items-center justify-between gap-2 shrink-0">
      <div class="flex items-center gap-1.5 min-w-0">
        <span class="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 text-[10px] font-bold uppercase tracking-wider shrink-0">
          Local
        </span>
        <span class="text-xs font-mono text-slate-600 dark:text-slate-300 truncate">
          {{ stack.length ? stack.map(d => d.name).join('/') : 'Client PC' }}
        </span>
      </div>

      <div class="flex items-center gap-0.5 shrink-0">
        <button type="button" @click="pickFolder" aria-label="Open local folder" v-tooltip="'Open local folder'" class="op-btn">
          <FolderOpen class="w-3.5 h-3.5" />
        </button>
        <button v-if="stack.length > 1" type="button" @click="goUp" aria-label="Parent local folder" v-tooltip="'Up'" class="op-btn">
          <CornerLeftUp class="w-3.5 h-3.5" />
        </button>
        <button v-if="stack.length && !virtualMode" type="button" @click="readCurrentDir" aria-label="Refresh local folder" v-tooltip="'Refresh'" class="op-btn">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        </button>
        <button type="button" @click="prepareUploadAll" :disabled="!stack.length || !entries.length || preparingUpload"
          aria-label="Upload all in current folder"
          v-tooltip="stack.length ? 'Upload all in current folder to Target' : 'Open a local folder first'"
          class="op-btn">
          <Upload class="w-3.5 h-3.5" />
        </button>
        <input ref="folderInput" type="file" webkitdirectory directory multiple class="hidden" @change="onFolderPick" />
      </div>
    </div>

    <div v-if="error" role="alert"
      class="px-2.5 py-1.5 bg-red-50 dark:bg-red-900/20 border-b border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 text-[11px] flex items-center justify-between gap-2 shrink-0">
      <span class="truncate">{{ error }}</span>
      <button type="button" @click="error = ''" aria-label="Dismiss error" class="p-0.5"><X class="w-3 h-3" /></button>
    </div>

    <!-- Body -->
    <div class="flex-1 overflow-y-auto min-h-0" @contextmenu.prevent="openCtx($event, null)">
      <!-- Local Folder Browser (File System Access API) -->
      <template v-if="stack.length">
        <div v-if="!entries.length" class="p-6 text-center text-xs text-slate-400">Empty local folder</div>
        <table v-else class="w-full text-left border-collapse">
          <thead class="sticky top-0 bg-white dark:bg-slate-800 border-b border-slate-100 dark:border-slate-700/70 z-10">
            <tr class="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <th class="py-1.5 pl-2.5 pr-2">Name</th>
              <th class="py-1.5 px-2 text-right w-16">Size</th>
              <th class="py-1.5 pl-1 pr-2.5 text-right w-16">Send</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50 text-xs">
            <tr v-for="e in entries" :key="e.name" class="hover-row" @contextmenu.prevent.stop="openCtx($event, e)">
              <td class="py-1.5 pl-2.5 pr-2 min-w-0">
                <button v-if="e.kind === 'directory'" type="button" @click="enterDir(e.handle)"
                  class="flex items-center gap-1.5 text-left font-medium text-slate-900 dark:text-white hover:underline truncate max-w-full">
                  <Folder class="w-3.5 h-3.5 text-amber-500 shrink-0" />
                  <span class="truncate font-mono text-[12px]">{{ e.name }}</span>
                </button>
                <div v-else class="flex items-center gap-1.5 text-slate-700 dark:text-slate-300 truncate">
                  <FileText class="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  <span class="truncate font-mono text-[12px]">{{ e.name }}</span>
                </div>
              </td>
              <td class="py-1.5 px-2 text-right font-mono text-[11px] text-slate-500 tabular-nums whitespace-nowrap">
                {{ e.kind === 'directory' ? '—' : formatBytes(e.size, 1) }}
              </td>
              <td class="py-1.5 pl-1 pr-2 text-right whitespace-nowrap">
                <button v-if="e.kind === 'file'" type="button" @click="sendFile(e.handle)"
                  :aria-label="`Upload ${e.name} to target`" v-tooltip="'Upload to Target'" class="op-btn">
                  <Upload class="w-3.5 h-3.5" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Empty / Dropzone Fallback -->
      <div v-else class="h-full flex flex-col items-center justify-center p-4 text-center gap-2.5">
        <div class="w-9 h-9 rounded-lg bg-slate-100 dark:bg-slate-700/60 flex items-center justify-center text-slate-500 dark:text-slate-400">
          <HardDrive class="w-4 h-4" />
        </div>
        <div class="space-y-0.5">
          <p class="text-xs font-semibold text-slate-900 dark:text-white">Local Files</p>
          <p class="text-[11px] text-slate-500 dark:text-slate-400 max-w-[240px]">
            Open a local folder to browse &amp; upload files, or drop files here to send to Target.
          </p>
          <p v-if="!fsApiSupported" class="text-[10px] text-amber-600 dark:text-amber-400 max-w-[260px]">
            On HTTP, the browser picker says “Upload” — files stay local in this pane until you click Upload.
          </p>
        </div>
        <div class="flex flex-wrap items-center justify-center gap-2">
          <button v-if="savedLocal" type="button" @click="reopenSavedFolder" class="btn-primary h-8 !text-xs max-w-[260px]">
            <FolderOpen class="w-3.5 h-3.5 shrink-0" />
            <span class="truncate">Reopen {{ savedLocalLabel }}</span>
          </button>
          <button type="button" @click="pickFolder" :class="savedLocal ? 'pagination-btn h-8 flex items-center gap-1.5' : 'btn-primary h-8 !text-xs'">
            <FolderOpen class="w-3.5 h-3.5" /> Open Local Folder
          </button>
        </div>
      </div>
    </div>

    <!-- Right-Click Context Menu -->
    <div v-if="ctx.open" v-click-outside="closeCtx"
      :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }"
      role="menu"
      class="fixed z-50 w-48 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-2xl py-1 text-xs">
      <template v-if="ctx.entry">
        <button v-if="ctx.entry.kind === 'directory'" type="button" role="menuitem" @click="enterDir(ctx.entry.handle); closeCtx()" class="ctx-item">
          <Folder class="w-3.5 h-3.5 text-amber-500" /> <span>Open Folder</span>
        </button>
        <button v-else type="button" role="menuitem" @click="sendFile(ctx.entry.handle); closeCtx()" class="ctx-item">
          <Upload class="w-3.5 h-3.5 text-slate-400" /> <span>Upload to Target</span>
        </button>
      </template>
      <template v-else>
        <button type="button" role="menuitem" @click="pickFolder(); closeCtx()" class="ctx-item">
          <FolderOpen class="w-3.5 h-3.5 text-slate-400" /> <span>Open Local Folder</span>
        </button>
        <button v-if="stack.length && entries.length" type="button" role="menuitem" @click="prepareUploadAll(); closeCtx()" class="ctx-item">
          <Upload class="w-3.5 h-3.5 text-slate-400" /> <span>Upload All in Folder</span>
        </button>
        <button v-if="stack.length && !virtualMode" type="button" role="menuitem" @click="readCurrentDir(); closeCtx()" class="ctx-item">
          <RefreshCw class="w-3.5 h-3.5 text-slate-400" /> <span>Refresh</span>
        </button>
      </template>
    </div>

    <!-- Drop Overlay -->
    <div v-if="dragging"
      class="absolute inset-0 z-20 bg-slate-900/10 dark:bg-white/10 backdrop-blur-[1px] border-2 border-dashed border-slate-900 dark:border-white rounded-lg flex items-center justify-center pointer-events-none">
      <span class="px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-xs font-semibold shadow-lg">
        Drop files to upload to Target
      </span>
    </div>

    <ConfirmationModal
      :isOpen="!!pendingBatch"
      title="Upload folder contents?"
      :message="uploadConfirmMessage"
      confirmText="Upload All"
      @close="pendingBatch = null"
      @confirm="confirmUploadAll"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { FolderOpen, CornerLeftUp, RefreshCw, Upload, Folder, FileText, HardDrive, X } from 'lucide-vue-next'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import { formatBytes } from '@/utils/format'
import { saveLocalFolderState, loadLocalFolderState } from '@/utils/sshFolderStore'

const props = defineProps({
  hostKey: { type: String, default: '' },
  targetCwd: { type: String, default: '.' }
})

const emit = defineEmits(['upload', 'upload-batch'])

const fsApiSupported = typeof window !== 'undefined' && typeof window.showDirectoryPicker === 'function'
const stack = ref([]) // Array of FileSystemDirectoryHandle OR virtual folder nodes { name, children }
const virtualMode = ref(false)
const entries = ref([])
const loading = ref(false)
const error = ref('')
const dragging = ref(false)
const folderInput = ref(null)
const ctx = ref({ open: false, x: 0, y: 0, entry: null })
const savedLocal = ref(null) // { handle, subpath, name }
const preparingUpload = ref(false)
const pendingBatch = ref(null) // { dirs: string[], files: { relDir, file }[], totalBytes: number, folderName: string }

const savedLocalLabel = computed(() => {
  if (!savedLocal.value) return ''
  const parts = [savedLocal.value.name || savedLocal.value.handle?.name || 'Folder', ...(savedLocal.value.subpath || [])]
  return parts.join('/')
})

const uploadConfirmMessage = computed(() => {
  if (!pendingBatch.value) return ''
  const { files, dirs, totalBytes, folderName } = pendingBatch.value
  const dirPart = dirs.length ? ` (${dirs.length} subfolder${dirs.length === 1 ? '' : 's'})` : ''
  return `Upload ${files.length} file${files.length === 1 ? '' : 's'}${dirPart} (${formatBytes(totalBytes, 1)}) from "${folderName}" to "${props.targetCwd}"? Existing files with the same name will be overwritten.`
})

const openCtx = (ev, entry) => {
  ctx.value = {
    open: true,
    x: Math.min(ev.clientX, window.innerWidth - 200),
    y: Math.min(ev.clientY, window.innerHeight - 160),
    entry
  }
}
const closeCtx = () => { ctx.value.open = false }

const sortEntries = (list) =>
  list.sort((a, b) => (a.kind !== b.kind ? (a.kind === 'directory' ? -1 : 1) : a.name.localeCompare(b.name)))

const readCurrentDir = async () => {
  const dir = stack.value[stack.value.length - 1]
  if (!dir) return
  if (virtualMode.value) {
    const list = Array.from(dir.children.values()).map(node => ({
      name: node.name,
      kind: node.kind,
      size: node.kind === 'file' ? node.file.size : 0,
      handle: node
    }))
    entries.value = sortEntries(list)
    return
  }
  loading.value = true
  error.value = ''
  try {
    const list = []
    for await (const handle of dir.values()) {
      let size = 0
      if (handle.kind === 'file') {
        try { size = (await handle.getFile()).size } catch { size = 0 }
      }
      list.push({ name: handle.name, kind: handle.kind, size, handle })
    }
    entries.value = sortEntries(list)
  } catch (e) {
    error.value = e?.message || 'Failed to read local directory'
  } finally {
    loading.value = false
  }
}

const buildVirtualTree = (files) => {
  const firstPath = files[0]?.webkitRelativePath || ''
  const rootName = firstPath.split('/')[0] || 'Folder'
  const root = { name: rootName, kind: 'directory', children: new Map() }
  for (const file of files) {
    const parts = (file.webkitRelativePath || file.name).split('/').filter(Boolean)
    const rel = parts[0] === rootName ? parts.slice(1) : parts
    let cur = root
    for (let i = 0; i < rel.length - 1; i++) {
      const seg = rel[i]
      if (!cur.children.has(seg)) {
        cur.children.set(seg, { name: seg, kind: 'directory', children: new Map() })
      }
      cur = cur.children.get(seg)
    }
    const fname = rel[rel.length - 1] || file.name
    cur.children.set(fname, { name: fname, kind: 'file', file })
  }
  return root
}

const onFolderPick = async (ev) => {
  const files = Array.from(ev.target.files || [])
  ev.target.value = ''
  if (!files.length) return
  error.value = ''
  virtualMode.value = true
  stack.value = [buildVirtualTree(files)]
  await readCurrentDir()
}

const persistCurrentLocal = () => {
  if (virtualMode.value || !stack.value.length || !props.hostKey) return
  const root = stack.value[0]
  const subpath = stack.value.slice(1).map(d => d.name)
  savedLocal.value = { handle: root, subpath, name: root.name }
  saveLocalFolderState(props.hostKey, root, subpath)
}

const openHandleWithSubpath = async (rootHandle, subpath = []) => {
  const nextStack = [rootHandle]
  let cur = rootHandle
  for (const seg of subpath) {
    try {
      cur = await cur.getDirectoryHandle(seg)
      nextStack.push(cur)
    } catch {
      break
    }
  }
  virtualMode.value = false
  stack.value = nextStack
  await readCurrentDir()
}

const restoreSavedLocal = async () => {
  if (!fsApiSupported || !props.hostKey) return
  const saved = await loadLocalFolderState(props.hostKey)
  if (!saved?.handle) {
    savedLocal.value = null
    return
  }
  savedLocal.value = saved
  try {
    let perm = await saved.handle.queryPermission({ mode: 'readwrite' })
    if (perm !== 'granted') perm = await saved.handle.queryPermission({ mode: 'read' })
    if (perm === 'granted') {
      await openHandleWithSubpath(saved.handle, saved.subpath || [])
    }
  } catch {
    /* permission query not supported or handle invalidated */
  }
}

const reopenSavedFolder = async () => {
  if (!savedLocal.value?.handle) return
  error.value = ''
  try {
    let perm = await savedLocal.value.handle.requestPermission({ mode: 'readwrite' })
    if (perm !== 'granted') perm = await savedLocal.value.handle.requestPermission({ mode: 'read' })
    if (perm === 'granted') {
      await openHandleWithSubpath(savedLocal.value.handle, savedLocal.value.subpath || [])
      persistCurrentLocal()
    } else {
      error.value = 'Folder permission was denied.'
    }
  } catch (e) {
    if (e?.name !== 'AbortError') error.value = e?.message || 'Could not reopen local folder'
  }
}

const pickFolder = async () => {
  error.value = ''
  if (!fsApiSupported) {
    folderInput.value?.click()
    return
  }
  try {
    const opts = { mode: 'readwrite' }
    if (savedLocal.value?.handle) opts.startIn = savedLocal.value.handle
    const dir = await window.showDirectoryPicker(opts)
    virtualMode.value = false
    stack.value = [dir]
    await readCurrentDir()
    persistCurrentLocal()
  } catch (e) {
    if (e?.name !== 'AbortError') error.value = e?.message || 'Could not open local folder'
  }
}

const enterDir = async (handle) => {
  stack.value = [...stack.value, handle]
  await readCurrentDir()
  persistCurrentLocal()
}

const goUp = async () => {
  if (stack.value.length <= 1) return
  stack.value = stack.value.slice(0, -1)
  await readCurrentDir()
  persistCurrentLocal()
}

const collectDirRecursive = async (dir, relDir, dirsOut, filesOut) => {
  if (virtualMode.value) {
    for (const node of dir.children.values()) {
      if (node.kind === 'directory') {
        const nextRel = relDir ? `${relDir}/${node.name}` : node.name
        dirsOut.push(nextRel)
        await collectDirRecursive(node, nextRel, dirsOut, filesOut)
      } else {
        filesOut.push({ relDir, file: node.file })
      }
    }
    return
  }
  for await (const handle of dir.values()) {
    if (handle.kind === 'directory') {
      const nextRel = relDir ? `${relDir}/${handle.name}` : handle.name
      dirsOut.push(nextRel)
      await collectDirRecursive(handle, nextRel, dirsOut, filesOut)
    } else {
      const file = await handle.getFile()
      filesOut.push({ relDir, file })
    }
  }
}

const prepareUploadAll = async () => {
  const dir = stack.value[stack.value.length - 1]
  if (!dir || preparingUpload.value) return
  preparingUpload.value = true
  error.value = ''
  try {
    const dirs = []
    const files = []
    await collectDirRecursive(dir, '', dirs, files)
    if (!files.length && !dirs.length) {
      error.value = 'Current local folder is empty.'
      return
    }
    const totalBytes = files.reduce((sum, item) => sum + (item.file?.size || 0), 0)
    pendingBatch.value = { dirs, files, totalBytes, folderName: dir.name }
  } catch (e) {
    error.value = e?.message || 'Failed to scan local folder'
  } finally {
    preparingUpload.value = false
  }
}

const confirmUploadAll = () => {
  if (!pendingBatch.value) return
  const payload = { dirs: pendingBatch.value.dirs, files: pendingBatch.value.files }
  pendingBatch.value = null
  emit('upload-batch', payload)
}

const sendFile = async (handle) => {
  try {
    const file = virtualMode.value ? handle.file : await handle.getFile()
    emit('upload', file)
  } catch (e) {
    error.value = e?.message || 'Failed to read file'
  }
}

const onDrop = (ev) => {
  dragging.value = false
  Array.from(ev.dataTransfer?.files || []).forEach(f => emit('upload', f))
}

onMounted(restoreSavedLocal)
watch(() => props.hostKey, (next, prev) => {
  if (next && next !== prev && !stack.value.length) restoreSavedLocal()
})

// Save a downloaded Blob directly into the open local folder (returns true if saved)
const saveBlob = async (filename, blob) => {
  if (virtualMode.value) return false
  const dir = stack.value[stack.value.length - 1]
  if (!dir) return false
  try {
    const fh = await dir.getFileHandle(filename, { create: true })
    const writable = await fh.createWritable()
    await writable.write(blob)
    await writable.close()
    await readCurrentDir()
    return true
  } catch {
    return false
  }
}

defineExpose({ saveBlob })
</script>

<style scoped>
.op-btn {
  @apply p-1 rounded hover:bg-slate-200/80 dark:hover:bg-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white transition-colors disabled:opacity-40;
}
.ctx-item {
  @apply w-full px-3 py-1.5 flex items-center gap-2 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 transition-colors;
}
</style>
