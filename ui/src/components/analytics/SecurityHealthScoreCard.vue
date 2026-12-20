<template>
  <div class="card-base !p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
    <div class="flex items-center gap-4">
      <div class="w-14 h-14 rounded-xl flex flex-col items-center justify-center border shrink-0"
        :class="gradeClass">
        <span class="text-xl font-bold leading-none tabular-nums">{{ scoreData.score }}</span>
        <span class="text-[10px] font-bold uppercase tracking-wider opacity-80 mt-0.5">Grade {{ scoreData.grade }}</span>
      </div>
      <div>
        <h3 class="text-base font-semibold text-slate-900 dark:text-white">Network Health Score</h3>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          {{ scoreData.deductions.length === 0 ? 'All security & hygiene checks passed.' : `${scoreData.deductions.length} item(s) reducing your score` }}
        </p>
      </div>
    </div>

    <div v-if="scoreData.deductions.length > 0" class="flex flex-wrap gap-1.5 sm:max-w-xl sm:justify-end">
      <router-link v-for="d in scoreData.deductions" :key="d.id" :to="d.route"
        class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-medium transition-colors"
        :class="d.severity === 'high'
          ? 'bg-red-500/10 border-red-500/25 text-red-700 dark:text-red-400 hover:bg-red-500/15'
          : d.severity === 'medium'
            ? 'bg-amber-500/10 border-amber-500/25 text-amber-700 dark:text-amber-400 hover:bg-amber-500/15'
            : 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-200/70'">
        <span>{{ d.label }}</span>
        <span class="font-mono text-[10px] opacity-75">-{{ d.penalty }}</span>
      </router-link>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/utils/api'

const scoreData = ref({ score: 100, grade: 'A', deductions: [] })

const gradeClass = computed(() => {
  const s = scoreData.value.score
  if (s >= 90) return 'bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400'
  if (s >= 75) return 'bg-blue-500/10 border-blue-500/30 text-blue-600 dark:text-blue-400'
  if (s >= 60) return 'bg-amber-500/10 border-amber-500/30 text-amber-600 dark:text-amber-400'
  return 'bg-red-500/10 border-red-500/30 text-red-600 dark:text-red-400'
})

const load = async () => {
  try {
    const res = await api.get('/analytics/security/score')
    if (res.data) scoreData.value = res.data
  } catch { /* ignore */ }
}

onMounted(load)
</script>
