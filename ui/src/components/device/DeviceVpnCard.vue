<template>
  <div v-if="nodes && nodes.length > 0" class="card-base">
    <div class="flex items-center justify-between mb-3 relative z-10">
      <h2 class="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
        <div class="w-1 h-4 bg-sky-500 rounded-full"></div>
        <Cloud class="w-3.5 h-3.5 text-sky-500" />
        <span>Tailscale VPN</span>
      </h2>
      <span
        :class="[
          'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider',
          hasOnline
            ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
            : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400'
        ]"
      >
        {{ hasOnline ? 'Active' : 'Offline' }}
      </span>
    </div>

    <div class="space-y-2.5">
      <div
        v-for="node in nodes"
        :key="node.id"
        class="p-3 bg-slate-50 dark:bg-slate-900/50 rounded-lg border border-slate-100 dark:border-slate-800 space-y-2"
      >
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2 min-w-0">
            <span
              class="w-2 h-2 rounded-full shrink-0"
              :class="node.status === 'online' ? 'bg-emerald-500' : 'bg-slate-400'"
            ></span>
            <span class="text-xs font-mono font-bold text-sky-600 dark:text-sky-400 truncate">{{ node.ip }}</span>
            <button
              type="button"
              aria-label="Copy VPN IP"
              @click="$emit('copy', node.ip)"
              v-tooltip="'Copy Tailscale IP'"
              class="p-1 hover:bg-slate-200/70 dark:hover:bg-slate-800 rounded transition-colors cursor-pointer border-none bg-transparent"
            >
              <Copy class="w-3 h-3 text-slate-400" />
            </button>
          </div>
          <button
            type="button"
            aria-label="Unlink VPN node"
            @click="$emit('unlink', node)"
            v-tooltip="'Unlink Tailscale node from this device'"
            class="p-1 text-slate-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-500/10 rounded transition-colors cursor-pointer border-none bg-transparent"
          >
            <Unlink class="w-3.5 h-3.5" />
          </button>
        </div>

        <div class="grid grid-cols-2 gap-2 text-[11px] pt-1 border-t border-slate-200/60 dark:border-slate-800">
          <div class="min-w-0">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Hostname</div>
            <div class="font-semibold text-slate-700 dark:text-slate-200 truncate">{{ node.hostname || '—' }}</div>
          </div>
          <div class="min-w-0">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">OS</div>
            <div class="font-semibold text-slate-700 dark:text-slate-200 truncate">{{ node.os || '—' }}</div>
          </div>
          <div class="min-w-0">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Version</div>
            <div class="font-mono text-[10px] text-slate-600 dark:text-slate-300 truncate">{{ node.client_version || '—' }}</div>
          </div>
          <div class="min-w-0">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Last Seen</div>
            <div class="text-slate-600 dark:text-slate-300 truncate">{{ node.last_seen ? formatRelativeTime(node.last_seen) : '—' }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Cloud, Copy, Unlink } from 'lucide-vue-next'
import { formatRelativeTime } from '@/utils/date'

const props = defineProps({
  nodes: { type: Array, default: () => [] }
})
defineEmits(['copy', 'unlink'])

const hasOnline = computed(() => props.nodes.some(n => n.status === 'online'))
</script>
