// Per-device persistence for SSH SFTP remote paths (localStorage) and local folder handles (IndexedDB).

const REMOTE_KEY = 'sshLastRemoteDirs'
const DB_NAME = 'iploom-ssh-folders'
const STORE_NAME = 'localHandles'

export function getSavedRemoteDir(hostKey) {
  if (!hostKey) return ''
  try {
    const map = JSON.parse(localStorage.getItem(REMOTE_KEY) || '{}')
    return typeof map[hostKey] === 'string' ? map[hostKey] : ''
  } catch {
    return ''
  }
}

export function setSavedRemoteDir(hostKey, path) {
  if (!hostKey || !path) return
  try {
    const map = JSON.parse(localStorage.getItem(REMOTE_KEY) || '{}')
    map[hostKey] = path
    localStorage.setItem(REMOTE_KEY, JSON.stringify(map))
  } catch {
    /* ignore storage quota errors */
  }
}

function openDb() {
  if (typeof indexedDB === 'undefined') return Promise.resolve(null)
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB_NAME, 1)
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(STORE_NAME)) {
          req.result.createObjectStore(STORE_NAME)
        }
      }
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => resolve(null)
    } catch {
      resolve(null)
    }
  })
}

export async function saveLocalFolderState(hostKey, rootHandle, subpath = []) {
  if (!hostKey || !rootHandle) return
  const db = await openDb()
  if (!db) return
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      tx.objectStore(STORE_NAME).put({ handle: rootHandle, subpath, name: rootHandle.name }, hostKey)
      tx.oncomplete = () => { db.close(); resolve() }
      tx.onerror = () => { db.close(); resolve() }
    } catch {
      db.close()
      resolve()
    }
  })
}

export async function loadLocalFolderState(hostKey) {
  if (!hostKey) return null
  const db = await openDb()
  if (!db) return null
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, 'readonly')
      const req = tx.objectStore(STORE_NAME).get(hostKey)
      req.onsuccess = () => { db.close(); resolve(req.result || null) }
      req.onerror = () => { db.close(); resolve(null) }
    } catch {
      db.close()
      resolve(null)
    }
  })
}
