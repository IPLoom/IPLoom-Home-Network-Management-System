<template>
  <div v-if="message" role="alert"
    class="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/50 text-red-700 dark:text-red-400 flex items-center justify-between gap-3 text-xs">
    <div class="flex items-center gap-2 min-w-0">
      <AlertTriangle class="w-4 h-4 shrink-0" />
      <span class="font-medium truncate">{{ message }}</span>
    </div>
    <button v-if="retryable" type="button" @click="$emit('retry')"
      class="px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-red-200 dark:border-red-800/60 text-red-700 dark:text-red-300 hover:bg-red-100 dark:hover:bg-red-900/40 font-semibold transition-colors shrink-0 flex items-center gap-1">
      <RefreshCw class="w-3 h-3" />
      Retry
    </button>
  </div>
</template>

<script setup>
import { AlertTriangle, RefreshCw } from 'lucide-vue-next'

defineProps({
  message: { type: String, default: '' },
  retryable: { type: Boolean, default: true }
})

defineEmits(['retry'])
</script>
