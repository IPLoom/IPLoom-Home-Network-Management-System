<template>
  <div class="space-y-4">
    <!-- Page Header -->
    <div class="page-header">
      <div>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white leading-tight">Security</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Trust posture, risky open ports, blocked devices, and recent arrivals
        </p>
      </div>
      <button
        type="button"
        @click="fetchSecurityData"
        :disabled="loading"
        aria-label="Refresh security data"
        class="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/60 text-xs font-medium text-slate-700 dark:text-slate-200 disabled:opacity-50 transition-colors"
      >
        <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        Refresh
      </button>
    </div>

    <SecurityHealthScoreCard />

    <div v-if="loading" class="space-y-4">
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div v-for="i in 4" :key="i" class="card-stat space-y-2.5">
          <Skeleton width="55%" height="0.85rem" borderRadius="4px" />
          <Skeleton width="35%" height="1.75rem" borderRadius="6px" />
        </div>
      </div>
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div v-for="i in 2" :key="i" class="card-base !p-5 space-y-3">
          <Skeleton width="40%" height="1.1rem" borderRadius="6px" />
          <Skeleton width="100%" height="12rem" borderRadius="8px" />
        </div>
      </div>
    </div>

    <div v-else class="space-y-4">
      <!-- Security KPIs -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="card-stat">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Untrusted Online</span>
            <div class="p-1.5 bg-amber-500/10 rounded-lg">
              <ShieldAlert class="h-3.5 w-3.5 text-amber-500" />
            </div>
          </div>
          <div class="heading-xl mt-2" :class="secCount.untrusted > 0 ? '!text-amber-600 dark:!text-amber-400' : ''">
            {{ secCount.untrusted }}
          </div>
        </div>

        <div class="card-stat">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Risky Open Ports</span>
            <div class="p-1.5 bg-red-500/10 rounded-lg">
              <Unlock class="h-3.5 w-3.5 text-red-500" />
            </div>
          </div>
          <div class="heading-xl mt-2" :class="secCount.riskyPorts > 0 ? '!text-red-600 dark:!text-red-400' : ''">
            {{ secCount.riskyPorts }}
          </div>
        </div>

        <div class="card-stat">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Blocked Devices</span>
            <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg">
              <Lock class="h-3.5 w-3.5 text-slate-600 dark:text-slate-300" />
            </div>
          </div>
          <div class="heading-xl mt-2">{{ secCount.blocked }}</div>
        </div>

        <div class="card-stat">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">New Devices (7d)</span>
            <div class="p-1.5 bg-blue-500/10 rounded-lg">
              <Clock class="h-3.5 w-3.5 text-blue-500" />
            </div>
          </div>
          <div class="heading-xl mt-2">{{ secCount.newDevices }}</div>
        </div>
      </div>

      <!-- 2x2 Security Panels -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <!-- Untrusted Devices -->
        <div class="card-base !p-0 shadow-sm flex flex-col">
          <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
            <div>
              <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <ShieldAlert class="w-4 h-4 text-amber-500" />
                Untrusted Devices
              </h3>
              <p class="text-[11px] text-slate-400 mt-0.5">Online devices not yet approved</p>
            </div>
            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {{ secCount.untrusted }}
            </span>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
            <div v-for="dev in securityData.untrusted_devices" :key="dev.id"
              class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors">
              <router-link :to="`/devices/${dev.id}`" class="flex items-center gap-3 min-w-0 flex-1 group">
                <div class="icon-box-sm shrink-0">
                  <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                    {{ dev.display_name || dev.name }}
                  </div>
                  <div class="text-[11px] text-slate-400 font-mono truncate">
                    {{ dev.ip }}<span v-if="dev.mac"> · {{ dev.mac }}</span>
                  </div>
                </div>
              </router-link>
              <button @click="triggerApprove(dev.id)"
                class="shrink-0 px-2.5 py-1 rounded-md text-xs font-medium border border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10 transition-colors flex items-center gap-1">
                <CheckCircle class="w-3.5 h-3.5" /> Approve
              </button>
            </div>
            <div v-if="securityData.untrusted_devices.length === 0" class="py-10 text-center text-xs text-slate-400">
              <ShieldCheck class="w-6 h-6 mx-auto mb-1.5 text-emerald-500/60" />
              All online devices are trusted
            </div>
          </div>
          <div v-if="secTotal.untrusted > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
            <span>Page {{ secPage.untrusted }} of {{ secTotal.untrusted }}</span>
            <div class="flex items-center gap-1.5">
              <button aria-label="Previous page" @click="changeSecPage('untrusted', -1)" :disabled="secPage.untrusted === 1" class="pagination-btn !p-1">
                <ChevronLeft class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Next page" @click="changeSecPage('untrusted', 1)" :disabled="secPage.untrusted >= secTotal.untrusted" class="pagination-btn !p-1">
                <ChevronRight class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <!-- Risky Open Ports -->
        <div class="card-base !p-0 shadow-sm flex flex-col">
          <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
            <div>
              <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <Unlock class="w-4 h-4 text-red-500" />
                Risky Open Ports
              </h3>
              <p class="text-[11px] text-slate-400 mt-0.5">FTP, SSH, Telnet, SMB, and RDP exposures</p>
            </div>
            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {{ secCount.riskyPorts }}
            </span>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
            <router-link v-for="(port, idx) in securityData.risky_ports" :key="idx" :to="`/devices/${port.id}`"
              class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="icon-box-sm shrink-0">
                  <component :is="getIcon(port.icon)" class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                    {{ port.display_name || port.name }}
                  </div>
                  <div class="text-[11px] text-slate-400 font-mono truncate">{{ port.ip }}</div>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <span class="text-[10px] uppercase text-slate-400 font-medium">{{ port.service || 'unknown' }}</span>
                <span class="text-xs font-mono font-semibold text-red-600 dark:text-red-400 bg-red-500/10 border border-red-500/20 px-2 py-0.5 rounded-md">
                  :{{ port.port }}
                </span>
              </div>
            </router-link>
            <div v-if="securityData.risky_ports.length === 0" class="py-10 text-center text-xs text-slate-400">
              <ShieldCheck class="w-6 h-6 mx-auto mb-1.5 text-emerald-500/60" />
              No risky open ports detected
            </div>
          </div>
          <div v-if="secTotal.riskyPorts > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
            <span>Page {{ secPage.riskyPorts }} of {{ secTotal.riskyPorts }}</span>
            <div class="flex items-center gap-1.5">
              <button aria-label="Previous page" @click="changeSecPage('riskyPorts', -1)" :disabled="secPage.riskyPorts === 1" class="pagination-btn !p-1">
                <ChevronLeft class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Next page" @click="changeSecPage('riskyPorts', 1)" :disabled="secPage.riskyPorts >= secTotal.riskyPorts" class="pagination-btn !p-1">
                <ChevronRight class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <!-- Blocked Devices -->
        <div class="card-base !p-0 shadow-sm flex flex-col">
          <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
            <div>
              <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <Lock class="w-4 h-4 text-slate-600 dark:text-slate-300" />
                Blocked Devices
              </h3>
              <p class="text-[11px] text-slate-400 mt-0.5">Active manual, quota, or scheduled restrictions</p>
            </div>
            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {{ secCount.blocked }}
            </span>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
            <router-link v-for="dev in securityData.blocked_devices" :key="dev.id" :to="`/devices/${dev.id}`"
              class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="icon-box-sm shrink-0">
                  <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                    {{ dev.display_name || dev.name }}
                  </div>
                  <div class="text-[11px] text-slate-400 font-mono truncate">{{ dev.ip }}</div>
                </div>
              </div>
              <div class="flex items-center gap-1.5 shrink-0">
                <span v-if="dev.is_manual_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-red-500/10 text-red-600 dark:text-red-400">Manual</span>
                <span v-if="dev.is_quota_exceeded" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-purple-500/10 text-purple-600 dark:text-purple-400">Quota</span>
                <span v-if="dev.is_scheduled_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-500/10 text-amber-600 dark:text-amber-400">Schedule</span>
                <span v-if="dev.is_blocked && !dev.is_manual_block && !dev.is_quota_exceeded && !dev.is_scheduled_block" class="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300">System</span>
                <ChevronRight class="w-3.5 h-3.5 text-slate-400" />
              </div>
            </router-link>
            <div v-if="securityData.blocked_devices.length === 0" class="py-10 text-center text-xs text-slate-400">
              No devices are currently blocked
            </div>
          </div>
          <div v-if="secTotal.blocked > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
            <span>Page {{ secPage.blocked }} of {{ secTotal.blocked }}</span>
            <div class="flex items-center gap-1.5">
              <button aria-label="Previous page" @click="changeSecPage('blocked', -1)" :disabled="secPage.blocked === 1" class="pagination-btn !p-1">
                <ChevronLeft class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Next page" @click="changeSecPage('blocked', 1)" :disabled="secPage.blocked >= secTotal.blocked" class="pagination-btn !p-1">
                <ChevronRight class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <!-- New Devices (7 Days) -->
        <div class="card-base !p-0 shadow-sm flex flex-col">
          <div class="px-5 py-3.5 border-b border-slate-100 dark:border-slate-700/80 flex items-center justify-between">
            <div>
              <h3 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <Clock class="w-4 h-4 text-blue-500" />
                New Devices (Last 7 Days)
              </h3>
              <p class="text-[11px] text-slate-400 mt-0.5">Recently discovered on your network</p>
            </div>
            <span class="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {{ secCount.newDevices }}
            </span>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 flex-1">
            <router-link v-for="dev in securityData.new_devices_7d" :key="dev.id" :to="`/devices/${dev.id}`"
              class="px-5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors group">
              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="icon-box-sm shrink-0">
                  <component :is="getIcon(dev.icon || dev.device_type)" class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-xs font-semibold text-slate-900 dark:text-white truncate group-hover:underline">
                    {{ dev.display_name || dev.name }}
                  </div>
                  <div class="text-[11px] text-slate-400 truncate">
                    {{ dev.vendor || 'Unknown Vendor' }}<span v-if="dev.ip" class="font-mono"> · {{ dev.ip }}</span>
                  </div>
                </div>
              </div>
              <span class="text-[11px] text-slate-400 font-mono shrink-0">
                {{ parseUTC(dev.first_seen).toLocal().toFormat('dd/MM/yyyy') }}
              </span>
            </router-link>
            <div v-if="securityData.new_devices_7d.length === 0" class="py-10 text-center text-xs text-slate-400">
              No new devices discovered in the last 7 days
            </div>
          </div>
          <div v-if="secTotal.newDevices > 1" class="px-5 py-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
            <span>Page {{ secPage.newDevices }} of {{ secTotal.newDevices }}</span>
            <div class="flex items-center gap-1.5">
              <button aria-label="Previous page" @click="changeSecPage('newDevices', -1)" :disabled="secPage.newDevices === 1" class="pagination-btn !p-1">
                <ChevronLeft class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Next page" @click="changeSecPage('newDevices', 1)" :disabled="secPage.newDevices >= secTotal.newDevices" class="pagination-btn !p-1">
                <ChevronRight class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <OpenWrtExposureCard />

    <ConfirmationModal
      :isOpen="showApproveModal"
      title="Approve Device"
      message="Are you sure you want to mark this device as trusted? This will remove it from the untrusted list."
      confirmText="Approve"
      type="primary"
      :loading="approving"
      @close="showApproveModal = false"
      @confirm="confirmApproveDevice"
    />
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import Skeleton from 'primevue/skeleton'
import {
  ShieldAlert, ShieldCheck, Unlock, Lock, Clock, CheckCircle,
  ChevronLeft, ChevronRight, RefreshCw
} from 'lucide-vue-next'
import api from '@/utils/api'
import { parseUTC } from '@/utils/date'
import { getIcon } from '@/utils/icons'
import { useNotifications } from '@/composables/useNotifications'
import SecurityHealthScoreCard from '@/components/analytics/SecurityHealthScoreCard.vue'
import OpenWrtExposureCard from '@/components/security/OpenWrtExposureCard.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'

