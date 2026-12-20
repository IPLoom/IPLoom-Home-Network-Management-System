<template>
  <div class="overflow-x-auto">
    <table class="min-w-full divide-y divide-slate-100 dark:divide-slate-800/70">
      <thead class="bg-transparent">
        <tr class="border-b border-slate-100 dark:border-slate-800/70">
          <!-- Expand Column for Mobile -->
          <th class="md:hidden px-4 py-3 w-8"></th>

          <th v-if="selectable" class="table-header-cell !px-3 w-8" @click.stop>
            <input type="checkbox" aria-label="Select all devices on page" class="accent-slate-900 dark:accent-white cursor-pointer"
              :checked="devices.length > 0 && devices.every(d => selectedIds.includes(d.id))"
              @change="toggleAll($event.target.checked)" />
          </th>
          
          <th v-if="columns.includes('device')" 
              @click="toggleSort('display_name')"
              class="table-header-cell cursor-pointer hover:text-slate-900 dark:hover:text-white transition-colors md:w-1/4">
            <div class="flex items-center gap-1">
              Device
              <component :is="getSortIcon('display_name')" class="h-3 w-3" />
            </div>
          </th>
          
          <th v-if="columns.includes('network')"
              @click="toggleSort('mac')"
              class="hidden md:table-cell table-header-cell cursor-pointer hover:text-slate-900 dark:hover:text-white transition-colors w-1/5">
            <div class="flex items-center gap-1">
              Network Info
              <component :is="getSortIcon('mac')" class="h-3 w-3" />
            </div>
          </th>
          
          <!-- Slot for extra headers (e.g. Deco Node, OpenWrt Interface) -->
          <slot name="extra-headers"></slot>
          
          <th v-if="columns.includes('activity')"
              class="hidden lg:table-cell table-header-cell w-1/6">
            Activity
          </th>
          
          <th v-if="columns.includes('ports')"
              class="hidden lg:table-cell table-header-cell w-1/6">
            Open Ports
          </th>
          
          <th v-if="columns.includes('type')"
              @click="toggleSort('device_type')"
              class="hidden md:table-cell table-header-cell cursor-pointer hover:text-slate-900 dark:hover:text-white transition-colors w-1/12">
            <div class="flex items-center gap-1">
              Type
              <component :is="getSortIcon('device_type')" class="h-3 w-3" />
            </div>
          </th>
          
          <th v-if="columns.includes('last_seen')"
              @click="toggleSort('last_seen')"
              class="hidden lg:table-cell table-header-cell cursor-pointer hover:text-slate-900 dark:hover:text-white transition-colors w-1/12">
            <div class="flex items-center gap-1">
              Last Seen
              <component :is="getSortIcon('last_seen')" class="h-3 w-3" />
            </div>
          </th>
          
          <th v-if="columns.includes('actions')"
              class="hidden md:table-cell table-header-cell text-right w-20">
            Actions
          </th>
        </tr>
      </thead>
      <tbody class="divide-y divide-slate-100 dark:divide-slate-800/70">
        <template v-for="device in devices" :key="device.id">
          <!-- Main Row -->
          <tr @click="navigateToDetails(device)"
              @keydown.enter="navigateToDetails(device)"
              @keydown.space.prevent="navigateToDetails(device)"
              tabindex="0"
              class="hover-row group cursor-pointer focus-visible:outline-none focus-visible:bg-slate-100 dark:focus-visible:bg-slate-700/70">
            
            <td v-if="selectable" class="table-data-cell !px-3" @click.stop>
              <input type="checkbox" :aria-label="`Select ${device.display_name || device.ip}`" class="accent-slate-900 dark:accent-white cursor-pointer"
                :checked="selectedIds.includes(device.id)" @change="toggleOne(device.id, $event.target.checked)" />
            </td>

            <!-- Mobile Toggle -->
            <td class="md:hidden table-data-cell" @click.stop>
              <button aria-label="Toggle device details" @click="toggleRow(device.id)" class="p-1 -ml-1 text-slate-400 hover:text-blue-500">
                <component :is="expandedRows.has(device.id) ? ChevronDown : ChevronRight" class="h-4 w-4" />
              </button>
            </td>
            
            <!-- Device Column -->
            <td v-if="columns.includes('device')" class="table-data-cell">
              <div class="flex items-center gap-2.5">
                <div class="relative flex-shrink-0">
                  <div class="p-1.5 bg-slate-100 dark:bg-slate-700/80 rounded-lg group-hover:bg-white dark:group-hover:bg-slate-600 transition-colors">
                    <img v-if="device.icon && device.icon.startsWith('/static/')" :src="device.icon" class="h-4 w-4 object-contain" />
                    <component v-else :is="getIcon(device.icon || 'help-circle')" class="h-4 w-4 text-slate-600 dark:text-slate-300" />
                  </div>
                  <span class="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-white dark:border-slate-800"
                        :class="getDeviceStatusColor(device)"></span>
                </div>
                <div class="min-w-0">
                  <div class="flex items-center gap-1.5 truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                    <img v-if="device.brand_icon" :src="device.brand_icon" class="w-3.5 h-3.5 object-contain rounded" />
                    <span class="text-[13px] font-medium text-slate-900 dark:text-white truncate">
                      {{ device.display_name || 'Unnamed Device' }}
                    </span>
                    <component v-if="device.is_trusted" :is="ShieldCheck" class="h-3.5 w-3.5 text-emerald-500 shrink-0" v-tooltip="'Trusted Device'" />
                    <span v-if="isNewDevice(device.first_seen)"
                          class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                      New
                    </span>
                  </div>
                  <div class="flex flex-wrap items-center gap-1.5 mt-0.5">
                    <span class="text-xs text-slate-500 font-mono tabular-nums">{{ device.ip }}</span>

                    <span v-if="device.ip_type === 'static'"
                          class="text-[10px] font-medium text-slate-700 dark:text-slate-300 bg-slate-100 dark:bg-slate-700/80 px-1.5 py-0.5 rounded">
                      Static
                    </span>

                    <span v-if="device.attributes?.connection_type === 'wireless'"
                          class="inline-flex items-center gap-0.5 text-[10px] font-medium text-slate-500 dark:text-slate-400"
                          v-tooltip="device.attributes.wlan_ssid ? `Connected to ${device.attributes.wlan_ssid}` : 'Connected via Wi-Fi Wireless'">
                      <component :is="Wifi" class="h-3 w-3 text-blue-500" /> {{ device.attributes.wlan_band || 'Wi-Fi' }}
                      <span v-if="device.attributes.wlan_rssi" class="opacity-75">({{ device.attributes.wlan_rssi }} dBm)</span>
                    </span>
                    <span v-else-if="device.attributes?.connection_type === 'wired'"
                          class="inline-flex items-center gap-0.5 text-[10px] font-medium text-slate-500 dark:text-slate-400"
                          v-tooltip="'Connected via Ethernet LAN'">
                      <component :is="Network" class="h-3 w-3 text-emerald-500" /> LAN
                    </span>

                    <template v-for="b in statusBadges(device).slice(0, 2)" :key="b.key">
                      <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold border inline-flex items-center gap-1" :class="b.cls" v-tooltip="b.tip">
                        <component :is="b.icon" class="h-3 w-3" /> {{ b.label }}
                      </span>
                    </template>
                    <span v-if="statusBadges(device).length > 2"
                          class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-slate-100 dark:bg-slate-700/80 text-slate-600 dark:text-slate-300"
                          v-tooltip="statusBadges(device).slice(2).map(b => b.label).join(', ')">
                      +{{ statusBadges(device).length - 2 }}
                    </span>
                  </div>

                  <!-- Quota Mini Progress Bar (only when quota configured) -->
                  <div v-if="device.quota" class="mt-1 flex items-center gap-1.5" v-tooltip="`${formatBytes(device.quota.current_usage)} / ${formatBytes(device.quota.limit_bytes)} used`">
                    <div class="w-16 h-1 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
                      <div class="h-full transition-all duration-300"
                           :class="device.is_quota_exceeded ? 'bg-red-500' : 'bg-blue-500'"
                           :style="{ width: Math.min((device.quota.current_usage / device.quota.limit_bytes) * 100, 100) + '%' }"></div>
                    </div>
                    <span class="text-[10px] font-semibold tabular-nums" :class="device.is_quota_exceeded ? 'text-red-500' : 'text-slate-500'">
                      {{ Math.round((device.quota.current_usage / device.quota.limit_bytes) * 100) }}%
                    </span>
                  </div>
                </div>
              </div>
            </td>
            
            <!-- Network Info Column -->
            <td v-if="columns.includes('network')" class="table-data-cell hidden md:table-cell">
              <div class="text-xs text-slate-600 dark:text-slate-300 font-medium">{{ device.vendor || 'Unknown' }}</div>
              <div class="text-xs text-slate-500 font-mono truncate max-w-[200px]">{{ device.mac || 'N/A' }}</div>
            </td>
            
            <!-- Slot for extra integration cells -->
            <slot name="extra-cells" :device="device"></slot>
            
            <!-- Activity Sparkline Column -->
            <td v-if="columns.includes('activity')" class="table-data-cell hidden lg:table-cell">
              <div class="h-8 w-24 relative" v-if="device.traffic_history && device.traffic_history.length > 1">
                <TrafficSparkline :data="device.traffic_history" :width="100" :height="32" />
              </div>
              <span v-else class="text-xs text-slate-400 italic">No Activity</span>
            </td>
            
            <!-- Open Ports Column -->
            <td v-if="columns.includes('ports')" class="table-data-cell hidden lg:table-cell">
              <div v-if="device.open_ports && device.open_ports.length > 0" class="flex flex-wrap gap-1">
                <span v-for="port in device.open_ports.slice(0, 3)"
                      :key="typeof port === 'object' ? port.port : port"
                      class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 border border-blue-100 dark:border-blue-800 uppercase">
                  {{ typeof port === 'object' ? (port.service || port.port) : port }}
                </span>
                <span v-if="device.open_ports.length > 3" class="text-[10px] text-slate-500 self-center">
                  +{{ device.open_ports.length - 3 }}
                </span>
              </div>
              <span v-else class="text-xs text-slate-400 italic">No ports</span>
            </td>
            
            <!-- Type Column -->
            <td v-if="columns.includes('type')" class="table-data-cell hidden md:table-cell">
              <span class="inline-flex px-2 py-1 text-xs font-medium rounded bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300">
                {{ device.device_type || 'Unknown' }}
              </span>
            </td>
            
            <!-- Last Seen Column -->
            <td v-if="columns.includes('last_seen')" class="table-data-cell hidden lg:table-cell !text-xs font-semibold">
              {{ formatRelativeTime(device.last_seen) }}
            </td>
            
            <!-- Actions Column -->
            <td v-if="columns.includes('actions')" class="table-data-cell text-right hidden md:table-cell w-20" @click.stop>
              <div class="flex items-center justify-end gap-1">
                <Button @click="navigateToDetails(device)"
                        severity="secondary"
                        text
                        v-tooltip="'View Details'"
                        :pt="{ root: 'p-1.5 rounded-lg' }">
                  <template #icon>
                    <component :is="Eye" class="h-4 w-4" />
                  </template>
                </Button>
                
                <Button @click.stop="toggleMenu($event, device)"
                        severity="secondary"
                        text
                        v-tooltip="'More Actions'"
                        :pt="{ root: 'p-1.5 rounded-lg' }">
                  <template #icon>
                    <component :is="MoreVertical" class="h-4 w-4" />
                  </template>
                </Button>
              </div>
            </td>
          </tr>
          
          <!-- Mobile Expanded Details -->
          <tr v-if="expandedRows.has(device.id)" class="md:hidden bg-slate-50/50 dark:bg-slate-800/30">
            <td :colspan="columns.length + 1" class="px-4 py-3 border-t border-slate-100 dark:border-slate-700">
              <div class="space-y-4">
                <!-- Actions Row -->
                <div v-if="columns.includes('actions')" class="flex gap-2 mb-4">
                  <Button @click="navigateToDetails(device)"
                          severity="secondary" outlined size="small"
                          :pt="{ root: 'flex-1 justify-center text-xs font-medium gap-1.5 rounded-lg py-2' }">
                    <template #icon><component :is="Eye" class="h-3.5 w-3.5" /></template>
                    View
                  </Button>
                  <Button @click.stop="$emit('edit', device)"
                          severity="info" outlined size="small"
                          :pt="{ root: 'flex-1 justify-center text-xs font-medium gap-1.5 rounded-lg py-2' }">
                    <template #icon><component :is="Pencil" class="h-3.5 w-3.5" /></template>
                    Edit
                  </Button>
                  <Button @click.stop="$emit('delete', device)"
                          severity="danger" outlined size="small"
                          :pt="{ root: 'flex-1 justify-center text-xs font-medium gap-1.5 rounded-lg py-2' }">
                    <template #icon><component :is="Trash2" class="h-3.5 w-3.5" /></template>
                    Delete
                  </Button>
                </div>
                
                <!-- Network Info -->
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Vendor</p>
                    <p class="text-sm text-slate-700 dark:text-slate-300">{{ device.vendor || 'Unknown' }}</p>
                  </div>
                  <div>
                    <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">MAC Address</p>
                    <p class="text-sm font-mono text-slate-600 dark:text-slate-400">{{ device.mac || 'N/A' }}</p>
                  </div>
                </div>
                
                <!-- Slot for extra mobile details (e.g. Deco Node, Interface) -->
                <slot name="extra-mobile-details" :device="device"></slot>
                
                <!-- Activity & Last Seen -->
                <div class="grid grid-cols-2 gap-4 items-end">
                  <div v-if="columns.includes('activity')">
                    <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Activity</p>
                    <div class="h-8 w-32 relative" v-if="device.traffic_history && device.traffic_history.length > 1">
                      <TrafficSparkline :data="device.traffic_history" :width="128" :height="32" />
                    </div>
                    <span v-else class="text-xs text-slate-400 italic">No Activity</span>
                  </div>
                  <div v-if="columns.includes('last_seen')">
                    <p class="text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Last Seen</p>
                    <p class="text-sm text-slate-600 dark:text-slate-400">{{ formatRelativeTime(device.last_seen) }}</p>
                  </div>
                </div>
              </div>
            </td>
          </tr>
        </template>
      </tbody>
    </table>

    <Menu ref="actionMenu" :model="menuItems" :popup="true"
      :pt="{
        root: 'min-w-[160px] rounded-lg shadow-xl border border-slate-200 dark:border-slate-700 bg-white/95 dark:bg-slate-800/95 backdrop-blur-xl p-1',
        list: 'py-0.5 space-y-0.5'
      }"
    >
      <template #item="{ item }">
        <button
          v-if="!item.separator"
          @click="item.command"
          class="w-full flex items-center gap-2 px-2.5 py-1.5 text-xs rounded-lg transition-colors text-left font-medium"
          :class="item.class || 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700/50 hover:text-slate-900 dark:hover:text-white'"
        >
          <component :is="item.icon" class="h-3.5 w-3.5 shrink-0" />
          <span>{{ item.label }}</span>
        </button>
        <div v-else class="h-px bg-slate-100 dark:bg-slate-700/50 my-1"></div>
      </template>
    </Menu>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import TrafficSparkline from '@/components/TrafficSparkline.vue'
