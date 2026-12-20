<script setup>
import { ref, onMounted, computed } from 'vue'
import { 
  Database, 
  RefreshCw, 
  Save, 
  Trash2, 
  AlertTriangle,
  Zap,
  Clock,
  CheckCircle2,
  Loader2,
  ShieldCheck
} from 'lucide-vue-next'

import api from '@/utils/api'
import { formatBytes } from '@/utils/format'
import { formatDate as formatUtcDate } from '@/utils/date'
import ConfirmationModal from '@/components/ConfirmationModal.vue'

// PrimeVue components
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'
import InputText from 'primevue/inputtext'

const periodOptions = [
  { value: 1, label: 'Hourly' },
  { value: 12, label: '12 Hours' },
  { value: 24, label: 'Daily (24h)' },
  { value: 168, label: 'Weekly (7d)' },
  { value: 720, label: 'Monthly (30d)' }
]

const props = defineProps({
  deviceId: {
    type: String,
    required: true
  }
})

const quota = ref(null)
const status = ref(null)
const loading = ref(true)
const saving = ref(false)
const error = ref(null)

const isDeleteModalOpen = ref(false)
const isResetModalOpen = ref(false)
const isUnblockModalOpen = ref(false)
const processingAction = ref(false)

const form = ref({
  limit_mb: 100,
  period_hours: 24,
  enabled: true
})

const fetchQuota = async () => {
  loading.value = true
  try {
    const [qRes, sRes] = await Promise.all([
      api.get(`/internet-quotas/devices/${props.deviceId}`),
      api.get(`/internet-quotas/devices/${props.deviceId}/status`)
    ])
    
    if (qRes.data) {
      const data = qRes.data
      quota.value = data
      form.value.limit_mb = Math.round(data.limit_bytes / (1024 * 1024))
      form.value.period_hours = data.period_hours
      form.value.enabled = data.enabled
    } else {
      quota.value = null
    }
    
    if (sRes.data) {
      status.value = sRes.data
    }
  } catch (err) {
    error.value = "Failed to load quota settings"
  } finally {
    loading.value = false
  }
}

const saveQuota = async () => {
  saving.value = true
  error.value = null
  try {
    await api.post(`/internet-quotas/devices/${props.deviceId}`, {
      device_id: props.deviceId,
      limit_bytes: form.value.limit_mb * 1024 * 1024,
      period_hours: form.value.period_hours,
      enabled: form.value.enabled
    })
    
    await fetchQuota()
  } catch (err) {
    error.value = err.response?.data?.detail || "Failed to save quota"
  } finally {
    saving.value = false
  }
}

const confirmDelete = async () => {
  processingAction.value = true
  try {
    await api.delete(`/internet-quotas/devices/${props.deviceId}`)
    quota.value = null
    status.value = null
    isDeleteModalOpen.value = false
  } catch (err) {
    error.value = "Failed to delete quota"
  } finally {
    processingAction.value = false
  }
}

const confirmReset = async () => {
  processingAction.value = true
  try {
    await api.post(`/internet-quotas/devices/${props.deviceId}/reset`)
    await fetchQuota()
    isResetModalOpen.value = false
  } catch (err) {
    error.value = "Failed to reset usage"
  } finally {
    processingAction.value = false
  }
}

const confirmUnblock = async () => {
  processingAction.value = true
  try {
    // Manually unblock by setting is_manual_unblock to true
    await api.patch(`/devices/${props.deviceId}`, {
      is_manual_unblock: true
    })
    await fetchQuota()
    isUnblockModalOpen.value = false
  } catch (err) {
    error.value = "Failed to apply manual unblock"
  } finally {
    processingAction.value = false
  }
}

const formatDate = (dateStr) => {
  if (!dateStr) return 'N/A'
  return formatUtcDate(dateStr)
}

onMounted(fetchQuota)
</script>

