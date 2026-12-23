<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import api from '@/utils/api'
import { Wifi, Upload, RefreshCw, Layers } from 'lucide-vue-next'

const mapEl = ref(null)
let map = null
let bgLayer = null
let heatLayer = null
let markersLayer = null

const loading = ref(true)
const error = ref('')
const floor = ref({ id: 'default', name: 'Main Floor', image_url: null, width_px: 1000, height_px: 700 })
const aps = ref([])
const devicePins = ref([])
const sessions = ref([])
const activeSessionId = ref('')
const compareSessionId = ref('')
const compareSummary = ref(null)
const samples = ref([])
const insights = ref(null)
const layer = ref('signal')
const selectedApId = ref('')
const availableDevices = ref([])
const selectedPinDeviceId = ref('')

const AP_PALETTE = ['#3B82F6', '#10B981', '#F59E0B', '#8B5CF6', '#06B6D4', '#EC4899']

function rssiForFilter(s, apId) {
  if (!apId) return s.rssi_avg
  if (Array.isArray(s.scan_results) && s.scan_results.length) {
    const hit = s.scan_results.find((sr) => sr.ap_id === apId)
    if (hit && hit.rssi_dbm != null) return Number(hit.rssi_dbm)
  }
  return s.ap_id === apId ? s.rssi_avg : null
}

const mapW = computed(() => floor.value?.width_px || 1000)
const mapH = computed(() => floor.value?.height_px || 700)

function signalColor(rssi) {
  if (rssi == null) return '#64748B'
  if (rssi >= -55) return '#10B981'
  if (rssi >= -67) return '#0D9488'
  if (rssi >= -75) return '#F59E0B'
  return '#EF4444'
}

function valueColor(val, mode) {
  if (val == null) return '#64748B'
  if (mode === 'signal') return signalColor(val)
  if (mode === 'linkSpeed') {
    if (val >= 400) return '#10B981'
    if (val >= 150) return '#0D9488'
    if (val >= 60) return '#F59E0B'
    return '#EF4444'
  }
  if (mode === 'latency') {
    if (val <= 8) return '#10B981'
    if (val <= 20) return '#0D9488'
    if (val <= 45) return '#F59E0B'
    return '#EF4444'
  }
  return '#64748B'
}

function idw(points, x, y, power = 2) {
  let num = 0
  let den = 0
  for (const p of points) {
    const d = Math.hypot(x - p.x, y - p.y)
    if (d < 1e-4) return p.value
    const w = 1 / Math.pow(d, power)
    num += w * p.value
    den += w
  }
  return den > 0 ? num / den : null
}

function buildHeatmapDataUrl(sampleList, mode, apColorMap) {
  if (!sampleList.length) return null
  const cols = 72
  const rows = 54
  const canvas = document.createElement('canvas')
  canvas.width = cols
  canvas.height = rows
  const ctx = canvas.getContext('2d')

  const pts = []
  if (mode !== 'servingAp') {
    for (const s of sampleList) {
      let v = null
      if (mode === 'signal') v = rssiForFilter(s, selectedApId.value)
      else if (mode === 'linkSpeed') v = s.link_speed_mbps
      else if (mode === 'latency') v = s.latency_ms
      if (v != null) pts.push({ x: s.x, y: s.y, value: v })
    }
    if (!pts.length) return null
  }

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const nx = (c + 0.5) / cols
      const ny = (r + 0.5) / rows
      let hex
      if (mode === 'servingAp') {
        let best = Infinity
        let nearest = null
        for (const s of sampleList) {
          const d2 = (nx - s.x) ** 2 + (ny - s.y) ** 2
          if (d2 < best) {
            best = d2
            nearest = s
          }
        }
        hex = (nearest && nearest.ap_id && apColorMap[nearest.ap_id]) || '#64748B'
        ctx.globalAlpha = 0.24
      } else {
        const val = idw(pts, nx, ny)
        hex = valueColor(val, mode)
        ctx.globalAlpha = 0.34
      }
      ctx.fillStyle = hex
      ctx.fillRect(c, r, 1, 1)
    }
  }
  ctx.globalAlpha = 1
  return canvas.toDataURL('image/png')
}

