import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '@/utils/api'

export const useIntegrationStore = defineStore('integrations', () => {
  const mqttStatus = ref({ status: 'unknown', reachable: false, loading: false })
  const openwrtStatus = ref({ verified: false, loading: false })
  const adguardStatus = ref({ verified: false, loading: false })
  const decoStatus = ref({ verified: false, loading: false })
  const tailscaleStatus = ref({ verified: false, loading: false })

  const fetchStatuses = async () => {
    mqttStatus.value.loading = true
    openwrtStatus.value.loading = true
    adguardStatus.value.loading = true
    decoStatus.value.loading = true
    tailscaleStatus.value.loading = true

    const [mqttRes, owRes, agRes, decoRes, tsRes] = await Promise.allSettled([
      api.get('/mqtt/status'),
      api.get('/integrations/openwrt/config'),
      api.get('/integrations/adguard/config'),
      api.get('/integrations/deco/config'),
      api.get('/integrations/tailscale/config'),
    ])

    if (mqttRes.status === 'fulfilled') {
      mqttStatus.value = { ...mqttRes.value.data, loading: false }
    } else {
      console.error('Failed to fetch MQTT status:', mqttRes.reason)
      mqttStatus.value = { ...mqttStatus.value, loading: false, status: 'error' }
    }

    if (owRes.status === 'fulfilled') {
      openwrtStatus.value = { verified: Boolean(owRes.value.data?.verified), loading: false }
    } else {
      console.error('Failed to fetch OpenWrt status:', owRes.reason)
      openwrtStatus.value = { verified: false, loading: false }
    }

    if (agRes.status === 'fulfilled') {
      adguardStatus.value = { verified: Boolean(agRes.value.data?.verified), loading: false }
    } else {
      console.error('Failed to fetch AdGuard status:', agRes.reason)
      adguardStatus.value = { verified: false, loading: false }
    }

    if (decoRes.status === 'fulfilled') {
      decoStatus.value = { verified: Boolean(decoRes.value.data?.verified), loading: false }
    } else {
      console.error('Failed to fetch Deco status:', decoRes.reason)
      decoStatus.value = { verified: false, loading: false }
    }

    if (tsRes.status === 'fulfilled') {
      const tsData = tsRes.value.data
      tailscaleStatus.value = {
        verified: Boolean(tsData?.verified || (tsData?.enabled && tsData?.api_key)),
        loading: false,
      }
    } else {
      tailscaleStatus.value = { verified: false, loading: false }
    }
  }

  return {
    mqttStatus,
    openwrtStatus,
    adguardStatus,
    decoStatus,
    tailscaleStatus,
    fetchStatuses
  }
})
