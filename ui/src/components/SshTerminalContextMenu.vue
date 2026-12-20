<template>
  <div v-if="open" v-click-outside="close" :style="{ left: pos.x + 'px', top: pos.y + 'px' }" role="menu"
    class="fixed z-50 w-52 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-2xl py-1 text-xs">
    <button type="button" role="menuitem" :disabled="!hasSelection" @click="$emit('copy'); close()"
      class="ctx-item disabled:opacity-40 disabled:cursor-not-allowed">
      <Copy class="w-3.5 h-3.5 text-slate-400" />
      <span>Copy Selection</span>
    </button>
    <button type="button" role="menuitem" :disabled="!connected" @click="$emit('paste'); close()"
      class="ctx-item disabled:opacity-40 disabled:cursor-not-allowed">
      <ClipboardPaste class="w-3.5 h-3.5 text-slate-400" />
      <span>Paste</span>
    </button>
    <button type="button" role="menuitem" @click="$emit('clear'); close()" class="ctx-item">
      <Trash2 class="w-3.5 h-3.5 text-slate-400" />
      <span>Clear Terminal</span>
    </button>

    <template v-if="connected">
      <div class="my-1 border-t border-slate-100 dark:border-slate-700/70"></div>

      <!-- Quick Commands Fan-Out Trigger -->
      <div class="relative" @mouseenter="subOpen = true" @mouseleave="subOpen = false">
        <button type="button" role="menuitem" aria-haspopup="menu" :aria-expanded="subOpen"
          @click="subOpen = !subOpen"
          class="ctx-item justify-between">
          <span class="flex items-center gap-2">
            <Zap class="w-3.5 h-3.5 text-slate-400" />
            <span>Quick Commands</span>
          </span>
          <ChevronRight class="w-3.5 h-3.5 text-slate-400" />
        </button>

        <!-- Fan-Out Submenu -->
        <div v-if="subOpen" role="menu"
          class="absolute top-0 w-72 max-h-[420px] flex flex-col rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-2xl overflow-hidden"
          :class="flipLeft ? 'right-full mr-1' : 'left-full ml-1'">
          <div class="px-3 py-1.5 border-b border-slate-100 dark:border-slate-700/70 flex items-center justify-between shrink-0">
            <span class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Insert into prompt</span>
            <button type="button" @click.stop="startAdd"
              class="text-[11px] font-semibold text-slate-700 dark:text-slate-200 hover:underline flex items-center gap-0.5">
              <Plus class="w-3 h-3" /> {{ adding ? 'Cancel' : 'New' }}
            </button>
          </div>

          <!-- Search Filter (matches anywhere in name or command) -->
          <div class="px-2.5 py-1.5 border-b border-slate-100 dark:border-slate-700/70 shrink-0" @click.stop>
            <div class="relative">
              <Search class="w-3 h-3 text-slate-400 absolute left-2 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input ref="searchInput" v-model="query" type="text" aria-label="Search quick commands"
                placeholder="Search commands…"
                class="w-full h-7 pl-6 pr-6 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded text-xs text-slate-900 dark:text-white placeholder-slate-400 outline-none focus:border-slate-900 dark:focus:border-slate-300" />
              <button v-if="query" type="button" @click="query = ''" aria-label="Clear search"
                class="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:hover:text-white">
                <X class="w-3 h-3" />
              </button>
            </div>
          </div>

          <form v-if="adding" @submit.prevent="saveSnippet" @click.stop
            class="p-2.5 border-b border-slate-100 dark:border-slate-700/70 bg-slate-50 dark:bg-slate-900/50 space-y-1.5 shrink-0">
            <input v-model="form.name" type="text" placeholder="Label (e.g. Tail logs)" class="box-input h-7 !text-xs" required />
            <input v-model="form.command" type="text" placeholder="Command" class="box-input h-7 !text-xs font-mono" required />
            <button type="submit" :disabled="saving" class="btn-primary w-full h-7 !text-[11px]">Save Command</button>
          </form>

          <div class="overflow-y-auto thin-scroll divide-y divide-slate-100 dark:divide-slate-700/60">
            <div v-if="filteredSaved.length" class="py-1">
              <div class="px-3 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">Saved ({{ filteredSaved.length }})</div>
              <div v-for="s in filteredSaved" :key="s.id" class="group flex items-center hover-row">
                <button type="button" role="menuitem" @click="insert(s.command)" class="flex-1 min-w-0 text-left px-3 py-1.5">
                  <div class="text-xs font-medium text-slate-900 dark:text-white truncate">{{ s.name }}</div>
                  <div class="text-[10px] font-mono text-slate-500 truncate">{{ s.command }}</div>
                </button>
                <button type="button" @click.stop="removeSnippet(s.id)" :aria-label="`Delete ${s.name}`"
                  class="mr-2 p-1 rounded text-slate-400 hover:text-red-600 hover:bg-red-500/10 opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity">
                  <Trash2 class="w-3 h-3" />
                </button>
              </div>
            </div>

            <div v-if="filteredBuiltins.length" class="py-1">
              <div class="px-3 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">Built-in ({{ filteredBuiltins.length }})</div>
              <button v-for="b in filteredBuiltins" :key="b.name" type="button" role="menuitem" @click="insert(b.command)"
                class="w-full text-left px-3 py-1.5 hover-row">
                <div class="text-xs font-medium text-slate-900 dark:text-white truncate">{{ b.name }}</div>
                <div class="text-[10px] font-mono text-slate-500 truncate">{{ b.command }}</div>
              </button>
            </div>

            <div v-if="!filteredSaved.length && !filteredBuiltins.length" class="p-4 text-center text-xs text-slate-400">
              No matching commands
            </div>
          </div>
        </div>
      </div>

      <!-- Quick "Save selection as command" shortcut when text is selected -->
      <button v-if="hasSelection" type="button" role="menuitem" @click="saveSelectionAsCommand" class="ctx-item">
        <BookmarkPlus class="w-3.5 h-3.5 text-slate-400" />
        <span>Save Selection as Command</span>
      </button>
    </template>
  </div>
