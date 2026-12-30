'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { Cancel01Icon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'

export function Lightbox({ src, onClose }: { src: string; onClose: () => void }) {
  const [closing, setClosing] = useState(false)
  const timerRef = useRef<number | null>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  const requestClose = useCallback(() => {
    if (timerRef.current !== null) return
    setClosing(true)
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null
      onCloseRef.current()
    }, 190)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') requestClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }
  }, [requestClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="图片预览"
      data-closing={closing ? 'true' : 'false'}
      onClick={requestClose}
      className="nova-lightbox fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4 sm:p-8"
    >
      <GlassButton
        size="lg"
        material="tinted"
        className="absolute top-5 right-5 z-10 w-12 !px-0 bg-[#1b2635] text-white"
        icon={<HugeiconsIcon icon={Cancel01Icon} />}
        aria-label="关闭预览"
        onClick={(e) => {
          e.stopPropagation()
          requestClose()
        }}
      />
      <img
        src={src}
        alt="图片预览"
        onClick={(e) => e.stopPropagation()}
        className="nova-lightbox-img max-h-[90vh] max-w-[94vw] rounded-2xl border border-white/15 object-contain"
      />
    </div>
  )
}
