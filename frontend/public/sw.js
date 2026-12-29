/* Owl-cad Service Worker
 * 只缓存应用外壳（index.html + 带哈希的静态资源 + 图标/manifest），让应用可离线启动。
 * 安全约束：任何 /api/ 请求一律直连网络，绝不读写缓存。 */
const PREFIX = 'cadforge-'
const META = PREFIX + 'meta'
const BUILD_KEY = '/__cadforge_build__'
const SHELL = '/index.html'
const CORE = [
  SHELL,
  '/manifest.webmanifest',
  '/icons/favicon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-192.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png',
]

// 当前生效的缓存名存在 meta 缓存里（SW 重启后仍能取到）
async function currentCacheName() {
  const meta = await caches.open(META)
  const r = await meta.match(BUILD_KEY)
  const id = r ? (await r.text()).trim() : ''
  return id ? PREFIX + id : null
}

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    // 绕过 HTTP 缓存拿最新的 index.html，从主包文件名提取本次构建 id
    const res = await fetch(SHELL, { cache: 'reload' })
    if (!res.ok) throw new Error('shell fetch failed: ' + res.status)
    const html = await res.text()
    const assetRe = /\/assets\/[A-Za-z0-9_.-]+\.(?:js|css)/g
    const assets = Array.from(new Set(html.match(assetRe) || []))
    const entry = assets.find((a) => /\/index-[^/]+\.js$/.test(a))
    const m = entry && entry.match(/-([A-Za-z0-9_-]{6,})\.js$/)
    const id = (m && m[1]) || Date.now().toString(36)

    // 入口包里带有 Vite 的懒加载依赖表（路由分包），一并预缓存，离线时也能切换页面
    if (entry) {
      try {
        const js = await (await fetch(entry, { cache: 'reload' })).text()
        const depRe = /assets\/[A-Za-z0-9_.-]+\.(?:js|css)/g
        let d
        while ((d = depRe.exec(js))) {
          const u = '/' + d[0]
          if (!assets.includes(u)) assets.push(u)
        }
      } catch (e) { /* 拿不到分包列表时仍可安装，分包会在首次访问时按需缓存 */ }
    }

    const cache = await caches.open(PREFIX + id)
    await cache.put(SHELL, new Response(html, {
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-cache' },
    }))
    const urls = assets.concat(CORE.filter((u) => u !== SHELL))
    await Promise.all(urls.map(async (u) => {
      try {
        const r = await fetch(u, { cache: 'reload' })
        if (r.ok) await cache.put(u, r)
      } catch (e) { /* 单个资源失败不阻塞安装 */ }
    }))

    const meta = await caches.open(META)
    await meta.put(BUILD_KEY, new Response(id))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = await currentCacheName()
    const names = await caches.keys()
    await Promise.all(names.map((n) => {
      if (n.startsWith(PREFIX) && n !== META && n !== keep) return caches.delete(n)
    }))
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  // 接口与敏感配置：完全不拦截，直连网络
  if (url.pathname.startsWith('/api/') || url.pathname === '/config.json') return

  // 页面导航：网络优先，失败回退到缓存的 index.html（离线也能打开外壳）
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      try {
        const res = await fetch(req)
        if (res && res.ok) {
          const cacheName = await currentCacheName()
          if (cacheName) {
            const copy = res.clone()
            const cache = await caches.open(cacheName)
            await cache.put(SHELL, copy)
          }
        }
        return res
      } catch (e) {
        const cacheName = await currentCacheName()
        if (cacheName) {
          const cache = await caches.open(cacheName)
          const cached = await cache.match(SHELL)
          if (cached) return cached
        }
        return new Response('离线中，暂时无法连接 Owl-cad 服务器。', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' },
        })
      }
    })())
    return
  }

  // 静态资源（带哈希的 assets、图标、manifest）：缓存优先
  const p = url.pathname
  const isStatic = p.startsWith('/assets/') || p.startsWith('/icons/') || p === '/manifest.webmanifest' || p === '/favicon.ico'
  if (!isStatic) return
  event.respondWith((async () => {
    const cacheName = await currentCacheName()
    const cache = cacheName ? await caches.open(cacheName) : null
    if (cache) {
      const hit = await cache.match(req, { ignoreSearch: true })
      if (hit) return hit
    }
    try {
      const res = await fetch(req)
      if (res && res.ok && cache && res.type === 'basic') {
        await cache.put(req, res.clone())
      }
      return res
    } catch (e) {
      return new Response('', { status: 504, statusText: 'Offline' })
    }
  })())
})
