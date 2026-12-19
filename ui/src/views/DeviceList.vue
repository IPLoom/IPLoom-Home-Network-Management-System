<template>
  <div class="space-y-3">
    <!-- Header -->
    <div class="page-header">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Devices</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{{ globalStats.total }} devices discovered</p>
      </div>
      <div class="flex items-center gap-1 p-1 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700/80">
        <!-- Export -->
        <button
          @click="exportDevices"
          class="px-2.5 h-7 rounded-md hover:bg-slate-100 dark:hover:bg-slate-700 hover:text-slate-900 dark:hover:text-white transition-colors text-slate-600 dark:text-slate-400 flex items-center gap-1.5 text-xs font-medium cursor-pointer border-none bg-transparent"
          v-tooltip="'Export Devices to JSON'"
        >
          <Download class="h-3.5 w-3.5" />
          <span class="hidden sm:inline">Export</span>
        </button>

        <div class="w-px h-4 bg-slate-200 dark:bg-slate-700"></div>

        <!-- Import -->
        <button
          @click="$refs.importInput.click()"
          class="px-2.5 h-7 rounded-md hover:bg-slate-100 dark:hover:bg-slate-700 hover:text-slate-900 dark:hover:text-white transition-colors text-slate-600 dark:text-slate-400 flex items-center gap-1.5 text-xs font-medium cursor-pointer border-none bg-transparent"
          v-tooltip="'Import Devices from JSON'"
        >
          <Upload class="h-3.5 w-3.5" />
          <span class="hidden sm:inline">Import</span>
        </button>
        <input type="file" ref="importInput" class="hidden" @change="handleImport" accept=".json" />

        <div class="w-px h-4 bg-slate-200 dark:bg-slate-700"></div>

        <!-- Find New -->
        <button
          @click="isDiscoveryOpen = true"
          class="px-2.5 h-7 rounded-md hover:bg-slate-100 dark:hover:bg-slate-700 hover:text-slate-900 dark:hover:text-white transition-colors text-slate-600 dark:text-slate-400 flex items-center gap-1.5 text-xs font-medium cursor-pointer border-none bg-transparent"
          v-tooltip="'Quick Scan for New Devices'"
        >
          <Radar class="w-3.5 h-3.5" />
          <span class="hidden sm:inline">Find New</span>
        </button>

        <div class="w-px h-4 bg-slate-200 dark:bg-slate-700"></div>

        <!-- Scan Network -->
        <button
          @click="triggerScan"
          :disabled="isScanning"
          class="h-7 w-7 flex items-center justify-center rounded-md hover:bg-slate-100 dark:hover:bg-slate-700 hover:text-slate-900 dark:hover:text-white transition-colors text-slate-600 dark:text-slate-400 cursor-pointer border-none bg-transparent"
          v-tooltip="isScanning ? 'Scanning Network...' : 'Scan Network'"
        >
          <component :is="isScanning ? Loader2 : RefreshCw" class="w-3.5 h-3.5" :class="{ 'animate-spin': isScanning }" />
        </button>
      </div>
    </div>

    <!-- Quick Stats -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <template v-if="loading && devices.length === 0">
        <div v-for="i in 4" :key="'skel-stat-' + i" class="card-stat">
          <div class="relative z-10 flex items-center justify-between w-full">
            <Skeleton width="1.75rem" height="1.75rem" borderRadius="8px" />
            <Skeleton width="3.5rem" height="1rem" borderRadius="9999px" />
          </div>
          <div class="relative z-10 mt-2.5">
            <Skeleton width="2.5rem" height="1.5rem" class="mb-1" />
            <Skeleton width="4rem" height="0.625rem" />
          </div>
        </div>
      </template>
      <template v-else>
        <div v-for="stat in deviceStats" :key="stat.label" class="card-stat group">
          <!-- Sparkline Background -->
          <Sparkline :data="stat.trend" :color="stat.color" class="opacity-15" />

          <!-- Header Row -->
          <div class="relative z-10 flex items-center justify-between w-full">
            <div :class="[stat.bgClass, 'p-1.5 rounded-lg']">
              <component :is="stat.icon" class="h-4 w-4" />
            </div>
            <Tag v-if="stat.change"
              :pt="{
                root: 'bg-slate-50 dark:bg-slate-900/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-700/80'
              }"
            >
              <template #default>
                <span :class="[stat.changeType === 'down' ? 'text-rose-500' : 'text-emerald-600', 'text-[11px] font-semibold tabular-nums']">
                  {{ stat.change }}
                </span>
              </template>
            </Tag>
          </div>

          <!-- Content -->
          <div class="relative z-10 mt-2">
            <p class="heading-xl">
              {{ stat.value }}
            </p>
            <p class="subtext-caps">
              {{ stat.label }}
            </p>
          </div>
        </div>
      </template>
    </div>

    <!-- Unified Filters & Devices Grid -->
    <div class="card-base !p-0 overflow-hidden w-full max-w-full">
      <!-- Filter Bar -->
      <div class="px-4 py-2.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-col md:flex-row gap-2.5 items-center">
        <!-- Search -->
        <div class="relative flex-1 w-full">
          <Search class="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
          <input
            v-model="search"
            @input="debounceFetch"
            type="text"
            placeholder="Search IP, MAC, Vendor or Name..."
            class="input-base"
          />
        </div>
        <div class="flex flex-col sm:flex-row items-center gap-2 w-full md:w-auto">
          <!-- Status Filter (PrimeVue Select for keyboard/ARIA accessibility) -->
          <Select
            v-model="statusFilter"
            :options="statusOptions"
            optionLabel="label"
            optionValue="value"
            @change="fetchDevices"
            placeholder="All Statuses"
            class="w-full sm:w-40 text-xs"
            :pt="{
              root: { class: 'h-[34px] px-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700/80 rounded-lg flex items-center justify-between text-xs font-medium text-slate-700 dark:text-slate-300 outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20' }
            }"
          />

          <!-- Type Filter (PrimeVue Select) -->
          <Select
            v-model="typeFilter"
            :options="typeOptions"
            optionLabel="label"
            optionValue="value"
            @change="fetchDevices"
            placeholder="All Types"
            class="w-full sm:w-40 text-xs"
            :pt="{
              root: { class: 'h-[34px] px-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700/80 rounded-lg flex items-center justify-between text-xs font-medium text-slate-700 dark:text-slate-300 outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20' }
            }"
          />
        </div>
      </div>

      <!-- Display Info Line -->
      <div class="px-4 py-1.5 bg-slate-50/70 dark:bg-slate-900/30 border-b border-slate-200/60 dark:border-slate-700/60 flex items-center justify-between text-[11px] font-medium text-slate-500 dark:text-slate-400">
        <div class="flex items-center gap-1.5">
          <Activity class="h-3.5 w-3.5 text-blue-500" />
          <span>Showing <b class="text-slate-700 dark:text-slate-200">{{ devices.length }}</b> of <b class="text-slate-700 dark:text-slate-200">{{ totalDevices }}</b> devices</span>
        </div>
        <div v-if="sortBy" class="hidden sm:block text-[11px] text-slate-400">
          Sorted by {{ sortBy }} ({{ sortOrder }})
        </div>
      </div>

      <!-- Devices Table -->
      <DeviceTable
        :devices="devices"
        :columns="['device', 'network', 'activity', 'ports', 'type', 'last_seen', 'actions']"
        :approvingId="approvingId"
        :blockingId="blockingId"
        :sortBy="sortBy"
        :sortOrder="sortOrder"
        @sort="toggleSort"
        @approve="approveDevice"
        @block-toggle="toggleBlockList"
        @edit="openEditDialog"
        @delete="confirmDelete"
      />

      <!-- Pagination -->
      <div v-if="totalPages > 1"
        class="flex justify-end items-center gap-2 px-4 py-2.5 border-t border-slate-200/60 dark:border-slate-700/60 bg-slate-50/50 dark:bg-slate-900/30">
        <button @click="changePage(currentPage - 1)" :disabled="currentPage <= 1" class="pagination-btn">
          Previous
        </button>
        <div class="px-3 py-1.5 bg-slate-900 dark:bg-white rounded-lg text-xs font-semibold text-white dark:text-slate-900 tabular-nums">
          {{ currentPage }} / {{ totalPages }}
        </div>
        <button @click="changePage(currentPage + 1)" :disabled="currentPage >= totalPages" class="pagination-btn">
          Next
        </button>
      </div>
    </div>

    <!-- Edit Modal -->
    <EditDeviceModal :isOpen="isEditModalOpen" :device="deviceToEdit" @close="isEditModalOpen = false"
      @save="handleDeviceSaved" />

    <!-- Delete Confirmation Modal -->
    <ConfirmationModal
      :isOpen="!!deviceToDelete"
      title="Delete Device?"
      :message="deviceToDelete ? `Are you sure you want to delete ${deviceToDelete.display_name || deviceToDelete.ip}? This action cannot be undone.` : ''"
      confirmText="Delete"
      type="danger"
      @close="cancelDelete"
      @confirm="deleteDevice"
    />

    <!-- Approve Confirmation Modal -->
    <ConfirmationModal
      :isOpen="!!deviceToApprove"
      title="Trust this Device?"
      :message="deviceToApprove ? `You are about to mark ${deviceToApprove.display_name || deviceToApprove.ip} as a trusted member of your network.` : ''"
      confirmText="Trust Device"
      :loading="!!approvingId"
      @close="deviceToApprove = null"
      @confirm="confirmApprove"
    />

    <!-- Discovery Modal -->
    <DiscoveryModal :isOpen="isDiscoveryOpen" @close="isDiscoveryOpen = false" @onboarded="fetchDevices" />
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, reactive, computed, watch } from 'vue'
import api from '@/utils/api'
import Sparkline from '@/components/Sparkline.vue'
import EditDeviceModal from '@/components/EditDeviceModal.vue'
import DiscoveryModal from '@/components/DiscoveryModal.vue'
import DeviceTable from '@/components/DeviceTable.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import { getIcon } from '@/utils/icons'
import { Download, Upload, RefreshCw, Loader2, Search, ChevronUp, ChevronDown, ChevronRight, ArrowUpDown, Activity, Wifi, Network, Database, ZapOff, Ticket, Filter, Layers, ShieldCheck, ShieldAlert, Radar, Ban, Zap, Clock } from 'lucide-vue-next'
import { DateTime } from 'luxon'
import { formatRelativeTime, parseUTC } from '@/utils/date'
import { useNotifications } from '@/composables/useNotifications'
import { useWebSockets } from '@/composables/useWebSockets'

