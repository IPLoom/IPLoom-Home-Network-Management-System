<template>
  <Dialog
    v-model:visible="visible"
    modal
    :draggable="false"
    :closable="!isSaving"
    :pt="{
      root: 'w-full max-w-lg rounded-lg bg-white dark:bg-slate-900 p-5 shadow-2xl border border-slate-200 dark:border-slate-800 max-h-[92vh] overflow-y-auto flex flex-col',
      header: 'hidden',
      content: 'p-0 flex flex-col gap-4'
    }"
  >
    <!-- Compact Header: Icon + Brand Badge + Inline Name & IP -->
    <div class="flex items-center gap-3 pb-3 border-b border-slate-100 dark:border-slate-800">
      <div class="relative shrink-0">
        <button type="button" @click="toggleIconPopover($event)" aria-label="Change device icon" v-tooltip="'Change icon'"
          class="h-12 w-12 rounded-lg bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:border-slate-400 dark:hover:border-slate-500 flex items-center justify-center transition-colors cursor-pointer">
          <img v-if="form.icon && form.icon.startsWith('/static/')" :src="form.icon" class="h-7 w-7 object-contain" />
          <component v-else :is="getIcon(form.icon || 'help-circle')" class="h-6 w-6 text-slate-600 dark:text-slate-300" />
        </button>
        <button type="button" @click="toggleBrandIconPopover($event)" aria-label="Change brand logo" v-tooltip="'Change brand logo'"
          class="absolute -bottom-1.5 -right-1.5 h-6 w-6 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-sm flex items-center justify-center hover:border-slate-400 transition-colors cursor-pointer">
          <img v-if="form.brand_icon" :src="form.brand_icon" class="h-4 w-4 object-contain" />
          <Pencil v-else class="h-3 w-3 text-slate-400" />
        </button>
      </div>

      <div class="flex-1 min-w-0">
        <input v-model="form.display_name" type="text" placeholder="Device display name…"
          class="w-full bg-transparent border-none text-base font-semibold text-slate-900 dark:text-white focus:outline-none p-0 placeholder:text-slate-400" />
        <div class="flex items-center gap-2 text-[11px] font-mono text-slate-500 dark:text-slate-400 mt-0.5">
          <span>{{ device?.ip }}</span>
          <span v-if="device?.mac" class="opacity-60">· {{ device.mac }}</span>
        </div>
      </div>

      <button type="button" @click="closeModal" :disabled="isSaving" aria-label="Close modal"
        class="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-white rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors shrink-0">
        <X class="w-4 h-4" />
      </button>
    </div>

    <!-- Icon Picker Popover -->
    <Popover ref="iconPopover" :pt="{ content: 'p-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl w-[300px] overflow-hidden' }">
      <div class="mb-2.5">
        <div class="relative">
          <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input v-model="iconSearch" type="text" placeholder="Search icons…" class="box-input h-8 !pl-8 !text-xs" />
        </div>
      </div>
      <div class="max-h-64 overflow-y-auto pr-1">
        <div v-for="(icons, category) in groupedIcons" :key="category" class="mb-3 last:mb-0">
          <h4 class="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-1.5 px-1">{{ category }}</h4>
          <div class="grid grid-cols-4 gap-1.5">
            <button v-for="icon in icons" :key="icon.name" type="button"
              @click="form.icon = icon.name; iconPopover.hide()"
              class="flex flex-col items-center gap-1 p-1.5 rounded-lg transition-colors border-none cursor-pointer"
              :class="form.icon === icon.name
                ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900'
                : 'hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 bg-transparent'">
              <img v-if="icon.name.startsWith('/static/')" :src="icon.name" class="h-5 w-5 object-contain" />
              <component v-else :is="getIcon(icon.name)" class="h-5 w-5" />
              <span class="text-[9px] font-medium truncate w-full text-center">{{ icon.label }}</span>
            </button>
          </div>
        </div>
      </div>
    </Popover>

    <!-- Brand Logo Popover -->
    <Popover ref="brandIconPopover" :pt="{ content: 'p-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-2xl w-[260px]' }">
      <div class="mb-2.5">
        <div class="relative">
          <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input v-model="brandSearch" type="text" placeholder="Search brands…" class="box-input h-8 !pl-8 !text-xs" />
        </div>
      </div>
      <div class="max-h-56 overflow-y-auto grid grid-cols-2 gap-1.5">
        <button type="button" @click="form.brand = ''; form.brand_icon = ''; brandIconPopover.hide()"
          class="flex items-center gap-2 p-1.5 rounded-lg border border-dashed border-slate-200 dark:border-slate-700 hover:border-slate-400 text-left bg-transparent cursor-pointer">
          <X class="w-3.5 h-3.5 text-slate-400 shrink-0" />
          <span class="text-[11px] font-medium text-slate-500">None</span>
        </button>
        <button v-for="brand in filteredBrands" :key="brand.id" type="button"
          @click="form.brand = brand.name; form.brand_icon = brand.path; brandIconPopover.hide()"
          class="flex items-center gap-2 p-1.5 rounded-lg border transition-colors text-left bg-transparent cursor-pointer"
          :class="form.brand === brand.name
            ? 'border-slate-900 dark:border-white bg-slate-100 dark:bg-slate-700/60'
            : 'border-transparent hover:bg-slate-100 dark:hover:bg-slate-700/50'">
          <img :src="brand.path" class="w-5 h-5 object-contain rounded bg-white p-0.5 shrink-0" />
          <span class="text-[11px] font-medium truncate text-slate-700 dark:text-slate-200">{{ brand.name }}</span>
        </button>
      </div>
    </Popover>

    <!-- Compact 2-Column Form -->
    <form @submit.prevent="saveDevice" class="space-y-3.5">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <!-- Category -->
        <div class="space-y-1">
          <label class="label-caps">Category</label>
          <button type="button" @click="toggleCategoryPopover($event)"
            class="w-full h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white hover:border-slate-400 transition-colors cursor-pointer">
            <span class="flex items-center gap-2 truncate">
              <component :is="getIcon(form.device_type)" class="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <span class="truncate">{{ form.device_type || 'Select category' }}</span>
            </span>
            <ChevronDown class="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>
          <Popover ref="categoryPopover" :pt="{ content: 'w-[240px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-xl p-2' }">
            <input v-model="categorySearch" type="text" placeholder="Search…" class="box-input h-7 !text-xs mb-1.5" />
            <div class="max-h-44 overflow-y-auto space-y-0.5">
              <button v-for="type in filteredDeviceTypes" :key="type" type="button"
                @click="form.device_type = type; categoryPopover.hide()"
                class="w-full px-2.5 py-1.5 text-xs text-left rounded-md transition-colors border-none cursor-pointer"
                :class="form.device_type === type
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold'
                  : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 bg-transparent'">
                {{ type }}
              </button>
            </div>
          </Popover>
        </div>

        <!-- Brand -->
        <div class="space-y-1">
          <label class="label-caps">Brand</label>
          <button type="button" @click="toggleBrandPopover($event)"
            class="w-full h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white hover:border-slate-400 transition-colors cursor-pointer">
            <span class="flex items-center gap-2 truncate">
              <img v-if="form.brand_icon" :src="form.brand_icon" class="w-4 h-4 object-contain rounded bg-white shrink-0" />
              <span class="truncate">{{ form.brand || 'None' }}</span>
            </span>
            <ChevronDown class="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>
          <Popover ref="brandPopover" :pt="{ content: 'w-[240px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-xl p-2' }">
            <input v-model="brandSearch" type="text" placeholder="Search or type custom…" class="box-input h-7 !text-xs mb-1.5" />
            <div class="max-h-44 overflow-y-auto space-y-0.5">
              <button v-for="brand in filteredBrands" :key="brand.id" type="button"
                @click="form.brand = brand.name; form.brand_icon = brand.path; brandPopover.hide()"
                class="w-full flex items-center gap-2 px-2.5 py-1.5 text-xs text-left rounded-md transition-colors border-none cursor-pointer"
                :class="form.brand === brand.name
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold'
                  : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 bg-transparent'">
                <img :src="brand.path" class="w-4 h-4 object-contain rounded bg-white p-0.5 shrink-0" />
                <span class="truncate">{{ brand.name }}</span>
              </button>
              <button v-if="brandSearch && !filteredBrands.length" type="button"
                @click="form.brand = brandSearch; brandPopover.hide()"
                class="w-full px-2.5 py-1.5 text-xs text-left font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-md border-none bg-transparent cursor-pointer">
                Use "{{ brandSearch }}"
              </button>
            </div>
          </Popover>
        </div>

        <!-- Connected Via (Parent) -->
        <div class="space-y-1">
          <label class="label-caps">Connected Via</label>
          <button type="button" @click="toggleParentPopover($event)"
            class="w-full h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white hover:border-slate-400 transition-colors cursor-pointer">
            <span class="truncate">{{ getParentLabel }}</span>
            <ChevronDown class="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>
          <Popover ref="parentPopover" :pt="{ content: 'w-[260px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-xl p-2' }">
            <input v-model="parentSearch" type="text" placeholder="Search devices…" class="box-input h-7 !text-xs mb-1.5" />
            <div class="max-h-44 overflow-y-auto space-y-0.5">
              <button type="button" @click="form.parent_id = null; parentPopover.hide()"
                class="w-full px-2.5 py-1.5 text-xs text-left rounded-md transition-colors border-none cursor-pointer"
                :class="!form.parent_id
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold'
                  : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 bg-transparent'">
                Main Gateway (Default)
              </button>
              <button v-for="d in filteredPotentialParents" :key="d.id" type="button"
                @click="form.parent_id = d.id; parentPopover.hide()"
                class="w-full flex items-center gap-2 px-2.5 py-1.5 text-xs text-left rounded-md transition-colors border-none cursor-pointer"
                :class="form.parent_id === d.id
                  ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900 font-semibold'
                  : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60 bg-transparent'">
                <component :is="getIcon(d.icon)" class="w-3.5 h-3.5 opacity-70 shrink-0" />
                <span class="truncate">{{ d.display_name || d.name || d.ip }}</span>
              </button>
            </div>
          </Popover>
        </div>

        <!-- Group / Owner -->
        <div class="space-y-1">
          <label class="label-caps">Group / Owner</label>
          <Select
            v-model="form.group_id"
            :options="groupOptions"
            optionLabel="label"
            optionValue="value"
            placeholder="No Group"
            class="w-full text-xs"
            :pt="{
              root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white outline-none' }
            }"
          />
        </div>
      </div>

      <!-- Tags -->
      <div class="space-y-1">
        <label class="label-caps">Tags (comma-separated)</label>
        <input v-model="tagsText" type="text" placeholder="e.g. iot, server, living-room" class="box-input h-9 !text-xs" />
      </div>

      <!-- Notes -->
      <div class="space-y-1">
        <label class="label-caps">Notes</label>
        <textarea v-model="form.notes" rows="2" placeholder="Location, warranty, purpose…"
          class="box-input !text-xs resize-none"></textarea>
      </div>

      <!-- Footer -->
      <div class="pt-3 border-t border-slate-100 dark:border-slate-800 flex justify-end gap-2">
        <button type="button" @click="closeModal" :disabled="isSaving" class="pagination-btn h-8 px-3 text-xs">
          Cancel
        </button>
        <button type="submit" :disabled="isSaving" class="btn-primary h-8 px-4 !text-xs">
          {{ isSaving ? 'Saving…' : 'Save Changes' }}
        </button>
      </div>
    </form>
  </Dialog>
