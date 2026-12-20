<template>
  <div class="card-base !p-0">
    <!-- Header & Controls -->
    <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <div class="p-1.5 bg-pink-500/10 rounded-lg text-pink-600 dark:text-pink-400">
          <Tag class="w-4 h-4" />
        </div>
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Custom Assets</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400">Brand logos and custom device icons ({{ assets.length }} total)</p>
        </div>
      </div>
      <button @click="openUploadModal(assetFilter === 'device' ? 'device' : 'brand')"
        class="h-8 px-3 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors shrink-0">
        <Plus class="w-3.5 h-3.5" />
        <span>Upload Asset</span>
      </button>
    </div>

    <!-- Filter & Search Bar -->
    <div class="px-5 py-2.5 bg-slate-50/70 dark:bg-slate-900/30 border-b border-slate-200/60 dark:border-slate-700/60 flex flex-wrap items-center justify-between gap-2.5">
      <div class="flex items-center gap-1 p-0.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg">
        <button
          v-for="f in assetFilterOptions"
          :key="f.value"
          @click="assetFilter = f.value"
          class="px-2.5 py-1 rounded text-xs font-medium transition-colors flex items-center gap-1.5"
          :class="assetFilter === f.value
            ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900'
            : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'"
        >
          <span>{{ f.label }}</span>
          <span class="text-[10px] opacity-70 tabular-nums">{{ f.count }}</span>
        </button>
      </div>
      <div class="relative w-full sm:w-56">
        <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input v-model="assetSearch" type="text" placeholder="Search assets..."
          class="w-full h-8 pl-8 pr-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-white placeholder-slate-400 outline-none focus:ring-2 focus:ring-slate-900/20 dark:focus:ring-white/20" />
      </div>
    </div>

    <!-- Grid -->
    <div class="p-5">
      <div v-if="loading" class="flex items-center justify-center py-12 gap-2.5">
        <Loader2 class="w-5 h-5 animate-spin text-slate-400" />
        <span class="text-xs text-slate-500">Loading asset library...</span>
      </div>
      <div v-else-if="filteredAssets.length > 0" class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 gap-3">
        <div v-for="asset in filteredAssets" :key="asset.id"
          class="group relative bg-white dark:bg-slate-900/60 rounded-lg border border-slate-200 dark:border-slate-700/80 hover:border-slate-400 dark:hover:border-slate-500 transition-colors overflow-hidden flex flex-col">
          <!-- Preview Stage -->
          <div class="relative h-20 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-center p-3 border-b border-slate-100 dark:border-slate-800">
            <img :src="asset.path" class="max-w-full max-h-full object-contain" :alt="asset.name" />
            <button @click="pendingDelete = asset" aria-label="Delete asset"
              class="absolute top-1.5 right-1.5 p-1 bg-white/90 dark:bg-slate-900/90 hover:bg-red-600 text-slate-400 hover:text-white rounded border border-slate-200 dark:border-slate-700 opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity"
              v-tooltip="'Delete Asset'">
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
          <!-- Footer Metadata -->
          <div class="px-2.5 py-2 flex items-center justify-between gap-2">
            <span class="text-xs font-medium text-slate-800 dark:text-slate-200 truncate" :title="asset.name">{{ asset.name }}</span>
            <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold shrink-0"
              :class="asset.type === 'brand'
                ? 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
                : 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'">
              {{ asset.type === 'brand' ? 'Brand' : 'Device' }}
            </span>
          </div>
        </div>
      </div>
      <div v-else class="text-center py-12 border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
        <Tag class="w-6 h-6 text-slate-300 dark:text-slate-600 mx-auto mb-2" />
        <p class="text-xs font-medium text-slate-600 dark:text-slate-300">
          {{ assetSearch || assetFilter !== 'all' ? 'No matching assets' : 'No custom assets yet' }}
        </p>
        <p class="text-[11px] text-slate-400 mt-0.5 mb-3">
          {{ assetSearch || assetFilter !== 'all' ? 'Try adjusting your search or filter.' : 'Upload SVG or PNG logos for brands and custom devices.' }}
        </p>
        <button v-if="assetSearch || assetFilter !== 'all'" @click="assetSearch = ''; assetFilter = 'all'"
          class="h-8 px-3 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors">
          Reset Filter
        </button>
        <button v-else @click="openUploadModal('brand')"
          class="h-8 px-3 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 transition-colors">
          <Plus class="w-3.5 h-3.5" />
          <span>Upload First Asset</span>
        </button>
      </div>
    </div>

    <AssetUploadModal
      :is-open="isUploadModalOpen"
      :type="uploadType"
      @close="isUploadModalOpen = false"
      @uploaded="fetchAssets"
    />

    <ConfirmationModal
      :is-open="!!pendingDelete"
      title="Delete Asset?"
      :message="pendingDelete ? `Delete '${pendingDelete.name}'? Devices using this icon will revert to defaults.` : ''"
      confirm-text="Delete"
      type="danger"
      :loading="deleting"
      @close="pendingDelete = null"
      @confirm="confirmDelete"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'
import { Tag, Plus, Search, Loader2, Trash2 } from 'lucide-vue-next'
import AssetUploadModal from '@/components/AssetUploadModal.vue'
import ConfirmationModal from '@/components/ConfirmationModal.vue'

const { notifySuccess, notifyError } = useNotifications()

const assets = ref([])
const loading = ref(false)
const assetFilter = ref('all')
const assetSearch = ref('')
const isUploadModalOpen = ref(false)
const uploadType = ref('brand')
const pendingDelete = ref(null)
const deleting = ref(false)

const assetFilterOptions = computed(() => [
  { value: 'all', label: 'All', count: assets.value.length },
  { value: 'brand', label: 'Brands', count: assets.value.filter(a => a.type === 'brand').length },
  { value: 'device', label: 'Devices', count: assets.value.filter(a => a.type !== 'brand').length }
])

const filteredAssets = computed(() => {
  const q = assetSearch.value.trim().toLowerCase()
  return assets.value.filter(a => {
    if (assetFilter.value === 'brand' && a.type !== 'brand') return false
    if (assetFilter.value === 'device' && a.type === 'brand') return false
    if (q && !a.name?.toLowerCase().includes(q)) return false
    return true
  })
})

const fetchAssets = async () => {
  loading.value = true
  try {
    const res = await api.get('/assets')
    assets.value = res.data || []
  } catch (e) {
    console.error('Failed to fetch assets:', e)
  } finally {
    loading.value = false
  }
}

const openUploadModal = (type) => {
  uploadType.value = type
  isUploadModalOpen.value = true
}

const confirmDelete = async () => {
  if (!pendingDelete.value) return
  deleting.value = true
  try {
    await api.delete(`/assets/${pendingDelete.value.id}`)
    notifySuccess('Asset deleted')
    pendingDelete.value = null
    await fetchAssets()
  } catch (e) {
    notifyError('Failed to delete asset')
  } finally {
    deleting.value = false
  }
}

onMounted(fetchAssets)
</script>
