'use client'

import { useEffect } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { Cancel01Icon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'

export function Lightbox({ src, onClose }: { src: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="图片预览"
      onClick={onClose}
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4 sm:p-8"
    >
      <GlassButton
        size="lg"
        material="tinted"
        className="absolute top-5 right-5 z-10 w-12 !px-0 bg-[#1b2635] text-white"
        icon={<HugeiconsIcon icon={Cancel01Icon} />}
        aria-label="关闭预览"
        onClick={(e) => {
          e.stopPropagation()
          onClose()
        }}
      />
      <img
        src={src}
        alt="图片预览"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] max-w-[94vw] rounded-2xl border border-white/15 object-contain"
      />
    </div>
  )
}