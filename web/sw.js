/* AI Assistant PWA Service Worker：安装性支持 + 网络优先（不缓存 API 与动态数据） */
const CACHE = 'ai-assistant-shell-v2'

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting())
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  let url
  try {
    url = new URL(req.url)
  } catch {
    return
  }
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/')) return
  event.respondWith(
    fetch(req).catch(async () => {
      const cached = await caches.match(req)
      if (cached) return cached
      return new Response('', { status: 503, statusText: 'Offline' })
    }),
  )
})
