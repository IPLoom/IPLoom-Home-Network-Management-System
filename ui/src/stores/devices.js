import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '@/utils/api'

export const useDeviceStore = defineStore('devices', () => {
  const stats = ref({
    total: 0,
    online: 0,
    offline: 0,
    new_24h: 0,
    untrusted: 0,
    stale_count: 0,
    stale_days: 20
  })
  const newDevices = ref([])
  const staleDevices = ref([])
  const isLoading = ref(false)

  const fetchStats = async () => {
    isLoading.value = true
    try {
      // Fetch just the first page with limit 1 to get global_stats efficiently
      const response = await api.get('/devices/', { params: { limit: 1 } })
      if (response.data.global_stats) {
        stats.value = response.data.global_stats
      }
    } catch (error) {
      console.error('Failed to fetch device stats:', error)
    } finally {
      isLoading.value = false
    }
  }

  const fetchNewDevices = async () => {
    try {
      const response = await api.get('/devices/', { params: { new_only: true, limit: 10, sort_by: 'first_seen', sort_order: 'desc' } })
      newDevices.value = response.data.items
    } catch (error) {
      console.error('Failed to fetch new devices:', error)
    }
  }

  const fetchLifecyclePreview = async () => {
    try {
      const response = await api.get('/devices/lifecycle')
      const data = response.data || {}
      newDevices.value = (data.new_devices || []).filter(d => d.is_new_24h).slice(0, 6)
      staleDevices.value = (data.stale_devices || []).slice(0, 6)
      if (data.summary) {
        stats.value = {
          ...stats.value,
          new_24h: data.summary.new_24h ?? stats.value.new_24h,
          stale_count: data.summary.stale_count ?? 0,
          stale_days: data.stale_days ?? stats.value.stale_days
        }
      }
    } catch (error) {
      console.error('Failed to fetch device lifecycle preview:', error)
    }
  }

  return {
    stats,
    newDevices,
    staleDevices,
    isLoading,
    fetchStats,
    fetchNewDevices,
    fetchLifecyclePreview
  }
})

