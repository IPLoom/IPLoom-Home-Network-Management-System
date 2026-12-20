<template>
  <div class="card-base !p-0">
    <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg text-slate-700 dark:text-slate-300">
          <Fingerprint class="w-4 h-4" />
        </div>
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Port Lookup Rules</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400">Define how devices are classified by open ports, hostname, or vendor ({{ rules.length }} rules)</p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <div class="relative w-48 sm:w-56">
          <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input v-model="ruleSearch" type="text" placeholder="Filter rules..."
            class="w-full h-8 pl-8 pr-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-white placeholder-slate-400 outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20" />
        </div>
        <button @click="openAddRule"
          class="h-8 px-3 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors shrink-0">
          <Plus class="w-3.5 h-3.5" />
          <span>Add Rule</span>
        </button>
      </div>
    </div>

    <div class="p-4">
      <div v-if="rulesLoading" class="flex items-center justify-center py-10 gap-2.5">
        <Loader2 class="w-5 h-5 animate-spin text-slate-400" />
        <span class="text-xs text-slate-500">Loading lookup rules...</span>
      </div>
      <div v-else-if="filteredRules.length === 0" class="text-center py-10 border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
        <Search class="w-6 h-6 text-slate-300 dark:text-slate-600 mx-auto mb-2" />
        <p class="text-xs font-medium text-slate-600 dark:text-slate-300">{{ ruleSearch ? 'No matching rules' : 'No rules configured' }}</p>
        <p class="text-[11px] text-slate-400 mt-0.5">{{ ruleSearch ? 'Try a different search term.' : 'Add a rule to classify devices automatically.' }}</p>
      </div>
      <div v-else class="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200/80 dark:border-slate-700/80 rounded-lg overflow-hidden">
        <div v-for="rule in filteredRules" :key="rule.id"
          class="px-3.5 py-2.5 bg-white dark:bg-slate-900/40 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="p-2 bg-slate-100 dark:bg-slate-800 rounded-lg text-slate-700 dark:text-slate-300 shrink-0">
              <component :is="getIconComponent(rule.icon)" class="w-4 h-4" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap">
                <span class="text-[13px] font-semibold text-slate-900 dark:text-white truncate">{{ rule.name }}</span>
                <span v-if="rule.is_builtin"
                  class="px-1.5 py-0.5 bg-slate-100 dark:bg-slate-800 text-[10px] font-medium text-slate-500 dark:text-slate-400 rounded">System</span>
                <span class="px-1.5 py-0.5 bg-slate-100 dark:bg-slate-800 text-[10px] font-semibold text-slate-700 dark:text-slate-300 rounded tabular-nums">
                  P{{ rule.priority }}
                </span>
              </div>
              <div class="flex flex-wrap gap-1.5 mt-1">
                <span v-if="rule.pattern_hostname"
                  class="px-1.5 py-0.5 bg-blue-500/10 text-blue-600 dark:text-blue-400 rounded text-[10px] font-mono">
                  host: {{ rule.pattern_hostname }}
                </span>
                <span v-if="rule.pattern_vendor"
                  class="px-1.5 py-0.5 bg-purple-500/10 text-purple-600 dark:text-purple-400 rounded text-[10px] font-mono">
                  vendor: {{ rule.pattern_vendor }}
                </span>
                <span v-if="rule.ports && rule.ports.length"
                  class="px-1.5 py-0.5 bg-amber-500/10 text-amber-600 dark:text-amber-400 rounded text-[10px] font-mono">
                  ports: {{ rule.ports.join(', ') }}
                </span>
              </div>
            </div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button @click="editRule(rule)" aria-label="Edit rule"
              class="p-1.5 text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
              v-tooltip="'Edit Rule'">
              <Pencil class="w-3.5 h-3.5" />
            </button>
            <button v-if="!rule.is_builtin" @click="requestDeleteRule(rule)" aria-label="Delete rule"
              class="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-500/10 rounded-lg transition-colors"
              v-tooltip="'Delete Rule'">
              <Trash class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Rule Form Modal (PrimeVue Dialog) -->
    <Dialog
      v-model:visible="isRuleFormOpen"
      modal
      dismissableMask
      :closable="false"
      :draggable="false"
      :pt="{
        root: 'relative bg-white dark:bg-slate-900 rounded-lg shadow-2xl max-w-lg w-full p-5 border border-slate-200 dark:border-slate-800 mx-4',
        header: 'hidden',
        content: 'p-0'
      }"
    >
          <div class="flex items-center justify-between pb-3 mb-4 border-b border-slate-100 dark:border-slate-800">
            <h3 class="text-base font-semibold text-slate-900 dark:text-white">{{ editingRule ? 'Edit' : 'Create' }} Classification Rule</h3>
            <button @click="isRuleFormOpen = false" aria-label="Close modal" class="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg">
              <X class="w-4 h-4" />
            </button>
          </div>

          <div class="space-y-3.5">
            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Rule Name</label>
              <InputText v-model="ruleForm.name" type="text" placeholder="e.g. My Custom Router" class="box-input" />
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Device Type</label>
                <Select v-model="ruleForm.device_type" :options="deviceTypes" class="w-full text-sm"
                  :pt="{ root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none' } }" />
              </div>
              <div>
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Priority</label>
                <InputText v-model.number="ruleForm.priority" type="number" class="box-input tabular-nums" />
              </div>
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Hostname Pattern (Regex)</label>
              <InputText v-model="ruleForm.pattern_hostname" type="text" placeholder="e.g. asus-.*" class="box-input font-mono text-xs" />
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Vendor Pattern (Regex)</label>
              <InputText v-model="ruleForm.pattern_vendor" type="text" placeholder="e.g. huawei|zte" class="box-input font-mono text-xs" />
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Ports (Comma separated)</label>
              <InputText v-model="portInput" type="text" placeholder="e.g. 80, 443, 8080" class="box-input font-mono text-xs" />
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5">Icon</label>
              <div class="grid grid-cols-7 gap-1.5 p-2.5 bg-slate-50 dark:bg-slate-800/50 rounded-lg border border-slate-200 dark:border-slate-700 max-h-36 overflow-y-auto overflow-x-hidden custom-scrollbar">
                <button v-for="icon in availableIcons" :key="icon" aria-label="Select icon" @click="ruleForm.icon = icon"
                  class="p-2 rounded-lg transition-colors flex items-center justify-center border border-transparent"
                  :class="ruleForm.icon === icon ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900' : 'hover:bg-white dark:hover:bg-slate-800 text-slate-400'">
                  <component :is="getIconComponent(icon)" class="w-4 h-4" />
                </button>
              </div>
            </div>

            <div class="flex gap-2 pt-2">
              <button @click="isRuleFormOpen = false" :disabled="savingRule"
                class="flex-1 h-9 px-4 border border-slate-200 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-50">Cancel</button>
              <button @click="saveRule" :disabled="savingRule"
                class="flex-1 h-9 px-4 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 flex items-center justify-center gap-1.5">
                <Loader2 v-if="savingRule" class="w-3.5 h-3.5 animate-spin" />
                <span>{{ savingRule ? 'Saving...' : 'Save Rule' }}</span>
              </button>
            </div>
          </div>
    </Dialog>

    <ConfirmationModal
      :is-open="!!ruleToDelete"
      title="Delete Classification Rule"
      :message="`Delete rule '${ruleToDelete?.name || ''}'? Devices will no longer match this custom rule.`"
      confirm-text="Delete Rule"
      type="danger"
      :loading="deletingRule"
      @close="ruleToDelete = null"
      @confirm="confirmDeleteRule"
    />
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import api from '@/utils/api'
import { getIcon as getIconComponent } from '@/utils/icons'
import { useNotifications } from '@/composables/useNotifications'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import { Fingerprint, Search, Plus, Loader2, Pencil, Trash, X } from 'lucide-vue-next'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import Dialog from 'primevue/dialog'

