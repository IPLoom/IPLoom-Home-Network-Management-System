<template>
  <div class="space-y-6">
    <!-- Header Card -->
    <div class="card-base !p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <span>Tailscale VPN Integration</span>
          <span :class="[
            'px-2 py-0.5 text-xs font-semibold rounded-full uppercase tracking-wider',
            isConfigured
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-400'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-400'
          ]">
            {{ isConfigured ? 'Connected' : 'Not Configured' }}
          </span>
        </h2>
        <p v-if="tailnet" class="text-xs font-mono text-slate-400 dark:text-slate-500 mt-1 truncate max-w-sm sm:max-w-md">
          Tailnet: {{ tailnet }}
        </p>
      </div>

      <div class="flex items-center gap-3">
        <button 
          @click="syncTailscale" 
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

    <template v-else-if="isConfigured">
      <!-- Synced Devices Table -->
      <div class="space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <Cloud class="h-5 w-5 text-teal-500" />
            <span>Active Tailnet Nodes ({{ filteredDevices.length }})</span>
          </h3>

          <IconField class="w-full sm:max-w-xs">
            <InputIcon>
              <Search class="w-4 h-4 text-slate-400" />
            </InputIcon>
            <InputText 
              v-model="searchQuery" 
              placeholder="Search Tailscale devices..." 
              class="w-full"
              :pt="{ root: 'input-base' }"
            />
          </IconField>
        </div>

        <div class="content-panel">
          <DeviceTable
            :devices="filteredDevices"
            :columns="['device', 'network', 'tailscale_meta', 'last_seen', 'actions']"
            :approvingId="approvingId"
            :customRowClick="true"
            @row-click="handleNodeClick"
            @approve="approveDevice"
            @edit="openEditDialog"
            @delete="confirmDelete"
          >
            <template #extra-headers>
              <th class="hidden md:table-cell table-header-cell">Key & Routes</th>
            </template>

            <template #extra-cells="{ device }">
              <td class="hidden md:table-cell table-data-cell">
                <div class="flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
                  <span v-if="device.is_exit_node" class="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-600 dark:text-blue-400">
                    Exit Node
                  </span>
                  <span v-if="(device.enabled_routes || []).length > 0" class="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-400" :title="(device.enabled_routes || []).join(', ')">
                    {{ device.enabled_routes.length }} Route{{ device.enabled_routes.length > 1 ? 's' : '' }}
                  </span>
                  <span v-if="device.update_available" class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-400">
                    Update Avail
                  </span>
                  <span v-if="device.key_expiry_disabled" class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">
                    No Expiry
                  </span>
                  <span v-else-if="device.key_expiry" class="px-1.5 py-0.5 rounded font-mono"
                    :class="parseUTC(device.key_expiry).toMillis() - Date.now() < 7 * 86400000
                      ? 'bg-red-500/15 text-red-600 dark:text-red-400'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-500'">
                    Exp {{ parseUTC(device.key_expiry).toLocal().toFormat('dd/MM/yyyy') }}
                  </span>
                </div>
              </td>
            </template>

            <!-- Mobile details slot -->
            <template #extra-mobile-details="{ device }">
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Tailscale OS</p>
                  <span class="text-xs text-slate-600 dark:text-slate-400 font-semibold">
                    {{ device.os || 'Unknown' }}
                  </span>
                </div>
                <div>
                  <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">LAN Device</p>
                  <span class="text-xs font-semibold" :class="device.device_id ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400'">
                    {{ device.device_id ? (device.linked_device_name || 'Linked') : 'Unlinked' }}
                  </span>
                </div>
              </div>
            </template>
          </DeviceTable>
        </div>

        <!-- Link Unlinked Tailscale Node to LAN Device Modal -->
        <Dialog
          v-model:visible="isLinkModalOpen"
          modal
          :header="nodeToLink ? `Link ${nodeToLink.display_name || nodeToLink.ip} to LAN Device` : 'Link to LAN Device'"
          class="w-full max-w-md"
        >
          <div class="space-y-3">
            <p class="text-xs text-slate-500 dark:text-slate-400">
              This Tailscale node is not linked to a LAN device yet. Select a LAN device below to connect them so clicking this node opens its Device Details page.
            </p>
            <InputText
              v-model="lanSearch"
              placeholder="Search LAN devices by name, IP, or MAC..."
              class="w-full"
              :pt="{ root: 'input-base' }"
            />
            <div class="max-h-64 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg">
              <div v-if="loadingLanDevices" class="p-4 text-center text-xs text-slate-400">Loading LAN devices...</div>
              <div v-else-if="filteredLanDevices.length === 0" class="p-4 text-center text-xs text-slate-400">No matching LAN devices</div>
              <button
                v-for="d in filteredLanDevices"
                :key="d.id"
                type="button"
                @click="linkToLanDevice(d)"
                :disabled="linking"
                class="w-full flex items-center justify-between px-3 py-2.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/70 transition-colors cursor-pointer border-none bg-transparent"
              >
                <div class="min-w-0">
                  <div class="text-xs font-semibold text-slate-900 dark:text-white truncate">{{ d.display_name || d.name || d.ip }}</div>
                  <div class="text-[11px] font-mono text-slate-400 truncate">{{ d.ip }} <span v-if="d.mac">· {{ d.mac }}</span></div>
                </div>
                <span class="text-[11px] font-semibold text-blue-600 dark:text-blue-400 shrink-0 ml-2">Link</span>
              </button>
            </div>
          </div>
        </Dialog>

        <!-- Modals -->
        <EditDeviceModal 
          :isOpen="isEditModalOpen" 
          :device="deviceToEdit" 
          apiPrefix="/integrations/tailscale/devices"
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
          <AlertTriangle class="h-8 w-8 text-amber-600 dark:text-amber-400" />
        </div>
        <div>
          <h3 class="text-lg font-bold text-slate-800 dark:text-slate-100">Tailscale integration is inactive</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Please make sure that the integration is enabled and credentials are configured in Settings page.
          </p>
        </div>
        <div>
          <router-link 
            to="/settings?tab=integrations&provider=tailscale" 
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
import { useRouter } from 'vue-router'
import Skeleton from 'primevue/skeleton'
import Dialog from 'primevue/dialog'
import api from '@/utils/api'
import { parseUTC } from '@/utils/date'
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
  Cloud,
  Search
} from 'lucide-vue-next'

