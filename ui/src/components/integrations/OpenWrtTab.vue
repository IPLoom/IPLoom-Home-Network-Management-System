<template>
  <div class="space-y-6">
    <!-- Header Card -->
    <div class="card-base !p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <span>OpenWrt Router Interface</span>
          <span :class="[
            'px-2 py-0.5 text-xs font-semibold rounded-full uppercase tracking-wider',
            isConfigured && isVerified
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-400'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-400'
          ]">
            {{ isConfigured && isVerified ? 'Connected' : (isConfigured ? 'Not Verified' : 'Not Configured') }}
          </span>
        </h2>
        <p v-if="url" class="text-xs font-mono text-slate-400 dark:text-slate-500 mt-1 truncate max-w-sm sm:max-w-md">
          Router URL: {{ url }}
        </p>
      </div>

      <div class="flex items-center gap-3">
        <button 
          @click="syncOpenWrt" 
          :disabled="syncing || !isConfigured"
          class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer shadow-sm flex items-center gap-2 border-none"
        >
          <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': syncing }" />
          <span>{{ syncing ? 'Syncing...' : 'Sync Now' }}</span>
        </button>
      </div>
    </div>

    <!-- Error State -->
    <div v-if="error" class="bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg p-4 text-red-700 dark:text-red-400 text-sm flex items-start gap-3">
      <AlertTriangle class="h-5 w-5 mt-0.5 shrink-0 text-red-600 dark:text-red-400" />
      <div>
        <h4 class="font-semibold">Integration Error</h4>
        <p class="mt-0.5">{{ error }}</p>
      </div>
    </div>

    <div v-if="loading" class="card-base space-y-3">
      <Skeleton width="12rem" height="1rem" />
      <Skeleton v-for="i in 4" :key="i" width="100%" height="2.75rem" borderRadius="8px" />
    </div>

    <template v-else-if="isConfigured && isVerified">
      <!-- Router Health & Port Forwards -->
      <div v-if="routerHealth" class="space-y-4">
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div class="card-stat">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Router Load (1m / 5m)</span>
            <div class="text-lg font-bold text-slate-900 dark:text-white mt-1 font-mono">
              {{ routerHealth.system?.load_1m ?? '—' }} / {{ routerHealth.system?.load_5m ?? '—' }}
            </div>
            <div class="text-[11px] text-slate-400">Uptime: {{ formatUptime(routerHealth.system?.uptime_seconds) }}</div>
          </div>
          <div class="card-stat">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Router Memory</span>
            <div class="text-lg font-bold text-slate-900 dark:text-white mt-1 font-mono">
              {{ routerMemPct != null ? `${routerMemPct}%` : '—' }}
            </div>
            <div class="text-[11px] text-slate-400">Available: {{ formatBytes(routerHealth.system?.memory_available || routerHealth.system?.memory_free || 0) }}</div>
          </div>
          <div class="card-stat">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">WAN Interface</span>
            <div class="text-sm font-bold mt-1 font-mono truncate" :class="routerHealth.wan?.up ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'">
              {{ routerHealth.wan?.ipv4 || (routerHealth.wan?.up ? 'Up' : 'Down') }}
            </div>
            <div class="text-[11px] text-slate-400">{{ routerHealth.wan?.device || 'wan' }} · {{ routerHealth.wan?.proto || '—' }}</div>
          </div>
          <div class="card-stat">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Port Forwards</span>
            <div class="text-lg font-bold mt-1" :class="(routerHealth.port_forwards?.length || 0) > 0 ? 'text-amber-600 dark:text-amber-400' : 'text-slate-900 dark:text-white'">
              {{ routerHealth.port_forwards?.length || 0 }}
            </div>
            <div class="text-[11px] text-slate-400">Active WAN redirects</div>
          </div>
        </div>

        <div v-if="routerHealth.port_forwards?.length" class="card-base !p-0 overflow-hidden">
          <div class="px-5 py-3 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Active Firewall Port Forwards</h3>
            <span class="text-xs font-mono text-slate-400">{{ routerHealth.port_forwards.length }} rules</span>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-left text-[10px] uppercase text-slate-400 border-b border-slate-100 dark:border-slate-800">
                  <th class="px-5 py-2.5">Rule</th>
                  <th class="px-5 py-2.5">Proto</th>
                  <th class="px-5 py-2.5">External Port</th>
                  <th class="px-5 py-2.5">Internal Target</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
                <tr v-for="pf in routerHealth.port_forwards" :key="pf.id" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td class="px-5 py-2.5 font-medium text-slate-800 dark:text-slate-100">{{ pf.name }}</td>
                  <td class="px-5 py-2.5 font-mono uppercase text-slate-500">{{ pf.proto }}</td>
                  <td class="px-5 py-2.5 font-mono font-semibold text-amber-600 dark:text-amber-400">:{{ pf.src_dport || '*' }}</td>
                  <td class="px-5 py-2.5 font-mono text-slate-700 dark:text-slate-200">{{ pf.dest_ip }}:{{ pf.dest_port }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- Synced Devices Table -->
      <div class="space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <Cpu class="h-5 w-5 text-teal-500" />
            <span>Active DHCP / Wireless Leases ({{ filteredDevices.length }})</span>
          </h3>

          <IconField class="w-full sm:max-w-xs">
            <InputIcon>
              <Search class="w-4 h-4 text-slate-400" />
            </InputIcon>
            <InputText 
              v-model="searchQuery" 
              placeholder="Search OpenWrt devices..." 
              class="w-full"
              :pt="{ root: 'input-base' }"
            />
          </IconField>
        </div>

        <div class="content-panel">
          <DeviceTable
            :devices="filteredDevices"
            :columns="['device', 'network', 'interface', 'last_seen', 'actions']"
            :approvingId="approvingId"
            :blockingId="blockingId"
            @approve="approveDevice"
            @block-toggle="toggleBlockList"
            @edit="openEditDialog"
            @delete="confirmDelete"
          >
            <!-- Interface / Network slot headers -->
            <template #extra-headers>
              <th class="hidden md:table-cell table-header-cell w-1/5 font-bold">Interface / Network</th>
            </template>
            
            <!-- Interface / Network slot cells -->
            <template #extra-cells="{ device }">
              <td class="hidden md:table-cell table-data-cell">
                <span class="text-xs text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-900 px-2.5 py-1 rounded border border-slate-200/40 dark:border-slate-800/40 font-semibold">
                  {{ device.attributes?.interface || 'lan' }}
                </span>
              </td>
            </template>

            <!-- Mobile details slot -->
            <template #extra-mobile-details="{ device }">
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Interface / Network</p>
                  <span class="text-xs text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-900 px-2.5 py-1 rounded border border-slate-200/40 dark:border-slate-800/40 font-semibold">
                    {{ device.attributes?.interface || 'lan' }}
                  </span>
                </div>
              </div>
            </template>
          </DeviceTable>
        </div>

        <!-- Modals -->
        <EditDeviceModal 
          :isOpen="isEditModalOpen" 
          :device="deviceToEdit" 
          @close="isEditModalOpen = false"
          @save="handleDeviceSaved" 
        />

        <ConfirmationModal
          :isOpen="!!deviceToDelete"
          title="Delete Device?"
          :message="deviceToDelete ? `Are you sure you want to delete ${deviceToDelete.display_name || deviceToDelete.ip}? This action cannot be undone.` : ''"
          confirmText="Delete"
          type="danger"
          :loading="deletingDevice"
          @close="cancelDelete"
          @confirm="deleteDevice"
        />

        <ConfirmationModal
          :isOpen="!!deviceToApprove"
          title="Trust this Device?"
          :message="deviceToApprove ? `You are about to mark ${deviceToApprove.display_name || deviceToApprove.ip} as a trusted member of your network.` : ''"
          confirmText="Trust Device"
          :loading="!!approvingId"
          @close="deviceToApprove = null"
          @confirm="confirmApprove"
        />
      </div>
    </template>

    <div v-else class="bg-white dark:bg-slate-800 rounded-lg p-8 border border-slate-200/60 dark:border-slate-700/60 text-center shadow-sm">
      <div class="max-w-md mx-auto space-y-4">
        <div class="w-16 h-16 bg-amber-50 dark:bg-amber-500/10 text-amber-600 dark:text-amber-400 rounded-full flex items-center justify-center mx-auto">
          <AlertTriangle class="h-8 w-8 text-amber-600 dark:text-amber-450" />
        </div>
        <div>
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-100">OpenWrt integration is inactive</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Please make sure that the integration is enabled and credentials are verified in Settings page.
          </p>
        </div>
        <div>
          <router-link 
            to="/settings?tab=integrations&provider=openwrt" 
            class="btn-primary !px-4 !py-2.5 rounded-lg text-sm font-semibold transition-all active:scale-95 shadow-sm inline-flex items-center justify-center cursor-pointer border-none"
          >
            Go to Settings
          </router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import Skeleton from 'primevue/skeleton'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'
import DeviceTable from '@/components/DeviceTable.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'
import EditDeviceModal from '@/components/EditDeviceModal.vue'

// PrimeVue components
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'

import {
  RefreshCw,
  AlertTriangle,
  Cpu,
  Search
} from 'lucide-vue-next'
import { formatBytes } from '@/utils/format'

const { notifySuccess, notifyError } = useNotifications()

const loading = ref(true)
const syncing = ref(false)
const error = ref(null)

const isConfigured = ref(false)
const isVerified = ref(false)
const url = ref('')
const devices = ref([])
const searchQuery = ref('')
const routerHealth = ref(null)

const routerMemPct = computed(() => {
  const sys = routerHealth.value?.system
  if (!sys?.memory_total) return null
  const avail = sys.memory_available ?? sys.memory_free ?? 0
  return Math.round(((sys.memory_total - avail) / sys.memory_total) * 100)
})

const formatUptime = (secs) => {
  if (!secs) return '—'
  const d = Math.floor(secs / 86400)
  const h = Math.floor((secs % 86400) / 3600)
  const m = Math.floor((secs % 3600) / 60)
  return d > 0 ? `${d}d ${h}h` : `${h}h ${m}m`
}

// Action states
const deviceToEdit = ref(null)
const isEditModalOpen = ref(false)
const deviceToDelete = ref(null)
const deviceToApprove = ref(null)
const approvingId = ref(null)
const blockingId = ref(null)

const fetchOpenWrtData = async () => {
  loading.value = true
  error.value = null
  try {
    const res = await api.get('/integrations/openwrt/data')
    isConfigured.value = res.data.enabled
    isVerified.value = res.data.verified
    url.value = res.data.url || ''
    devices.value = res.data.devices || []
    if (isConfigured.value && isVerified.value) {
      api.get('/integrations/openwrt/router-health')
        .then(r => { routerHealth.value = r.data })
        .catch(() => { routerHealth.value = null })
    }
  } catch (err) {
    console.error('Error fetching OpenWrt data:', err)
    error.value = err.response?.data?.detail || 'Failed to load OpenWrt integration details.'
  } finally {
    loading.value = false
  }
}

// Action handlers implementation
const approveDevice = (device) => {
  deviceToApprove.value = device
}

const confirmApprove = async () => {
  if (!deviceToApprove.value) return
  const device = deviceToApprove.value
  approvingId.value = device.id
  try {
    await api.patch(`/devices/${device.id}`, { is_trusted: true })
    await fetchOpenWrtData()
    notifySuccess(`"${device.display_name || device.ip}" is now trusted`)
    deviceToApprove.value = null
  } catch (e) {
    notifyError('Failed to approve device')
  } finally {
    approvingId.value = null
  }
}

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
      device.is_blocked = !device.is_blocked
      notifySuccess(`Device ${device.is_blocked ? 'blocked' : 'unblocked'} successfully`)
    }
  } catch (err) {
    notifyError(err.response?.data?.detail || `Failed to ${action} device`)
  } finally {
    blockingId.value = null
  }
}

