import { ref } from 'vue'
import { useNotifications } from './useNotifications'
import { useNotificationStore } from '@/stores/notifications'
import { useIntegrationStore } from '@/stores/integrations'

// Shared state (Singleton)
const socket = ref(null)
const connected = ref(false)
const lastNotification = ref(null)
let reconnectTimer = null
let intentionalDisconnect = false
let reconnectAttempts = 0

export function useWebSockets() {
  const { notifySuccess, notifyError, notifyInfo } = useNotifications()
  const integrationStore = useIntegrationStore()

  const connect = () => {
    const token = localStorage.getItem('token')
    if (!token) return

    // If already connecting or connected, don't start another
    if (socket.value && (socket.value.readyState === WebSocket.OPEN || socket.value.readyState === WebSocket.CONNECTING)) {
        return
    }

    intentionalDisconnect = false
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    const wsUrl = `${protocol}//${host}/api/v1/notifications/ws?token=${token}`;

    socket.value = new WebSocket(wsUrl)

    socket.value.onopen = () => {
      console.log('WebSocket Connected')
      connected.value = true
      reconnectAttempts = 0
      clearTimeout(reconnectTimer)
    }

    socket.value.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data)
        if (payload.type === 'notification') {
          handleNotification(payload.data)
        } else if (payload.type === 'live_update') {
          handleLiveUpdate(payload.data)
        } else if (payload.type === 'integration_status') {
          handleIntegrationStatus(payload)
        }
      } catch (err) {
        console.error('Failed to parse WebSocket message', err)
      }
    }

    socket.value.onclose = (event) => {
      console.log('WebSocket Disconnected')
      connected.value = false
      // Stop reconnecting on intentional disconnect, auth rejection (1008), or missing token
      if (intentionalDisconnect || event?.code === 1008 || !localStorage.getItem('token')) {
        return
      }
      const delay = Math.min(30000, 2000 * Math.pow(2, reconnectAttempts))
      reconnectAttempts += 1
      reconnectTimer = setTimeout(connect, delay)
    }

    socket.value.onerror = (err) => {
      console.error('WebSocket Error', err)
    }
  }

  const handleNotification = (data) => {
    lastNotification.value = data
    const { task_type, event_type, message, level } = data

    // Update notification store so badge and list update immediately
    const notificationStore = useNotificationStore()
    notificationStore.addNotification({
      id: data.id || Math.random().toString(36).substring(2, 9),
      type: data.type || (['new_device', 'status_changed'].includes(event_type) ? 'device' : 'task'),
      task_type,
      event_type,
      message,
      level: level?.toUpperCase() || 'INFO',
      target: data.target,
      details: data.details,
      created_at: data.timestamp || new Date().toISOString(),
      read_at: null
    })

    if (level === 'ERROR') {
      notifyError(message)
    } else if (level === 'WARNING') {
      notifyInfo(message)
    } else {
      if (event_type === 'new_device' || event_type === 'completed') {
        notifySuccess(message)
      } else {
        notifyInfo(message)
      }
    }
  }

  const handleLiveUpdate = (data) => {
    lastNotification.value = data
  }

  const handleIntegrationStatus = (payload) => {
    const { integration, data } = payload
    if (integration === 'mqtt') {
      integrationStore.mqttStatus = { ...integrationStore.mqttStatus, ...data }
    } else if (integration === 'openwrt') {
      integrationStore.openwrtStatus = { ...integrationStore.openwrtStatus, ...data }
    } else if (integration === 'adguard') {
      integrationStore.adguardStatus = { ...integrationStore.adguardStatus, ...data }
    }
  }

  const disconnect = () => {
    intentionalDisconnect = true
    clearTimeout(reconnectTimer)
    if (socket.value) {
      socket.value.close()
      socket.value = null
    }
    connected.value = false
  }

  return {
    connected,
    lastNotification,
    connect,
    disconnect
  }
}
