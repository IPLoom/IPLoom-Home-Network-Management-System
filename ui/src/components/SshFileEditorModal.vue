<template>
  <Dialog
    v-model:visible="visible"
    modal
    :draggable="false"
    :closable="!saving"
    :pt="{
      root: 'w-full max-w-4xl h-[82vh] rounded-lg bg-white dark:bg-slate-900 p-0 text-left shadow-2xl border border-slate-200 dark:border-slate-800 flex flex-col overflow-hidden',
      header: 'hidden',
      content: 'p-0 flex flex-col flex-1 min-h-0'
    }"
  >
    <!-- Header -->
    <div class="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 bg-slate-50/70 dark:bg-slate-900 shrink-0">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="p-1.5 rounded-lg bg-slate-200/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300 shrink-0">
          <FileCode class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <h3 class="text-sm font-semibold text-slate-900 dark:text-white font-mono truncate">{{ file?.name }}</h3>
            <span v-if="isDirty" class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-400 text-[10px] font-semibold">Unsaved</span>
          </div>
          <p class="text-[11px] font-mono text-slate-500 truncate">{{ file?.path }}</p>
        </div>
      </div>

      <div class="flex items-center gap-1.5 shrink-0">
        <button type="button" @click="highlightOn = !highlightOn" :aria-label="highlightOn ? 'Disable syntax highlighting' : 'Enable syntax highlighting'"
          v-tooltip="highlightOn ? `Syntax: ${language}` : 'Plain text'"
          class="btn-action !px-2 !py-1 text-[10px] font-mono font-semibold uppercase"
          :class="highlightOn && language !== 'text' ? '!bg-slate-900 !text-white dark:!bg-white dark:!text-slate-900' : ''">
          {{ language }}
        </button>
        <button type="button" @click="wordWrap = !wordWrap" :aria-label="wordWrap ? 'Disable word wrap' : 'Enable word wrap'"
          v-tooltip="wordWrap ? 'Word wrap: On' : 'Word wrap: Off'"
          class="btn-action !p-1.5" :class="wordWrap ? '!bg-slate-900 !text-white dark:!bg-white dark:!text-slate-900' : ''">
          <WrapText class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="toggleFind" aria-label="Find in file" v-tooltip="'Find (Ctrl+F)'"
          class="btn-action !p-1.5" :class="findOpen ? '!bg-slate-900 !text-white dark:!bg-white dark:!text-slate-900' : ''">
          <Search class="w-3.5 h-3.5" />
        </button>
        <button type="button" @click="save" :disabled="saving || loading || !isDirty || !!binaryError"
          class="btn-primary h-8 px-3">
          <Loader2 v-if="saving" class="w-3.5 h-3.5 animate-spin" />
          <Save v-else class="w-3.5 h-3.5" />
          <span>Save</span>
        </button>
        <button type="button" aria-label="Close editor" @click="close"
          class="p-1.5 text-slate-400 hover:text-slate-700 dark:hover:text-white rounded-lg hover:bg-slate-200/70 dark:hover:bg-slate-800 transition-colors">
          <X class="w-4 h-4" />
        </button>
      </div>
    </div>

    <!-- Find / Go-To-Line Bar -->
    <div v-if="findOpen"
      class="px-4 py-2 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 flex flex-wrap items-center gap-2 shrink-0">
      <Search class="w-3.5 h-3.5 text-slate-400 shrink-0" />
      <input ref="findInput" v-model="findQuery" type="text" placeholder="Find text…"
        @keydown.enter.prevent="findNext"
        class="box-input h-7 !py-0.5 !text-xs font-mono max-w-[200px]" />
      <button type="button" @click="findNext" class="pagination-btn h-7 !py-0 !px-2.5">Next</button>
      <span v-if="findQuery" class="text-[11px] font-mono text-slate-500 tabular-nums">{{ matchCount }} matches</span>

      <div class="h-4 w-px bg-slate-200 dark:bg-slate-700 mx-1"></div>
      <form @submit.prevent="goToLine" class="flex items-center gap-1.5">
        <input v-model.number="jumpLine" type="number" min="1" :max="lineCount" placeholder="Line #"
          class="box-input h-7 !py-0.5 !text-xs font-mono !w-20 tabular-nums" />
        <button type="submit" class="pagination-btn h-7 !py-0 !px-2">Go</button>
      </form>

      <button type="button" @click="findOpen = false" aria-label="Close find" class="ml-auto p-1 text-slate-400 hover:text-slate-700 dark:hover:text-white">
        <X class="w-3.5 h-3.5" />
      </button>
    </div>

    <!-- Unsaved Discard Guard -->
    <div v-if="confirmDiscard" role="alert"
      class="px-4 py-2 bg-amber-50 dark:bg-amber-900/20 border-b border-amber-200 dark:border-amber-800/50 text-amber-800 dark:text-amber-300 text-xs flex items-center justify-between gap-2 shrink-0">
      <span class="font-medium">You have unsaved changes. Discard them?</span>
      <div class="flex items-center gap-1.5">
        <button type="button" @click="confirmDiscard = false" class="pagination-btn h-7 !py-0 !px-2.5">Keep Editing</button>
        <button type="button" @click="forceClose" class="px-2.5 h-7 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold">Discard</button>
      </div>
    </div>

    <!-- Error -->
    <div v-if="error || binaryError" role="alert"
      class="px-4 py-2 bg-red-50 dark:bg-red-900/20 border-b border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 text-xs font-medium shrink-0">
      {{ binaryError || error }}
    </div>

    <!-- Editor Body (Synced Line Gutter + Highlight Overlay + Transparent Textarea) -->
    <div class="flex-1 min-h-0 relative bg-white dark:bg-slate-950 flex overflow-hidden">
      <div v-if="loading" class="flex-1 flex items-center justify-center gap-2 text-xs text-slate-500">
        <Loader2 class="w-4 h-4 animate-spin" /> Loading file…
      </div>
      <template v-else-if="!binaryError">
        <!-- Line Number Gutter -->
        <div ref="gutterEl" aria-hidden="true"
          class="py-3 px-2.5 bg-slate-50 dark:bg-slate-900/60 border-r border-slate-200/80 dark:border-slate-800 text-right font-mono text-[12.5px] leading-[1.6] text-slate-400 dark:text-slate-600 select-none overflow-hidden shrink-0 tabular-nums min-w-[3rem]">
          <div v-for="n in lineCount" :key="n">{{ n }}</div>
        </div>

        <!-- Code Surface -->
        <div class="flex-1 min-w-0 relative overflow-hidden">
          <pre
            v-if="useHighlight"
            ref="preEl"
            aria-hidden="true"
            class="editor-layer pointer-events-none text-slate-900 dark:text-slate-100 overflow-hidden m-0"
            :class="wordWrap ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'"
            v-html="highlightedHtml + '\n'"
          ></pre>
          <textarea
            ref="editorEl"
            v-model="content"
            spellcheck="false"
            :wrap="wordWrap ? 'soft' : 'off'"
            @scroll="syncScroll"
            @keydown="onKeydown"
            class="editor-layer bg-transparent outline-none resize-none overflow-auto caret-slate-900 dark:caret-white"
            :class="[
              wordWrap ? 'whitespace-pre-wrap break-words' : 'whitespace-pre',
              useHighlight ? 'text-transparent selection:bg-slate-900/20 dark:selection:bg-white/25' : 'text-slate-900 dark:text-slate-100'
            ]"
          ></textarea>
        </div>
      </template>
    </div>

    <!-- Footer Status Bar -->
    <div class="px-4 py-1.5 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900 flex items-center justify-between text-[11px] font-mono text-slate-500 shrink-0">
      <span>{{ lineCount }} lines · {{ content.length.toLocaleString() }} chars · UTF-8</span>
      <span>Ctrl+S save · Ctrl+F find · Tab indents</span>
    </div>
  </Dialog>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import Dialog from 'primevue/dialog'
