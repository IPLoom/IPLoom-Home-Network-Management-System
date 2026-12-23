import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/components/Layout.vue'
import Dashboard from '@/views/Dashboard.vue'
import { useAuthStore } from '@/stores/authStore'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { public: true, title: 'Sign in' }
  },
  {
    path: '/status',
    name: 'StatusPage',
    component: () => import('@/views/StatusPage.vue'),
    meta: { public: true, title: 'Status' }
  },
  {
    path: '/onboarding',
    name: 'Onboarding',
    component: () => import('@/views/Onboarding.vue'),
    meta: { requiresAuth: true, title: 'Setup' }
  },
  {
    path: '/',
    component: Layout,
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'Dashboard',
        component: Dashboard,
        meta: { title: 'Dashboard', breadcrumbs: [] }
      },
      {
        path: 'devices',
        name: 'Devices',
        component: () => import('@/views/DeviceList.vue'),
        meta: { title: 'Devices', breadcrumbs: [{ label: 'Devices' }] }
      },
      {
        path: 'devices/lifecycle',
        name: 'DeviceLifecycle',
        component: () => import('@/views/DeviceLifecycle.vue'),
        meta: { title: 'Device Lifecycle', breadcrumbs: [{ label: 'Devices', to: '/devices' }, { label: 'Lifecycle' }] }
      },
      {
        path: 'devices/:id',
        name: 'DeviceDetails',
        component: () => import('@/views/DeviceDetails.vue'),
        meta: { title: 'Device Details', breadcrumbs: [{ label: 'Devices', to: '/devices' }, { label: 'Device Details' }] }
      },
      {
        path: 'occupancy',
        name: 'Occupancy',
        component: () => import('@/views/Occupancy.vue'),
        meta: { title: 'IP Occupancy', breadcrumbs: [{ label: 'IP Occupancy' }] }
      },
      {
        path: 'settings',
        name: 'Settings',
        component: () => import('@/views/Settings.vue'),
        meta: { title: 'Settings', breadcrumbs: [{ label: 'Settings' }] }
      },
      {
        path: 'events',
        redirect: { path: '/logs', query: { tab: 'connectivity' } }
      },
      {
        path: 'analytics',
        name: 'Analytics',
        component: () => import('@/views/Analytics.vue'),
        meta: { title: 'Analytics', breadcrumbs: [{ label: 'Analytics' }] }
      },
      {
        path: 'security',
        name: 'Security',
        component: () => import('@/views/Security.vue'),
        meta: { title: 'Security', breadcrumbs: [{ label: 'Security' }] }
      },
      {
        path: 'logs',
        name: 'Logs',
        component: () => import('@/views/Logs.vue'),
        meta: { title: 'Logs & Activity', breadcrumbs: [{ label: 'Logs & Activity' }] }
      },
      {
        path: 'topology',
        name: 'Topology',
        component: () => import('@/views/Topology.vue'),
        meta: { title: 'Topology', breadcrumbs: [{ label: 'Topology' }] }
      },
      {
        path: 'wifi-map',
        name: 'WifiMap',
        component: () => import('@/views/WifiMap.vue'),
        meta: { title: 'Wi-Fi Signal Map', breadcrumbs: [{ label: 'Wi-Fi Signal Map' }] }
      },
      {
        path: 'ssh',
        name: 'SSH',
        component: () => import('@/views/SshWorkspace.vue'),
        meta: { title: 'SSH', breadcrumbs: [{ label: 'SSH' }] }
      },
      {
        path: 'integrations',
        name: 'Integrations',
        component: () => import('@/views/Integrations.vue'),
        meta: { title: 'Integrations', breadcrumbs: [{ label: 'Integrations' }] }
      }
    ]
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/'
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to, from, next) => {
  const authStore = useAuthStore()
  
  // Wait for setup status on first load (deduplicated with authStore.init())
  if (!authStore.initialized) {
    await authStore.checkSetupStatus()
  }

  const isAuthenticated = authStore.isAuthenticated

  if (to.meta.requiresAuth && !isAuthenticated) {
    next({ name: 'Login' })
  } else if (isAuthenticated && authStore.setupStatus.needs_setup && to.name !== 'Onboarding') {
    next({ name: 'Onboarding' })
  } else if (to.name === 'Login' && isAuthenticated && !authStore.setupStatus.needs_setup) {
    next({ name: 'Dashboard' })
  } else {
    next()
  }
})

router.afterEach((to) => {
  const title = to.meta?.title
  document.title = title ? `${title} · IPLoom` : 'IPLoom'
})

export default router
