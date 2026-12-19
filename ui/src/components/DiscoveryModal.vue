<template>
  <Dialog
    v-model:visible="visible"
    modal
    dismissableMask
    :draggable="false"
    :closable="false"
    :pt="{
      root: 'relative bg-white dark:bg-slate-900 w-full max-w-4xl rounded-lg shadow-2xl border border-slate-200 dark:border-slate-800 overflow-hidden flex flex-col max-h-[90vh] mx-4',
      header: 'hidden',
      content: 'p-0 flex flex-col flex-1 overflow-hidden'
    }"
  >
        <!-- Header -->
        <div class="px-6 py-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between bg-slate-50/50 dark:bg-slate-800/30">
          <div>
            <h2 class="text-lg font-semibold text-slate-900 dark:text-white flex items-center gap-2.5">
              <Radar class="w-5 h-5 text-blue-500" :class="{ 'animate-pulse': scanning }" />
              New Device Radar
            </h2>
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Scanning configured subnet for active devices</p>
          </div>
          <button @click="close" aria-label="Close modal" class="p-1.5 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg transition-colors">
            <X class="w-4 h-4 text-slate-500" />
          </button>
        </div>

        <!-- Scan Progress / State -->
        <div v-if="scanning" class="p-12 flex flex-col items-center justify-center text-center space-y-6">
          <div class="relative w-48 h-48">
            <div class="absolute inset-0 rounded-full border-4 border-blue-500/10"></div>
            <div class="absolute inset-0 rounded-full border-t-4 border-blue-500 animate-spin"></div>
            <div class="absolute inset-4 rounded-full bg-blue-500/5 flex items-center justify-center">
              <div class="text-2xl font-bold text-blue-500">{{ progress }}%</div>
            </div>
          </div>
          <div class="space-y-2">
            <h3 class="text-lg font-bold text-slate-900 dark:text-white">Pinging every IP...</h3>
            <p class="text-sm text-slate-500 max-w-xs mx-auto">Identifying devices, resolving hostnames, and checking status. This usually takes 5-10 seconds.</p>
          </div>
        </div>

        <!-- Results -->
        <div v-else class="flex-1 overflow-hidden flex flex-col">
          <!-- Stats Summary -->
          <div class="px-8 py-4 bg-blue-50/50 dark:bg-blue-900/10 border-b border-blue-100 dark:border-blue-900/30 flex items-center gap-6">
             <div class="flex items-center gap-2">
                <span class="text-lg font-bold text-blue-600 dark:text-blue-400">{{ results.filter(r => r.is_new).length }}</span>
                <span class="text-[10px] font-bold uppercase tracking-widest text-slate-500">New Devices</span>
             </div>
             <div class="flex items-center gap-2">
                <span class="text-lg font-bold text-slate-900 dark:text-white">{{ results.filter(r => r.status === 'MOVED').length }}</span>
                <span class="text-[10px] font-bold uppercase tracking-widest text-slate-500">Moved IP</span>
             </div>
             <div class="flex items-center gap-2">
                <span class="text-lg font-bold text-slate-400">{{ results.filter(r => r.status === 'KNOWN').length }}</span>
                <span class="text-[10px] font-bold uppercase tracking-widest text-slate-500">Known</span>
             </div>
          </div>

          <!-- Error State -->
          <div v-if="scanError" class="m-6 p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-600 dark:text-red-400 font-medium">
            {{ scanError }}
          </div>

          <!-- List -->
          <div v-else-if="results.length > 0" class="flex-1 overflow-y-auto p-6 space-y-3 custom-scrollbar">
            <div v-for="device in results" :key="device.ip" 
                 class="group p-4 bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between transition-all hover:shadow-lg hover:border-blue-300 dark:hover:border-blue-700"
                 :class="{ '!bg-blue-50/50 dark:!bg-blue-900/20 !border-blue-200 dark:!border-blue-800': device.is_new }">
              
              <div class="flex items-center gap-4">
                <div class="p-3 rounded-lg shadow-sm transition-colors"
                     :class="device.is_new ? 'bg-blue-500 text-white shadow-blue-500/20' : 'bg-slate-200 dark:bg-slate-700 text-slate-500'">
                  <img v-if="device.icon && device.icon.startsWith('/static/')" :src="device.icon" class="w-5 h-5 object-contain" />
                  <component v-else :is="getIcon(device.icon || 'monitor')" class="w-5 h-5" />
                </div>
                <div>
                  <div class="flex items-center gap-2">
                    <img v-if="device.brand_icon" :src="device.brand_icon" class="w-4 h-4 object-contain" />
                    <h4 class="text-sm font-bold text-slate-900 dark:text-white truncate max-w-[200px]">
                      {{ device.hostname || 'Unknown Device' }}
                    </h4>
                    <span v-if="device.status === 'NEW'" class="px-2 py-0.5 bg-blue-100 dark:bg-blue-900/50 text-blue-600 dark:text-blue-400 text-[10px] font-bold uppercase tracking-widest rounded">New Found</span>
                    <span v-if="device.status === 'MOVED'" class="px-2 py-0.5 bg-amber-100 dark:bg-amber-900/50 text-amber-600 dark:text-amber-400 text-[10px] font-bold uppercase tracking-widest rounded">IP Moved</span>
                  </div>
                  <div class="flex items-center gap-3 mt-1">
                    <span class="text-[10px] font-mono text-slate-500">{{ device.ip }}</span>
                    <span class="text-[10px] text-slate-400 font-medium">{{ device.vendor }}</span>
                  </div>
                </div>
              </div>

              <div class="flex items-center gap-2">
                <button v-if="device.is_new" 
                        @click="addToInventory(device)"
                        class="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5">
                  <Plus class="w-3.5 h-3.5" /> Add to Map
                </button>
                <div v-else class="text-[10px] font-bold uppercase tracking-widest text-slate-400 px-4">
                  Already in Registry
                </div>
              </div>
            </div>
          </div>

          <!-- Empty State -->
          <div v-else class="flex-1 flex flex-col items-center justify-center p-12 text-center text-slate-500 dark:text-slate-400">
            <Radar class="w-8 h-8 mb-2 opacity-30" />
            <p class="text-sm font-semibold text-slate-700 dark:text-slate-300">No active devices found</p>
            <p class="text-xs mt-1">Verify your configured subnet in Settings and try rescanning.</p>
          </div>
        </div>

        <!-- Footer -->
        <div class="px-6 py-4 border-t border-slate-100 dark:border-slate-800 flex justify-between items-center bg-slate-50/50 dark:bg-slate-800/30">
          <p class="text-xs font-medium text-slate-500 dark:text-slate-400 tabular-nums">
            Scan completed in {{ scanTime }}s
          </p>
          <div class="flex gap-2.5">
            <button @click="close" class="px-4 py-2 text-xs font-semibold text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
              Dismiss
            </button>
            <button @click="startScan" :disabled="scanning" class="btn-primary px-4 py-2">
              <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': scanning }" />
              {{ scanning ? 'Scanning...' : 'Rescan' }}
            </button>
          </div>
        </div>
  </Dialog>
