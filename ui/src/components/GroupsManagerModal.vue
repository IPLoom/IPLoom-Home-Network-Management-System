<template>
  <Dialog v-model:visible="visible" modal :draggable="false" header="Device Groups & Shared Policies"
    :style="{ width: '40rem', maxWidth: '94vw' }">
    <div class="space-y-4 text-xs">
      <!-- Create Group Form -->
      <form @submit.prevent="createGroup" class="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
        <div>
          <label class="block text-[11px] font-medium text-slate-500 mb-1">Name</label>
          <input v-model="newGroup.name" type="text" placeholder="e.g. Kids, IoT, Servers" class="box-input h-8 !text-xs" required />
        </div>
        <div>
          <label class="block text-[11px] font-medium text-slate-500 mb-1">Kind</label>
          <Select
            v-model="newGroup.kind"
            :options="kindOptions"
            optionLabel="label"
            optionValue="value"
            class="w-full text-xs"
            :pt="{
              root: { class: 'h-8 px-2.5 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white outline-none' }
            }"
          />
        </div>
        <button type="submit" :disabled="creating" class="btn-primary h-8 !text-xs">
          {{ creating ? 'Adding…' : 'Add Group' }}
        </button>
      </form>

      <!-- Existing Groups -->
      <div v-if="groups.length === 0" class="py-8 text-center text-slate-400">
        No device groups yet. Create one above, then assign devices in Edit Device.
      </div>
      <div v-else class="divide-y divide-slate-100 dark:divide-slate-700/60 border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden">
        <div v-for="g in groups" :key="g.id" class="p-3 bg-white dark:bg-slate-800/60 space-y-2">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="font-semibold text-slate-900 dark:text-white">{{ g.name }}</span>
              <span class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[10px] font-mono uppercase text-slate-500">{{ g.kind }}</span>
              <span class="text-[11px] text-slate-500 tabular-nums">{{ g.online_count }}/{{ g.device_count }} online</span>
            </div>
            <div class="flex items-center gap-2">
              <button type="button" @click="toggleMembersEditor(g)" class="pagination-btn h-7 !px-2 text-[11px]">
                {{ membersGroupId === g.id ? 'Close' : 'Members' }}
              </button>
              <button type="button" @click="togglePolicyEditor(g)" class="pagination-btn h-7 !px-2 text-[11px]">
                {{ editingGroupId === g.id ? 'Close' : 'Shared Quota' }}
              </button>
              <button type="button" @click="deleteGroup(g.id)" class="text-xs text-red-500 hover:underline">Delete</button>
            </div>
          </div>

          <div v-if="g.quota" class="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
            Shared Quota: <strong class="text-slate-800 dark:text-slate-200">{{ Math.round(g.quota.limit_bytes / 1048576) }} MB</strong> / {{ g.quota.period_hours }}h
            <span v-if="g.quota.is_exceeded" class="ml-1 text-red-500 font-semibold">(Exceeded)</span>
          </div>

          <!-- Members Multi-Select Checklist -->
          <div v-if="membersGroupId === g.id" class="pt-2 border-t border-slate-100 dark:border-slate-700/60 space-y-2">
            <div class="flex items-center gap-2">
              <input v-model="memberSearch" type="text" placeholder="Filter devices by name, IP, or MAC…"
                class="box-input h-8 !text-xs flex-1" />
              <button type="button" @click="saveGroupMembers(g.id)" :disabled="savingMembers"
                class="btn-primary h-8 !px-3 !text-xs shrink-0">
                {{ savingMembers ? 'Saving…' : `Save (${selectedMemberIds.length})` }}
              </button>
            </div>
            <div class="max-h-48 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-700/50 border border-slate-200 dark:border-slate-700 rounded-lg">
              <label v-for="d in filteredDevices" :key="d.id"
                class="flex items-center justify-between gap-2 px-2.5 py-1.5 hover:bg-slate-50 dark:hover:bg-slate-700/40 cursor-pointer">
                <div class="flex items-center gap-2 min-w-0">
                  <input type="checkbox" :value="d.id" v-model="selectedMemberIds" class="rounded shrink-0" />
                  <span class="h-1.5 w-1.5 rounded-full shrink-0" :class="d.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"></span>
                  <span class="font-medium text-slate-800 dark:text-slate-100 truncate">{{ d.display_name || d.name || d.ip }}</span>
                  <span class="font-mono text-[10px] text-slate-400 shrink-0">{{ d.ip }}</span>
                </div>
                <span v-if="d.group_id && d.group_id !== g.id" class="text-[10px] text-amber-600 dark:text-amber-400 shrink-0">
                  in {{ groupNameById(d.group_id) }}
                </span>
              </label>
              <div v-if="!filteredDevices.length" class="p-3 text-center text-slate-400 text-[11px]">No matching devices</div>
            </div>
          </div>

          <div v-if="editingGroupId === g.id" class="pt-2 border-t border-slate-100 dark:border-slate-700/60 flex flex-wrap items-end gap-2">
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">Shared Limit (MB)</label>
              <input v-model.number="quotaDraft.limitMb" type="number" min="10" class="box-input h-8 !w-28 !text-xs tabular-nums" />
            </div>
            <div>
              <label class="block text-[10px] text-slate-400 mb-0.5">Period (Hours)</label>
              <input v-model.number="quotaDraft.periodHours" type="number" min="1" max="720" class="box-input h-8 !w-24 !text-xs tabular-nums" />
            </div>
            <button type="button" @click="saveGroupQuota(g.id)" class="btn-primary h-8 !px-3 !text-xs">Save Quota</button>
            <button v-if="g.quota" type="button" @click="removeGroupQuota(g.id)" class="pagination-btn h-8 !px-2 text-xs text-red-500">Remove</button>
          </div>
        </div>
      </div>
    </div>
  </Dialog>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import Dialog from 'primevue/dialog'
