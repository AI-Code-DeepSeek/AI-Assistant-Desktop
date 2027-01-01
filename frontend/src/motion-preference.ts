// 应用内动画偏好：用户明确要求 AI Assistant 的所有界面切换都有动画。
// Windows 关闭“动画效果”时 Chromium 会把 prefers-reduced-motion 报告为 reduce，
// 液态玻璃组件会因此把所有弹簧动画瞬间归位、CSS 动画也被压缩成 0.01ms，导致设置页切页僵硬。
// 这里仅在应用运行时把 reduced-motion 查询覆写为 false，不修改 Windows 系统设置。
if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
  const nativeMatchMedia = window.matchMedia.bind(window)
  const REDUCED_MOTION = '(prefers-reduced-motion:reduce)'
  window.matchMedia = (query: string) => {
    const media = nativeMatchMedia(query)
    if (query.replace(/\s+/g, '').toLowerCase() !== REDUCED_MOTION) return media
    return new Proxy(media, {
      get(target, prop) {
        if (prop === 'matches') return false
        const value = Reflect.get(target, prop, target)
        return typeof value === 'function' ? value.bind(target) : value
      },
    })
  }
}