const { notifySuccess, notifyError } = useNotifications()
const router = useRouter()

const loading = ref(true)
const syncing = ref(false)
const error = ref(null)

const isConfigured = ref(false)
const tailnet = ref('-')
const devices = ref([])
const searchQuery = ref('')

// Link-to-LAN modal state
const isLinkModalOpen = ref(false)
const nodeToLink = ref(null)
const lanDevices = ref([])
const loadingLanDevices = ref(false)
const linking = ref(false)
const lanSearch = ref('')

const filteredLanDevices = computed(() => {
  const q = lanSearch.value.toLowerCase().trim()
  if (!q) return lanDevices.value
  return lanDevices.value.filter(d =>
    (d.display_name || '').toLowerCase().includes(q) ||
    (d.name || '').toLowerCase().includes(q) ||
    (d.ip || '').toLowerCase().includes(q) ||
    (d.mac || '').toLowerCase().includes(q)
  )
})

const handleNodeClick = async (node) => {
  if (node.device_id) {
    router.push({ name: 'DeviceDetails', params: { id: node.device_id } })
    return
  }
  nodeToLink.value = node
  lanSearch.value = ''
  isLinkModalOpen.value = true
  loadingLanDevices.value = true
  try {
    const res = await api.get('/devices/', { params: { limit: 500 } })
    lanDevices.value = res.data?.items || []
  } catch (e) {
    notifyError('Failed to load LAN devices')
  } finally {
    loadingLanDevices.value = false
  }
}

const linkToLanDevice = async (lanDevice) => {
  if (!nodeToLink.value || linking.value) return
  linking.value = true
  try {
    await api.patch(`/integrations/tailscale/devices/${nodeToLink.value.id}`, { device_id: lanDevice.id })
    notifySuccess(`Linked ${nodeToLink.value.display_name || nodeToLink.value.ip} to ${lanDevice.display_name || lanDevice.ip}`)
    isLinkModalOpen.value = false
    await fetchTailscaleData()
    router.push({ name: 'DeviceDetails', params: { id: lanDevice.id } })
  } catch (e) {
    notifyError('Failed to link Tailscale node')
  } finally {
    linking.value = false
  }
}

// Action states
const deviceToEdit = ref(null)
const isEditModalOpen = ref(false)
const deviceToDelete = ref(null)
const deviceToApprove = ref(null)
const approvingId = ref(null)

const fetchTailscaleData = async () => {
  loading.value = true
  error.value = null
  try {
    const configRes = await api.get('/integrations/tailscale/config')
    isConfigured.value = configRes.data.enabled && !!configRes.data.api_key
    tailnet.value = configRes.data.tailnet || '-'
    
    if (isConfigured.value) {
      const devRes = await api.get('/integrations/tailscale/devices')
      devices.value = devRes.data || []
    }
  } catch (err) {
    console.error('Error fetching Tailscale data:', err)
    error.value = err.response?.data?.detail || 'Failed to load Tailscale integration details.'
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
    await api.patch(`/integrations/tailscale/devices/${device.id}`, { is_trusted: true })
    await fetchTailscaleData()
    notifySuccess(`"${device.display_name || device.ip}" is now trusted`)
    deviceToApprove.value = null
  } catch (e) {
    notifyError('Failed to approve device')
  } finally {
    approvingId.value = null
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
    await api.delete(`/integrations/tailscale/devices/${deviceToDelete.value.id}`)
    await fetchTailscaleData()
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
  await fetchTailscaleData()
}

const syncTailscale = async () => {
  syncing.value = true
  try {
    await api.post('/integrations/tailscale/sync')
    notifySuccess('Tailscale synchronization queued in background')
    setTimeout(fetchTailscaleData, 2000)
  } catch (err) {
    console.error('Failed to trigger Tailscale sync:', err)
    notifyError(err.response?.data?.detail || 'Failed to start Tailscale synchronization.')
  } finally {
    syncing.value = false
  }
}

const filteredDevices = computed(() => {
  const query = searchQuery.value.toLowerCase().trim()
  if (!query) return devices.value
  return devices.value.filter(d => 
    d.name?.toLowerCase().includes(query) || 
    (d.ip && d.ip.toLowerCase().includes(query))
  )
})

onMounted(() => {
  fetchTailscaleData()
})
</script>