const { notifySuccess, notifyError } = useNotifications()

const rules = ref([])
const rulesLoading = ref(false)
const ruleSearch = ref('')
const isRuleFormOpen = ref(false)
const editingRule = ref(null)
const portInput = ref('')

const emptyRule = {
  name: '',
  pattern_hostname: '',
  pattern_vendor: '',
  ports: [],
  device_type: 'Generic',
  icon: 'help-circle',
  priority: 100
}
const ruleForm = reactive({ ...emptyRule })

const deviceTypes = [
  'Smartphone', 'Tablet', 'Laptop', 'Desktop', 'Server',
  'Router/Gateway', 'Network Bridge', 'Switch', 'Access Point',
  'TV/Entertainment', 'IoT Device', 'Smart Bulb', 'Smart Plug/Switch',
  'Microcontroller', 'Security Camera', 'Sensor', 'Audio/Speaker',
  'Streaming Device', 'Printer', 'NAS/Storage', 'Game Console',
  'Media Server', 'Home Automation', 'Generic'
]

const availableIcons = [
  'smartphone', 'tablet', 'laptop', 'monitor', 'server', 'router', 'network',
  'layers', 'rss', 'tv', 'cpu', 'lightbulb', 'plug', 'microchip', 'camera',
  'waves', 'speaker', 'play', 'printer', 'hard-drive', 'gamepad-2',
  'play-circle', 'home', 'settings', 'shield-check', 'help-circle'
]