import { FileCode, WrapText, Search, Save, Loader2, X } from 'lucide-vue-next'
import api from '@/utils/api'
import { detectLanguage, highlightCode } from '@/utils/syntaxHighlight'

const MAX_EDIT_BYTES = 2 * 1024 * 1024 // 2 MB text editor cap
const MAX_HIGHLIGHT_CHARS = 120000 // Disable live highlighting on very large files for RPi/browser smoothness

const props = defineProps({
  sessionId: { type: String, default: '' },
  file: { type: Object, default: null } // { name, path, size }
})
const emit = defineEmits(['close', 'saved'])

const visible = computed({
  get: () => !!props.file,
  set: (v) => { if (!v) close() }
})

const loading = ref(false)
const saving = ref(false)
const error = ref('')
const binaryError = ref('')
const original = ref('')
const content = ref('')
const wordWrap = ref(false)
const highlightOn = ref(true)
const editorEl = ref(null)
const preEl = ref(null)
const gutterEl = ref(null)

const findOpen = ref(false)
const findQuery = ref('')
const jumpLine = ref(null)
const findInput = ref(null)
const confirmDiscard = ref(false)

const language = computed(() => detectLanguage(props.file?.name || ''))
const useHighlight = computed(() => highlightOn.value && language.value !== 'text' && content.value.length <= MAX_HIGHLIGHT_CHARS)
const highlightedHtml = computed(() => (useHighlight.value ? highlightCode(content.value, language.value) : ''))

const isDirty = computed(() => content.value !== original.value)
const lineCount = computed(() => (content.value ? content.value.split('\n').length : 1))
const matchCount = computed(() => {
  if (!findQuery.value) return 0
  const hay = content.value.toLowerCase()
  const needle = findQuery.value.toLowerCase()
  let count = 0, pos = 0
  while ((pos = hay.indexOf(needle, pos)) !== -1) { count++; pos += needle.length }
  return count
})