function initOrRenderMap() {
  if (!mapEl.value) return
  const w = mapW.value
  const h = mapH.value
  const bounds = [[0, 0], [h, w]]

  if (!map) {
    map = L.map(mapEl.value, {
      crs: L.CRS.Simple,
      minZoom: -2,
      maxZoom: 3,
      attributionControl: false
    })
  }

  if (bgLayer) map.removeLayer(bgLayer)
  if (heatLayer) map.removeLayer(heatLayer)
  if (markersLayer) map.removeLayer(markersLayer)

  if (floor.value.image_url) {
    bgLayer = L.imageOverlay(floor.value.image_url, bounds).addTo(map)
  } else {
    bgLayer = L.rectangle(bounds, {
      color: '#334155',
      weight: 1,
      fillColor: '#0F172A',
      fillOpacity: 0.06
    }).addTo(map)
  }

  const apColorMap = {}
  aps.value.forEach((ap, i) => {
    apColorMap[ap.id] = AP_PALETTE[i % AP_PALETTE.length]
  })

  const heatUrl = buildHeatmapDataUrl(samples.value, layer.value, apColorMap)
  if (heatUrl) {
    heatLayer = L.imageOverlay(heatUrl, bounds, { interactive: false }).addTo(map)
  }

  markersLayer = L.layerGroup().addTo(map)

  // Sample pins
  for (const s of samples.value) {
    const latlng = [(1 - s.y) * h, s.x * w]
    const shownRssi = rssiForFilter(s, selectedApId.value)
    const col = layer.value === 'servingAp'
      ? (apColorMap[s.ap_id] || '#64748B')
      : valueColor(
          layer.value === 'signal' ? shownRssi : layer.value === 'linkSpeed' ? s.link_speed_mbps : s.latency_ms,
          layer.value
        )
    L.circleMarker(latlng, {
      radius: 5,
      color: '#FFFFFF',
      weight: 1.5,
      fillColor: col,
      fillOpacity: 1
    })
      .bindTooltip(
        `${shownRssi != null ? shownRssi + ' dBm' : '—'} · ${s.band || '—'} · ${s.link_speed_mbps != null ? s.link_speed_mbps + ' Mbps' : '—'}${s.latency_ms != null ? ' · ' + s.latency_ms + ' ms' : ''}`
      )
      .addTo(markersLayer)
  }

  // Draggable Device pins
  for (const pin of devicePins.value) {
    const latlng = [(1 - pin.y) * h, pin.x * w]
    const icon = L.divIcon({
      className: '',
      html: `<div style="width:14px;height:14px;border-radius:3px;background:#FFFFFF;border:2px solid ${pin.status === 'online' ? '#10B981' : '#64748B'};box-shadow:0 1px 3px rgba(0,0,0,.35);"></div>`,
      iconSize: [14, 14],
      iconAnchor: [7, 7]
    })
    const marker = L.marker(latlng, { icon, draggable: true })
      .bindTooltip(`${pin.name} (${pin.ip || pin.device_id}) · drag to move`)
      .addTo(markersLayer)
    marker.on('dragend', async (ev) => {
      const p = ev.target.getLatLng()
      const nx = Math.max(0, Math.min(1, p.lng / w))
      const ny = Math.max(0, Math.min(1, 1 - p.lat / h))
      pin.x = nx
      pin.y = ny
      try {
        await api.put(`/wifi-map/device-pins/${pin.device_id}`, { x: nx, y: ny })
      } catch {
        error.value = 'Failed to save device pin position.'
      }
    })
  }

  // Draggable Known AP markers
  for (const ap of aps.value) {
    const ax = ap.x != null ? ap.x : 0.5
    const ay = ap.y != null ? ap.y : 0.5
    const latlng = [(1 - ay) * h, ax * w]
    const col = apColorMap[ap.id] || '#3B82F6'
    const icon = L.divIcon({
      className: '',
      html: `<div style="width:20px;height:20px;border-radius:4px;background:${col};border:2px solid #FFFFFF;box-shadow:0 1px 4px rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;color:#fff;font-size:9px;font-weight:800;">AP</div>`,
      iconSize: [20, 20],
      iconAnchor: [10, 10]
    })
    const marker = L.marker(latlng, { icon, draggable: true })
      .bindTooltip(`AP: ${ap.name} · drag to reposition`)
      .addTo(markersLayer)
    marker.on('dragend', async (ev) => {
      const p = ev.target.getLatLng()
      const nx = Math.max(0, Math.min(1, p.lng / w))
      const ny = Math.max(0, Math.min(1, 1 - p.lat / h))
      ap.x = nx
      ap.y = ny
      try {
        await api.patch(`/wifi-map/aps/${ap.id}`, { x: nx, y: ny })
      } catch {
        error.value = 'Failed to save AP position.'
      }
    })
  }

  map.fitBounds(bounds)
  map.invalidateSize()
}

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const [fRes, aRes, pRes, sRes, dRes] = await Promise.all([
      api.get('/wifi-map/floor'),
      api.get('/wifi-map/aps'),
      api.get('/wifi-map/device-pins'),
      api.get('/wifi-map/sessions'),
      api.get('/devices').catch(() => ({ data: [] }))
    ])
    floor.value = fRes.data
    aps.value = aRes.data || []
    devicePins.value = pRes.data || []
    sessions.value = sRes.data || []
    availableDevices.value = Array.isArray(dRes.data) ? dRes.data : (dRes.data?.items || dRes.data?.devices || [])
    if (!activeSessionId.value && sessions.value.length) {
      activeSessionId.value = sessions.value[0].id
      await loadSession(activeSessionId.value)
    } else if (activeSessionId.value) {
      await loadSession(activeSessionId.value)
    } else {
      samples.value = []
      insights.value = null
    }
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to load Wi-Fi Signal Map data.'
  } finally {
    loading.value = false
    await nextTick()
    initOrRenderMap()
  }
}