</template>

<script setup>
import { ref, reactive, computed } from 'vue'
import { Copy, ClipboardPaste, Trash2, Zap, ChevronRight, Plus, BookmarkPlus, Search, X } from 'lucide-vue-next'
import api from '@/utils/api'
import { BUILTIN_SSH_SNIPPETS as builtins } from '@/config/sshSnippets'

const props = defineProps({
  connected: { type: Boolean, default: false }
})
const emit = defineEmits(['copy', 'paste', 'clear', 'insert'])

const open = ref(false)
const subOpen = ref(false)
const flipLeft = ref(false)
const hasSelection = ref(false)
const selectedText = ref('')
const pos = reactive({ x: 0, y: 0 })

const saved = ref([])
const query = ref('')
const searchInput = ref(null)
const adding = ref(false)
const saving = ref(false)
const form = reactive({ name: '', command: '' })

const matchesQuery = (item, q) =>
  item.name.toLowerCase().includes(q) || item.command.toLowerCase().includes(q)

const filteredSaved = computed(() => {
  const q = query.value.trim().toLowerCase()
  const sorted = [...saved.value].sort((a, b) => a.name.localeCompare(b.name))
  return q ? sorted.filter(s => matchesQuery(s, q)) : sorted
})

const filteredBuiltins = computed(() => {
  const q = query.value.trim().toLowerCase()
  return q ? builtins.filter(b => matchesQuery(b, q)) : builtins
})

const fetchSnippets = async () => {
  try { saved.value = (await api.get('/ssh/snippets')).data } catch { /* ignore */ }
}

const show = (ev, selection = '') => {
  const menuW = 208
  const subW = 296
  const menuH = 190
  pos.x = Math.min(ev.clientX, window.innerWidth - menuW - 8)
  pos.y = Math.min(ev.clientY, window.innerHeight - menuH - 8)
  flipLeft.value = pos.x + menuW + subW > window.innerWidth - 8
  selectedText.value = selection.trim()
  hasSelection.value = !!selection
  query.value = ''
  subOpen.value = false
  adding.value = false
  open.value = true
  if (props.connected) fetchSnippets()
}

const close = () => {
  open.value = false
  subOpen.value = false
  adding.value = false
}

const insert = (cmd) => {
  emit('insert', cmd)
  close()
}

const startAdd = () => {
  adding.value = !adding.value
  if (adding.value) { form.name = ''; form.command = '' }
}

const saveSelectionAsCommand = () => {
  form.name = ''
  form.command = selectedText.value
  subOpen.value = true
  adding.value = true
}

const saveSnippet = async () => {
  saving.value = true
  try {
    await api.post('/ssh/snippets', { name: form.name, command: form.command })
    form.name = ''
    form.command = ''
    adding.value = false
    await fetchSnippets()
  } finally { saving.value = false }
}

const removeSnippet = async (id) => {
  try {
    await api.delete(`/ssh/snippets/${id}`)
    await fetchSnippets()
  } catch { /* ignore */ }
}

defineExpose({ show, close })
</script>

<style scoped>
.ctx-item {
  @apply w-full px-3 py-1.5 flex items-center gap-2 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 transition-colors;
}
.thin-scroll { scrollbar-width: thin; scrollbar-color: rgba(148,163,184,0.35) transparent; }
.thin-scroll::-webkit-scrollbar { width: 5px; }
.thin-scroll::-webkit-scrollbar-thumb { background: rgba(148,163,184,0.35); border-radius: 9999px; }
</style>