const syncScroll = () => {
  const el = editorEl.value
  if (!el) return
  if (gutterEl.value) gutterEl.value.scrollTop = el.scrollTop
  if (preEl.value) {
    preEl.value.scrollTop = el.scrollTop
    preEl.value.scrollLeft = el.scrollLeft
  }
}

const loadFile = async () => {
  if (!props.file || !props.sessionId) return
  loading.value = true
  error.value = ''
  binaryError.value = ''
  confirmDiscard.value = false
  content.value = ''
  original.value = ''
  try {
    if (props.file.size > MAX_EDIT_BYTES) {
      binaryError.value = 'File exceeds 2 MB in-browser editor limit. Use Download instead.'
      return
    }
    const res = await api.get(`/ssh/sftp/${props.sessionId}/download`, {
      params: { path: props.file.path },
      responseType: 'arraybuffer'
    })
    const bytes = new Uint8Array(res.data)
    const probeLen = Math.min(bytes.length, 8192)
    for (let i = 0; i < probeLen; i++) {
      if (bytes[i] === 0) {
        binaryError.value = 'Binary file cannot be edited as text. Use Download instead.'
        return
      }
    }
    const text = new TextDecoder('utf-8', { fatal: false }).decode(bytes)
    content.value = text
    original.value = text
  } catch (e) {
    error.value = e.response?.data?.detail || 'Failed to read remote file.'
  } finally {
    loading.value = false
  }
}

const save = async () => {
  if (!props.file || !props.sessionId || saving.value) return
  saving.value = true
  error.value = ''
  try {
    const parentDir = props.file.path.replace(/\/[^/]+$/, '') || '/'
    const formData = new FormData()
    formData.append('file', new File([content.value], props.file.name, { type: 'text/plain' }))
    await api.post(`/ssh/sftp/${props.sessionId}/upload`, formData, {
      params: { path: parentDir },
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    original.value = content.value
    confirmDiscard.value = false
    emit('saved')
  } catch (e) {
    error.value = e.response?.data?.detail || 'Failed to save file.'
  } finally {
    saving.value = false
  }
}

const toggleFind = async () => {
  findOpen.value = !findOpen.value
  if (findOpen.value) {
    await nextTick()
    findInput.value?.focus()
  }
}

const findNext = () => {
  const el = editorEl.value
  if (!el || !findQuery.value) return
  const hay = content.value.toLowerCase()
  const needle = findQuery.value.toLowerCase()
  const start = el.selectionEnd || 0
  let idx = hay.indexOf(needle, start)
  if (idx === -1) idx = hay.indexOf(needle, 0)
  if (idx !== -1) {
    el.focus()
    el.setSelectionRange(idx, idx + needle.length)
  }
}

const goToLine = () => {
  const el = editorEl.value
  if (!el || !jumpLine.value) return
  const target = Math.max(1, Math.min(lineCount.value, Number(jumpLine.value)))
  const lines = content.value.split('\n')
  let offset = 0
  for (let i = 0; i < target - 1; i++) offset += lines[i].length + 1
  el.focus()
  el.setSelectionRange(offset, offset + (lines[target - 1]?.length || 0))
  const lineHeight = 20
  el.scrollTop = Math.max(0, (target - 5) * lineHeight)
  syncScroll()
}

const onKeydown = (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    if (isDirty.value && !saving.value) save()
    return
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f') {
    e.preventDefault()
    findOpen.value = true
    nextTick(() => findInput.value?.focus())
    return
  }
  if (e.key === 'Tab') {
    e.preventDefault()
    const el = editorEl.value
    const s = el.selectionStart
    const end = el.selectionEnd
    content.value = content.value.slice(0, s) + '  ' + content.value.slice(end)
    nextTick(() => el.setSelectionRange(s + 2, s + 2))
  }
}

const forceClose = () => {
  confirmDiscard.value = false
  findOpen.value = false
  emit('close')
}

const close = () => {
  if (saving.value) return
  if (isDirty.value) {
    confirmDiscard.value = true
    return
  }
  forceClose()
}

watch(() => props.file, (f) => { if (f) loadFile() }, { immediate: true })
</script>

<style scoped>
.editor-layer {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  padding: 0.75rem 1rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12.5px;
  line-height: 1.6;
  tab-size: 2;
}

.editor-layer :deep(.tok-com) { color: #64748b; font-style: italic; }
.editor-layer :deep(.tok-str) { color: #059669; }
.editor-layer :deep(.tok-key) { color: #0284c7; font-weight: 600; }
.editor-layer :deep(.tok-num) { color: #d97706; }
.editor-layer :deep(.tok-kw)  { color: #7c3aed; font-weight: 600; }

:global(.dark) .editor-layer :deep(.tok-com) { color: #64748b; }
:global(.dark) .editor-layer :deep(.tok-str) { color: #34d399; }
:global(.dark) .editor-layer :deep(.tok-key) { color: #38bdf8; }
:global(.dark) .editor-layer :deep(.tok-num) { color: #fbbf24; }
:global(.dark) .editor-layer :deep(.tok-kw)  { color: #c084fc; }
</style>