const filteredRules = computed(() => {
  const q = ruleSearch.value.trim().toLowerCase()
  if (!q) return rules.value
  return rules.value.filter(r =>
    r.name?.toLowerCase().includes(q) ||
    r.pattern_hostname?.toLowerCase().includes(q) ||
    r.pattern_vendor?.toLowerCase().includes(q) ||
    (r.ports && r.ports.join(',').includes(q))
  )
})

const fetchRules = async () => {
  rulesLoading.value = true
  try {
    const res = await api.get('/classification/')
    rules.value = res.data || []
  } catch (e) {
    notifyError('Failed to fetch classification rules')
  } finally {
    rulesLoading.value = false
  }
}

const openAddRule = () => {
  editingRule.value = null
  Object.assign(ruleForm, emptyRule)
  portInput.value = ''
  isRuleFormOpen.value = true
}

const editRule = (rule) => {
  editingRule.value = rule
  Object.assign(ruleForm, {
    name: rule.name,
    pattern_hostname: rule.pattern_hostname || '',
    pattern_vendor: rule.pattern_vendor || '',
    device_type: rule.device_type || 'Generic',
    icon: rule.icon || 'help-circle',
    priority: rule.priority ?? 100
  })
  portInput.value = (rule.ports || []).join(', ')
  isRuleFormOpen.value = true
}

const savingRule = ref(false)
const deletingRule = ref(false)
const ruleToDelete = ref(null)

const saveRule = async () => {
  if (!ruleForm.name?.trim()) {
    notifyError('Rule name is required')
    return
  }
  for (const [label, pat] of [['Hostname pattern', ruleForm.pattern_hostname], ['Vendor pattern', ruleForm.pattern_vendor]]) {
    if (pat) {
      try { new RegExp(pat) } catch {
        notifyError(`${label} is not a valid regex`)
        return
      }
    }
  }
  const ports = portInput.value
    .split(',')
    .map(p => parseInt(p.trim(), 10))
    .filter(p => !isNaN(p) && p > 0)

  const payload = { ...ruleForm, name: ruleForm.name.trim(), ports }
  savingRule.value = true
  try {
    if (editingRule.value) {
      await api.put(`/classification/${editingRule.value.id}`, payload)
      notifySuccess('Rule updated')
    } else {
      await api.post('/classification/', payload)
      notifySuccess('Rule created')
    }
    isRuleFormOpen.value = false
    await fetchRules()
  } catch (e) {
    notifyError('Failed to save rule')
  } finally {
    savingRule.value = false
  }
}

const requestDeleteRule = (rule) => {
  ruleToDelete.value = rule
}

const confirmDeleteRule = async () => {
  if (!ruleToDelete.value) return
  deletingRule.value = true
  try {
    await api.delete(`/classification/${ruleToDelete.value.id}`)
    notifySuccess('Rule deleted')
    ruleToDelete.value = null
    await fetchRules()
  } catch (e) {
    notifyError('Failed to delete rule')
  } finally {
    deletingRule.value = false
  }
}

onMounted(fetchRules)
</script>
