<template>
    <div class="space-y-4">
        <!-- Outbound Alert Channels -->
        <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-3">
                <div>
                    <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Outbound Alert Channels</h2>
                    <p class="text-xs text-slate-500 dark:text-slate-400">Deliver network alerts and digests to Webhook (e.g. Alberto Home Butler), Discord, or Telegram with per-rule cooldowns</p>
                </div>
                <button type="button" @click="showForm = !showForm"
                    class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors shrink-0">
                    {{ showForm ? 'Cancel' : 'Add Channel' }}
                </button>
            </div>

            <!-- Add Channel Form -->
            <div v-if="showForm" class="p-5 border-b border-slate-200/80 dark:border-slate-700/80 bg-slate-50/60 dark:bg-slate-900/40 space-y-4">
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                        <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Channel Name</label>
                        <input v-model="form.name" type="text" placeholder="Alberto Home Butler"
                            class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Provider</label>
                        <select v-model="form.channel_type"
                            class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                            <option value="webhook">Generic Webhook</option>
                            <option value="discord">Discord Webhook</option>
                            <option value="telegram">Telegram Bot</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Cooldown (seconds)</label>
                        <input v-model.number="form.cooldown_seconds" type="number" min="0" max="86400"
                            class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 tabular-nums" />
                    </div>
                </div>

                <!-- Provider-specific fields -->
                <div v-if="form.channel_type === 'webhook' || form.channel_type === 'discord'" class="space-y-3">
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                            <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Webhook URL</label>
                            <input v-model="form.config.url" type="url" placeholder="https://..."
                                class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                        </div>
                        <div v-if="form.channel_type === 'webhook'">
                            <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Signing Secret (optional)</label>
                            <input v-model="form.config.secret" type="password" placeholder="Sends X-IPLoom-Secret & X-IPLoom-Signature (HMAC-SHA256)"
                                class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                        </div>
                    </div>

                    <!-- Optional Custom Headers for Webhook -->
                    <div v-if="form.channel_type === 'webhook'" class="space-y-2">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-medium text-slate-600 dark:text-slate-300">Custom Headers (optional)</span>
                            <button type="button" @click="addHeaderRow"
                                class="text-[11px] font-semibold text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white underline">
                                + Add Header
                            </button>
                        </div>
                        <div v-for="(h, idx) in customHeaders" :key="idx" class="flex items-center gap-2">
                            <input v-model="h.key" type="text" placeholder="Authorization"
                                class="w-1/3 h-8 px-2.5 rounded-lg text-xs font-mono bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                            <input v-model="h.value" type="text" placeholder="Bearer ..."
                                class="flex-1 h-8 px-2.5 rounded-lg text-xs font-mono bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                            <button type="button" @click="customHeaders.splice(idx, 1)"
                                class="h-8 px-2 rounded-lg text-xs text-slate-400 hover:text-red-500">×</button>
                        </div>
                    </div>
                </div>

                <div v-else-if="form.channel_type === 'telegram'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                        <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Bot Token</label>
                        <input v-model="form.config.bot_token" type="password" placeholder="123456:ABC..."
                            class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Chat ID</label>
                        <input v-model="form.config.chat_id" type="text" placeholder="-1001234567890"
                            class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700" />
                    </div>
                </div>

                <!-- Event Subscriptions -->
                <div>
                    <div class="text-xs font-medium text-slate-600 dark:text-slate-300 mb-2">Subscribed Events</div>
                    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                        <label v-for="ev in eventTypes" :key="ev.id"
                            class="flex items-start gap-2 p-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800/70 cursor-pointer text-xs">
                            <input type="checkbox" :value="ev.id" v-model="form.events" class="mt-0.5 rounded" />
                            <div>
                                <div class="font-medium text-slate-800 dark:text-slate-100">{{ ev.label }}</div>
                                <div class="text-[10px] text-slate-400">{{ ev.description }}</div>
                            </div>
                        </label>
                    </div>
                </div>

                <div class="flex justify-end">
                    <button type="button" @click="createChannel" :disabled="saving"
                        class="h-8 px-4 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40">
                        {{ saving ? 'Saving...' : 'Create Channel' }}
                    </button>
                </div>
            </div>

            <!-- Existing Channels List -->
            <div class="divide-y divide-slate-100 dark:divide-slate-800">
                <div v-for="ch in channels" :key="ch.id" class="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
                    <div class="min-w-0">
                        <div class="flex items-center gap-2">
                            <span class="text-xs font-semibold text-slate-900 dark:text-white">{{ ch.name }}</span>
                            <span class="px-1.5 py-0.5 text-[10px] font-mono uppercase rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {{ ch.channel_type }}
                            </span>
                            <span class="text-[10px] text-slate-400">{{ ch.cooldown_seconds }}s cooldown</span>
                        </div>
                        <div class="text-[11px] text-slate-400 mt-1 flex flex-wrap gap-1">
                            <span v-for="ev in ch.events" :key="ev" class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800/80 text-slate-500 dark:text-slate-400 font-mono text-[10px]">
                                {{ ev }}
                            </span>
                        </div>
                    </div>
                    <div class="flex items-center gap-2 shrink-0">
                        <button type="button" @click="testChannel(ch.id)"
                            class="px-2.5 py-1 rounded-md text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800">
                            Test
                        </button>
                        <button type="button" @click="toggleChannel(ch)"
                            class="px-2.5 py-1 rounded-md text-xs font-medium border transition-colors"
                            :class="ch.enabled
                                ? 'border-emerald-500/40 text-emerald-600 dark:text-emerald-400'
                                : 'border-slate-200 dark:border-slate-700 text-slate-400'">
                            {{ ch.enabled ? 'Enabled' : 'Paused' }}
                        </button>
                        <button type="button" @click="deleteChannel(ch.id)"
                            class="px-2.5 py-1 rounded-md text-xs font-medium border border-red-500/30 text-red-600 dark:text-red-400 hover:bg-red-500/10">
                            Delete
                        </button>
                    </div>
                </div>
                <div v-if="channels.length === 0" class="py-10 text-center text-xs text-slate-400 italic">
                    No outbound alert channels configured yet.
                </div>
            </div>
        </div>

        <!-- Scheduled Network Digest -->
        <div class="card-base !p-0">
            <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Scheduled Network Digest</h2>
                    <p class="text-xs text-slate-500 dark:text-slate-400">
                        Push a daily or weekly summary to channels subscribed to <code class="font-mono">network_digest</code>
                    </p>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                    <button type="button" @click="sendDigestNow" :disabled="sendingDigest"
                        class="h-8 px-3 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40">
                        {{ sendingDigest ? 'Sending...' : 'Send Now' }}
                    </button>
                    <button type="button" @click="saveDigest" :disabled="savingDigest"
                        class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40">
                        {{ savingDigest ? 'Saving...' : 'Save' }}
                    </button>
                </div>
            </div>
            <div class="p-5 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                <label class="flex items-center gap-2 h-9 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 cursor-pointer text-xs font-medium text-slate-700 dark:text-slate-200">
                    <input type="checkbox" v-model="digest.enabled" class="rounded" />
                    <span>Enable Digest</span>
                </label>
                <div>
                    <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Frequency</label>
                    <select v-model="digest.frequency"
                        class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                        <option value="daily">Daily</option>
                        <option value="weekly">Weekly</option>
                    </select>
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Local Hour (0–23)</label>
                    <input v-model.number="digest.hour" type="number" min="0" max="23"
                        class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 tabular-nums" />
                </div>
                <div v-if="digest.frequency === 'weekly'">
                    <label class="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Day of Week</label>
                    <select v-model.number="digest.day_of_week"
                        class="w-full h-9 px-3 rounded-lg text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                        <option :value="0">Monday</option>
                        <option :value="1">Tuesday</option>
                        <option :value="2">Wednesday</option>
                        <option :value="3">Thursday</option>
                        <option :value="4">Friday</option>
                        <option :value="5">Saturday</option>
                        <option :value="6">Sunday</option>
                    </select>
                </div>
            </div>
        </div>
    </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