</template>

<script setup>
import { ref, watch, computed, onMounted } from 'vue'
import Dialog from 'primevue/dialog'
import Popover from 'primevue/popover'
import Select from 'primevue/select'
import { Search, ChevronDown, Pencil, X } from 'lucide-vue-next'
import api from '@/utils/api'
import { getIcon } from '@/utils/icons'
import { useNotifications } from '@/composables/useNotifications'
import { useSystemStore } from '@/stores/system'

const systemStore = useSystemStore()

const props = defineProps({
  isOpen: Boolean,
  device: Object,
  apiPrefix: { type: String, default: '/devices' }
})

const emit = defineEmits(['close', 'save'])

const isSaving = ref(false)
const allDevices = ref([])
const groups = ref([])
const tagsText = ref('')
const parentSearch = ref('')

const iconPopover = ref(null)
const brandIconPopover = ref(null)
const categoryPopover = ref(null)
const brandPopover = ref(null)
const parentPopover = ref(null)

const toggleIconPopover = (ev) => iconPopover.value.toggle(ev)
const toggleBrandIconPopover = (ev) => brandIconPopover.value.toggle(ev)
const toggleCategoryPopover = (ev) => categoryPopover.value.toggle(ev)
const toggleBrandPopover = (ev) => brandPopover.value.toggle(ev)
const toggleParentPopover = (ev) => parentPopover.value.toggle(ev)