<template>
  <div class="space-y-4">
    <div class="card-base overflow-hidden relative !p-0">
      <!-- Top Section: Title & Header -->
      <div class="px-5 py-4 border-b border-slate-200/80 dark:border-slate-700/80">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <div class="w-9 h-9 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-700 dark:text-slate-300 shrink-0">
              <Zap class="w-4 h-4" />
            </div>
            <div>
              <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Internet Data Quota</h2>
              <p class="text-xs text-slate-500 dark:text-slate-400">Control total bandwidth consumption over time.</p>
            </div>
          </div>

          <div v-if="quota" class="flex items-center gap-2">
            <button
              type="button"
              @click.stop="isResetModalOpen = true"
              class="flex items-center gap-1.5 px-3 h-8 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300 rounded-lg transition-colors font-semibold text-xs"
              title="Reset Consumption Counter"
            >
              <RefreshCw class="w-3.5 h-3.5" />
              <span>Reset</span>
            </button>
            <button
              type="button"
              @click.stop="isDeleteModalOpen = true"
              aria-label="Remove quota policy"
              class="h-8 w-8 flex items-center justify-center bg-red-50 dark:bg-red-900/20 hover:bg-red-100 dark:hover:bg-red-900/40 text-red-600 dark:text-red-400 rounded-lg transition-colors"
              title="Remove Policy"
            >
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      <!-- Center Section: Real-time Stats & Progress -->
      <div v-if="status && quota" class="p-5 border-b border-slate-200/80 dark:border-slate-700/80 space-y-4">
        <!-- Stats Grid -->
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div class="p-3 bg-slate-50 dark:bg-slate-900/40 rounded-lg border border-slate-200/70 dark:border-slate-800">
            <div class="label-caps mb-1">Usage</div>
            <div class="flex items-baseline gap-1.5">
              <span class="text-lg font-bold text-slate-900 dark:text-white tabular-nums">{{ formatBytes(status.current_usage) }}</span>
              <span class="text-[11px] font-medium text-slate-500 tabular-nums">/ {{ formatBytes(status.limit_bytes) }}</span>
            </div>
          </div>

          <div class="p-3 bg-slate-50 dark:bg-slate-900/40 rounded-lg border border-slate-200/70 dark:border-slate-800">
            <div class="label-caps mb-1">Status</div>
            <div class="flex items-center gap-2">
              <div :class="status.is_exceeded ? 'bg-red-500 animate-pulse' : 'bg-emerald-500'" class="w-2 h-2 rounded-full"></div>
              <div class="text-xs font-semibold text-slate-900 dark:text-white">
                {{ status.is_exceeded ? 'Quota Exceeded' : 'Under Limit' }}
              </div>
            </div>
          </div>

          <div class="p-3 bg-slate-50 dark:bg-slate-900/40 rounded-lg border border-slate-200/70 dark:border-slate-800">
            <div class="label-caps mb-1">Resets</div>
            <div class="text-xs font-semibold text-slate-700 dark:text-slate-300 truncate tabular-nums">
              {{ formatDate(status.next_reset_at) }}
            </div>
          </div>
        </div>

        <!-- Progress Bar -->
        <div class="space-y-1.5">
          <div class="flex items-center justify-between">
            <h3 class="label-caps">Consumption</h3>
            <span class="text-sm font-bold tabular-nums" :class="status.is_exceeded ? 'text-red-500' : (status.percent_used > 85 ? 'text-amber-500' : 'text-slate-900 dark:text-white')">
              {{ Math.round(status.percent_used) }}%
            </span>
          </div>

          <div class="h-2.5 bg-slate-100 dark:bg-slate-900 rounded-full border border-slate-200 dark:border-slate-800 overflow-hidden">
            <div
              class="h-full rounded-full transition-all duration-500 ease-out"
              :class="[
                status.is_exceeded ? 'bg-red-500' : (status.percent_used > 85 ? 'bg-amber-500' : 'bg-slate-900 dark:bg-white')
              ]"
              :style="{ width: Math.min(status.percent_used, 100) + '%' }"
            ></div>
          </div>
        </div>
      </div>

      <!-- Modals -->
      <ConfirmationModal
        :isOpen="isDeleteModalOpen"
        title="Remove Quota Policy"
        message="Are you sure you want to permanently remove the internet data quota for this device? All usage history and limits will be deleted."
        confirmText="Remove Policy"
        type="danger"
        :loading="processingAction"
        @close="isDeleteModalOpen = false"
        @confirm="confirmDelete"
      />

      <ConfirmationModal
        :isOpen="isResetModalOpen"
        title="Reset Data Usage"
        message="This will reset the current consumption counter to zero. If the device was blocked due to quota, access will be restored until the limit is reached again."
        confirmText="Reset Now"
        :loading="processingAction"
        @close="isResetModalOpen = false"
        @confirm="confirmReset"
      />

      <!-- Configuration Form Section -->
      <div class="p-5 space-y-4">
        <h3 class="label-caps">Quota Configuration</h3>

        <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div class="space-y-1.5">
            <label for="quota-limit-mb" class="label-caps">Limit (MB)</label>
            <div class="relative">
              <InputText
                id="quota-limit-mb"
                v-model.number="form.limit_mb"
                type="number"
                class="w-full h-9 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg px-3 pr-10 text-sm font-medium focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors dark:text-white"
                placeholder="e.g. 500"
              />
              <div class="absolute right-3 top-1/2 -translate-y-1/2 text-[11px] font-semibold text-slate-400">MB</div>
            </div>
          </div>

          <div class="space-y-1.5">
            <label class="label-caps">Reset Window</label>
            <Select
              v-model.number="form.period_hours"
              :options="periodOptions"
              optionLabel="label"
              optionValue="value"
              class="w-full text-sm"
              :pt="{
                root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm font-medium outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300' }
              }"
            />
          </div>

          <div class="flex flex-col justify-end pb-1">
            <label class="flex items-center gap-2.5 cursor-pointer group">
              <ToggleSwitch v-model="form.enabled" />
              <span class="text-xs font-semibold" :class="form.enabled ? 'text-slate-900 dark:text-white' : 'text-slate-400'">
                {{ form.enabled ? 'Enabled' : 'Paused' }}
              </span>
            </label>
          </div>
        </div>

        <div class="flex justify-end pt-3 border-t border-slate-100 dark:border-slate-800">
          <button
            @click="saveQuota"
            :disabled="saving"
            class="btn-primary h-9 px-4"
          >
            <Save v-if="!saving" class="w-3.5 h-3.5" />
            <Loader2 v-else class="w-3.5 h-3.5 animate-spin" />
            {{ quota ? 'Update Policy' : 'Enable Quota' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="error" class="p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/50 rounded-lg text-red-600 dark:text-red-400 text-xs font-medium flex items-center gap-2.5">
      <AlertTriangle class="w-4 h-4 shrink-0" />
      <span>{{ error }}</span>
    </div>
  </div>
</template>
