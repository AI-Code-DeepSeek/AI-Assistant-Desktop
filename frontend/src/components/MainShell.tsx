'use client'

import type { RefObject } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { Menu01Icon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { Composer } from '@/components/Composer'
import { MessageList } from '@/components/MessageList'
import { Sidebar } from '@/components/Sidebar'
import type {
  Attachment,
  ChatRecord,
  ChatSummary,
  Draft,
  Runtime,
  StatePayload,
} from '@/types'

type Props = {
  state: StatePayload
  currentId: string | null
  chat: ChatRecord | null
  runtime: Runtime | null
  draft: Draft
  input: string
  onInputChange: (value: string) => void
  attachments: Attachment[]
  onAddFiles: (files: FileList | File[]) => void | Promise<void>
  onRemoveAttachment: (index: number) => void
  onSend: () => void | Promise<void>
  onStop: () => void | Promise<void>
  busySending: boolean
  textareaRef: RefObject<HTMLTextAreaElement | null>
  expanded: Set<string>
  onToggleTool: (id: string) => void
  onApprove: (id: string, approve: boolean) => Promise<void>
  onZoom: (src: string) => void
  onHeroPick: (prompt: string) => void
  scrollSignal: number
  search: string
  onSearch: (value: string) => void
  onNewChat: () => void
  onOpenChat: (id: string) => void
  onDeleteChat: (chat: ChatSummary) => void
  onOpenSettings: () => void
  onSelectModel: (value: string | null) => void
  sidebarOpen: boolean
  onToggleSidebar: () => void
  onCloseSidebar: () => void
}

export function MainShell(props: Props) {
  const {
    state,
    currentId,
    chat,
    runtime,
    draft,
    input,
    onInputChange,
    attachments,
    onAddFiles,
    onRemoveAttachment,
    onSend,
    onStop,
    busySending,
    textareaRef,
    expanded,
    onToggleTool,
    onApprove,
    onZoom,
    onHeroPick,
    scrollSignal,
    search,
    onSearch,
    onNewChat,
    onOpenChat,
    onDeleteChat,
    onOpenSettings,
    onSelectModel,
    sidebarOpen,
    onToggleSidebar,
    onCloseSidebar,
  } = props

  const providers = state.providers || []
  const modelOptions = providers.flatMap((p) =>
    (p.models || []).map((m) => ({ value: `${p.id}|||${m}`, label: m, group: p.name })),
  )

  function currentSelection(): { pid: string; model: string } | null {
    if (chat && chat.provider_id && chat.model) {
      const exists = providers.some((p) => p.id === chat.provider_id && (p.models || []).includes(chat.model as string))
      if (exists) return { pid: chat.provider_id, model: chat.model }
    }
    const a = state.active || { active_provider_id: null, active_model: null }
    if (
      a.active_provider_id &&
      a.active_model &&
      providers.some((p) => p.id === a.active_provider_id && (p.models || []).includes(a.active_model as string))
    ) {
      return { pid: a.active_provider_id, model: a.active_model }
    }
    const p = providers.find((x) => x.models && x.models.length)
    if (p) return { pid: p.id, model: p.models[0] }
    return null
  }

  const cur = currentSelection()
  const curProvider = cur ? providers.find((p) => p.id === cur.pid) : null
  const modelLabel = cur ? `${cur.model}${curProvider ? ' · ' + curProvider.name : ''}` : '未配置模型'
  const running = !!runtime
  const subtitle = running ? runtime?.status || '运行中…' : chat ? `${modelLabel} · 标准用户权限` : '选择或新建一个任务'
  const executing = running && (runtime?.status || '').startsWith('正在执行')

  return (
    <div className="nova-app-view relative z-10 flex h-full w-full overflow-hidden">
      <Sidebar
        open={sidebarOpen}
        onClose={onCloseSidebar}
        currentId={currentId}
        chats={state.chats || []}
        runningIds={state.running || []}
        activeRunning={running}
        search={search}
        onSearch={onSearch}
        onNewChat={onNewChat}
        onOpenChat={onOpenChat}
        onDeleteChat={onDeleteChat}
        onOpenSettings={onOpenSettings}
        version={state.version}
        port={state.system?.port}
      />

      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex h-[68px] shrink-0 items-center gap-2.5 border-b border-white/8 px-3.5 sm:px-5">
          <GlassButton
            size="lg"
            className="nova-menu-btn w-12 !px-0"
            icon={<HugeiconsIcon icon={Menu01Icon} />}
            aria-label={sidebarOpen ? '收起侧栏' : '展开侧栏'}
            aria-expanded={sidebarOpen}
            onClick={onToggleSidebar}
          />
          <div className="min-w-0 flex-1">
            <div className="truncate text-[15px] leading-snug font-semibold tracking-[-0.01em] text-[#f2f5f9]">
              {chat?.title || '新任务'}
            </div>
            <div className="flex min-w-0 items-center gap-1.5 text-[12px] leading-snug text-[#8492a5]">
              {running && (
                <span className={`nova-run-bars ${executing ? 'nova-run-bars-control' : ''}`} aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
              )}
              <span className="truncate">{subtitle}</span>
            </div>
          </div>

          <GlassSelect
            label="切换模型"
            className="w-[188px] shrink-0 [&>*:first-child]:sr-only sm:w-[236px]"
            search="搜索模型"
            empty="没有匹配的模型"
            placeholder="尚未选择模型"
            options={modelOptions}
            value={cur ? `${cur.pid}|||${cur.model}` : null}
            onValueChange={onSelectModel}
          />
        </header>

        <MessageList
          chat={chat}
          runtime={runtime}
          draft={draft}
          toolLabels={state.tool_labels}
          expanded={expanded}
          onToggleTool={onToggleTool}
          onApprove={onApprove}
          onZoom={onZoom}
          onHeroPick={onHeroPick}
          scrollKey={currentId || '__new__'}
          scrollSignal={scrollSignal}
        />

        <Composer
          key={currentId || '__new__'}
          text={input}
          onTextChange={onInputChange}
          attachments={attachments}
          onAddFiles={onAddFiles}
          onRemoveAttachment={onRemoveAttachment}
          onSend={onSend}
          onStop={onStop}
          running={running}
          busy={busySending}
          textareaRef={textareaRef}
        />
      </main>
    </div>
  )
}