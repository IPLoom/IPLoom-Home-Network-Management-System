<template>
  <div class="card-base !p-0">
    <div class="px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-700/80 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Nightly Off-Site Backup</h2>
        <p class="text-xs text-slate-500 dark:text-slate-400">Ship a checkpointed DuckDB snapshot nightly after compaction (Google Drive, SFTP, or WebDAV)</p>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <button type="button" @click="runNow" :disabled="running"
          class="h-8 px-3 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40">
          {{ running ? 'Uploading…' : 'Back Up Now' }}
        </button>
        <button type="button" @click="save" :disabled="saving"
          class="h-8 px-3 rounded-lg text-xs font-semibold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-40">
          {{ saving ? 'Saving…' : 'Save' }}
        </button>
      </div>
    </div>

    <div class="p-5 space-y-4">
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
        <label class="flex items-center gap-2 h-9 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 cursor-pointer text-xs font-medium text-slate-700 dark:text-slate-200">
          <input type="checkbox" v-model="cfg.enabled" class="rounded" />
          <span>Enable Nightly Upload</span>
        </label>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Provider</label>
          <select v-model="cfg.provider" class="box-input h-9 !text-xs">
            <option value="gdrive">Google Drive (OAuth2)</option>
            <option value="sftp">SFTP (NAS / Server)</option>
            <option value="webdav">WebDAV (Nextcloud / OwnCloud)</option>
          </select>
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Keep Last (Snapshots)</label>
          <input v-model.number="cfg.keep_last" type="number" min="1" max="90" class="box-input h-9 !text-xs tabular-nums" />
        </div>
      </div>

      <div v-if="cfg.provider === 'gdrive'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">OAuth Client ID</label>
          <input v-model="cfg.gdrive_client_id" type="text" placeholder="12345.apps.googleusercontent.com" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">OAuth Client Secret</label>
          <input v-model="cfg.gdrive_client_secret" type="password" placeholder="GOCSPX-..." class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">OAuth Refresh Token (drive.file scope)</label>
          <input v-model="cfg.gdrive_refresh_token" type="password" placeholder="1//0..." class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Target Folder ID (optional)</label>
          <input v-model="cfg.gdrive_folder_id" type="text" placeholder="Drive folder ID" class="box-input h-9 !text-xs font-mono" />
        </div>
      </div>

      <div v-else-if="cfg.provider === 'sftp'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">SFTP Host</label>
          <input v-model="cfg.sftp_host" type="text" placeholder="192.168.1.10" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Port</label>
          <input v-model.number="cfg.sftp_port" type="number" min="1" max="65535" class="box-input h-9 !text-xs font-mono tabular-nums" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username</label>
          <input v-model="cfg.sftp_username" type="text" placeholder="backup" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password</label>
          <input v-model="cfg.sftp_password" type="password" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div class="sm:col-span-2">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Remote Directory</label>
          <input v-model="cfg.sftp_remote_dir" type="text" placeholder="/backups/iploom" class="box-input h-9 !text-xs font-mono" />
        </div>
      </div>

      <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="sm:col-span-3">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">WebDAV Folder URL</label>
          <input v-model="cfg.webdav_url" type="url" placeholder="https://nas.local/remote.php/dav/files/user/iploom" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Username</label>
          <input v-model="cfg.webdav_username" type="text" class="box-input h-9 !text-xs font-mono" />
        </div>
        <div class="sm:col-span-2">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Password / App Password</label>
          <input v-model="cfg.webdav_password" type="password" class="box-input h-9 !text-xs font-mono" />
        </div>
      </div>

      <p v-if="cfg.last_backup_at" class="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
        Last backup: {{ cfg.last_backup_at }} ({{ cfg.last_status || 'ok' }})
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import api from '@/utils/api'
import { useNotifications } from '@/composables/useNotifications'

const { notifySuccess, notifyError } = useNotifications()
const saving = ref(false)
const running = ref(false)
const cfg = reactive({
  enabled: false,
  provider: 'gdrive',
  keep_last: 7,
  gdrive_client_id: '',
  gdrive_client_secret: '',
  gdrive_refresh_token: '',
  gdrive_folder_id: '',
  sftp_host: '',
  sftp_port: 22,
  sftp_username: '',
  sftp_password: '',
  sftp_remote_dir: '/backups/iploom',
  webdav_url: '',
  webdav_username: '',
  webdav_password: '',
  last_backup_at: null,
  last_status: null,
})

const load = async () => {
  try {
    const res = await api.get('/system/offsite-backup')
    if (res.data) Object.assign(cfg, res.data)
  } catch { /* ignore */ }
}

const save = async () => {
  saving.value = true
  try {
    const res = await api.put('/system/offsite-backup', { ...cfg })
    if (res.data) Object.assign(cfg, res.data)
    notifySuccess('Off-site backup settings saved')
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Failed to save off-site backup settings')
  } finally {
    saving.value = false
  }
}

const runNow = async () => {
  running.value = true
  try {
    const res = await api.post('/system/offsite-backup/run')
    notifySuccess(`Backup uploaded: ${res.data?.filename || 'ok'}`)
    await load()
  } catch (e) {
    notifyError(e.response?.data?.detail || 'Off-site backup failed')
  } finally {
    running.value = false
  }
}

onMounted(load)
</script>