const confirmDelete = (device) => {
  deviceToDelete.value = device
}

const deletingDevice = ref(false)

const cancelDelete = () => {
  if (!deletingDevice.value) deviceToDelete.value = null
}

const deleteDevice = async () => {
  if (!deviceToDelete.value || deletingDevice.value) return
  deletingDevice.value = true
  try {
    await api.delete(`/devices/${deviceToDelete.value.id}`)
    await fetchOpenWrtData()
    notifySuccess('Device deleted successfully')
    deviceToDelete.value = null
  } catch (e) {
    notifyError('Failed to delete device')
  } finally {
    deletingDevice.value = false
  }
}

const openEditDialog = (device) => {
  deviceToEdit.value = { ...device }
  isEditModalOpen.value = true
}

const handleDeviceSaved = async () => {
  await fetchOpenWrtData()
}

const syncOpenWrt = async () => {
  syncing.value = true
  try {
    await api.post('/integrations/openwrt/sync')
    notifySuccess('OpenWrt synchronization queued in background')
    setTimeout(fetchOpenWrtData, 2000)
  } catch (err) {
    console.error('Failed to trigger OpenWrt sync:', err)
    notifyError(err.response?.data?.detail || 'Failed to start OpenWrt synchronization.')
  } finally {
    syncing.value = false
  }
}

const filteredDevices = computed(() => {
  const query = searchQuery.value.toLowerCase().trim()
  if (!query) return devices.value
  return devices.value.filter(d => 
    d.name.toLowerCase().includes(query) || 
    d.mac.toLowerCase().includes(query) || 
    (d.ip && d.ip.toLowerCase().includes(query))
  )
})

onMounted(() => {
  fetchOpenWrtData()
})
</script>
