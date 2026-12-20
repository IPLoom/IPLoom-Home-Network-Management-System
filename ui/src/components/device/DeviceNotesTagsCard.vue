<template>
  <div class="card-base space-y-2.5">
    <div class="flex items-center justify-between gap-2">
      <h2 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
        <div class="w-1 h-4 bg-slate-900 dark:bg-white rounded-full"></div>
        Notes &amp; Tags
      </h2>
      <button v-if="!editing" type="button" @click="startEdit" class="pagination-btn h-7 !px-2.5 text-[11px]">
        Edit
      </button>
      <div v-else class="flex items-center gap-1.5">
        <button type="button" @click="editing = false" :disabled="saving" class="pagination-btn h-7 !px-2 text-[11px]">Cancel</button>
        <button type="button" @click="save" :disabled="saving" class="btn-primary h-7 !px-2.5 !text-[11px]">
          {{ saving ? 'Saving…' : 'Save' }}
        </button>
      </div>
    </div>

    <template v-if="!editing">
      <div v-if="tagsList.length" class="flex flex-wrap gap-1.5">
        <span v-for="t in tagsList" :key="t"
          class="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-[11px] font-medium text-slate-700 dark:text-slate-300">
          #{{ t }}
        </span>
      </div>
      <p v-if="notesText" class="text-xs text-slate-600 dark:text-slate-300 whitespace-pre-wrap leading-relaxed">{{ notesText }}</p>
      <p v-if="!tagsList.length && !notesText" class="text-[11px] text-slate-400">
        No notes or tags yet. Click <strong>Edit</strong> to add location, warranty, or custom tags.
      </p>
    </template>

    <div v-else class="space-y-2.5">
      <div class="space-y-1">
        <label class="label-caps">Tags (comma-separated)</label>
        <input v-model="draftTags" type="text" placeholder="e.g. iot, server, living-room" class="box-input h-8 !text-xs" />
      </div>
      <div class="space-y-1">
        <label class="label-caps">Notes</label>
        <textarea v-model="draftNotes" rows="3" placeholder="Location, warranty, purpose…" class="box-input !text-xs resize-none"></textarea>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

const props = defineProps({
  deviceId: { type: String, required: true },
  notes: { type: String, default: '' },
  tags: { type: Array, default: () => [] },
})
const emit = defineEmits(['updated'])

const { notifySuccess, notifyError } = useNotifications()
const editing = ref(false)
const saving = ref(false)
const draftTags = ref('')
const draftNotes = ref('')

const tagsList = computed(() => Array.isArray(props.tags) ? props.tags : [])
const notesText = computed(() => (props.notes || '').trim())

const startEdit = () => {
  draftTags.value = tagsList.value.join(', ')
  draftNotes.value = props.notes || ''
  editing.value = true
}

const save = async () => {
  saving.value = true
  try {
    const parsedTags = draftTags.value.split(',').map(t => t.trim()).filter(Boolean)
    const notesVal = draftNotes.value.trim()
    await api.patch(`/devices/${props.deviceId}`, { tags: parsedTags, notes: notesVal })
    notifySuccess('Notes & tags updated')
    editing.value = false
    emit('updated', { tags: parsedTags, notes: notesVal })
  } catch {
    notifyError('Failed to save notes & tags')
  } finally {
    saving.value = false
  }
}
</script>