import { getIcon } from '@/utils/icons'
import { formatRelativeTime } from '@/utils/date'
import { formatBytes as formatBytesBase } from '@/utils/format'
import { DateTime } from 'luxon'
import {
  ChevronDown,
  ChevronRight,
  ShieldAlert,
  ShieldCheck,
  Wifi,
  Network,
  Ban,
  Clock,
  Zap,
  Eye,
  Pencil,
  Trash2,
  Loader2,
  ArrowUpDown,
  ChevronUp,
  MoreVertical
} from 'lucide-vue-next'

// PrimeVue components
import Button from 'primevue/button'
import Menu from 'primevue/menu'

const props = defineProps({
  selectable: { type: Boolean, default: false },
  selectedIds: { type: Array, default: () => [] },
  devices: {
    type: Array,
    required: true
  },
  columns: {
    type: Array,
    default: () => ['device', 'network', 'activity', 'ports', 'type', 'last_seen', 'actions']
  },
  approvingId: {
    type: String,
    default: null
  },
  blockingId: {
    type: String,
    default: null
  },
  sortBy: {
    type: String,
    default: 'ip'
  },
  sortOrder: {
    type: String,
    default: 'asc'
  },
  customRowClick: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['approve', 'block-toggle', 'edit', 'delete', 'sort', 'row-click', 'update:selectedIds'])

const router = useRouter()
const expandedRows = ref(new Set())

const toggleRow = (id) => {
  if (expandedRows.value.has(id)) {
    expandedRows.value.delete(id)
  } else {
    expandedRows.value.add(id)
  }
}

const toggleSort = (key) => {
  emit('sort', key)
}

const getSortIcon = (key) => {
  if (props.sortBy !== key) return ArrowUpDown
  return props.sortOrder === 'asc' ? ChevronUp : ChevronDown
}

const getDeviceStatusColor = (device) => {
  if (device.status === 'online') return 'bg-emerald-500'
  if (device.status === 'offline') return 'bg-slate-400'
  return 'bg-slate-300'
}

const formatBytes = (bytes) => formatBytesBase(bytes, 1)

const isNewDevice = (firstSeen) => {
  if (!firstSeen) return false
  try {
    const firstSeenDate = DateTime.fromISO(firstSeen)
    return DateTime.now().diff(firstSeenDate, 'hours').hours < 24
  } catch (e) {
    return false
  }
}

const navigateToDetails = (device) => {
  if (props.customRowClick) {
    emit('row-click', device)
    return
  }
  router.push({ name: 'DeviceDetails', params: { id: device.id } })
}

// Overflow menu for secondary actions (Edit, Delete)
const actionMenu = ref(null)
const menuTargetDevice = ref(null)

const toggleMenu = (event, device) => {
  menuTargetDevice.value = device
  if (actionMenu.value) {
    actionMenu.value.toggle(event)
  }
}

const menuItems = computed(() => {
  if (!menuTargetDevice.value) return []
  
  const items = []
  
  // 1. Trust Action (only if not trusted)
  if (!menuTargetDevice.value.is_trusted) {
    items.push({
      label: 'Trust Device',
      icon: ShieldCheck,
      class: 'text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-950/20',
      command: () => {
        emit('approve', menuTargetDevice.value)
      }
    })
    items.push({ separator: true })
  }
  
  // 2. Block/Unblock Action
  items.push({
    label: menuTargetDevice.value.is_blocked ? 'Unblock Device' : 'Block Device',
    icon: Ban,
    class: menuTargetDevice.value.is_blocked 
      ? 'text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-950/20' 
      : 'text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/20',
    command: () => {
      emit('block-toggle', menuTargetDevice.value)
    }
  })
  
  items.push({ separator: true })
  
  // 3. Edit Action
  items.push({
    label: 'Edit Device',
    icon: Pencil,
    command: () => {
      emit('edit', menuTargetDevice.value)
    }
  })
  
  items.push({ separator: true })
  
  // 4. Delete Action
  items.push({
    label: 'Delete Device',
    icon: Trash2,
    class: 'text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/20',
    command: () => {
      emit('delete', menuTargetDevice.value)
    }
  })
  
  return items
})

// Priority-ordered status badges (row shows top 2, rest in +N tooltip)
const statusBadges = (d) => {
  const out = []
  if (d.is_blocked) out.push({ key: 'blocked', label: 'Blocked', icon: Ban, cls: 'text-red-600 dark:text-red-400 bg-red-500/10 border-red-500/20', tip: 'Internet Access Blocked' })
  if (!d.is_trusted) out.push({ key: 'untrusted', label: 'Untrusted', icon: ShieldAlert, cls: 'text-red-600 dark:text-red-400 bg-red-500/10 border-red-500/20', tip: 'Untrusted device' })
  if (d.is_quota_exceeded) out.push({ key: 'quota', label: d.is_manual_unblock ? 'Quota Bypass' : 'Quota', icon: Zap, cls: 'text-amber-600 dark:text-amber-400 bg-amber-500/10 border-amber-500/20', tip: d.is_manual_unblock ? 'Quota block is bypassed by manual override' : 'Internet Data Quota Exceeded' })
  if (d.has_schedule) out.push({ key: 'schedule', label: d.is_scheduled_block ? (d.is_manual_unblock ? 'Bypassed' : 'Scheduled') : 'Schedule', icon: Clock, cls: 'text-red-600 dark:text-red-400 bg-red-500/10 border-red-500/20', tip: d.is_scheduled_block ? (d.is_manual_unblock ? 'Scheduled block is bypassed by manual override' : 'Currently blocked by schedule') : 'Has recurring schedules defined' })
  if (d.is_manual_unblock && (d.is_scheduled_block || d.is_quota_exceeded)) out.push({ key: 'override', label: 'Override', icon: ShieldCheck, cls: 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 border-emerald-500/20', tip: 'Access manually restored by administrator override' })
  return out
}

const emitSelect = (ids) => emit('update:selectedIds', ids)
const toggleOne = (id, on) => emitSelect(on ? [...props.selectedIds, id] : props.selectedIds.filter(x => x !== id))
const toggleAll = (on) => {
  const pageIds = props.devices.map(d => d.id)
  emitSelect(on ? [...new Set([...props.selectedIds, ...pageIds])] : props.selectedIds.filter(x => !pageIds.includes(x)))
}
</script>
