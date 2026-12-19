<template>
    <TransitionGroup tag="div" aria-live="polite" enter-active-class="transform ease-out duration-300 transition"
        enter-from-class="translate-y-2 opacity-0 sm:translate-y-0 sm:translate-x-2"
        enter-to-class="translate-y-0 opacity-100 sm:translate-x-0" leave-active-class="transition ease-in duration-100"
        leave-from-class="opacity-100" leave-to-class="opacity-0"
        class="pointer-events-none fixed top-16 right-4 z-[1200] flex flex-col gap-2 w-full max-w-sm">
        <div v-for="notification in notifications" :key="notification.id" role="status"
            class="pointer-events-auto w-full max-w-sm overflow-hidden rounded-lg bg-white dark:bg-slate-800 shadow-lg border border-slate-200 dark:border-slate-700">
            <div class="p-3.5">
                <div class="flex items-start gap-3">
                    <div class="flex-shrink-0 mt-0.5">
                        <CheckCircle2 v-if="notification.type === 'success'" class="h-5 w-5 text-emerald-500" />
                        <AlertCircle v-else-if="notification.type === 'error'" class="h-5 w-5 text-red-500" />
                        <AlertTriangle v-else-if="notification.type === 'warning'" class="h-5 w-5 text-amber-500" />
                        <Info v-else class="h-5 w-5 text-blue-500" />
                    </div>
                    <div class="w-0 flex-1">
                        <p class="text-xs font-semibold text-slate-900 dark:text-slate-100">
                            {{ notification.title || (notification.type === 'error' ? 'Error' : notification.type === 'warning' ? 'Warning' : notification.type === 'success' ? 'Success' : 'Info') }}
                        </p>
                        <p class="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                            {{ notification.message }}
                        </p>
                    </div>
                    <div class="flex flex-shrink-0">
                        <button type="button" @click="removeNotification(notification.id)" aria-label="Dismiss notification"
                            class="inline-flex rounded p-0.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-colors">
                            <X class="h-4 w-4" />
                        </button>
                    </div>
                </div>
            </div>
        </div>
    </TransitionGroup>
</template>

<script setup>
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-vue-next'
import { useNotifications } from '@/composables/useNotifications'

const { notifications, removeNotification } = useNotifications()
</script>
