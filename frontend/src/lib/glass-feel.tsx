'use client'

import { createContext, useContext, useMemo, type ReactNode } from 'react'
import type { GlassOptics } from '@/components/liquid-glass/glass-layer'

/**
 * 玻璃质感（0–100）：0–25 = 纯毛玻璃，60 = 默认，75–100 = 液态玻璃。
 *
 * 只使用 liquid-glass skill 文档化的 props（surface / optics / tint / blur / Switch / Checkbox / RangeSlider 的参数）
 * 来调节手感，不修改 components/liquid-glass 下的任何组件文件。
 * 0–25 直接使用上游 frosted 材质，并把折射、色散、形变、高光等全部归零；
 * 25 之后才逐渐引入液态玻璃的光学效果，60 回到上游默认值。
 */

export type SliderFeel = {
  refraction: number
  dispersion: number
  rimIntensity: number
  lensScale: number
  motionStretch: number
  motionSmoothing: number
  pressBounce: number
  restFrost: number
}

export type GlassFeel = {
  value: number
  /** 毛玻璃区间用上游 frosted 材质；其余用 liquid 材质并随数值增强 */
  surface: 'frosted' | 'liquid'
  /** 输入框、搜索框等 GlassInput 的 optics */
  optics: GlassOptics
  /** 弹窗、Toast 的 optics（在组件自带 PANE 基础上叠加） */
  paneOptics: GlassOptics
  buttonTint: number
  inputTint: number
  inputBlur: number
  dialogTint: number
  dialogBlur: number
  toastTint: number
  toastBlur: number
  switchRefraction: number
  switchLensScale: number
  switchKnobBounce: number
  checkboxSwell: number
  slider: SliderFeel
}

export function clampTouch(value: number | undefined | null): number {
  const n = Number(value)
  if (!Number.isFinite(n)) return 60
  return Math.min(100, Math.max(0, Math.round(n)))
}

export function glassFeelName(value: number | undefined | null): string {
  const v = clampTouch(value)
  if (v <= 25) return '毛玻璃'
  if (v >= 75) return '液态玻璃'
  return '均衡'
}

const FROSTED_END = 25

/** 以 60 为基准锚点做分段线性插值：0–25→low（纯毛玻璃），60→base（上游默认），100→high */
function anchor(value: number, low: number, base: number, high: number): number {
  const v = clampTouch(value)
  if (v <= FROSTED_END) return low
  if (v <= 60) return low + (base - low) * ((v - FROSTED_END) / (60 - FROSTED_END))
  return base + (high - base) * ((v - 60) / 40)
}

export function buildGlassFeel(rawValue: number | undefined | null): GlassFeel {
  const value = clampTouch(rawValue)
  const frosted = value <= FROSTED_END
  const optics: GlassOptics = {
    refraction: anchor(value, 0, 1, 1.6),
    dispersion: anchor(value, 0, 0.12, 0.3),
    clearBlur: anchor(value, 2.4, 0.35, 0.16),
    clearBlurEdge: anchor(value, 4.4, 2.2, 1.25),
    bendDepth: anchor(value, 0, 1, 1.3),
    bendCurve: anchor(value, 1.6, 1.6, 2.3),
    rim: anchor(value, 0, 1, 1.45),
    rimWidth: anchor(value, 1, 1, 1.2),
    fresnel: anchor(value, 0, 1, 1.4),
    inner: anchor(value, 0, 1, 1.2),
    reflection: anchor(value, 0, 1, 1.6),
    caustic: anchor(value, 0, 1, 1.65),
    mirror: anchor(value, 0, 1, 1.65),
    light: anchor(value, 0.65, 1, 1.25),
  }
  const paneOptics: GlassOptics = {
    refraction: anchor(value, 0, 1, 1.6),
    dispersion: anchor(value, 0, 0.12, 0.3),
    bendDepth: anchor(value, 0, 0.7, 1.0),
    bendCurve: anchor(value, 8, 12, 22),
    rim: anchor(value, 0, 1, 1.4),
    fresnel: anchor(value, 0, 1, 1.35),
    reflection: anchor(value, 0, 1, 1.5),
    caustic: anchor(value, 0, 1, 1.55),
    mirror: anchor(value, 0, 1, 1.55),
  }
  return {
    value,
    surface: frosted ? 'frosted' : 'liquid',
    optics,
    paneOptics,
    buttonTint: anchor(value, 0.8, 0.6, 0.36),
    inputTint: anchor(value, 0.92, 0.74, 0.5),
    inputBlur: anchor(value, 8.5, 3.5, 1.2),
    dialogTint: anchor(value, 0.86, 0.7, 0.54),
    dialogBlur: anchor(value, 18, 10.25, 6),
    toastTint: anchor(value, 0.86, 0.7, 0.54),
    toastBlur: anchor(value, 18, 10.25, 6),
    switchRefraction: anchor(value, 0, 26, 42),
    switchLensScale: anchor(value, 1, 1.55, 1.74),
    switchKnobBounce: anchor(value, 0.05, 0.3, 0.46),
    checkboxSwell: anchor(value, 1, 1.18, 1.45),
    slider: {
      refraction: anchor(value, 0, 37, 56),
      dispersion: anchor(value, 0, 0.12, 0.26),
      rimIntensity: anchor(value, 0, 0.55, 0.86),
      lensScale: anchor(value, 0.57, 1, 1),
      motionStretch: anchor(value, 1, 3, 5.2),
      motionSmoothing: 30,
      pressBounce: anchor(value, 0.08, 0.4, 0.56),
      restFrost: anchor(value, 1, 1, 0.4),
    },
  }
}

const GlassFeelContext = createContext<GlassFeel>(buildGlassFeel(60))

export function GlassFeelProvider({ value, children }: { value?: number | null; children: ReactNode }) {
  const feel = useMemo(() => buildGlassFeel(value), [value])
  return <GlassFeelContext.Provider value={feel}>{children}</GlassFeelContext.Provider>
}

export function useGlassFeel(): GlassFeel {
  return useContext(GlassFeelContext)
}
