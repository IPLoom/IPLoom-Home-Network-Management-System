<template>
  <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200/80 dark:border-slate-700/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
    <div class="space-y-0.5 min-w-0">
      <div class="text-xs font-semibold text-slate-900 dark:text-white">Quota Group / Household Owner</div>
      <p class="text-[11px] text-slate-500 dark:text-slate-400">
        <template v-if="selectedGroup?.quota">
          Shared quota: <strong class="text-slate-800 dark:text-slate-200">{{ Math.round(selectedGroup.quota.limit_bytes / 1048576) }} MB</strong> / {{ selectedGroup.quota.period_hours }}h
          <span v-if="selectedGroup.quota.is_exceeded" class="text-red-500 font-semibold">(Exceeded)</span>
        </template>
        <template v-else-if="selectedGroup">
          Member of <strong class="text-slate-800 dark:text-slate-200">{{ selectedGroup.name }}</strong> (no shared quota set)
        </template>
        <template v-else>
          Assign this device to a group to share schedules and data quotas across multiple devices.
        </template>
      </p>
    </div>

    <div class="flex items-center gap-2 shrink-0">
      <Select
        :modelValue="currentGroupId"
        @update:modelValue="onGroupChange"
        :options="groupOptions"
        optionLabel="label"
        optionValue="value"
        :disabled="saving"
        placeholder="No Group"
        class="w-48 text-xs"
        :pt="{
          root: { class: 'h-8 px-2.5 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-xs font-medium text-slate-900 dark:text-white outline-none' }
        }"
      />
      <button type="button" @click="manageOpen = true" class="pagination-btn h-8 !px-2.5 text-xs">
        Manage
      </button>
    </div>

    <GroupsManagerModal :isOpen="manageOpen" @close="manageOpen = false" @updated="loadGroups" />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import Select from 'primevue/select'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'
import GroupsManagerModal from '@/components/GroupsManagerModal.vue'

const props = defineProps({
  deviceId: { type: String, required: true },
  groupId: { type: String, default: null },
})
const emit = defineEmits(['updated'])

const { notifySuccess, notifyError } = useNotifications()
const groups = ref([])
const currentGroupId = ref(props.groupId)
const saving = ref(false)
const manageOpen = ref(false)

watch(() => props.groupId, (val) => { currentGroupId.value = val })

const selectedGroup = computed(() =>
  groups.value.find(g => g.id === currentGroupId.value) || null
)

const groupOptions = computed(() => [
  { label: 'No Group', value: null },
  ...groups.value.map(g => ({ label: `${g.name} (${g.kind})`, value: g.id }))
])

const loadGroups = async () => {
  try {
    const res = await api.get('/groups/')
    groups.value = res.data || []
  } catch { /* ignore */ }
}

const onGroupChange = async (val) => {
  const nextId = val || null
  saving.value = true
  try {
    await api.patch(`/devices/${props.deviceId}`, { group_id: nextId })
    currentGroupId.value = nextId
    notifySuccess(nextId ? 'Device added to group' : 'Device removed from group')
    emit('updated', nextId)
  } catch {
    notifyError('Failed to update device group')
  } finally {
    saving.value = false
  }
}

onMounted(loadGroups)
</script>
