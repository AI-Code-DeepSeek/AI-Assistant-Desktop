'use client'

import { useEffect, useState } from 'react'
import type { BackgroundSetting } from '@/types'

/**
 * 页面背景：
 * - 未设置自定义背景时：纯色底 + 细网格 + 低饱和平涂色块与线框（液态玻璃的折射、色散来源）；
 * - 设置图片/视频背景后：全屏 cover 显示用户媒体，叠加克制的纯色暗幕保证可读性。
 * 这些普通 DOM 内容由 liquid-glass 组件采样折射；媒体文件不会进入 localStorage 或 base64。
 */
export function Backdrop({ background }: { background?: BackgroundSetting }) {
  const kind = background?.kind
  const file = background?.file
  const version = background?.version ?? 0
  const isMedia = (kind === 'image' || kind === 'video') && !!file
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setFailed(false)
  }, [kind, file, version])

  const src = isMedia && !failed ? `/api/background/media?v=${version}` : ''

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#07090c]">
      {src && kind === 'image' && (
        <img
          key={src}
          src={src}
          alt=""
          draggable={false}
          onError={() => setFailed(true)}
          className="nova-bg-media absolute inset-0 h-full w-full object-cover select-none"
        />
      )}
      {src && kind === 'video' && (
        <video
          key={src}
          src={src}
          autoPlay
          muted
          loop
          playsInline
          preload="auto"
          disablePictureInPicture
          onError={() => setFailed(true)}
          className="nova-bg-media absolute inset-0 h-full w-full object-cover"
        />
      )}

      {src ? (
        <div className="absolute inset-0 bg-[#07090c]/38" />
      ) : (
        <>
          <svg className="absolute inset-0 h-full w-full" aria-hidden="true">
            <defs>
              <pattern id="nova-grid-fine" width="64" height="64" patternUnits="userSpaceOnUse">
                <path d="M 64 0 L 0 0 0 64" fill="none" stroke="rgba(205, 225, 245, 0.038)" strokeWidth="1" />
              </pattern>
              <pattern id="nova-grid-major" width="256" height="256" patternUnits="userSpaceOnUse">
                <path d="M 256 0 L 0 0 0 256" fill="none" stroke="rgba(205, 225, 245, 0.065)" strokeWidth="1" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#nova-grid-fine)" />
            <rect width="100%" height="100%" fill="url(#nova-grid-major)" />
          </svg>

          {/* 大色块：青、靛、梅紫、赭 */}
          <span className="nova-bd nova-bd-teal" style={{ left: '-13%', top: '-28%', width: 640, height: 640 }} />
          <span className="nova-bd nova-bd-indigo" style={{ left: '17%', top: '55%', width: 560, height: 320 }} />
          <span className="nova-bd nova-bd-plum" style={{ right: '-12%', top: '2%', width: 540, height: 540 }} />
          <span className="nova-bd nova-bd-ochre" style={{ right: '12%', bottom: '-18%', width: 500, height: 280 }} />

          {/* 小块与游移的圆点：低速穿过控件下方，让折射与色散随之变化 */}
          <span className="nova-bd nova-bd-steel" style={{ left: '46%', top: '8%', width: 120, height: 120 }} />
          <span className="nova-bd nova-bd-green" style={{ left: '62.5%', top: '46%', width: 78, height: 78 }} />
          <span className="nova-bd nova-bd-slate" style={{ left: '8.5%', bottom: '15%', width: 96, height: 96 }} />
          <span className="nova-bd nova-bd-rose" style={{ left: '30%', top: '33%', width: 54, height: 54 }} />
          <span className="nova-bd nova-bd-cyan" style={{ left: '52%', bottom: '18%', width: 40, height: 40 }} />

          {/* 细线圆框与圆角框 */}
          <span className="nova-bd nova-bd-ring1" style={{ left: '37%', top: '-12%', width: 480, height: 480 }} />
          <span className="nova-bd nova-bd-ring2" style={{ right: '8%', top: '23%', width: 164, height: 164 }} />
        </>
      )}
    </div>
  )
}