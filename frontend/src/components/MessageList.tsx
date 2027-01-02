'use client'

import { useEffect, useRef, useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { toast } from '@/components/liquid-glass/glass-toast'
import { BrandMark } from '@/components/BrandMark'
import { ACCENT_TINT, FALLBACK_LABELS, HERO_CHIPS, STATUS_TEXT, TOOL_GLYPH } from '@/lib/data'
import { md, summarizeArgs } from '@/lib/markdown'
import { fmtTime } from '@/lib/api'
import type { ChatRecord, Draft, Message, Runtime, ToolLabel } from '@/types'

type Props = {
  chat: ChatRecord | null
  runtime: Runtime | null
  draft: Draft
  toolLabels?: Record<string, ToolLabel>
  expanded: Set<string>
  onToggleTool: (id: string) => void
  onApprove: (id: string, approve: boolean) => Promise<void>
  onZoom: (src: string) => void
  onHeroPick: (prompt: string) => void
  scrollKey: string
  scrollSignal: number
}

const STATUS_COLOR: Record<string, string> = {
  running: 'text-[#9cc8ef]',
  done: 'text-[#96c4af]',
  error: 'text-[#e3a3a3]',
  denied: 'text-[#b3a4a4]',
  waiting_approval: 'text-[#e2c58c]',
}

function NovaAvatar({ live = false }: { live?: boolean }) {
  return (
    <span
      className={`nova-avatar relative mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full border border-white/12 bg-white/5 text-[#e8eef6] ${
        live ? 'nova-avatar-live' : ''
      }`}
    >
      <BrandMark size={13} />
    </span>
  )
}

function ThinkingBlock({
  text,
  defaultOpen = false,
  live = false,
}: {
  text: string
  defaultOpen?: boolean
  live?: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className={`nova-think mb-2 ${live ? 'nova-think-live' : ''}`}>
      <button
        type="button"
        className="nova-think-btn"
        aria-expanded={open}
        aria-live={live ? 'polite' : undefined}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="nova-think-arrow" data-open={open ? 'true' : 'false'}>
          ▸
        </span>
        <span>{live ? '正在思考' : '思考过程'}</span>
        {live && (
          <span className="nova-think-bars" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
        )}
      </button>
      <div className="nova-collapse" data-open={open ? 'true' : 'false'}>
        <div className="nova-collapse-inner">
          <div className="nova-think-body">
            {text}
            {live && <span className="nova-think-caret" aria-hidden="true" />}
          </div>
        </div>
      </div>
    </div>
  )
}

function ToolCard({
  m,
  label,
  glyph,
  open,
  onToggle,
  onApprove,
  onZoom,
}: {
  m: Message
  label: string
  glyph: string
  open: boolean
  onToggle: () => void
  onApprove: (id: string, approve: boolean) => Promise<void>
  onZoom: (src: string) => void
}) {
  const st = m.status || 'done'
  const toolName = m.name || ''
  const isComputer = toolName === 'computer'
  const running = st === 'running'
  const summary = summarizeArgs(toolName, m.args) || ''
  const [busy, setBusy] = useState(false)
  const preview = toolName === 'shell' ? String((m.args || {}).command || '') : JSON.stringify(m.args || {}, null, 1)

  async function decide(approve: boolean) {
    if (!m.approval_id || busy) return
    setBusy(true)
    try {
      await onApprove(m.approval_id, approve)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      className={`nova-msg-tool nova-tool-card overflow-hidden rounded-2xl border border-white/10 bg-[#0a0f16]/55 ${
        isComputer ? 'nova-tool-computer' : ''
      } ${running ? 'nova-tool-running' : ''} nova-tool-status-${st}`}
      data-tool={toolName}
      data-status={st}
    >
      {running && (
        <span className="nova-tool-progress" aria-hidden="true">
          <i />
        </span>
      )}
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="nova-tool-head relative flex w-full cursor-pointer items-center gap-3 overflow-hidden px-3.5 py-2.5 text-left"
      >
        <span className="nova-tool-icon flex size-7 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-[12px] font-medium text-[#c5d2e2]">
          {glyph}
          {isComputer && <span className="nova-tool-radar" aria-hidden="true" />}
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="text-[13.5px] font-semibold leading-snug text-[#e9eef5]">{label}</span>
          {summary && <span className="truncate text-[12.5px] leading-snug text-[#8b99ac]">{summary}</span>}
        </span>
        {isComputer && running && (
          <span className="nova-cursor-path" aria-hidden="true">
            <i />
          </span>
        )}
        <span className={`nova-tool-status inline-flex shrink-0 items-center gap-1.5 text-[12px] font-medium ${STATUS_COLOR[st] || 'text-[#93a1b3]'}`}>
          {running && <span className="nova-tool-status-dot" aria-hidden="true" />}
          {STATUS_TEXT[st] || st}
        </span>
        <span className="nova-tool-chevron w-3 shrink-0 text-center text-[11px] text-[#7c8a9c]" data-open={open ? 'true' : 'false'}>
          ▸
        </span>
      </button>

      {st === 'waiting_approval' && (
        <div className="nova-approval-panel mx-3.5 mb-3 rounded-xl border border-[#6b5a2e]/55 bg-[#17130a]/70 p-3.5">
          <div className="text-[13px] font-medium text-[#ead8b4]">
            需要你的授权：{m.approval_reason || '敏感操作'}
          </div>
          <pre className="nova-scroll mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-white/8 bg-[#0a0c0e]/80 p-2.5 font-mono text-[12px] leading-relaxed text-[#d6dfeb]">
            {String(preview).slice(0, 1200)}
          </pre>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <GlassButton size="md" disabled={busy} onClick={() => void decide(false)}>
              拒绝
            </GlassButton>
            <GlassButton
              size="md"
              material="tinted"
              className={ACCENT_TINT}
              disabled={busy}
              onClick={() => void decide(true)}
            >
              允许
            </GlassButton>
          </div>
        </div>
      )}

      {m.image && (
        <div className="px-3.5 pb-3">
          {isComputer ? (
            <div className="nova-computer-shot">
              <img
                src={`/api/${m.image}`}
                data-zoom={`/api/${m.image}`}
                loading="lazy"
                alt="屏幕截图"
                onClick={() => onZoom(`/api/${m.image}`)}
                className="nova-msg-image block max-h-64 max-w-full cursor-pointer rounded-xl border border-white/10 object-contain"
              />
              <span className="nova-computer-corners" aria-hidden="true" />
              <span className="nova-computer-scanline" aria-hidden="true" />
            </div>
          ) : (
            <img
              src={`/api/${m.image}`}
              data-zoom={`/api/${m.image}`}
              loading="lazy"
              alt="屏幕截图"
              onClick={() => onZoom(`/api/${m.image}`)}
              className="nova-msg-image max-h-64 max-w-full cursor-pointer rounded-xl border border-white/10 object-contain"
            />
          )}
        </div>
      )}

      <div className="nova-collapse" data-open={open ? 'true' : 'false'}>
        <div className="nova-collapse-inner">
          <div className="border-t border-white/8 px-3.5 py-3">
            <div className="text-[11.5px] font-medium tracking-[0.04em] text-[#8593a6]">参数</div>
            <pre className="nova-scroll mt-1.5 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-xl border border-white/8 bg-[#070b10]/70 p-3 font-mono text-[12px] leading-relaxed text-[#cbd6e3]">
              {JSON.stringify(m.args || {}, null, 2)}
            </pre>
            {m.output && (
              <>
                <div className="mt-3 text-[11.5px] font-medium tracking-[0.04em] text-[#8593a6]">输出</div>
                <pre className="nova-scroll mt-1.5 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-xl border border-white/8 bg-[#070b10]/70 p-3 font-mono text-[12px] leading-relaxed text-[#cbd6e3]">
                  {m.output}
                </pre>
              </>
            )}
            <div className="mt-2.5 text-[11.5px] text-[#7b899c]">
              {m.duration_ms ? `${m.duration_ms} ms · ` : ''}
              {label}
              {toolName && toolName !== label ? ` · ${toolName}` : ''}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function RecordView({
  m,
  toolLabels,
  expanded,
  onToggleTool,
  onApprove,
  onZoom,
}: {
  m: Message
  toolLabels?: Record<string, ToolLabel>
  expanded: Set<string>
  onToggleTool: (id: string) => void
  onApprove: (id: string, approve: boolean) => Promise<void>
  onZoom: (src: string) => void
}) {
  if (m.kind === 'user') {
    const imgs = (m.attachments || []).filter((a) => a.kind === 'image' && a.path && !String(a.path).startsWith('data:'))
    return (
      <div className="nova-msg-user flex flex-col items-end gap-1.5">
        <div className="max-w-[86%] rounded-[20px] border border-white/10 bg-[#111a26]/68 px-4 py-3 transition-[border-color,background-color] duration-300 hover:border-white/20">
          <div className="md" dangerouslySetInnerHTML={{ __html: md(m.text || '') }} />
          {imgs.length > 0 && (
            <div className="mt-2.5 flex flex-wrap gap-2">
              {imgs.map((a, i) => (
                <img
                  key={i}
                  src={`/api/${a.path}`}
                  data-zoom={`/api/${a.path}`}
                  alt={a.name || '图片'}
                  loading="lazy"
                  className="nova-msg-image max-h-52 max-w-[240px] cursor-pointer rounded-xl border border-white/10 object-cover"
                />
              ))}
            </div>
          )}
        </div>
        <div className="pr-1 text-[11.5px] text-[#7f8da0]">你 · {fmtTime(m.ts)}</div>
      </div>
    )
  }

  if (m.kind === 'assistant') {
    return (
      <div className="nova-msg-assistant flex items-start gap-3">
        <NovaAvatar />
        <div className="min-w-0 flex-1">
          {m.reasoning && <ThinkingBlock text={m.reasoning} />}
          {m.content && (
            <div className="rounded-[20px] border border-white/10 bg-[#0b121b]/62 px-4 py-3">
              <div className="md" dangerouslySetInnerHTML={{ __html: md(m.content) }} />
            </div>
          )}
          <div className="mt-1.5 pl-1 text-[11.5px] text-[#7f8da0]">
            AI Assistant · {fmtTime(m.ts)}
            {m.model ? ` · ${m.model}` : ''}
          </div>
        </div>
      </div>
    )
  }

  if (m.kind === 'tool') {
    const toolName = m.name || ''
    const info = toolLabels?.[toolName]
    const label = info?.label || FALLBACK_LABELS[toolName] || toolName
    const glyph = TOOL_GLYPH[toolName] || (info?.category === 'plugin' ? '件' : '工')
    return (
      <ToolCard
        m={m}
        label={label}
        glyph={glyph}
        open={expanded.has(m.id)}
        onToggle={() => onToggleTool(m.id)}
        onApprove={onApprove}
        onZoom={onZoom}
      />
    )
  }

  if (m.kind === 'error') {
    return (
      <div className="nova-msg-error flex items-start gap-2.5 rounded-2xl border border-[#7f4444]/50 bg-[#1d1113]/70 px-4 py-3">
        <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-[#c78c8c]/40 text-[12px] font-semibold text-[#e7b0b0]">
          !
        </span>
        <div className="md min-w-0 flex-1" dangerouslySetInnerHTML={{ __html: md(m.text || '') }} />
      </div>
    )
  }

  if (m.kind === 'notice') {
    return <div className="nova-msg-notice py-1 text-center text-[12.5px] text-[#8391a4]">{m.text || ''}</div>
  }

  return null
}

export function MessageList({
  chat,
  runtime,
  draft,
  toolLabels,
  expanded,
  onToggleTool,
  onApprove,
  onZoom,
  onHeroPick,
  scrollKey,
  scrollSignal,
}: Props) {
  const boxRef = useRef<HTMLDivElement>(null)
  const nearBottomRef = useRef(true)
  const prevKeyRef = useRef<string | undefined>(undefined)
  const prevSignalRef = useRef<number>(-1)

  const messages = chat?.messages || []
  const showHero = !chat || (messages.length === 0 && !runtime)
  const isExecuting = !!(runtime?.status || '').startsWith('正在执行')

  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    let force = false
    if (prevKeyRef.current !== scrollKey) {
      prevKeyRef.current = scrollKey
      force = true
    }
    if (prevSignalRef.current !== scrollSignal) {
      prevSignalRef.current = scrollSignal
      force = true
    }
    if (force || nearBottomRef.current) {
      el.scrollTop = el.scrollHeight
      nearBottomRef.current = true
    }
  }, [scrollKey, scrollSignal, messages, runtime, draft.text, draft.reasoning])

  async function handleClick(e: React.MouseEvent<HTMLDivElement>) {
    const target = e.target as HTMLElement
    const zoomEl = target.closest('[data-zoom]') as HTMLElement | null
    if (zoomEl) {
      const src = zoomEl.getAttribute('data-zoom')
      if (src) onZoom(src)
      return
    }
    const copy = target.closest('[data-copy]') as HTMLButtonElement | null
    if (copy) {
      const text = copy.closest('pre.code')?.querySelector('code')?.textContent || ''
      if (navigator.clipboard && text) {
        try {
          await navigator.clipboard.writeText(text)
          copy.textContent = '已复制'
          copy.classList.remove('nova-copy-pop')
          void copy.offsetWidth
          copy.classList.add('nova-copy-pop')
          window.setTimeout(() => {
            if (copy.isConnected) {
              copy.textContent = '复制'
              copy.classList.remove('nova-copy-pop')
            }
          }, 1300)
        } catch {
          toast.error('复制失败')
        }
      } else {
        toast.error('复制失败')
      }
    }
  }

  return (
    <div
      ref={boxRef}
      onScroll={(e) => {
        const el = e.currentTarget
        nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 200
      }}
      onClick={(e) => {
        void handleClick(e)
      }}
      className="nova-scroll min-h-0 flex-1 overflow-y-auto"
    >
      {showHero ? (
        <div key="__hero__" className="nova-hero nova-chat-page mx-auto flex min-h-full w-full max-w-[840px] flex-col justify-center px-5 py-8 sm:px-8">
          <div className="mb-4 flex size-11 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#eef3f9]">
            <BrandMark size={22} />
          </div>
          <h2 className="text-[27px] leading-tight font-semibold tracking-[-0.025em] text-[#f3f6fa]">
            有什么可以帮你？
          </h2>
          <p className="mt-2.5 max-w-[38rem] text-[14.5px] leading-relaxed text-[#9aa8ba]">
            我是运行在你这台电脑上的 AI Assistant，可以操作终端、文件、屏幕和键鼠。试试下面这些：
          </p>
          <div className="mt-7 grid gap-2.5 sm:grid-cols-2">
            {HERO_CHIPS.map((c, i) => (
              <button
                key={c.title}
                type="button"
                style={{ animationDelay: `${Math.min(i, 8) * 45}ms` }}
                onClick={() => onHeroPick(c.prompt)}
                className="nova-hero-chip flex cursor-pointer items-start gap-3.5 rounded-2xl border border-white/12 bg-[#0b1119]/55 px-4 py-3.5 text-left hover:border-white/25 hover:bg-[#111a26]/65"
              >
                <span className="pt-0.5 font-mono text-[11.5px] text-[#7f93a8]">{String(i + 1).padStart(2, '0')}</span>
                <span className="min-w-0">
                  <span className="block text-[14px] font-semibold text-[#e9eef5]">{c.title}</span>
                  <span className="mt-0.5 block text-[12.5px] leading-relaxed text-[#8d9bb0]">{c.desc}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div key={scrollKey} className="nova-chat-page mx-auto flex w-full max-w-[880px] flex-col gap-5 px-4 py-6 sm:px-8">
          {messages.map((m) => (
            <RecordView
              key={m.id}
              m={m}
              toolLabels={toolLabels}
              expanded={expanded}
              onToggleTool={onToggleTool}
              onApprove={onApprove}
              onZoom={onZoom}
            />
          ))}

          {runtime && (
            <div className="nova-stream-live flex items-start gap-3">
              <NovaAvatar live />
              <div className="min-w-0 flex-1">
                {draft.reasoning && <ThinkingBlock text={draft.reasoning} defaultOpen={!draft.text} live />}
                {!draft.reasoning && !draft.text && !isExecuting && (
                  <div className="nova-think nova-think-live nova-think-waiting mb-2">
                    <div className="nova-think-btn" aria-live="polite">
                      <span className="nova-think-arrow" data-open="true">▸</span>
                      <span>正在思考</span>
                      <span className="nova-typing" aria-hidden="true">
                        <span />
                        <span />
                        <span />
                      </span>
                    </div>
                    <div className="nova-think-scan" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </div>
                  </div>
                )}
                <div
                  className={`nova-live-bubble rounded-[20px] border border-white/10 bg-[#0b121b]/62 px-4 py-3 transition-[border-color] duration-500 ${
                    isExecuting ? 'nova-live-control' : ''
                  }`}
                >
                  {draft.text ? (
                    <div className="md" dangerouslySetInnerHTML={{ __html: md(draft.text) }} />
                  ) : (
                    <span className="nova-live-line">
                      {isExecuting ? (
                        <span className="nova-live-control-glyph" aria-hidden="true">
                          <i />
                          <i />
                        </span>
                      ) : (
                        <span className="nova-live-think-glyph" aria-hidden="true">
                          <i />
                          <i />
                          <i />
                        </span>
                      )}
                      {isExecuting ? '正在操控电脑' : draft.reasoning ? '正在整理回答' : '正在生成'}
                      <span className="nova-typing" aria-hidden="true">
                        <span />
                        <span />
                        <span />
                      </span>
                    </span>
                  )}
                </div>
                <div className="nova-live-status mt-1.5 pl-1 text-[11.5px] text-[#8594a8]">
                  {isExecuting && (
                    <span className="nova-cursor-mini" aria-hidden="true">
                      <i />
                    </span>
                  )}
                  <span className="nova-live-status-text">{runtime.status || '正在思考…'}</span>
                  <span className="nova-typing" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
