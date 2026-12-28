export type ApiOptions = {
  method?: string
  body?: unknown
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function api<T = any>(path: string, opts: ApiOptions = {}): Promise<T> {
  const init: RequestInit = { method: opts.method || 'GET', headers: {} }
  if (opts.body !== undefined) {
    ;(init.headers as Record<string, string>)['Content-Type'] = 'application/json'
    init.body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new Error('无法连接 AI Assistant 本地服务（可能已退出）')
  }
  const ct = res.headers.get('content-type') || ''
  let data: any = null
  if (ct.includes('json')) {
    try {
      data = await res.json()
    } catch {
      data = null
    }
  } else {
    data = await res.text()
  }
  if (!res.ok) throw new ApiError((data && data.error) || `请求失败（HTTP ${res.status}）`, res.status)
  return data as T
}

export function fmtTime(ts?: number): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function timeAgo(ts?: number): string {
  if (!ts) return ''
  const now = Date.now() / 1000
  const diff = Math.max(0, now - ts)
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  const d = new Date(ts * 1000)
  const today = new Date()
  if (d.toDateString() === today.toDateString()) return fmtTime(ts)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

export function readFileAsDataURL(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result || ''))
    r.onerror = () => reject(new Error('读取文件失败'))
    r.readAsDataURL(file)
  })
}

/** 流式上传自定义背景（大视频不进内存、不受 JSON 32MB 限制）；进度回调 0–100。 */
export function uploadBackground(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<{ ok: boolean; background: any; settings: any }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/background')
    xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream')
    xhr.setRequestHeader('X-File-Name', encodeURIComponent(file.name))
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && e.total > 0) onProgress?.(Math.min(99, Math.round((e.loaded / e.total) * 100)))
    }
    xhr.onload = () => {
      let data: any = null
      try {
        data = JSON.parse(xhr.responseText || '{}')
      } catch {
        data = null
      }
      if (xhr.status >= 200 && xhr.status < 300 && data?.ok) {
        onProgress?.(100)
        resolve(data)
      } else {
        reject(new Error(data?.error || `上传失败（HTTP ${xhr.status}）`))
      }
    }
    xhr.onerror = () => reject(new Error('上传失败：无法连接 AI Assistant 本地服务'))
    xhr.onabort = () => reject(new Error('上传已取消'))
    xhr.send(file)
  })
}