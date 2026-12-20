<template>
  <Dialog
    v-model:visible="visible"
    modal
    :draggable="false"
    :pt="{
      root: 'w-full max-w-md transform rounded-lg bg-white dark:bg-slate-900 p-5 text-left align-middle shadow-2xl transition-all border border-slate-200 dark:border-slate-800',
      header: 'hidden',
      content: 'p-0 flex flex-col gap-4'
    }"
  >
    <div class="flex items-center justify-between">
      <div>
        <h3 class="text-base font-semibold text-slate-900 dark:text-white leading-tight">
          Upload {{ internalType === 'brand' ? 'Brand' : 'Device' }} Asset
        </h3>
        <p class="text-xs text-slate-500 mt-0.5">Add custom SVG or PNG icons to your library</p>
      </div>
      <button aria-label="Close modal" @click="close" class="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-white rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors border-none bg-transparent cursor-pointer">
        <X class="w-4 h-4" />
      </button>
    </div>

    <div class="space-y-4">
      <!-- File Picker / Dropzone -->
      <div
        @click="triggerFilePicker"
        @dragover.prevent="isDragging = true"
        @dragenter.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDrop"
        :class="[
          'relative h-36 rounded-lg border-2 border-dashed flex flex-col items-center justify-center gap-2 transition-colors cursor-pointer overflow-hidden',
          isDragging ? 'border-blue-500 bg-blue-500/5' : 'border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600 bg-slate-50 dark:bg-slate-800/40'
        ]"
      >
        <template v-if="previewUrl">
          <img :src="previewUrl" class="w-full h-full object-contain p-4" />
          <div class="absolute inset-0 bg-slate-900/50 opacity-0 hover:opacity-100 transition-opacity flex items-center justify-center">
            <p class="text-white text-xs font-semibold">Change File</p>
          </div>
        </template>
        <template v-else>
          <div class="p-2.5 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
            <Upload class="w-4 h-4 text-blue-500" />
          </div>
          <div class="text-center">
            <p class="text-xs font-semibold text-slate-800 dark:text-white">Click or drag image here</p>
            <p class="text-[11px] text-slate-500 mt-0.5">SVG, PNG, or JPG (Max 2MB)</p>
          </div>
        </template>
        <input type="file" ref="fileInput" @change="handleFileSelect" accept="image/*" class="hidden" />
      </div>

      <!-- Asset Type Selector -->
      <div class="space-y-1.5">
        <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Asset Type</label>
        <div class="grid grid-cols-2 gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg">
          <button
            type="button"
            @click="internalType = 'brand'"
            class="border-none cursor-pointer px-3 py-1.5 text-xs font-medium rounded transition-colors"
            :class="internalType === 'brand' ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 bg-transparent'"
          >Brand Logo</button>
          <button
            type="button"
            @click="internalType = 'device'"
            class="border-none cursor-pointer px-3 py-1.5 text-xs font-medium rounded transition-colors"
            :class="internalType === 'device' ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 bg-transparent'"
          >Device Icon</button>
        </div>
      </div>

      <!-- Asset Name -->
      <div class="space-y-1.5">
        <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Asset Name</label>
        <InputText
          v-model="name"
          type="text"
          placeholder="e.g. Apple HomePod"
          class="box-input"
        />
      </div>

      <!-- Action Buttons -->
      <div class="flex items-center gap-2 pt-1">
        <Button
          @click="close"
          label="Cancel"
          :pt="{ root: 'flex-1 h-9 px-4 rounded-lg text-xs font-semibold text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors bg-transparent cursor-pointer' }"
        />
        <Button
          @click="upload"
          :disabled="!file || !name || loading"
          :loading="loading"
          :pt="{ root: 'flex-1 h-9 px-4 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors disabled:opacity-50 flex items-center justify-center gap-2 border-none cursor-pointer' }"
        >
          <template #icon>
            <Loader2 v-if="loading" class="w-3.5 h-3.5 animate-spin" />
          </template>
          <span>{{ loading ? 'Uploading...' : 'Upload' }}</span>
        </Button>
      </div>
    </div>
  </Dialog>
</template>

<script setup>
import { ref, watch, computed } from 'vue'
import Dialog from 'primevue/dialog'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import { X, Upload, Loader2 } from 'lucide-vue-next'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

const { notifySuccess, notifyError } = useNotifications()

const props = defineProps({
  isOpen: Boolean,
  type: String // 'brand' or 'device'
})

const emit = defineEmits(['close', 'uploaded'])

const fileInput = ref(null)
const file = ref(null)
const previewUrl = ref(null)
const name = ref('')
const loading = ref(false)
const isDragging = ref(false)
const internalType = ref('brand')

const visible = computed({
  get: () => props.isOpen,
  set: (val) => {
    if (!val) {
      close()
    }
  }
})

watch(() => props.isOpen, (val) => {
  if (val) {
    file.value = null
    previewUrl.value = null
    name.value = ''
    loading.value = false
    internalType.value = props.type || 'brand'
  }
})

const triggerFilePicker = () => {
  fileInput.value.click()
}

const handleFileSelect = (e) => {
  const selected = e.target.files[0]
  if (selected) processFile(selected)
}

const handleDrop = (e) => {
  isDragging.value = false
  const dropped = e.dataTransfer.files[0]
  if (dropped) processFile(dropped)
}

const processFile = (selectedFile) => {
  if (!selectedFile.type.startsWith('image/')) {
    notifyError('Please select an image file')
    return
  }
  file.value = selectedFile
  previewUrl.value = URL.createObjectURL(selectedFile)
  if (!name.value) {
    name.value = selectedFile.name.split('.')[0]
  }
}

const upload = async () => {
  if (!file.value || !name.value) return
  
  loading.value = true
  const formData = new FormData()
  formData.append('file', file.value)
  formData.append('type', internalType.value)
  formData.append('name', name.value)

  try {
    await api.post('/assets/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    notifySuccess('Asset uploaded successfully')
    emit('uploaded')
    close()
  } catch (e) {
    console.error(e)
    notifyError('Failed to upload asset')
  } finally {
    loading.value = false
  }
}

const close = () => {
  emit('close')
}
</script>