// PrimeVue components
import Button from 'primevue/button'
import Tag from 'primevue/tag'
import Skeleton from 'primevue/skeleton'
import InputText from 'primevue/inputtext'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import Select from 'primevue/select'
import Toolbar from 'primevue/toolbar'

const { lastNotification } = useWebSockets()
const formatBytes = (bytes) => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i]
}

const isNewDevice = (firstSeen) => {
  if (!firstSeen) return false
  try {
    const firstSeenDate = DateTime.fromISO(firstSeen)
    return DateTime.now().diff(firstSeenDate, 'hours').hours < 24
  } catch (e) {
    return false
  }
}

watch(lastNotification, (notif) => {
  if (notif && (notif.event_type === 'new_device' || notif.event_type === 'status_changed' || notif.event_type === 'completed')) {
    fetchDevices()
  }
})

const devices = ref([])
const totalDevices = ref(0)
const globalStats = ref({ total: 0, online: 0, offline: 0, top_vendor: 'None', top_vendor_count: 0 })
const currentPage = ref(1)
const totalPages = ref(1)
const limit = ref(20)

const expandedRows = ref(new Set())

const toggleRow = (id) => {
  if (expandedRows.value.has(id)) {
    expandedRows.value.delete(id)
  } else {
    expandedRows.value.add(id)
  }
}

