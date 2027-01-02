'use client'

/**
 * 玻璃质感（0–100）只负责把设置里的档位映射为“外表模式”：
 *
 * - 0–25：毛玻璃模式。styles.css 只在 html[data-glass-mode="frosted"] 下把宿主画成
 *   完全透明的形状 + 15px 背景模糊，满足毛玻璃端的既定外观。
 * - 26–100：液态玻璃。所有玻璃组件始终以官方 Liquid Glass UI 的
 *   <GlassSurfaceProvider surface="liquid"> 运行，使用插件原版组件、原版光学常数和默认交互，
 *   不再注入任何自定义 tint / blur / optics / 运动参数。
 *
 * 组件表面始终是 liquid，档位只切换毛玻璃外观覆盖，因此拖动滑块时不会在运行中
 * 切换插件 surface，也就不会破坏玻璃引擎状态。
 */

export type GlassFeel = {
  value: number
  surface: 'frosted' | 'liquid'
}

export function clampTouch(value: number | undefined | null): number {
  const n = Number(value)
  if (!Number.isFinite(n)) return 60
  return Math.min(100, Math.max(0, Math.round(n)))
}

export function glassFeelName(value: number | undefined | null): string {
  return clampTouch(value) <= 25 ? '毛玻璃' : '液态玻璃'
}

const FROSTED_END = 25

export function buildGlassFeel(rawValue: number | undefined | null): GlassFeel {
  const value = clampTouch(rawValue)
  return {
    value,
    surface: value <= FROSTED_END ? 'frosted' : 'liquid',
  }
}