const { notifySuccess, notifyError } = useNotifications()

const channels = ref([])
const eventTypes = ref([])
const showForm = ref(false)
const saving = ref(false)
const savingDigest = ref(false)
const sendingDigest = ref(false)
const customHeaders = ref([])

const form = reactive({
    name: '',
    channel_type: 'webhook',
    cooldown_seconds: 300,
    config: { url: '', secret: '', bot_token: '', chat_id: '' },
    events: ['new_device', 'device_offline', 'port_drift', 'wan_down', 'network_digest'],
})

const digest = reactive({
    enabled: false,
    frequency: 'daily',
    hour: 8,
    day_of_week: 0,
})

const addHeaderRow = () => {
    if (customHeaders.value.length < 10) customHeaders.value.push({ key: '', value: '' })
}

const load = async () => {
    const [chRes, evRes, dgRes] = await Promise.allSettled([
        api.get('/alerts/channels'),
        api.get('/alerts/event-types'),
        api.get('/alerts/digest'),
    ])
    if (chRes.status === 'fulfilled') channels.value = chRes.value.data || []
    if (evRes.status === 'fulfilled') eventTypes.value = evRes.value.data || []
    if (dgRes.status === 'fulfilled' && dgRes.value.data) {
        Object.assign(digest, {
            enabled: !!dgRes.value.data.enabled,
            frequency: dgRes.value.data.frequency || 'daily',
            hour: dgRes.value.data.hour ?? 8,
            day_of_week: dgRes.value.data.day_of_week ?? 0,
        })
    }
}