const { notify } = useNotifications()
const loading = ref(true)

const securityData = reactive({
  untrusted_devices: [],
  blocked_devices: [],
  new_devices_7d: [],
  risky_ports: [],
})

const showApproveModal = ref(false)
const pendingApproveId = ref(null)
const approving = ref(false)

const secPage = reactive({ untrusted: 1, blocked: 1, newDevices: 1, riskyPorts: 1 })
const secTotal = reactive({ untrusted: 1, blocked: 1, newDevices: 1, riskyPorts: 1 })
const secCount = reactive({ untrusted: 0, blocked: 0, newDevices: 0, riskyPorts: 0 })

const fetchUntrusted = async () => {
  try {
    const res = await api.get(`/analytics/security/untrusted?page=${secPage.untrusted}&limit=5`)
    securityData.untrusted_devices = res.data.items || []
    secTotal.untrusted = res.data.pages || 1
    secCount.untrusted = res.data.total ?? securityData.untrusted_devices.length
    if (securityData.untrusted_devices.length === 0 && secPage.untrusted > 1) {
      secPage.untrusted--
      await fetchUntrusted()
    }
  } catch (e) { console.error(e) }
}

const fetchBlocked = async () => {
  try {
    const res = await api.get(`/analytics/security/blocked?page=${secPage.blocked}&limit=5`)
    securityData.blocked_devices = res.data.items || []
    secTotal.blocked = res.data.pages || 1
    secCount.blocked = res.data.total ?? securityData.blocked_devices.length
  } catch (e) { console.error(e) }
}