import Select from 'primevue/select'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

const props = defineProps({ isOpen: Boolean })
const emit = defineEmits(['close', 'updated'])

const { notifySuccess, notifyError } = useNotifications()
const groups = ref([])
const allDevices = ref([])
const creating = ref(false)
const kindOptions = [
  { label: 'Group', value: 'group' },
  { label: 'Person', value: 'person' }
]
const newGroup = reactive({ name: '', kind: 'group' })
const editingGroupId = ref(null)
const quotaDraft = reactive({ limitMb: 1024, periodHours: 24 })
const membersGroupId = ref(null)
const memberSearch = ref('')
const selectedMemberIds = ref([])
const savingMembers = ref(false)

const visible = computed({
  get: () => props.isOpen,
  set: (v) => { if (!v) emit('close') }
})

const filteredDevices = computed(() => {
  const q = memberSearch.value.trim().toLowerCase()
  if (!q) return allDevices.value
  return allDevices.value.filter(d =>
    (d.display_name || '').toLowerCase().includes(q) ||
    (d.name || '').toLowerCase().includes(q) ||
    (d.ip || '').includes(q) ||
    (d.mac || '').toLowerCase().includes(q)
  )
})

const groupNameById = (gid) => groups.value.find(g => g.id === gid)?.name || 'other group'

const load = async () => {
  const [gRes, dRes] = await Promise.allSettled([
    api.get('/groups/'),
    api.get('/devices/', { params: { limit: -1 } }),
  ])
  if (gRes.status === 'fulfilled') groups.value = gRes.value.data || []
  if (dRes.status === 'fulfilled') allDevices.value = dRes.value.data?.items || []
}

const toggleMembersEditor = (g) => {
  if (membersGroupId.value === g.id) {
    membersGroupId.value = null
    return
  }
  editingGroupId.value = null
  membersGroupId.value = g.id
  memberSearch.value = ''
  selectedMemberIds.value = allDevices.value.filter(d => d.group_id === g.id).map(d => d.id)
}

const saveGroupMembers = async (gid) => {
  savingMembers.value = true
  try {
    await api.post(`/groups/${gid}/devices`, { device_ids: selectedMemberIds.value })
    notifySuccess(`Updated group members (${selectedMemberIds.value.length})`)
    membersGroupId.value = null
    await load()
    emit('updated')
  } catch {
    notifyError('Failed to update group members')
  } finally {
    savingMembers.value = false
  }
}

const createGroup = async () => {
  if (!newGroup.name.trim()) return
  creating.value = true
  try {
    await api.post('/groups/', { name: newGroup.name.trim(), kind: newGroup.kind })
    newGroup.name = ''
    notifySuccess('Group created')
    await load()
    emit('updated')
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to create group')
  } finally {
    creating.value = false
  }
}

const deleteGroup = async (id) => {
  try {
    await api.delete(`/groups/${id}`)
    notifySuccess('Group deleted')
    await load()
    emit('updated')
  } catch {
    notifyError('Failed to delete group')
  }
}

const togglePolicyEditor = (g) => {
  if (editingGroupId.value === g.id) {
    editingGroupId.value = null
    return
  }
  editingGroupId.value = g.id
  quotaDraft.limitMb = g.quota ? Math.max(10, Math.round(g.quota.limit_bytes / 1048576)) : 1024
  quotaDraft.periodHours = g.quota ? g.quota.period_hours : 24
}

const saveGroupQuota = async (gid) => {
  try {
    await api.post(`/groups/${gid}/quota`, {
      limit_bytes: Math.round(quotaDraft.limitMb) * 1048576,
      period_hours: quotaDraft.periodHours,
      enabled: true,
    })
    notifySuccess('Shared group quota saved')
    editingGroupId.value = null
    await load()
    emit('updated')
  } catch {
    notifyError('Failed to save group quota')
  }
}

const removeGroupQuota = async (gid) => {
  try {
    await api.delete(`/groups/${gid}/quota`)
    notifySuccess('Group quota removed')
    editingGroupId.value = null
    await load()
    emit('updated')
  } catch {
    notifyError('Failed to remove group quota')
  }
}

watch(() => props.isOpen, (open) => { if (open) load() })
</script>
