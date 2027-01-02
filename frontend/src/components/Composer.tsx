'use client'

import { useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { ArrowUp01Icon, Attachment01Icon, SquareStopIcon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'
import { ACCENT_TINT } from '@/lib/data'
import type { Attachment } from '@/types'

const WARM_PLACEHOLDERS = [
  '工作累了吧，我来帮你干。',
  '今天也辛苦了，先歇一会儿吧。',
  '别急，慢慢说，剩下的交给我。',
  '有我在呢，想做什么尽管说。',
  '喝口水，喘口气，事情我来处理。',
  '不用一个人扛，有事就告诉我。',
  '已经做得很好了，接下来交给我。',
  '慢慢来，我会一直在这里陪着你。',
  '新的一天，愿你轻松一点、顺利一点。',
  '不管多麻烦，我们一点点搞定。',
  '先别忙了，交给我来试试看。',
  '你一开口，我就开始动手。',
]

function pickWarmPlaceholder(): string {
  let last = -1
  try {
    last = Number(localStorage.getItem('nova.warm_placeholder_last') ?? -1)
  } catch {
    /* localStorage 不可用时直接随机 */
  }
  const total = WARM_PLACEHOLDERS.length
  let idx = Math.floor(Math.random() * total)
  if (idx === last) idx = (idx + 1 + Math.floor(Math.random() * (total - 1))) % total
  try {
    localStorage.setItem('nova.warm_placeholder_last', String(idx))
  } catch {
    /* 忽略存储失败 */
  }
  return WARM_PLACEHOLDERS[idx]
}

type Props = {
  text: string
  onTextChange: (text: string) => void
  attachments: Attachment[]
  onAddFiles: (files: FileList | File[]) => void | Promise<void>
  onRemoveAttachment: (index: number) => void
  onSend: () => void | Promise<void>
  onStop: () => void | Promise<void>
  running: boolean
  busy: boolean
  textareaRef: RefObject<HTMLTextAreaElement | null>
}

export function Composer({
  text,
  onTextChange,
  attachments,
  onAddFiles,
  onRemoveAttachment,
  onSend,
  onStop,
  running,
  busy,
  textareaRef,
}: Props) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [warmPlaceholder] = useState(pickWarmPlaceholder)

  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`
  }, [text, textareaRef])

  const canSend = text.trim().length > 0 || attachments.length > 0

  return (
    <div className="nova-composer-safe px-3 pb-3 pt-1 sm:px-6 sm:pb-4">
      <div className="nova-composer rounded-[24px] border p-3" data-running={running ? 'true' : 'false'}>
        <div className="nova-composer-progress" data-running={running ? 'true' : 'false'} aria-hidden="true" />
        {attachments.length > 0 && (
          <div className="mb-2.5 flex flex-wrap gap-2">
            {attachments.map((a, i) => (
              <div
                key={`${a.name}-${i}`}
                style={{ animationDelay: `${Math.min(i, 6) * 28}ms` }}
                className="nova-attach-chip inline-flex max-w-[240px] items-center gap-2 rounded-xl border border-white/10 bg-[#0b1119]/70 py-1 pr-1.5 pl-1 text-[12.5px] text-[#cbd6e3]"
              >
                {a.kind === 'image' && a.preview ? (
                  <img src={a.preview} alt="" className="size-7 shrink-0 rounded-lg object-cover" />
                ) : (
                  <span className="flex size-7 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/5 font-mono text-[10px] text-[#9fb0c4]">
                    TXT
                  </span>
                )}
                <span className="min-w-0 truncate">{a.name}</span>
                <button
                  type="button"
                  aria-label={`移除附件 ${a.name}`}
                  onClick={() => onRemoveAttachment(i)}
                  className="flex size-5 shrink-0 cursor-pointer items-center justify-center rounded-md text-[14px] leading-none text-[#8c9aad] hover:bg-white/10 hover:text-white"
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-end gap-2">
          <GlassButton
            size="md"
            className="w-10 !px-0"
            icon={<HugeiconsIcon icon={Attachment01Icon} />}
            aria-label="添加附件"
            onClick={() => fileRef.current?.click()}
          />
          <input
            ref={fileRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => {
              const files = e.target.files
              if (files && files.length) {
                void onAddFiles(files)
              }
              e.target.value = ''
            }}
          />
          <textarea
            ref={textareaRef}
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                if (!running) void onSend()
              }
            }}
            rows={1}
            aria-label="消息输入框"
            placeholder={warmPlaceholder}
            className="nova-scroll max-h-[168px] min-h-10 flex-1 resize-none bg-transparent px-1.5 py-2 text-[15px] leading-6 text-[#eef2f7] outline-none placeholder:text-[#758396]"
          />
          {running ? (
            <GlassButton
              size="md"
              className="nova-send-busy w-10 !px-0"
              icon={<HugeiconsIcon icon={SquareStopIcon} />}
              aria-label="停止生成"
              onClick={() => void onStop()}
            />
          ) : (
            <GlassButton
              size="md"
              material="tinted"
              className={`w-10 !px-0 ${ACCENT_TINT} ${busy ? 'nova-send-busy' : ''}`}
              icon={<HugeiconsIcon icon={ArrowUp01Icon} />}
              aria-label="发送消息"
              disabled={busy || !canSend}
              onClick={() => void onSend()}
            />
          )}
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center justify-center gap-2 px-1 text-[11.5px] text-[#7f8da0]">
        <span>下面是你接入的 AI 模型生成的回答，它也可能犯错；关键事实、数字或重要决定，建议再核对一下原始来源。</span>
      </div>
    </div>
  )
}