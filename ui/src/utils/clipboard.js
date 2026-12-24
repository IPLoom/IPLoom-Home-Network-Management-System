/**
 * Copy text to clipboard with execCommand fallback for non-HTTPS LAN URLs
 * where navigator.clipboard is unavailable.
 */
export async function copyToClipboard(text) {
  const value = String(text ?? '')
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(value)
      return
    } catch {
      // Fall through to execCommand fallback if Clipboard API is denied
    }
  }
  const prevFocus = document.activeElement
  const ta = document.createElement('textarea')
  ta.value = value
  ta.setAttribute('readonly', '')
  ta.style.position = 'fixed'
  ta.style.left = '-9999px'
  ta.style.top = '0'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  ta.setSelectionRange(0, value.length)
  const ok = document.execCommand('copy')
  document.body.removeChild(ta)
  if (prevFocus && typeof prevFocus.focus === 'function') {
    prevFocus.focus({ preventScroll: true })
  }
  if (!ok) throw new Error('Clipboard copy failed')
}
