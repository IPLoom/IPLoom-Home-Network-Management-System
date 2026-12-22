import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'happy-dom',
    globals: true
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-charts': ['apexcharts', 'vue3-apexcharts'],
          'vendor-primevue': ['primevue', '@primevue/themes'],
          'vendor-graph': ['v-network-graph', 'd3-force'],
          'vendor-terminal': ['@xterm/xterm', '@xterm/addon-fit'],
          'vendor-icons': ['lucide-vue-next']
        }
      }
    }
  },
  server: {
    proxy: {
      '/api/v1/ssh': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
      },
      '/api/v1/notifications': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
      },
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/mcp': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      }
    }
  }
})