async function loadSession(id) {
  if (!id) return
  const res = await api.get(`/wifi-map/sessions/${id}`)
  samples.value = res.data.samples || []
  insights.value = res.data.insights?.summary || null
  await nextTick()
  initOrRenderMap()
}

async function runCompare() {
  if (!activeSessionId.value || !compareSessionId.value || activeSessionId.value === compareSessionId.value) {
    compareSummary.value = null
    return
  }
  const res = await api.get('/wifi-map/compare', {
    params: { a: compareSessionId.value, b: activeSessionId.value }
  })
  compareSummary.value = res.data
}

async function pinSelectedDevice() {
  const id = selectedPinDeviceId.value
  if (!id) return
  try {
    await api.put(`/wifi-map/device-pins/${id}`, { x: 0.5, y: 0.5 })
    selectedPinDeviceId.value = ''
    await loadAll()
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to pin device.'
  }
}

async function unpinDevice(deviceId) {
  try {
    await api.delete(`/wifi-map/device-pins/${deviceId}`)
    await loadAll()
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to unpin device.'
  }
}

async function uploadFloorImage(event) {
  const file = event.target.files?.[0]
  if (!file) return
  const form = new FormData()
  form.append('file', file)
  try {
    await api.post('/wifi-map/floor/image', form, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    await loadAll()
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to upload floorplan image.'
  } finally {
    event.target.value = ''
  }
}

watch(layer, () => initOrRenderMap())
watch(selectedApId, () => initOrRenderMap())
watch(activeSessionId, (id, oldId) => {
  if (!id || id === oldId || loading.value) return
  loadSession(id)
  runCompare()
})
watch(compareSessionId, () => runCompare())

onMounted(loadAll)
onBeforeUnmount(() => {
  if (map) {
    map.remove()
    map = null
  }
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-bold tracking-tight flex items-center gap-2">
          <Wifi class="w-5 h-5 text-emerald-500" />
          Wi-Fi Signal Map
        </h1>
        <p class="text-xs text-slate-500">
          {{ floor.name }} · Shared Leaflet (L.CRS.Simple) floorplan synced with Mobile App surveys
        </p>
      </div>
      <div class="flex items-center gap-2">
        <label class="px-3 py-1.5 text-xs font-semibold rounded border border-slate-300 dark:border-slate-700 cursor-pointer inline-flex items-center gap-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
          <Upload class="w-3.5 h-3.5" />
          Upload Floorplan
          <input type="file" accept=".png,.jpg,.jpeg,.webp" class="hidden" @change="uploadFloorImage" />
        </label>
        <button @click="loadAll" class="px-3 py-1.5 text-xs font-semibold rounded border border-slate-300 dark:border-slate-700 inline-flex items-center gap-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
          <RefreshCw class="w-3.5 h-3.5" />
          Reload
        </button>
      </div>
    </div>

    <div v-if="error" class="p-3 rounded border border-red-400/50 bg-red-500/10 text-red-500 text-xs">
      {{ error }}
    </div>

    <!-- Controls Strip -->
    <div class="flex flex-wrap items-center gap-2 p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
      <div class="flex items-center gap-1.5 text-xs font-semibold text-slate-500 mr-1">
        <Layers class="w-3.5 h-3.5" />
        Layer
      </div>
      <button
        v-for="item in [
          { id: 'signal', label: 'Signal (dBm)' },
          { id: 'linkSpeed', label: 'Link Speed' },
          { id: 'latency', label: 'Latency' },
          { id: 'servingAp', label: 'AP Handoff' }
        ]"
        :key="item.id"
        @click="layer = item.id"
        class="px-2.5 py-1 text-xs font-semibold rounded border"
        :class="layer === item.id
          ? 'bg-slate-900 text-white border-slate-900 dark:bg-white dark:text-slate-900 dark:border-white'
          : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
      >
        {{ item.label }}
      </button>

      <div class="ml-auto flex flex-wrap items-center gap-2">
        <select
          v-if="availableDevices.length"
          v-model="selectedPinDeviceId"
          @change="pinSelectedDevice"
          class="text-xs px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent"
        >
          <option value="">+ Pin Device...</option>
          <option v-for="d in availableDevices" :key="d.id" :value="d.id">
            {{ d.display_name || d.name || d.ip }}
          </option>
        </select>

        <select
          v-if="aps.length"
          v-model="selectedApId"
          class="text-xs px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent"
        >
          <option value="">All APs</option>
          <option v-for="ap in aps" :key="ap.id" :value="ap.id">
            {{ ap.name }}
          </option>
        </select>

        <select
          v-model="activeSessionId"
          class="text-xs px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent"
        >
          <option value="" disabled>No surveys yet</option>
          <option v-for="s in sessions" :key="s.id" :value="s.id">
            {{ s.label }} ({{ s.sample_count }} pins)
          </option>
        </select>

        <select
          v-if="sessions.length > 1"
          v-model="compareSessionId"
          class="text-xs px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent"
        >
          <option value="">Compare vs...</option>
          <option
            v-for="s in sessions.filter(x => x.id !== activeSessionId)"
            :key="s.id"
            :value="s.id"
          >
            {{ s.label }}
          </option>
        </select>
      </div>
    </div>

    <!-- Leaflet Floorplan Container -->
    <div class="relative z-0 rounded border border-slate-200 dark:border-slate-800 overflow-hidden bg-slate-100 dark:bg-slate-950" style="isolation: isolate;">
      <div ref="mapEl" class="w-full" style="height: 520px;" />
    </div>

    <!-- Pinned Devices Quick Unpin Strip -->
    <div v-if="devicePins.length" class="flex flex-wrap items-center gap-2">
      <span class="text-[10px] font-bold uppercase text-slate-500">Pinned Devices:</span>
      <span
        v-for="pin in devicePins"
        :key="pin.device_id"
        class="inline-flex items-center gap-1.5 px-2 py-0.5 text-xs rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
      >
        {{ pin.name }}
        <button @click="unpinDevice(pin.device_id)" class="text-slate-400 hover:text-red-500" title="Unpin">×</button>
      </span>
    </div>

    <!-- Summary Insights -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      <div class="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div class="text-[10px] font-bold uppercase text-slate-500">Pins</div>
        <div class="text-lg font-bold">{{ insights?.sample_count ?? 0 }}</div>
      </div>
      <div class="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div class="text-[10px] font-bold uppercase text-slate-500">Avg RSSI</div>
        <div class="text-lg font-bold">
          {{ insights?.avg_rssi_dbm != null ? `${insights.avg_rssi_dbm} dBm` : '—' }}
        </div>
      </div>
      <div class="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div class="text-[10px] font-bold uppercase text-slate-500">Dead Zones</div>
        <div class="text-lg font-bold" :class="(insights?.dead_zone_count ?? 0) > 0 ? 'text-red-500' : 'text-emerald-500'">
          {{ insights?.dead_zone_count ?? 0 }}
        </div>
      </div>
      <div class="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div class="text-[10px] font-bold uppercase text-slate-500">Compare Delta</div>
        <div class="text-lg font-bold">
          {{ compareSummary?.avg_delta_db != null ? `${compareSummary.avg_delta_db > 0 ? '+' : ''}${compareSummary.avg_delta_db} dB` : '—' }}
        </div>
      </div>
    </div>
  </div>
</template>
