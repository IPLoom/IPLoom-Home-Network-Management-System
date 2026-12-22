<template>
  <div v-if="doc" class="card-base !p-0">
    <!-- Collapsible Header -->
    <div
      class="px-5 py-3 flex flex-wrap items-center justify-between gap-3 cursor-pointer select-none hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors"
      :class="{ 'border-b border-slate-200/80 dark:border-slate-700/80': isOpen }"
      @click="isOpen = !isOpen"
      role="button"
      :aria-expanded="isOpen"
    >
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="p-1.5 bg-slate-100 dark:bg-slate-800 rounded-lg text-slate-600 dark:text-slate-300 shrink-0">
          <BookOpen class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <h3 class="text-xs font-semibold text-slate-900 dark:text-white">{{ doc.title }}</h3>
            <span class="text-[11px] text-slate-400 dark:text-slate-500">Quick Setup</span>
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400 truncate">{{ doc.summary }}</p>
        </div>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <a
          :href="docUrl"
          target="_blank"
          rel="noopener noreferrer"
          @click.stop
          class="h-7 px-2.5 inline-flex items-center gap-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors"
        >
          <span>Full Docs</span>
          <ExternalLink class="w-3 h-3" />
        </a>
        <ChevronDown
          class="w-4 h-4 text-slate-400 transition-transform duration-200"
          :class="{ 'rotate-180': isOpen }"
        />
      </div>
    </div>

    <!-- Collapsible Body -->
    <div v-if="isOpen" class="p-5 space-y-4 text-xs">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
        <!-- Prerequisites -->
        <div class="space-y-2">
          <h4 class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Prerequisites
          </h4>
          <ul class="space-y-1.5 text-slate-600 dark:text-slate-300">
            <li v-for="(item, idx) in doc.prerequisites" :key="idx" class="flex items-start gap-2">
              <span class="w-1.5 h-1.5 rounded-full bg-slate-400 dark:bg-slate-500 mt-1.5 shrink-0"></span>
              <span class="leading-relaxed">{{ item }}</span>
            </li>
          </ul>
        </div>

        <!-- Steps -->
        <div class="space-y-2">
          <h4 class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Setup Steps
          </h4>
          <ol class="space-y-1.5 text-slate-600 dark:text-slate-300">
            <li v-for="(step, idx) in doc.steps" :key="idx" class="flex items-start gap-2">
              <span class="w-4 h-4 rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-[10px] font-semibold text-slate-600 dark:text-slate-300 inline-flex items-center justify-center shrink-0 mt-0.5 tabular-nums">
                {{ idx + 1 }}
              </span>
              <span class="leading-relaxed">{{ step }}</span>
            </li>
          </ol>
        </div>
      </div>

      <!-- Optional Copyable Snippet -->
      <div v-if="doc.snippet" class="rounded-lg border border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-slate-900/70 overflow-hidden">
        <div class="px-3 py-1.5 border-b border-slate-200/80 dark:border-slate-700/60 flex items-center justify-between">
          <span class="text-[11px] font-medium text-slate-500 dark:text-slate-400">{{ doc.snippet.label }}</span>
          <button
            type="button"
            @click="copySnippet(doc.snippet.code)"
            class="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white transition-colors"
          >
            <Check v-if="copied" class="w-3 h-3 text-emerald-500" />
            <Copy v-else class="w-3 h-3" />
            <span>{{ copied ? 'Copied' : 'Copy' }}</span>
          </button>
        </div>
        <pre class="px-3 py-2 text-[11px] font-mono text-slate-700 dark:text-slate-200 overflow-x-auto whitespace-pre-wrap break-all">{{ doc.snippet.code }}</pre>
      </div>

      <!-- Related Docs Links -->
      <div v-if="doc.extraLinks?.length" class="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-100 dark:border-slate-800">
        <span class="text-[11px] text-slate-400 dark:text-slate-500">Related:</span>
        <a
          v-for="link in doc.extraLinks"
          :key="link.slug"
          :href="getDocUrl(link.slug)"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200/70 dark:hover:bg-slate-700 transition-colors"
        >
          <span>{{ link.label }}</span>
          <ExternalLink class="w-2.5 h-2.5" />
        </a>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { copyToClipboard } from '@/utils/clipboard'
import { BookOpen, ChevronDown, ExternalLink, Copy, Check } from 'lucide-vue-next'
import { INTEGRATION_DOCS, getIntegrationDocUrl, getDocUrl } from '@/config/integrationDocs'

const props = defineProps({
  integration: {
    type: String,
    required: true
  },
  defaultOpen: {
    type: Boolean,
    default: false
  }
})

const isOpen = ref(props.defaultOpen)
const copied = ref(false)

const doc = computed(() => INTEGRATION_DOCS[props.integration] || null)
const docUrl = computed(() => getIntegrationDocUrl(props.integration))

watch(() => props.integration, () => {
  copied.value = false
})

const copySnippet = async (text) => {
  try {
    await copyToClipboard(text)
    copied.value = true
    setTimeout(() => { copied.value = false }, 2000)
  } catch {
    // Clipboard copy unavailable
  }
}
</script>