const search = ref('')
const statusFilter = ref('')
const typeFilter = ref('')

const sortBy = ref('ip')
const sortOrder = ref('asc')

const isScanning = ref(false)
const isDiscoveryOpen = ref(false)
const loading = ref(false)
const approvingId = ref(null)
const deviceToApprove = ref(null)
const isEditModalOpen = ref(false)
const deviceToEdit = ref(null)

const { notifySuccess, notifyError } = useNotifications()

// PrimeVue Select options
const statusOptions = [
  { label: 'All Statuses', value: '' },
  { label: 'Online', value: 'online' },
  { label: 'Offline', value: 'offline' }
]

import { useSystemStore } from '@/stores/system'
const systemStore = useSystemStore()

const deviceTypes = computed(() => {
  return systemStore.deviceTypes
})

const typeOptions = computed(() => {
  return [
    { label: 'All Types', value: '' },
    ...deviceTypes.value.map(t => ({ label: t, value: t }))
  ]
})

const tableHeaders = [
  { key: 'display_name', label: 'Device', class: 'md:w-1/4' },
  { key: 'mac', label: 'Network Info', class: 'hidden md:table-cell w-1/5' },
  { key: 'activity', label: 'Activity', class: 'hidden md:table-cell w-1/6' },
  { key: 'open_ports', label: 'Open Ports', class: 'hidden md:table-cell w-1/6' },
  { key: 'device_type', label: 'Type', class: 'hidden md:table-cell w-1/12' },
  { key: 'last_seen', label: 'Last Seen', class: 'hidden md:table-cell w-1/12' },
]