const { notifySuccess, notifyError } = useNotifications()

const form = ref({
  display_name: '',
  device_type: '',
  icon: '',
  brand: '',
  brand_icon: '',
  parent_id: null,
  group_id: null,
  notes: '',
  tags: []
})

const categorySearch = ref('')
const iconSearch = ref('')
const brandSearch = ref('')

const visible = computed({
  get: () => props.isOpen,
  set: (v) => { if (!v) closeModal() }
})

const groupOptions = computed(() => [
  { label: 'No Group', value: null },
  ...groups.value.map(g => ({ label: `${g.name} (${g.kind})`, value: g.id }))
])

const deviceTypes = computed(() => systemStore.deviceTypes)
const availableIcons = computed(() => systemStore.availableIcons)

const filteredDeviceTypes = computed(() => {
  if (!categorySearch.value) return deviceTypes.value
  return deviceTypes.value.filter(t => t.toLowerCase().includes(categorySearch.value.toLowerCase()))
})

const filteredIcons = computed(() => {
  if (!iconSearch.value) return availableIcons.value
  const s = iconSearch.value.toLowerCase()
  return availableIcons.value.filter(icon =>
    (icon.label || '').toLowerCase().includes(s) ||
    (icon.category || '').toLowerCase().includes(s) ||
    (icon.name || '').toLowerCase().includes(s)
  )
})

