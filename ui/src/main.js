import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import router from './router'
import { createPinia } from 'pinia'
import tooltip from './directives/tooltip'
import clickOutside from './directives/click-outside'
import VueApexCharts from "vue3-apexcharts"
import VNetworkGraph from "v-network-graph"
import "v-network-graph/lib/style.css"
import PrimeVue from 'primevue/config'
import Aura from '@primevue/themes/aura'
import { definePreset } from '@primevue/themes'

const IPLoomPreset = definePreset(Aura, {
    semantic: {
        primary: {
            50: '{slate.50}',
            100: '{slate.100}',
            200: '{slate.200}',
            300: '{slate.300}',
            400: '{slate.400}',
            500: '{slate.500}',
            600: '{slate.600}',
            700: '{slate.700}',
            800: '{slate.800}',
            900: '{slate.900}',
            950: '{slate.950}'
        },
        colorScheme: {
            light: {
                primary: {
                    color: '{slate.900}',
                    inverseColor: '#ffffff',
                    hoverColor: '{slate.800}',
                    activeColor: '{slate.950}'
                },
                highlight: {
                    background: '{slate.900}',
                    focusBackground: '{slate.800}',
                    color: '#ffffff',
                    focusColor: '#ffffff'
                }
            },
            dark: {
                primary: {
                    color: '{slate.50}',
                    inverseColor: '{slate.900}',
                    hoverColor: '{slate.200}',
                    activeColor: '{slate.300}'
                },
                highlight: {
                    background: 'rgba(248, 250, 252, 0.14)',
                    focusBackground: 'rgba(248, 250, 252, 0.22)',
                    color: '#ffffff',
                    focusColor: '#ffffff'
                }
            }
        }
    }
})

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(VueApexCharts)
app.use(VNetworkGraph)
app.use(PrimeVue, {
    theme: {
        preset: IPLoomPreset,
        options: {
            darkModeSelector: '.dark',
            cssLayer: {
                name: 'primevue',
                order: 'tailwind-base, primevue, tailwind-utilities'
            }
        }
    }
})
app.directive('tooltip', tooltip)
app.directive('click-outside', clickOutside)

// Initialize stores
import { useAuthStore } from './stores/authStore'
import { useSystemStore } from './stores/system.js'

const authStore = useAuthStore()
const systemStore = useSystemStore()

authStore.init()
systemStore.fetchConstants()

app.mount('#app')