const createChannel = async () => {
    if (!form.name.trim()) {
        notifyError('Channel name is required')
        return
    }
    saving.value = true
    try {
        const cfg = { ...form.config }
        if (form.channel_type === 'webhook') {
            const headersObj = {}
            for (const h of customHeaders.value) {
                if (h.key.trim()) headersObj[h.key.trim()] = h.value.trim()
            }
            if (Object.keys(headersObj).length) cfg.headers = headersObj
        }
        await api.post('/alerts/channels', {
            name: form.name,
            channel_type: form.channel_type,
            cooldown_seconds: form.cooldown_seconds,
            config: cfg,
            events: [...form.events],
            enabled: true,
        })
        notifySuccess('Alert channel created')
        form.name = ''
        customHeaders.value = []
        showForm.value = false
        await load()
    } catch (e) {
        notifyError(e.response?.data?.detail || 'Failed to create channel')
    } finally {
        saving.value = false
    }
}

const testChannel = async (id) => {
    try {
        await api.post(`/alerts/channels/${id}/test`)
        notifySuccess('Test alert delivered')
    } catch (e) {
        notifyError(e.response?.data?.detail || 'Test delivery failed')
    }
}

const toggleChannel = async (ch) => {
    try {
        await api.put(`/alerts/channels/${ch.id}`, { enabled: !ch.enabled })
        ch.enabled = !ch.enabled
    } catch {
        notifyError('Failed to update channel')
    }
}

const deleteChannel = async (id) => {
    try {
        await api.delete(`/alerts/channels/${id}`)
        notifySuccess('Channel deleted')
        await load()
    } catch {
        notifyError('Failed to delete channel')
    }
}

const saveDigest = async () => {
    savingDigest.value = true
    try {
        await api.put('/alerts/digest', {
            enabled: digest.enabled,
            frequency: digest.frequency,
            hour: digest.hour,
            day_of_week: digest.day_of_week,
        })
        notifySuccess('Digest schedule saved')
    } catch (e) {
        notifyError(e.response?.data?.detail || 'Failed to save digest schedule')
    } finally {
        savingDigest.value = false
    }
}

const sendDigestNow = async () => {
    sendingDigest.value = true
    try {
        const res = await api.post('/alerts/digest/send')
        const n = res.data?.sent_channels ?? 0
        notifySuccess(n > 0 ? `Digest sent to ${n} channel${n === 1 ? '' : 's'}` : 'Digest generated (no channels subscribed to network_digest)')
    } catch (e) {
        notifyError(e.response?.data?.detail || 'Failed to send digest')
    } finally {
        sendingDigest.value = false
    }
}

onMounted(load)
</script>