const getSortIcon = (key) => {
  if (sortBy.value !== key) return ArrowUpDown
  return sortOrder.value === 'asc' ? ChevronUp : ChevronDown
}

const toggleSort = (key) => {
  if (sortBy.value === key) {
    sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = key
    sortOrder.value = 'asc'
  }
  fetchDevices()
}

const changePage = (page) => {
  if (page < 1 || page > totalPages.value) return
  currentPage.value = page
  fetchDevices()
}

const getDeviceStatusColor = (device) => {
  if (device.status === 'online') return 'bg-emerald-500'
  if (device.status === 'offline') return 'bg-slate-400'
  return 'bg-slate-300'
}

const deviceStats = computed(() => {
  return [
    {
      label: 'Total Devices',
      value: globalStats.value.total,
      icon: Database,
      color: '#3b82f6',
      textColor: 'text-blue-500',
      bgClass: 'bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400',
      trend: [10, 12, 11, 13, 12, 14, 13, 15, 14, 16],
      change: '+2.4%',
      changeType: 'up'
    },
    {
      label: 'Online',
      value: globalStats.value.online,
      icon: Wifi,
      color: '#10b981',
      textColor: 'text-emerald-500',
      bgClass: 'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/30 dark:text-emerald-400',
      trend: [8, 9, 7, 10, 9, 11, 10, 12, 11, 13],
      change: 'Active',
      changeType: 'up'
    },
    {
      label: 'Offline',
      value: globalStats.value.offline,
      icon: ZapOff,
      color: '#f43f5e',
      textColor: 'text-rose-500',
      bgClass: 'bg-rose-100 text-rose-600 dark:bg-rose-900/30 dark:text-rose-400',
      trend: [2, 3, 4, 3, 3, 3, 3, 3, 3, 3],
      change: 'Standby',
      changeType: 'down'
    },
    {
      label: 'Top Vendor',
      value: (globalStats.value.top_vendor && typeof globalStats.value.top_vendor === 'string' && globalStats.value.top_vendor.length > 10) ? globalStats.value.top_vendor.substring(0, 8) + '..' : (globalStats.value.top_vendor || 'None'),
      icon: Ticket,
      color: '#8b5cf6',
      textColor: 'text-violet-500',
      bgClass: 'bg-violet-100 text-violet-600 dark:bg-violet-900/30 dark:text-violet-400',
      trend: [5, 6, 5, 7, 6, 8, 7, 9, 8, 10],
      change: `count: ${globalStats.value.top_vendor_count}`,
      changeType: 'up'
    }
  ]
})