const groupedIcons = computed(() => {
  const map = {}
  filteredIcons.value.forEach(icon => {
    const cat = icon.category || 'Other'
    if (!map[cat]) map[cat] = []
    map[cat].push(icon)
  })
  return map
})

const filteredBrands = computed(() => {
  const registry = systemStore.brandRegistry || []
  if (!brandSearch.value) return registry
  const s = brandSearch.value.toLowerCase()
  return registry.filter(b => b.name.toLowerCase().includes(s))
})

const filteredPotentialParents = computed(() => {
  const others = allDevices.value.filter(d => d.id !== props.device?.id)
  if (!parentSearch.value) return others
  const s = parentSearch.value.toLowerCase()
  return others.filter(d =>
    (d.display_name || '').toLowerCase().includes(s) ||
    (d.name || '').toLowerCase().includes(s) ||
    (d.ip || '').includes(s)
  )
})

const getParentLabel = computed(() => {
  if (!form.value.parent_id) return 'Main Gateway (Default)'
  const p = allDevices.value.find(d => d.id === form.value.parent_id)
  return p ? (p.display_name || p.name || p.ip) : 'Unknown Device'
})

watch(() => form.value.device_type, (newType) => {
  if (newType && systemStore.iconMap[newType]) form.value.icon = systemStore.iconMap[newType]
})

const fetchAllDevices = async () => {
  try {
    const res = await api.get('/devices/?limit=-1')
    allDevices.value = res.data.items || []
  } catch { /* ignore */ }
}

const fetchGroups = async () => {
  try {
    const res = await api.get('/groups/')
    groups.value = res.data || []
  } catch { /* ignore */ }
}

onMounted(() => {
  fetchAllDevices()
  fetchGroups()
})

watch(() => props.isOpen, (open) => {
  if (open) fetchGroups()
})

watch(() => props.device, (newVal) => {
  if (newVal) {
    const existingTags = Array.isArray(newVal.tags) ? newVal.tags : []
    tagsText.value = existingTags.join(', ')
    form.value = {
      display_name: newVal.display_name || newVal.name || '',
      device_type: newVal.device_type || 'unknown',
      icon: newVal.icon || 'help-circle',
      brand: newVal.brand || '',
      brand_icon: newVal.brand_icon || '',
      parent_id: newVal.parent_id || null,
      group_id: newVal.group_id || null,
      notes: newVal.notes || '',
      tags: existingTags
    }
  }
}, { immediate: true })

const closeModal = () => emit('close')

const saveDevice = async () => {
  if (!props.device) return
  isSaving.value = true
  try {
    const parsedTags = tagsText.value.split(',').map(t => t.trim()).filter(Boolean)
    const payload = { ...form.value, tags: parsedTags }
    const response = await api.patch(`${props.apiPrefix}/${props.device.id}`, payload)
    notifySuccess('Device updated successfully')
    emit('save', response.data)
    closeModal()
  } catch (error) {
    console.error('Failed to update device', error)
    notifyError('Failed to update device')
  } finally {
    isSaving.value = false
  }
}
</script>
