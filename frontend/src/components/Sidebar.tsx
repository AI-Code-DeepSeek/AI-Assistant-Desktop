'use client'

import { HugeiconsIcon } from '@hugeicons/react'
import { Cancel01Icon, PlusSignIcon, Search01Icon, Settings02Icon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { BrandMark } from '@/components/BrandMark'
import { timeAgo } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import { useGlassFeel } from '@/lib/glass-feel'
import type { ChatSummary } from '@/types'

type Props = {
  open: boolean
  onClose: () => void
  currentId: string | null
  chats: ChatSummary[]
  runningIds: string[]
  activeRunning: boolean
  search: string
  onSearch: (value: string) => void
  onNewChat: () => void
  onOpenChat: (id: string) => void
  onDeleteChat: (chat: ChatSummary) => void
  onOpenSettings: () => void
  version: string
  port?: number | string
}

export function Sidebar({
  open,
  onClose,
  currentId,
  chats,
  runningIds,
  activeRunning,
  search,
  onSearch,
  onNewChat,
  onOpenChat,
  onDeleteChat,
  onOpenSettings,
  version,
  port,
}: Props) {
  const feel = useGlassFeel()
  const q = search.trim().toLowerCase()
  const visible = chats.filter((c) => !q || (c.title || '').toLowerCase().includes(q))

  return (
    <>
      <button
        type="button"
        aria-label="关闭侧栏遮罩"
        aria-hidden={!open}
        tabIndex={open ? 0 : -1}
        data-open={open ? 'true' : 'false'}
        onClick={onClose}
        className="nova-sidebar-overlay fixed inset-0 z-30 cursor-default bg-black/45 min-[980px]:hidden"
      />
      <aside
        id="nova-sidebar"
        data-state={open ? 'open' : 'closed'}
        aria-hidden={!open}
        className="nova-panel nova-drawer-left nova-sidebar fixed inset-y-0 left-0 z-40 flex h-full shrink-0 flex-col overflow-hidden border-r min-[980px]:static min-[980px]:z-auto"
      >
        <div className="nova-sidebar-inner flex h-full flex-col">
          <div className="flex items-center justify-between gap-2 px-4 pt-4 pb-1">
            <div className="flex items-center gap-2.5">
              <span className="flex size-8 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#eef3f9]">
                <BrandMark size={17} />
              </span>
              <span className="text-[17px] font-semibold tracking-[-0.01em] text-[#f3f6fa]">AI Assistant</span>
              <span className="rounded-full border border-white/10 px-1.5 py-0.5 text-[10px] font-medium tracking-[0.1em] text-[#8e9caf]">
                LOCAL
              </span>
            </div>
            <GlassButton
              size="sm"
              tint={feel.buttonTint}
              className="w-8 !px-0"
              icon={<HugeiconsIcon icon={Cancel01Icon} />}
              aria-label="收起侧栏"
              onClick={onClose}
            />
          </div>

          <div className="flex flex-col gap-2 px-3.5 pt-3">
            <GlassButton
              size="lg"
              material="tinted"
              className={`w-full justify-center ${ACCENT_TINT}`}
              icon={<HugeiconsIcon icon={PlusSignIcon} />}
              iconPosition="start"
              onClick={onNewChat}
            >
              新建任务
            </GlassButton>
            <GlassInput
              size="lg"
              className="w-full"
              tint={feel.inputTint}
              blur={feel.inputBlur}
              optics={feel.optics}
              start={<HugeiconsIcon icon={Search01Icon} />}
              placeholder="搜索任务"
              aria-label="搜索任务"
              clearable
              clearLabel="清空搜索"
              value={search}
              onValueChange={(v) => onSearch(String(v ?? ''))}
            />
          </div>

          <div className="mt-4 flex items-center justify-between px-4 pb-1.5 text-[11.5px] font-medium tracking-[0.06em] text-[#8492a5]">
            <span>任务</span>
            <span className="tabular-nums">{visible.length}</span>
          </div>

          <div className="nova-scroll min-h-0 flex-1 overflow-y-auto px-2.5 pb-2">
            {visible.length === 0 ? (
              <div className="nova-notice-enter px-3 py-5 text-center text-[12.5px] leading-relaxed text-[#7f8da0]">
                {q ? '没有匹配的任务' : '还没有任务。点上面的「新建任务」开始。'}
              </div>
            ) : (
              <div className="flex flex-col gap-1">
                {visible.map((c, index) => {
                  const running = runningIds.includes(c.id) || (c.id === currentId && activeRunning)
                  const active = c.id === currentId
                  return (
                    <div
                      key={c.id}
                      style={{ animationDelay: `${Math.min(index, 12) * 18}ms` }}
                      className={`nova-chat-item group flex items-center gap-1 rounded-xl border px-2.5 py-2 ${
                        active ? 'border-white/15 bg-white/10' : 'border-transparent hover:bg-white/5'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => onOpenChat(c.id)}
                        className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 text-left"
                      >
                        {running && <span aria-hidden className="nova-running-dot size-1.5 shrink-0 rounded-full bg-[#8ec3ed]" />}
                        <span className="min-w-0">
                          <span className="block truncate text-[13.5px] font-medium text-[#e9eef5]">{c.title || '新任务'}</span>
                          <span className="block text-[11.5px] text-[#7f8da0]">
                            {running ? '运行中 · ' : ''}
                            {timeAgo(c.updated)}
                          </span>
                        </span>
                      </button>
                      <button
                        type="button"
                        aria-label={`删除任务 ${c.title || ''}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          onDeleteChat(c)
                        }}
                        className="nova-chat-delete flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md text-[15px] leading-none text-[#6f7d90] hover:bg-white/10 hover:text-[#e3a3a3]"
                      >
                        ×
                      </button>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          <div className="mt-auto border-t border-white/10 px-3.5 pt-3 pb-3.5">
            <GlassButton
              size="lg"
              tint={feel.buttonTint}
              className="w-full justify-start"
              icon={<HugeiconsIcon icon={Settings02Icon} />}
              iconPosition="start"
              onClick={onOpenSettings}
            >
              模型与设置
            </GlassButton>
            <div className="mt-2.5 flex items-center justify-between px-1 text-[11.5px] text-[#7d8b9e]">
              <span className="font-mono">v{version}</span>
              <span className="font-mono">端口 {port ?? '—'}</span>
            </div>
          </div>
        </div>
      </aside>
    </>
  )
}
