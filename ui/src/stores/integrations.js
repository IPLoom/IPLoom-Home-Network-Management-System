import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/utils/api'
import { parseUTC } from '@/utils/date'

const computeHealth = (cfg) => {
  if (!cfg || !cfg.enabled) return { state: 'disabled', ageMinutes: null, ageLabel: '' }
  if (!cfg.verified) return { state: 'error', ageMinutes: null, ageLabel: 'Unverified' }
  const interval = Math.max(1, Number(cfg.interval) || 10)
  if (!cfg.last_sync) return { state: 'stale', ageMinutes: null, ageLabel: 'Never synced' }

  const syncDt = parseUTC(cfg.last_sync)
  if (!syncDt || !syncDt.isValid) return { state: 'stale', ageMinutes: null, ageLabel: 'Unknown' }

  const ageMin = Math.max(0, Math.round((Date.now() - syncDt.toMillis()) / 60000))
  const ageLabel = ageMin < 60
    ? `${ageMin}m ago`
    : ageMin < 1440
      ? `${Math.floor(ageMin / 60)}h ${ageMin % 60}m ago`
      : `${Math.floor(ageMin / 1440)}d ago`

  const staleThreshold = Math.max(interval * 3, 30)
  const errorThreshold = Math.max(interval * 6, 90)
  if (ageMin > errorThreshold) return { state: 'error', ageMinutes: ageMin, ageLabel }
  if (ageMin > staleThreshold) return { state: 'stale', ageMinutes: ageMin, ageLabel }
  return { state: 'healthy', ageMinutes: ageMin, ageLabel }
}

export const useIntegrationStore = defineStore('integrations', () => {
  const mqttStatus = ref({ status: 'unknown', reachable: false, loading: false, health: { state: 'disabled', ageLabel: '' } })
  const openwrtStatus = ref({ verified: false, enabled: false, last_sync: null, last_run: null, interval: 10, loading: false, health: { state: 'disabled', ageLabel: '' } })
  const adguardStatus = ref({ verified: false, enabled: false, last_sync: null, last_run: null, interval: 10, loading: false, health: { state: 'disabled', ageLabel: '' } })
  const decoStatus = ref({ verified: false, enabled: false, last_sync: null, last_run: null, interval: 10, loading: false, health: { state: 'disabled', ageLabel: '' } })
  const tailscaleStatus = ref({ verified: false, enabled: false, last_sync: null, last_run: null, interval: 10, loading: false, health: { state: 'disabled', ageLabel: '' } })

  const normalize = (data, extraVerified = false) => {
    const enabled = Boolean(data?.enabled)
    const verified = Boolean(data?.verified || extraVerified)
    const cfg = { enabled, verified, last_sync: data?.last_sync || null, last_run: data?.last_run || null, interval: data?.interval || 10 }
    return { ...cfg, loading: false, health: computeHealth(cfg) }
  }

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
      const m = mqttRes.value.data
      mqttStatus.value = {
        ...m,
        loading: false,
        health: m?.reachable ? { state: 'healthy', ageLabel: 'Connected' } : { state: m?.enabled ? 'error' : 'disabled', ageLabel: m?.enabled ? 'Unreachable' : '' }
      }
    } else {
      mqttStatus.value = { ...mqttStatus.value, loading: false, status: 'error', health: { state: 'error', ageLabel: 'Error' } }
    }

    openwrtStatus.value = owRes.status === 'fulfilled'
      ? normalize(owRes.value.data)
      : { verified: false, enabled: false, loading: false, health: { state: 'disabled', ageLabel: '' } }

    adguardStatus.value = agRes.status === 'fulfilled'
      ? normalize(agRes.value.data)
      : { verified: false, enabled: false, loading: false, health: { state: 'disabled', ageLabel: '' } }

    decoStatus.value = decoRes.status === 'fulfilled'
      ? normalize(decoRes.value.data)
      : { verified: false, enabled: false, loading: false, health: { state: 'disabled', ageLabel: '' } }

    if (tsRes.status === 'fulfilled') {
      const tsData = tsRes.value.data
      tailscaleStatus.value = normalize(tsData, Boolean(tsData?.enabled && tsData?.api_key))
    } else {
      tailscaleStatus.value = { verified: false, enabled: false, loading: false, health: { state: 'disabled', ageLabel: '' } }
    }
  }

  const unhealthyIntegrations = computed(() => {
    const entries = [
      { key: 'openwrt', label: 'OpenWrt', ...openwrtStatus.value },
      { key: 'adguard', label: 'AdGuard Home', ...adguardStatus.value },
      { key: 'deco', label: 'TP-Link Deco', ...decoStatus.value },
      { key: 'tailscale', label: 'Tailscale', ...tailscaleStatus.value },
    ]
    return entries.filter(e => e.enabled && (e.health?.state === 'stale' || e.health?.state === 'error'))
  })

  return {
    mqttStatus,
    openwrtStatus,
    adguardStatus,
    decoStatus,
    tailscaleStatus,
    unhealthyIntegrations,
    fetchStatuses
  }
})
