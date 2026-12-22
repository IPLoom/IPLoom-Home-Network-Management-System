<template>
  <div class="space-y-4">
    <!-- MCP Server Status & Toggle -->
    <div class="card-base !p-0">
      <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-2.5">
          <div class="p-1.5 bg-indigo-500/10 rounded-lg text-indigo-600 dark:text-indigo-400">
            <Plug class="w-4 h-4" />
          </div>
          <div>
            <h2 class="text-sm font-semibold text-slate-900 dark:text-white">MCP Server (Read-Only)</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400">Connect AI assistants (Antigravity, Claude Desktop, Cursor) over Streamable HTTP</p>
          </div>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <span class="inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-semibold"
            :class="enabled ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'">
            <span class="w-1.5 h-1.5 rounded-full" :class="enabled ? 'bg-emerald-500' : 'bg-slate-400'"></span>
            {{ enabled ? 'Enabled' : 'Disabled' }}
          </span>
          <ToggleSwitch v-model="enabled" @update:modelValue="toggleMcp" />
        </div>
      </div>

      <div class="p-5 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-700/60">
          <div class="text-xs font-mono text-slate-700 dark:text-slate-200 truncate">
            {{ mcpUrl }}
          </div>
          <button type="button" @click="copyText(mcpUrl, 'MCP endpoint copied')"
            class="h-7 px-2.5 rounded-md text-[11px] font-medium border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 inline-flex items-center gap-1.5">
            <Copy class="w-3 h-3" />
            Copy URL
          </button>
        </div>
        <p class="text-[11px] text-slate-500 dark:text-slate-400">
          Authenticated via scoped API keys (<code class="font-mono">Authorization: Bearer iplm_...</code>). Read-only tools only — no write actions, SSH, raw SQL, or secrets are exposed.
        </p>
      </div>
    </div>

    <!-- API Keys Management -->
    <div class="card-base !p-0">
      <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">API Keys</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400">SHA-256 hashed at rest. Plaintext keys are shown once on creation.</p>
        </div>
        <button type="button" @click="showCreateForm = !showCreateForm"
          class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 transition-colors inline-flex items-center gap-1.5">
          <Plus class="w-3.5 h-3.5" />
          {{ showCreateForm ? 'Cancel' : 'Create Key' }}
        </button>
      </div>

      <div class="p-5 space-y-4">
        <!-- One-time newly created key banner -->
        <div v-if="createdKey" class="p-3.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 space-y-2">
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              API key created — copy it now (won't be shown again)
            </span>
            <button type="button" @click="createdKey = null" class="text-xs text-slate-500 hover:text-slate-800 dark:hover:text-white">
              Dismiss
            </button>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <code class="flex-1 min-w-0 px-2.5 py-1.5 rounded bg-white dark:bg-slate-900 border border-emerald-500/30 text-xs font-mono text-slate-900 dark:text-white break-all">
              {{ createdKey.key }}
            </code>
            <button type="button" @click="copyText(createdKey.key, 'API key copied')"
              class="h-8 px-3 rounded-md text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white inline-flex items-center gap-1.5 shrink-0">
              <Copy class="w-3.5 h-3.5" />
              Copy Key
            </button>
          </div>
        </div>

        <!-- Create Key Form -->
        <div v-if="showCreateForm" class="p-4 rounded-lg bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          <div class="sm:col-span-1">
            <label class="block text-[11px] font-medium text-slate-500 mb-1">Key Name</label>
            <input v-model.trim="newKey.name" type="text" placeholder="e.g. Antigravity Desktop" class="box-input h-8 !text-xs" />
          </div>
          <div>
            <label class="block text-[11px] font-medium text-slate-500 mb-1">Expiry (days, optional)</label>
            <input v-model.number="newKey.expires_days" type="number" min="1" max="3650" placeholder="Never expires" class="box-input h-8 !text-xs font-mono tabular-nums" />
          </div>
          <button type="button" @click="createKey" :disabled="creating || !newKey.name"
            class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40 transition-colors">
            {{ creating ? 'Creating...' : 'Generate Key' }}
          </button>
        </div>

        <!-- Keys List -->
        <div v-if="keys.length === 0" class="py-6 text-center text-xs text-slate-400 italic border border-dashed border-slate-200 dark:border-slate-700 rounded-lg">
          No API keys created yet. Click <strong class="not-italic">Create Key</strong> to connect an MCP client.
        </div>
        <div v-else class="overflow-x-auto border border-slate-200/80 dark:border-slate-700/70 rounded-lg">
          <table class="w-full text-xs">
            <thead class="bg-slate-50 dark:bg-slate-900/40 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th class="px-3 py-2 text-left">Name</th>
                <th class="px-3 py-2 text-left">Prefix</th>
                <th class="px-3 py-2 text-left">Scope</th>
                <th class="px-3 py-2 text-left">Last Used</th>
                <th class="px-3 py-2 text-left">Status</th>
                <th class="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 dark:divide-slate-700/60">
              <tr v-for="k in keys" :key="k.id" class="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                <td class="px-3 py-2 font-medium text-slate-900 dark:text-white">{{ k.name }}</td>
                <td class="px-3 py-2 font-mono text-[11px] text-slate-500">{{ k.prefix }}…</td>
                <td class="px-3 py-2">
                  <span class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[10px] font-semibold uppercase text-slate-600 dark:text-slate-200">
                    {{ (k.scopes || ['read']).join(', ') }}
                  </span>
                </td>
                <td class="px-3 py-2 text-[11px] text-slate-500 tabular-nums">{{ k.last_used_at ? formatDate(k.last_used_at) : 'Never' }}</td>
                <td class="px-3 py-2">
                  <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
                    :class="k.is_active ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/10 text-red-600 dark:text-red-400'">
                    {{ k.is_active ? 'Active' : 'Revoked' }}
                  </span>
                </td>
                <td class="px-3 py-2 text-right space-x-2">
                  <button v-if="k.is_active" type="button" @click="revokeKey(k.id)" class="text-[11px] font-medium text-amber-600 dark:text-amber-400 hover:underline">
                    Revoke
                  </button>
                  <button type="button" @click="deleteKey(k.id)" class="text-[11px] font-medium text-red-500 hover:underline">
                    Delete
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Client Config Snippet -->
    <div class="card-base !p-5 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Client Configuration</h3>
          <p class="text-xs text-slate-500 dark:text-slate-400">Paste into your MCP client config and replace <code class="font-mono">YOUR_API_KEY</code></p>
        </div>
        <div class="flex items-center gap-2">
          <div class="seg-tabs">
            <button v-for="c in clientTabs" :key="c.id" type="button" @click="activeClient = c.id"
              class="seg-tab !px-2 !py-0.5 !text-[11px]"
              :class="{ 'seg-tab-active': activeClient === c.id }">
              {{ c.label }}
            </button>
          </div>
          <button type="button" @click="copyText(clientSnippet, 'Config copied')"
            class="h-7 px-2.5 rounded-md text-[11px] font-medium border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 inline-flex items-center gap-1.5">
            <Copy class="w-3 h-3" />
            Copy
          </button>
        </div>
      </div>
      <pre class="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200/80 dark:border-slate-800 text-[11px] font-mono text-slate-700 dark:text-slate-200 overflow-x-auto leading-relaxed">{{ clientSnippet }}</pre>
    </div>

    <!-- Exposed Read-Only Tools -->
    <div class="card-base !p-5 space-y-3">
      <div>
        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Exposed Read-Only Tools ({{ tools.length }})</h3>
        <p class="text-xs text-slate-500 dark:text-slate-400">All tools strictly reuse existing IPLoom services with bounded queries</p>
      </div>
      <div class="flex flex-wrap gap-1.5">
        <span v-for="t in tools" :key="t"
          class="px-2 py-1 rounded-md bg-slate-100 dark:bg-slate-800 border border-slate-200/70 dark:border-slate-700 text-[11px] font-mono text-slate-700 dark:text-slate-200">
          {{ t }}
        </span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import ToggleSwitch from 'primevue/toggleswitch'
import { Plug, Plus, Copy } from 'lucide-vue-next'
import api from '@/utils/api'
import { formatDate } from '@/utils/date'
import { copyToClipboard } from '@/utils/clipboard'
import { useNotifications } from '@/composables/useNotifications'

const { notifySuccess, notifyError } = useNotifications()

const enabled = ref(true)
const tools = ref([])
const keys = ref([])
const showCreateForm = ref(false)
const creating = ref(false)
const createdKey = ref(null)
const newKey = reactive({ name: '', expires_days: null })
const activeClient = ref('antigravity')
const clientTabs = [
  { id: 'antigravity', label: 'Antigravity' },
  { id: 'cursor', label: 'Cursor' },
  { id: 'curl', label: 'cURL' },
]

const mcpUrl = computed(() => `${window.location.origin}/mcp`)

const clientSnippet = computed(() => {
  const token = createdKey.value?.key || 'YOUR_API_KEY'
  if (activeClient.value === 'curl') {
    return `curl -X POST "${mcpUrl.value}" \\
  -H "Authorization: Bearer ${token}" \\
  -H "Content-Type: application/json" \\
  -H "Accept: application/json" \\
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`
  }
  return JSON.stringify({
    mcpServers: {
      iploom: {
        url: mcpUrl.value,
        headers: {
          Authorization: `Bearer ${token}`,
        },
      },
    },
  }, null, 2)
})

const copyText = async (text, msg) => {
  try {
    await copyToClipboard(text)
    notifySuccess(msg)
  } catch {
    notifyError('Copy failed')
  }
}

const loadAll = async () => {
  try {
    const [stRes, keysRes] = await Promise.all([
      api.get('/api-keys/mcp/status'),
      api.get('/api-keys/keys'),
    ])
    if (stRes.data) {
      enabled.value = Boolean(stRes.data.enabled)
      tools.value = stRes.data.tools || []
    }
    keys.value = Array.isArray(keysRes.data) ? keysRes.data : []
  } catch (e) {
    notifyError('Failed to load MCP settings')
  }
}

const toggleMcp = async (val) => {
  try {
    await api.put('/api-keys/mcp/config', { enabled: val })
    notifySuccess(val ? 'MCP server enabled' : 'MCP server disabled')
  } catch {
    enabled.value = !val
    notifyError('Failed to update MCP status')
  }
}

const createKey = async () => {
  creating.value = true
  try {
    const payload = { name: newKey.name }
    if (newKey.expires_days) payload.expires_days = newKey.expires_days
    const res = await api.post('/api-keys/keys', payload)
    createdKey.value = res.data
    newKey.name = ''
    newKey.expires_days = null
    showCreateForm.value = false
    await loadAll()
    notifySuccess('API key created')
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to create API key')
  } finally {
    creating.value = false
  }
}

const revokeKey = async (id) => {
  try {
    await api.post(`/api-keys/keys/${id}/revoke`)
    await loadAll()
    notifySuccess('API key revoked')
  } catch {
    notifyError('Failed to revoke API key')
  }
}

const deleteKey = async (id) => {
  try {
    await api.delete(`/api-keys/keys/${id}`)
    await loadAll()
    notifySuccess('API key deleted')
  } catch {
    notifyError('Failed to delete API key')
  }
}

onMounted(loadAll)
</script>