</template>

<script setup>
import { ref, watch, computed, onUnmounted } from 'vue'
import Dialog from 'primevue/dialog'
import { Radar, X, Loader2, RefreshCw, Plus, Monitor, CheckCircle2 } from 'lucide-vue-next'
import api from '@/utils/api'
import { getIcon } from '@/utils/icons'
import { useNotifications } from '@/composables/useNotifications'

const props = defineProps({
  isOpen: Boolean
})

const emit = defineEmits(['close', 'onboarded'])
const { notifySuccess, notifyError } = useNotifications()

const visible = computed({
  get: () => props.isOpen,
  set: (val) => {
    if (!val) close()
  }
})

const scanning = ref(false)
const progress = ref(0)
const results = ref([])
const scanTime = ref(0)
const scanError = ref('')
let abortController = null
let progressInterval = null

const cleanupScan = () => {
  if (progressInterval) {
    clearInterval(progressInterval)
    progressInterval = null
  }
  if (abortController) {
    abortController.abort()
    abortController = null
  }
}

const close = () => {
  cleanupScan()
  scanning.value = false
  emit('close')
}

onUnmounted(() => {
  cleanupScan()
})

const startScan = async () => {
  cleanupScan()
  abortController = new AbortController()
  scanning.value = true
  scanError.value = ''
  progress.value = 0
  results.value = []
  const startTime = Date.now()

  // Progress feedback while scanning
  progressInterval = setInterval(() => {
    if (progress.value < 90) progress.value = Math.min(90, progress.value + Math.floor(Math.random() * 12) + 3)
  }, 600)

  try {
    const res = await api.post('/discovery/scan', {}, { signal: abortController.signal, timeout: 300000 })
    results.value = Array.isArray(res.data) ? res.data : []
    progress.value = 100
    scanTime.value = ((Date.now() - startTime) / 1000).toFixed(1)
  } catch (e) {
    if (e.name === 'CanceledError' || e.code === 'ERR_CANCELED') return
    const detail = e.response?.data?.detail || e.message || 'Discovery scan failed'
    scanError.value = detail
    notifyError(detail)
  } finally {
    if (progressInterval) {
      clearInterval(progressInterval)
      progressInterval = null
    }
    abortController = null
    scanning.value = false
  }
}

const addToInventory = async (device) => {
  try {
    await api.post('/devices/onboard', {
       ip: device.ip,
       mac: device.mac,
       hostname: device.hostname,
       vendor: device.vendor
    })
    notifySuccess(`Device ${device.ip} added to inventory`)
    device.is_new = false
    device.status = 'KNOWN'
    emit('onboarded')
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to add device')
  }
}

watch(() => props.isOpen, (newVal) => {
  if (newVal) startScan()
})
</script>

<style scoped>
.custom-scrollbar::-webkit-scrollbar {
  width: 6px;
}
.custom-scrollbar::-webkit-scrollbar-thumb {
  background: rgba(148, 163, 184, 0.2);
  border-radius: 10px;
}
</style>