const fetchDevices = async () => {
  loading.value = true
  try {
    const res = await api.get('/devices/', {
      params: {
        page: currentPage.value,
        limit: limit.value,
        search: search.value || undefined,
        status: statusFilter.value || undefined,
        device_type: typeFilter.value || undefined,
        sort_by: sortBy.value,
        sort_order: sortOrder.value
      }
    })
    devices.value = res.data.items
    totalDevices.value = res.data.total
    totalPages.value = res.data.total_pages
    if (res.data.global_stats) {
      globalStats.value = res.data.global_stats
    }
  } catch (e) {
    notifyError('Failed to load devices')
    console.error(e)
  } finally {
    loading.value = false
  }
}

let debounceTimer = null
const debounceFetch = () => {
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    currentPage.value = 1
    fetchDevices()
  }, 300)
}

const triggerScan = async () => {
  isScanning.value = true
  try {
    await api.post('/scans/discovery')
    await new Promise(resolve => setTimeout(resolve, 2000))
    await fetchDevices()
  } catch (e) {
    notifyError('Scan failed')
  } finally {
    isScanning.value = false
  }
}

const approveDevice = (device) => {
  deviceToApprove.value = device
}

const blockingId = ref(null)
const toggleBlockList = async (device) => {
  if (!device.mac || device.mac === 'unknown' || device.mac === 'N/A') {
    notifyError('Cannot block device without a valid MAC address')
    return
  }
  blockingId.value = device.id
  const action = device.is_blocked ? 'unblock' : 'block'
  try {
    const res = await api.post(`/integrations/openwrt/devices/${device.mac}/${action}`)
    if (res.data.status === 'success') {
      await fetchDevices()
      notifySuccess(`Device block status updated successfully`)
    }
  } catch (err) {
    notifyError(err.response?.data?.detail || `Failed to ${action} device`)
  } finally {
    blockingId.value = null
  }
}

const confirmApprove = async () => {
  if (!deviceToApprove.value) return
  
  const device = deviceToApprove.value
  approvingId.value = device.id
  try {
    await api.patch(`/devices/${device.id}`, { is_trusted: true })
    await fetchDevices()
    notifySuccess(`"${device.display_name || device.ip}" is now trusted`)
    deviceToApprove.value = null
  } catch (e) {
    notifyError('Failed to approve device')
  } finally {
    approvingId.value = null
  }
}

const deviceToDelete = ref(null)
const confirmDelete = (device) => { deviceToDelete.value = device }
const cancelDelete = () => { deviceToDelete.value = null }

const deleteDevice = async () => {
  if (!deviceToDelete.value) return
  try {
    await api.delete(`/devices/${deviceToDelete.value.id}`)
    await fetchDevices()
    notifySuccess('Device deleted successfully')
    deviceToDelete.value = null
  } catch (e) {
    notifyError('Failed to delete device')
  }
}

const openEditDialog = (device) => {
  deviceToEdit.value = { ...device } // Clone to avoid direct mutation
  isEditModalOpen.value = true
}

const handleDeviceSaved = async () => {
  await fetchDevices()
}

const exportDevices = async () => {
  try {
    const res = await api.get('/devices/export/json')
    const dataStr = JSON.stringify(res.data, null, 2)
    const blob = new Blob([dataStr], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const dateStr = DateTime.now().toUTC().toFormat('yyyy-MM-dd')
    a.download = `devices-${dateStr}.json`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    notifyError('Export failed')
  }
}

const handleImport = async (event) => {
  const file = event.target.files[0]
  if (!file) return
  try {
    const text = await file.text()
    const data = JSON.parse(text)
    await api.post('/devices/import/json', data)
    await fetchDevices()
    notifySuccess('Devices imported successfully')
  } catch (e) {
    notifyError('Import failed')
  }
}

let pollInterval = null

onMounted(() => {
  fetchDevices()
  pollInterval = setInterval(fetchDevices, 30000) // Increase interval for paginated view
})

onUnmounted(() => {
  if (pollInterval) clearInterval(pollInterval)
})
</script>
