function esc(s: unknown): string {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string)
}

type Block = { lang: string; code: string }

function codeHtml(b: Block): string {
  return `<pre class="code"><div class="code-head"><span>${esc(b.lang || 'text')}</span><button class="copy-btn" data-copy type="button">复制</button></div><code>${esc(b.code)}</code></pre>`
}

export function md(src: unknown): string {
  let s = String(src ?? '')
  const fenceCount = (s.match(/```/g) || []).length
  if (fenceCount % 2 === 1) s += '\n```'
  const blocks: Block[] = []
  s = s.replace(/```([\w+\-.]*)[ \t]*\n?([\s\S]*?)```/g, (_m, lang: string, code: string) => {
    const i = blocks.length
    blocks.push({ lang: (lang || '').trim(), code: code.replace(/\n$/, '') })
    return `\u0000CB${i}\u0000`
  })
  s = esc(s)
  s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>')
  s = s.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
  s = s.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>')
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')

  const lines = s.split('\n')
  let html = ''
  let listType: 'ul' | 'ol' | null = null
  const closeList = () => {
    if (listType) {
      html += `</${listType}>`
      listType = null
    }
  }
  for (const rawLine of lines) {
    const line = rawLine.replace(/\s+$/, '')
    const cb = line.match(/^\u0000CB(\d+)\u0000$/)
    if (cb) {
      closeList()
      html += codeHtml(blocks[Number(cb[1])] || { lang: '', code: '' })
      continue
    }
    if (!line.trim()) {
      closeList()
      continue
    }
    let m: RegExpMatchArray | null
    if ((m = line.match(/^(#{1,4})\s+(.*)$/))) {
      closeList()
      const lv = Math.min(m[1].length + 2, 6)
      html += `<h${lv} class="md-h">${m[2]}</h${lv}>`
      continue
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      closeList()
      html += '<hr>'
      continue
    }
    if ((m = line.match(/^\s*[-*+]\s+(.*)$/))) {
      if (listType !== 'ul') {
        closeList()
        html += '<ul>'
        listType = 'ul'
      }
      html += `<li>${m[1]}</li>`
      continue
    }
    if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
      if (listType !== 'ol') {
        closeList()
        html += '<ol>'
        listType = 'ol'
      }
      html += `<li>${m[1]}</li>`
      continue
    }
    if ((m = line.match(/^\s*&gt;\s?(.*)$/))) {
      closeList()
      html += `<blockquote>${m[1]}</blockquote>`
      continue
    }
    closeList()
    html += `<p>${line}</p>`
  }
  closeList()
  html = html.replace(/\u0000CB(\d+)\u0000/g, (_m, i: string) => codeHtml(blocks[Number(i)] || { lang: '', code: '' }))
  return html
}

function summaryFromArgs(args: Record<string, unknown>): string {
  if (args.command) return String(args.command).replace(/\s+/g, ' ').slice(0, 170)
  for (const k of ['path', 'url', 'query', 'src', 'action', 'title', 'name']) {
    if (args[k]) return String(args[k]).slice(0, 170)
  }
  return ''
}

export function summarizeArgs(name: string, rawArgs: unknown): string {
  const args = (rawArgs || {}) as Record<string, any>
  try {
    if (name === 'shell') return String(args.command || '').replace(/\s+/g, ' ').slice(0, 170)
    if (name === 'computer') {
      const a = args.action || ''
      if (a === 'screenshot') return '截取全屏'
      if (a === 'type') return `键入「${String(args.text || '').slice(0, 40)}」`
      if (a === 'key') return `快捷键 ${args.keys || ''}`
      if (a === 'click' || a === 'double_click' || a === 'right_click' || a === 'middle_click' || a === 'move') return `(${args.x ?? '?'}, ${args.y ?? '?'})`
      if (a === 'drag') return `(${args.x ?? '?'},${args.y ?? '?'}) → (${args.x2 ?? '?'},${args.y2 ?? '?'})`
      if (a === 'scroll') return `${args.amount ?? 0} 格`
      if (a === 'focus_window' || a === 'close_window' || a === 'minimize_window' || a === 'maximize_window') return `「${args.title || ''}」`
      if (a === 'launch') return String(args.path || '')
      if (a === 'clipboard_set') return `写入 ${String(args.text || '').length} 字符`
      if (a === 'clipboard_get') return '读取剪贴板文本'
      if (a === 'list_windows') return '列出可见窗口'
      if (a === 'wait') return `等待 ${args.seconds ?? 1} 秒`
      return String(a || '')
    }
    if (name === 'file_op' && args.src) {
      return `${args.action ?? ''} ${args.src}${args.dst ? ' → ' + args.dst : ''}`.slice(0, 170)
    }
    return summaryFromArgs(args)
  } catch {
    return ''
  }
}