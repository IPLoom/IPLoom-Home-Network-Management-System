/**
 * Lightweight, zero-dependency, XSS-safe syntax highlighter for common config/code files.
 * Escapes HTML first so rendered markup is always safe for v-html.
 */

const EXT_MAP = {
  json: 'json',
  yml: 'yaml', yaml: 'yaml',
  sh: 'shell', bash: 'shell', zsh: 'shell',
  py: 'python',
  js: 'js', mjs: 'js', cjs: 'js', ts: 'js', jsx: 'js', tsx: 'js', vue: 'js',
  conf: 'config', cfg: 'config', ini: 'config', env: 'config', service: 'config', toml: 'config', properties: 'config',
  sql: 'sql',
  html: 'markup', htm: 'markup', xml: 'markup', svg: 'markup',
  css: 'css', scss: 'css',
  md: 'markdown'
}

export function detectLanguage(filename = '') {
  const lower = filename.toLowerCase()
  if (lower === 'dockerfile' || lower.startsWith('dockerfile.')) return 'shell'
  if (lower.startsWith('.env') || lower.endsWith('rc')) return 'config'
  const ext = lower.includes('.') ? lower.split('.').pop() : ''
  return EXT_MAP[ext] || 'text'
}

const escapeHtml = (s) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

const KEYWORDS = {
  shell: /\b(if|then|else|elif|fi|for|while|do|done|case|esac|function|return|exit|export|local|echo|sudo|set|source)\b/g,
  python: /\b(def|class|import|from|as|return|if|elif|else|for|while|try|except|finally|with|async|await|yield|pass|break|continue|raise|lambda|in|is|not|and|or|True|False|None)\b/g,
  js: /\b(const|let|var|function|return|if|else|for|while|switch|case|break|continue|try|catch|finally|throw|new|class|extends|import|export|from|default|async|await|typeof|instanceof|true|false|null|undefined)\b/g,
  sql: /\b(SELECT|FROM|WHERE|INSERT|INTO|VALUES|UPDATE|SET|DELETE|CREATE|TABLE|DROP|ALTER|INDEX|JOIN|LEFT|RIGHT|INNER|ON|GROUP|BY|ORDER|LIMIT|AS|AND|OR|NOT|NULL|PRIMARY|KEY|UNIQUE)\b/gi,
  yaml: /\b(true|false|null|yes|no|on|off)\b/gi,
  json: /\b(true|false|null)\b/g,
  config: /\b(true|false|yes|no|on|off)\b/gi
}

// Single-pass tokenizer per line so spans never nest or corrupt each other
export function highlightCode(source, lang) {
  if (!source) return ''
  if (lang === 'text') return escapeHtml(source)

  const kw = KEYWORDS[lang]
  const commentRe = (lang === 'js' || lang === 'css') ? /\/\/.*$/ : (lang === 'sql' ? /--.*$/ : /#.*$/)

  return source.split('\n').map((rawLine) => {
    const escaped = escapeHtml(rawLine)
    // Extract trailing comment first (naive outside-quotes check)
    let codePart = escaped
    let commentPart = ''
    if (lang !== 'json' && lang !== 'markup') {
      const m = commentRe.exec(escaped)
      if (m && (escaped.slice(0, m.index).match(/"/g) || []).length % 2 === 0) {
        codePart = escaped.slice(0, m.index)
        commentPart = `<span class="tok-com">${escaped.slice(m.index)}</span>`
      }
    }

    // Tokenize strings, keys, numbers, and keywords in one regex pass
    const tokenRe = /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(^[\t ]*[A-Za-z0-9_.-]+(?=[\t ]*[:=]))|\b(\d+(?:\.\d+)?)\b/g
    let out = ''
    let last = 0
    for (const match of codePart.matchAll(tokenRe)) {
      const idx = match.index
      if (idx > last) {
        const plain = codePart.slice(last, idx)
        out += kw ? plain.replace(kw, '<span class="tok-kw">$&</span>') : plain
      }
      if (match[1]) out += `<span class="tok-str">${match[1]}</span>`
      else if (match[2]) out += `<span class="tok-key">${match[2]}</span>`
      else if (match[3]) out += `<span class="tok-num">${match[3]}</span>`
      last = idx + match[0].length
    }
    if (last < codePart.length) {
      const tail = codePart.slice(last)
      out += kw ? tail.replace(kw, '<span class="tok-kw">$&</span>') : tail
    }
    return out + commentPart
  }).join('\n')
}