const fetchNewDevices = async () => {
  try {
    const res = await api.get(`/analytics/security/new-devices?page=${secPage.newDevices}&limit=5`)
    securityData.new_devices_7d = res.data.items || []
    secTotal.newDevices = res.data.pages || 1
    secCount.newDevices = res.data.total ?? securityData.new_devices_7d.length
  } catch (e) { console.error(e) }
}

const fetchRiskyPorts = async () => {
  try {
    const res = await api.get(`/analytics/security/risky-ports?page=${secPage.riskyPorts}&limit=5`)
    securityData.risky_ports = res.data.items || []
    secTotal.riskyPorts = res.data.pages || 1
    secCount.riskyPorts = res.data.total ?? securityData.risky_ports.length
  } catch (e) { console.error(e) }
}

const changeSecPage = (type, delta) => {
  const newPage = secPage[type] + delta
  if (newPage >= 1 && newPage <= secTotal[type]) {
    secPage[type] = newPage
    if (type === 'untrusted') fetchUntrusted()
    else if (type === 'blocked') fetchBlocked()
    else if (type === 'newDevices') fetchNewDevices()
    else if (type === 'riskyPorts') fetchRiskyPorts()
  }
}

const fetchSecurityData = async () => {
  loading.value = true
  try {
    await Promise.all([
      fetchUntrusted(),
      fetchBlocked(),
      fetchNewDevices(),
      fetchRiskyPorts(),
    ])
  } catch {
    notify('Failed to load network security data', 'error')
  } finally {
    loading.value = false
  }
}

const triggerApprove = (deviceId) => {
  pendingApproveId.value = deviceId
  showApproveModal.value = true
}

const confirmApproveDevice = async () => {
  if (!pendingApproveId.value) return
  approving.value = true
  try {
    await api.patch(`/devices/${pendingApproveId.value}`, { is_trusted: true })
    notify('Device approved and trusted', 'success')
    await fetchUntrusted()
    showApproveModal.value = false
  } catch {
    notify('Failed to approve device', 'error')
  } finally {
    approving.value = false
    pendingApproveId.value = null
  }
}

onMounted(fetchSecurityData)
</script>
