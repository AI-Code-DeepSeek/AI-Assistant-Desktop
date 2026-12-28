'use client'

import { createContext, useContext, useMemo, type ReactNode } from 'react'
import type { GlassOptics } from '@/components/liquid-glass/glass-layer'

/**
 * Liquid Glass 触感（0–100）。
 *
 * 只使用 liquid-glass skill 文档化的 props（optics / tint / blur / Switch / Checkbox / RangeSlider 的参数）
 * 来调节手感，不修改 components/liquid-glass 下的任何组件文件。
 * 60 为默认值，此时各项参数等于上游组件的默认值；数值越大，玻璃越清透、
 * 边缘折射与色散越强、高光与按压回弹越明显，越接近原生 Apple Liquid Glass。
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

/** 以 60 为基准锚点做分段线性插值：0→low，60→base（上游默认），100→high */
function anchor(value: number, low: number, base: number, high: number): number {
  const s = clampTouch(value) / 100
  if (s <= 0.6) return low + (base - low) * (s / 0.6)
  return base + (high - base) * ((s - 0.6) / 0.4)
}

export function buildGlassFeel(rawValue: number | undefined | null): GlassFeel {
  const value = clampTouch(rawValue)
  const optics: GlassOptics = {
    refraction: anchor(value, 0.65, 1, 1.55),
    dispersion: anchor(value, 0.05, 0.12, 0.26),
    clearBlur: anchor(value, 0.55, 0.35, 0.18),
    clearBlurEdge: anchor(value, 3.0, 2.2, 1.35),
    bendDepth: anchor(value, 0.85, 1, 1.25),
    bendCurve: anchor(value, 1.3, 1.6, 2.2),
    rim: anchor(value, 0.7, 1, 1.4),
    rimWidth: anchor(value, 0.9, 1, 1.18),
    fresnel: anchor(value, 0.7, 1, 1.35),
    inner: anchor(value, 0.8, 1, 1.15),
    reflection: anchor(value, 0.65, 1, 1.5),
    caustic: anchor(value, 0.6, 1, 1.55),
    mirror: anchor(value, 0.55, 1, 1.55),
    light: anchor(value, 0.88, 1, 1.22),
  }
  const paneOptics: GlassOptics = {
    refraction: anchor(value, 0.65, 1, 1.55),
    dispersion: anchor(value, 0.05, 0.12, 0.26),
    bendDepth: anchor(value, 0.55, 0.7, 0.95),
    bendCurve: anchor(value, 9, 12, 20),
    rim: anchor(value, 0.75, 1, 1.35),
    fresnel: anchor(value, 0.75, 1, 1.3),
    reflection: anchor(value, 0.7, 1, 1.45),
    caustic: anchor(value, 0.65, 1, 1.5),
    mirror: anchor(value, 0.6, 1, 1.5),
  }
  return {
    value,
    optics,
    paneOptics,
    buttonTint: anchor(value, 0.68, 0.6, 0.38),
    inputTint: anchor(value, 0.82, 0.74, 0.52),
    inputBlur: anchor(value, 5.6, 3.5, 1.5),
    dialogTint: anchor(value, 0.8, 0.7, 0.56),
    dialogBlur: anchor(value, 15, 10.25, 6.5),
    toastTint: anchor(value, 0.8, 0.7, 0.56),
    toastBlur: anchor(value, 15, 10.25, 6.5),
    switchRefraction: anchor(value, 18, 26, 38),
    switchLensScale: anchor(value, 1.38, 1.55, 1.72),
    switchKnobBounce: anchor(value, 0.18, 0.3, 0.44),
    checkboxSwell: anchor(value, 1.05, 1.18, 1.4),
    slider: {
      refraction: anchor(value, 22, 37, 52),
      dispersion: anchor(value, 0.05, 0.12, 0.22),
      rimIntensity: anchor(value, 0.38, 0.55, 0.82),
      lensScale: anchor(value, 0.82, 1, 1),
      motionStretch: anchor(value, 1.8, 3, 4.8),
      motionSmoothing: 30,
      pressBounce: anchor(value, 0.26, 0.4, 0.52),
      restFrost: anchor(value, 1, 1, 0.86),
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
