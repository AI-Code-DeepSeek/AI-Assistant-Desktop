'use client'

import { useEffect, useRef, useState } from 'react'
import { GlassSurfaceProvider } from '@/components/liquid-glass'
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogFooter,
  GlassDialogTitle,
} from '@/components/liquid-glass/glass-dialog'
import { GlassToaster, toast } from '@/components/liquid-glass/glass-toast'
import { Backdrop } from '@/components/Backdrop'
import { BrandMark } from '@/components/BrandMark'
import { AuthScreen } from '@/components/AuthScreen'
import { Lightbox } from '@/components/Lightbox'
import { MainShell } from '@/components/MainShell'
import { Onboarding } from '@/components/Onboarding'
import { SettingsDialog } from '@/components/SettingsDialog'
import { ShutdownScreen } from '@/components/ShutdownScreen'
import { ApiError, api, readFileAsDataURL } from '@/lib/api'
import { buildGlassFeel, clampTouch, glassFeelName } from '@/lib/glass-feel'
import type {
  Attachment,
  AuthStatus,
  ChatDetail,
  ChatRecord,
  ChatSummary,
  ConfirmState,
  Draft,
  Permissions,
  Provider,
  Runtime,
  StatePayload,
} from '@/types'

type View = 'loading' | 'auth' | 'onboarding' | 'main'

const GLASS_AUTO_STORAGE_KEY = 'nova.glass_auto_frosted'
type GlassAutoFallback = { active: boolean; previous: number }

function BootScreen({ error }: { error: string | null }) {
  return (
    <div className="nova-view-enter relative z-10 flex h-full items-center justify-center px-6">
      {error ? (
        <div className="nova-notice-enter nova-panel w-full max-w-[540px] rounded-2xl border p-6">
          <div className="text-[16px] font-semibold text-[#f1f5f9]">AI Assistant 启动失败</div>
          <p className="mt-2 text-[13.5px] leading-relaxed text-[#b3c0d1]">启动失败：{error}</p>
          <p className="mt-2 text-[13px] leading-relaxed text-[#8492a5]">
            请查看当前账号数据目录下的 logs/ai-assistant.log，或重新打开 AI Assistant。
          </p>
        </div>
      ) : (
        <div className="nova-boot-text flex flex-col items-center gap-4">
          <span className="nova-boot-mark flex size-14 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#eef3f9]">
            <BrandMark size={27} />
          </span>
          <span className="inline-flex items-center text-[13.5px] text-[#8e9cae]">
            正在启动 AI Assistant
            <span className="nova-typing" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
          </span>
        </div>
      )}
    </div>
  )
}

export default function App() {
  /* ------------------------------ 全局状态 ------------------------------ */
  const [state, setState] = useState<StatePayload | null>(null)
  const stateRef = useRef<StatePayload | null>(null)
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null)
  const [bootError, setBootError] = useState<string | null>(null)
  const [view, setView] = useState<View>('loading')
  const [shutdown, setShutdown] = useState(false)
  const shutdownRef = useRef(false)

  const [currentId, setCurrentId] = useState<string | null>(null)
  const currentIdRef = useRef<string | null>(null)
  const [chat, setChat] = useState<ChatRecord | null>(null)
  const chatRef = useRef<ChatRecord | null>(null)
  const [runtime, setRuntime] = useState<Runtime | null>(null)
  const runtimeRef = useRef<Runtime | null>(null)
  const [draft, setDraft] = useState<Draft>({ text: '', reasoning: '' })
  const lastSeqRef = useRef(0)
  const esRef = useRef<EventSource | null>(null)
  const snapInflight = useRef(false)
  const snapDirty = useRef(false)

  const [expanded, setExpanded] = useState<Set<string>>(() => new Set())
  const [input, setInput] = useState('')
  const inputValueRef = useRef('')
  const [attachments, setAttachments] = useState<Attachment[]>([])
  const attachmentsRef = useRef<Attachment[]>([])
  const [busySending, setBusySending] = useState(false)
  const busySendingRef = useRef(false)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)
  const [scrollSignal, setScrollSignal] = useState(0)

  const [search, setSearch] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(() => {
    if (typeof window === 'undefined' || window.innerWidth < 980) return false
    try {
      if (window.localStorage.getItem('nova.sidebar_open') === '0') return false
    } catch {
      /* localStorage 不可用时使用默认值 */
    }
    return true
  })
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [glassAuto, setGlassAuto] = useState<GlassAutoFallback>({ active: false, previous: 60 })
  const glassAutoRef = useRef<GlassAutoFallback>({ active: false, previous: 60 })
  const glassTouchRef = useRef(60)
  const glassGuardBlockedRef = useRef(true)
  const glassCooldownUntilRef = useRef(0)
  const glassAutoToastIdRef = useRef<string | null>(null)
  const applyAutoFrostRef = useRef<() => void>(() => {})
  glassTouchRef.current = clampTouch(state?.settings?.glass_touch ?? 60)
  const [lightboxSrc, setLightboxSrc] = useState<string | null>(null)
  const [confirmState, setConfirmState] = useState<ConfirmState | null>(null)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const modalOpenRef = useRef(false)

  /* 背景色块持续漂移时，让液态玻璃定期重取背景快照。
     性能优先：弹窗打开、指针按下/拖动、滚轮/滚动、按键期间暂停整页玻璃重绘，交互结束并留出弹簧回稳时间后再恢复；
     空闲时每 200ms 触发一次（与引擎 120ms 快照阈值组合后仍是约 5Hz 的背景折射更新），避免每 100ms 做一次全页重绘。 */
  const glassBackdropLive = !settingsOpen && !confirmOpen && !lightboxSrc && !shutdown
  useEffect(() => {
    modalOpenRef.current = !glassBackdropLive
    if (!glassBackdropLive) return
    const REFRESH_MS = 200
    const SETTLE_MS = 220
    let timer = 0
    let n = 0
    let lastInteraction = -Infinity
    const activePointers = new Set<number>()

    const clearTimer = () => {
      if (!timer) return
      window.clearTimeout(timer)
      timer = 0
    }
    const schedule = (delay: number) => {
      clearTimer()
      timer = window.setTimeout(tick, delay)
    }
    const tick = () => {
      timer = 0
      if (document.hidden || activePointers.size > 0) return
      const left = SETTLE_MS - (performance.now() - lastInteraction)
      if (left > 0) {
        schedule(left + 16)
        return
      }
      n = (n + 1) % 997
      document.documentElement.style.setProperty('--nova-frame', String(n))
      schedule(REFRESH_MS)
    }
    const pauseBriefly = () => {
      lastInteraction = performance.now()
      if (activePointers.size > 0) clearTimer()
      else schedule(SETTLE_MS)
    }
    const onPointerDown = (e: PointerEvent) => {
      activePointers.add(e.pointerId)
      clearTimer()
    }
    const onPointerEnd = (e: PointerEvent) => {
      if (!activePointers.delete(e.pointerId)) return
      lastInteraction = performance.now()
      if (activePointers.size === 0) schedule(SETTLE_MS)
    }
    const onPointerReset = () => {
      activePointers.clear()
      lastInteraction = performance.now()
      schedule(SETTLE_MS)
    }
    const onVisibility = () => {
      if (document.hidden) clearTimer()
      else if (activePointers.size === 0 && !timer) schedule(REFRESH_MS)
    }
    window.addEventListener('pointerdown', onPointerDown, true)
    window.addEventListener('pointerup', onPointerEnd, true)
    window.addEventListener('pointercancel', onPointerEnd, true)
    window.addEventListener('blur', onPointerReset)
    window.addEventListener('wheel', pauseBriefly, { capture: true, passive: true })
    window.addEventListener('scroll', pauseBriefly, { capture: true, passive: true })
    window.addEventListener('keydown', pauseBriefly, true)
    document.addEventListener('visibilitychange', onVisibility)
    schedule(REFRESH_MS)
    return () => {
      clearTimer()
      window.removeEventListener('pointerdown', onPointerDown, true)
      window.removeEventListener('pointerup', onPointerEnd, true)
      window.removeEventListener('pointercancel', onPointerEnd, true)
      window.removeEventListener('blur', onPointerReset)
      window.removeEventListener('wheel', pauseBriefly, true)
      window.removeEventListener('scroll', pauseBriefly, true)
      window.removeEventListener('keydown', pauseBriefly, true)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [glassBackdropLive])

  /* ------------------------------ 玻璃质感：卡顿自动降级 ------------------------------ */
  function syncGlassAuto(next: GlassAutoFallback) {
    glassAutoRef.current = next
    setGlassAuto(next)
    try {
      if (next.active) window.localStorage.setItem(GLASS_AUTO_STORAGE_KEY, JSON.stringify({ previous: next.previous }))
      else window.localStorage.removeItem(GLASS_AUTO_STORAGE_KEY)
    } catch {
      /* localStorage 不可用时仅保留本次会话状态 */
    }
  }

  function dismissGlassAutoToast() {
    if (glassAutoToastIdRef.current) {
      toast.dismiss(glassAutoToastIdRef.current)
      glassAutoToastIdRef.current = null
    }
  }

  async function restoreGlassTouch(value?: number) {
    const raw = value ?? glassAutoRef.current.previous
    const target = clampTouch(raw) > 0 ? clampTouch(raw) : 60
    glassCooldownUntilRef.current = performance.now() + 120000
    dismissGlassAutoToast()
    syncGlassAuto({ active: false, previous: target })
    patchSettingsLocal({ glass_touch: target })
    try {
      await postSettings({ glass_touch: target })
      toast.success('已恢复玻璃质感', { description: `当前：${glassFeelName(target)}` })
    } catch (e: any) {
      toast.error('恢复玻璃质感失败', { description: e?.message || '未知错误' })
      refreshState(true).catch(() => {})
    }
  }

  async function applyAutoFrost() {
    if (glassAutoRef.current.active) return
    const current = clampTouch(stateRef.current?.settings?.glass_touch ?? 60)
    if (current <= 0) return
    const previous = current
    glassCooldownUntilRef.current = performance.now() + 180000
    syncGlassAuto({ active: true, previous })
    patchSettingsLocal({ glass_touch: 0 })
    glassAutoToastIdRef.current = toast('检测到运行卡顿，已自动切换到毛玻璃', {
      description: '可在「设置 → 背景与触感」随时调回来。',
      action: { label: '调回来', onAction: () => void restoreGlassTouch(previous) },
    })
    try {
      await postSettings({ glass_touch: 0 })
    } catch {
      /* 本地已先降级，保存失败不影响本次切换 */
    }
  }
  applyAutoFrostRef.current = () => {
    void applyAutoFrost()
  }

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(GLASS_AUTO_STORAGE_KEY)
      if (!raw) return
      const parsed = JSON.parse(raw)
      const previous = clampTouch(parsed?.previous)
      if (previous > 0) {
        const next = { active: true, previous }
        glassAutoRef.current = next
        setGlassAuto(next)
      }
    } catch {
      /* 忽略损坏的本地记录 */
    }
  }, [])

  useEffect(() => {
    glassGuardBlockedRef.current =
      view !== 'main' || settingsOpen || confirmOpen || !!lightboxSrc || shutdown || glassAuto.active || !state
    if (view !== 'main' || settingsOpen || confirmOpen || !!lightboxSrc || shutdown) {
      glassCooldownUntilRef.current = Math.max(glassCooldownUntilRef.current, performance.now() + 1000)
    }
  }, [view, settingsOpen, confirmOpen, lightboxSrc, shutdown, glassAuto.active, state])

  useEffect(() => {
    if (!state || !glassAutoRef.current.active) return
    if (clampTouch(state.settings.glass_touch) !== 0) {
      syncGlassAuto({ active: false, previous: clampTouch(state.settings.glass_touch) })
    }
  }, [state])

  useEffect(() => {
    let raf = 0
    let readySince = 0
    let last = 0
    let windowStart = 0
    let frames = 0
    let slowFrames = 0
    let badWindows = 0

    const reset = () => {
      readySince = 0
      last = 0
      windowStart = 0
      frames = 0
      slowFrames = 0
      badWindows = 0
    }

    const tick = (now: number) => {
      raf = window.requestAnimationFrame(tick)
      const ready =
        !glassGuardBlockedRef.current &&
        document.visibilityState === 'visible' &&
        document.hasFocus() &&
        now >= glassCooldownUntilRef.current
      if (!ready) {
        reset()
        return
      }
      if (!readySince) {
        readySince = now
        return
      }
      if (now - readySince < 3500) return
      if (!last) {
        last = now
        windowStart = now
        frames = 0
        slowFrames = 0
        return
      }
      const dt = now - last
      last = now
      frames += 1
      if (dt >= 50) slowFrames += 1
      const span = now - windowStart
      if (span < 2000) return
      const fps = (frames * 1000) / span
      const slowRatio = slowFrames / Math.max(1, frames)
      if (fps < 28 || (fps < 34 && slowRatio >= 0.35)) badWindows += 1
      else badWindows = 0
      frames = 0
      slowFrames = 0
      windowStart = now
      if (badWindows >= 2 || (fps < 15 && span >= 1500)) {
        badWindows = 0
        if (glassTouchRef.current > 0) applyAutoFrostRef.current()
      }
    }

    raf = window.requestAnimationFrame(tick)
    return () => window.cancelAnimationFrame(raf)
  }, [])

  /* ------------------------------ 同步工具 ------------------------------ */
  const setStateBoth = (st: StatePayload) => {
    stateRef.current = st
    setState(st)
  }
  const setCurrent = (id: string | null) => {
    currentIdRef.current = id
    setCurrentId(id)
  }
  const updateChat = (c: ChatRecord | null) => {
    chatRef.current = c
    setChat(c)
  }
  const updateRuntime = (r: Runtime | null) => {
    runtimeRef.current = r
    setRuntime(r)
  }
  const setDraftBoth = (d: Draft) => {
    setDraft(d)
  }
  const setComposerText = (v: string) => {
    inputValueRef.current = v
    setInput(v)
  }
  const setAtts = (next: Attachment[]) => {
    attachmentsRef.current = next
    setAttachments(next)
  }
  const focusComposer = () => {
    window.setTimeout(() => textareaRef.current?.focus(), 40)
  }

  /* ------------------------------ API 状态 ------------------------------ */
  function handleSessionLost() {
    closeEs()
    setSettingsOpen(false)
    setConfirmOpen(false)
    setLightboxSrc(null)
    stateRef.current = null
    setState(null)
    updateChat(null)
    updateRuntime(null)
    setCurrent(null)
    setDraftBoth({ text: '', reasoning: '' })
    setView('auth')
    api<AuthStatus>('/api/auth/status')
      .then((a) => setAuthStatus(a))
      .catch(() => {})
  }

  async function refreshState(silent = true): Promise<StatePayload | null> {
    try {
      const st = await api<StatePayload>('/api/state')
      if (shutdownRef.current) return null
      const prev = stateRef.current
      if (!prev || JSON.stringify(prev) !== JSON.stringify(st)) setStateBoth(st)
      return st
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 401) {
        handleSessionLost()
        return null
      }
      if (!silent) toast.error(e?.message || '无法连接 AI Assistant 本地服务')
      return null
    }
  }

  /* ------------------------------ 会话与事件流 ------------------------------ */
  function closeEs() {
    if (esRef.current) {
      esRef.current.close()
      esRef.current = null
    }
  }

  function handleEvent(ev: any) {
    const type = ev?.type
    if (type === 'delta') {
      if (!runtimeRef.current) {
        updateRuntime({
          status: '生成中…',
          partial_text: '',
          partial_reasoning: '',
          started: Date.now() / 1000,
          llm_calls: 0,
          tool_calls: 0,
        })
      }
      setDraft((prev) => ({ ...prev, text: prev.text + (ev.text || '') }))
    } else if (type === 'thinking') {
      if (!runtimeRef.current) {
        updateRuntime({
          status: '思考中…',
          partial_text: '',
          partial_reasoning: '',
          started: Date.now() / 1000,
          llm_calls: 0,
          tool_calls: 0,
        })
      }
      setDraft((prev) => ({ ...prev, reasoning: prev.reasoning + (ev.text || '') }))
    } else if (type === 'status') {
      const rt = runtimeRef.current
      if (rt) updateRuntime({ ...rt, status: ev.text || '运行中…' })
    } else if (type === 'chat_updated') {
      scheduleSnapshot()
    } else if (type === 'done') {
      updateRuntime(null)
      setDraftBoth({ text: '', reasoning: '' })
      scheduleSnapshot()
      refreshState(true).catch(() => {})
    }
  }

  function connectEvents(cid: string) {
    if (!cid) return
    closeEs()
    const es = new EventSource(`/api/chats/${cid}/events?since=${lastSeqRef.current}`)
    esRef.current = es
    es.onmessage = (e) => {
      const seq = Number(e.lastEventId || 0)
      if (seq > lastSeqRef.current) lastSeqRef.current = seq
      let ev: any
      try {
        ev = JSON.parse(e.data)
      } catch {
        return
      }
      if (currentIdRef.current === cid) handleEvent(ev)
    }
    es.onerror = () => {
      if (esRef.current === es) {
        es.close()
        esRef.current = null
      }
      if (currentIdRef.current === cid && !esRef.current) {
        window.setTimeout(() => {
          if (currentIdRef.current === cid && !esRef.current && chatRef.current) connectEvents(cid)
        }, 1500)
      }
    }
  }

  function scheduleSnapshot(cid?: string) {
    const target = cid || currentIdRef.current
    if (!target || shutdownRef.current) return
    if (snapInflight.current) {
      snapDirty.current = true
      return
    }
    snapInflight.current = true
    ;(async () => {
      try {
        do {
          snapDirty.current = false
          const id = currentIdRef.current
          if (id) await fetchSnapshot(id)
        } while (snapDirty.current)
      } finally {
        snapInflight.current = false
      }
    })()
  }

  async function fetchSnapshot(cid: string) {
    if (shutdownRef.current) return
    try {
      const d = await api<ChatDetail>(`/api/chats/${cid}`)
      if (currentIdRef.current !== cid) return
      updateChat(d.chat)
      updateRuntime(d.runtime || null)
      setDraftBoth({
        text: d.runtime?.partial_text || '',
        reasoning: d.runtime?.partial_reasoning || '',
      })
      if (typeof d.seq === 'number' && d.seq > lastSeqRef.current) lastSeqRef.current = d.seq
      setState((prev) => {
        if (!prev) return prev
        const next: StatePayload = {
          ...prev,
          chats: (prev.chats || []).map((c) =>
            c.id === cid
              ? { ...c, title: d.chat.title ?? c.title, updated: d.chat.updated ?? c.updated }
              : c,
          ),
        }
        stateRef.current = next
        return next
      })
    } catch {
      /* 会话可能已被删除 */
    }
  }

  function closeSidebarIfMobile() {
    if (typeof window !== 'undefined' && window.innerWidth < 980) setSidebarOpen(false)
  }

  function toggleSidebar() {
    setSidebarOpen((v) => {
      const next = !v
      if (typeof window !== 'undefined' && window.innerWidth >= 980) {
        try {
          window.localStorage.setItem('nova.sidebar_open', next ? '1' : '0')
        } catch {
          /* 忽略存储失败 */
        }
      }
      return next
    })
  }

  function closeSidebar() {
    setSidebarOpen(false)
    try {
      window.localStorage.setItem('nova.sidebar_open', '0')
    } catch {
      /* 忽略存储失败 */
    }
  }

  function startNewChat() {
    closeEs()
    setCurrent(null)
    updateChat(null)
    updateRuntime(null)
    lastSeqRef.current = 0
    setExpanded(new Set())
    setAtts([])
    setDraftBoth({ text: '', reasoning: '' })
    closeSidebarIfMobile()
    focusComposer()
  }

  async function openChat(id: string) {
    closeEs()
    if (currentIdRef.current === id && chatRef.current) {
      closeSidebarIfMobile()
      return
    }
    setCurrent(id)
    setExpanded(new Set())
    setAtts([])
    setDraftBoth({ text: '', reasoning: '' })
    closeSidebarIfMobile()
    try {
      const d = await api<ChatDetail>(`/api/chats/${id}`)
      if (currentIdRef.current !== id) return
      updateChat(d.chat)
      updateRuntime(d.runtime || null)
      lastSeqRef.current = d.seq || 0
      setDraftBoth({
        text: d.runtime?.partial_text || '',
        reasoning: d.runtime?.partial_reasoning || '',
      })
      setScrollSignal((s) => s + 1)
      connectEvents(id)
    } catch (e: any) {
      toast.error('打开任务失败', { description: e?.message || '未知错误' })
      startNewChat()
    }
  }

  /* ------------------------------ 启动与轮询 ------------------------------ */
  async function enterAuthedApp() {
    const st = await refreshState(true)
    if (!st) throw new Error('无法读取当前账号的数据')
    if (!st.providers || !st.providers.length) {
      setView('onboarding')
    } else {
      setView('main')
      if (st.chats && st.chats.length) await openChat(st.chats[0].id)
      else startNewChat()
    }
  }

  async function handleAuthed() {
    const a = await api<AuthStatus>('/api/auth/status')
    if (!a.authenticated) {
      setAuthStatus(a)
      setView('auth')
      throw new Error('登录状态未生效，请重试')
    }
    setAuthStatus(a)
    await enterAuthedApp()
  }

  async function handleLogout() {
    try {
      await api('/api/auth/logout', { method: 'POST', body: {} })
    } catch {
      /* 会话可能已失效，仍然回到登录页 */
    }
    closeEs()
    setSettingsOpen(false)
    setConfirmOpen(false)
    setLightboxSrc(null)
    stateRef.current = null
    setState(null)
    updateChat(null)
    updateRuntime(null)
    setCurrent(null)
    setDraftBoth({ text: '', reasoning: '' })
    setAtts([])
    setComposerText('')
    try {
      const a = await api<AuthStatus>('/api/auth/status')
      setAuthStatus(a)
    } catch {
      /* 忽略：AuthScreen 会在下次轮询/操作时重新读取 */
    }
    setView('auth')
  }

  useEffect(() => {
    let disposed = false
    ;(async () => {
      try {
        const a = await api<AuthStatus>('/api/auth/status')
        if (disposed) return
        setAuthStatus(a)
        if (!a.authenticated) {
          setView('auth')
          return
        }
        const st = await api<StatePayload>('/api/state')
        if (disposed) return
        setStateBoth(st)
        if (!st.providers || !st.providers.length) {
          setView('onboarding')
        } else {
          setView('main')
          if (st.chats && st.chats.length) await openChat(st.chats[0].id)
          else startNewChat()
        }
      } catch (e: any) {
        if (!disposed) setBootError(e?.message || '未知错误')
      }
    })()

    const iv = window.setInterval(() => {
      if (document.hidden || shutdownRef.current || modalOpenRef.current || !stateRef.current) return
      refreshState(true).catch(() => {})
    }, 5000)

    return () => {
      disposed = true
      window.clearInterval(iv)
      closeEs()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /* ------------------------------ 设置与授权 ------------------------------ */
  function patchSettingsLocal(patch: Partial<StatePayload['settings']>) {
    const prev = stateRef.current
    if (!prev) return
    setStateBoth({ ...prev, settings: { ...prev.settings, ...patch } })
  }

  async function postSettings(body: Record<string, unknown>): Promise<StatePayload['settings']> {
    const r = await api<{ settings: StatePayload['settings'] }>('/api/settings', { method: 'POST', body })
    const cur = stateRef.current
    if (cur) setStateBoth({ ...cur, settings: r.settings })
    return r.settings
  }

  async function handlePermissionChange(key: keyof Permissions, value: boolean) {
    const prev = stateRef.current
    if (!prev) return
    const prevPerms = prev.settings.permissions || { files: false, shell: false, computer: false, network: false }
    setStateBoth({
      ...prev,
      settings: { ...prev.settings, permissions: { ...prevPerms, [key]: value } },
    })
    try {
      const r = await api<{ settings: StatePayload['settings'] }>('/api/settings', {
        method: 'POST',
        body: { permissions: { [key]: value } },
      })
      const cur = stateRef.current
      if (cur) setStateBoth({ ...cur, settings: r.settings })
    } catch (e: any) {
      toast.error('保存授权失败', { description: e?.message || '未知错误' })
      refreshState(true).catch(() => {})
    }
  }

  async function handleApprovalModeChange(mode: 'auto' | 'confirm') {
    patchSettingsLocal({ approval_mode: mode })
    try {
      await postSettings({ approval_mode: mode })
    } catch (e: any) {
      toast.error('保存确认模式失败', { description: e?.message || '未知错误' })
      refreshState(true).catch(() => {})
    }
  }

  async function handleVisionChange(value: boolean) {
    patchSettingsLocal({ vision: value })
    try {
      await postSettings({ vision: value })
    } catch (e: any) {
      toast.error('保存视觉输入设置失败', { description: e?.message || '未知错误' })
      refreshState(true).catch(() => {})
    }
  }

  async function handleSelectModel(value: string | null) {
    if (!value || !value.includes('|||')) return
    const [pid, ...rest] = value.split('|||')
    const model = rest.join('|||')
    try {
      const cid = currentIdRef.current
      if (cid && chatRef.current) {
        const r = await api<{ chat: ChatRecord }>(`/api/chats/${cid}`, {
          method: 'PATCH',
          body: { provider_id: pid, model },
        })
        if (currentIdRef.current === cid) updateChat(r.chat)
      } else {
        await api('/api/active', { method: 'POST', body: { provider_id: pid, model } })
      }
      await refreshState(true)
      toast.success(`已切换到模型：${model}`)
    } catch (e: any) {
      toast.error('切换模型失败', { description: e?.message || '未知错误' })
      refreshState(true).catch(() => {})
    }
  }

  /* ------------------------------ 发送、停止与工具授权 ------------------------------ */
  function handleAddFiles(fileList: FileList | File[]) {
    const incoming = Array.from(fileList || [])
    void (async () => {
      const cur = [...attachmentsRef.current]
      for (const file of incoming) {
        if (cur.length >= 6) {
          toast.error('附件最多 6 个')
          break
        }
        if (file.type.startsWith('image/')) {
          if (file.size > 12 * 1024 * 1024) {
            toast.error('图片过大（上限 12MB）', { description: file.name })
            continue
          }
          try {
            const data = await readFileAsDataURL(file)
            cur.push({ kind: 'image', name: file.name, data, preview: data })
          } catch (e: any) {
            toast.error('读取文件失败', { description: e?.message || '未知错误' })
            continue
          }
        } else {
          if (file.size > 300 * 1024) {
            toast.error('文本文件过大（上限 300KB）', { description: file.name })
            continue
          }
          try {
            const content = await file.text()
            cur.push({ kind: 'text', name: file.name, content })
          } catch (e: any) {
            toast.error('读取文件失败', { description: e?.message || '未知错误' })
            continue
          }
        }
        setAtts([...cur])
      }
    })()
  }

  function handleRemoveAttachment(index: number) {
    const next = [...attachmentsRef.current]
    next.splice(index, 1)
    setAtts(next)
  }

  async function sendMessage() {
    if (runtimeRef.current) {
      await stopGeneration()
      return
    }
    if (busySendingRef.current) return
    const text = inputValueRef.current.trim()
    const attsNow = attachmentsRef.current
    if (!text && !attsNow.length) {
      textareaRef.current?.focus()
      return
    }
    busySendingRef.current = true
    setBusySending(true)
    try {
      let cid = currentIdRef.current
      if (!cid) {
        const r = await api<{ chat: ChatRecord }>('/api/chats', { method: 'POST', body: {} })
        cid = r.chat.id
        setCurrent(cid)
        updateChat(r.chat)
        lastSeqRef.current = 0
        connectEvents(cid)
        refreshState(true).catch(() => {})
      }
      const atts = attsNow.map((a) =>
        a.kind === 'image'
          ? { kind: 'image', name: a.name, data: a.data }
          : { kind: 'text', name: a.name, content: a.content },
      )
      await api(`/api/chats/${cid}/send`, { method: 'POST', body: { text, attachments: atts } })
      setComposerText('')
      setAtts([])
      if (!runtimeRef.current) {
        updateRuntime({
          status: '准备中…',
          partial_text: '',
          partial_reasoning: '',
          started: Date.now() / 1000,
          llm_calls: 0,
          tool_calls: 0,
        })
      }
      setDraftBoth({ text: '', reasoning: '' })
      setScrollSignal((s) => s + 1)
      refreshState(true).catch(() => {})
    } catch (e: any) {
      toast.error('发送失败', { description: e?.message || '未知错误' })
      const cid = currentIdRef.current
      if (cid) scheduleSnapshot(cid)
    } finally {
      busySendingRef.current = false
      setBusySending(false)
    }
  }

  async function stopGeneration() {
    const cid = currentIdRef.current
    if (!cid) return
    try {
      await api(`/api/chats/${cid}/stop`, { method: 'POST', body: {} })
      const rt = runtimeRef.current
      if (rt) updateRuntime({ ...rt, status: '正在停止…' })
    } catch (e: any) {
      toast.error('停止失败', { description: e?.message || '未知错误' })
    }
  }

  async function handleApprove(id: string, approve: boolean) {
    if (!id) return
    try {
      await api(`/api/approvals/${id}`, { method: 'POST', body: { approve } })
      toast.success(approve ? '已允许' : '已拒绝')
      scheduleSnapshot()
    } catch (e: any) {
      toast.error('授权操作失败', { description: e?.message || '未知错误' })
      scheduleSnapshot()
    }
  }

  function toggleTool(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function pickHeroPrompt(prompt: string) {
    setComposerText(prompt)
    focusComposer()
  }

  /* ------------------------------ 提供商与聊天删除 / 退出 ------------------------------ */
  async function handleOnboarded(_prov: Provider) {
    await refreshState(true)
    setView('main')
    startNewChat()
    toast.success('模型提供商已保存，开始使用 AI Assistant 吧')
  }

  function askConfirm(confirm: ConfirmState) {
    setConfirmState(confirm)
    setConfirmOpen(true)
  }

  function handleDeleteChat(c: ChatSummary) {
    askConfirm({
      title: `删除任务「${c.title || '新任务'}」？`,
      description: '聊天记录会从本机删除，且无法恢复。',
      confirmLabel: '删除任务',
      destructive: true,
      action: async () => {
        try {
          await api(`/api/chats/${c.id}`, { method: 'DELETE' })
          if (currentIdRef.current === c.id) startNewChat()
          await refreshState(true)
          toast('已删除任务')
        } catch (e: any) {
          toast.error('删除失败', { description: e?.message || '未知错误' })
        }
      },
    })
  }

  async function handleShutdown() {
    shutdownRef.current = true
    closeEs()
    try {
      await api('/api/shutdown', { method: 'POST', body: {} })
    } catch {
      /* 服务可能已经停止 */
    }
    setSettingsOpen(false)
    setShutdown(true)
  }

  /* ------------------------------ 渲染 ------------------------------ */
  const feel = buildGlassFeel(state?.settings?.glass_touch ?? 60)
  useEffect(() => {
    document.documentElement.dataset.glassMode = feel.surface
    return () => {
      delete document.documentElement.dataset.glassMode
    }
  }, [feel.surface])
  const pageKey = shutdown
    ? 'shutdown'
    : view === 'auth' && authStatus
      ? `auth-${authStatus.setup_required ? 'setup' : 'login'}`
      : !state || view === 'loading'
        ? 'boot'
        : view === 'onboarding'
          ? 'onboarding'
          : 'main'
  return (
    <GlassSurfaceProvider surface="liquid">
      <Backdrop background={state?.settings?.background} />

      <div key={pageKey} className="nova-page-swap relative h-full w-full">
      {shutdown ? (
        <ShutdownScreen />
      ) : view === 'auth' && authStatus ? (
        <AuthScreen key={authStatus.setup_required ? 'setup' : 'login'} status={authStatus} onAuthed={handleAuthed} />
      ) : !state || view === 'loading' ? (
        <BootScreen error={bootError} />
      ) : view === 'onboarding' ? (
        <Onboarding onOnboarded={handleOnboarded} />
      ) : (
        <MainShell
          state={state}
          currentId={currentId}
          chat={chat}
          runtime={runtime}
          draft={draft}
          input={input}
          onInputChange={setComposerText}
          attachments={attachments}
          onAddFiles={handleAddFiles}
          onRemoveAttachment={handleRemoveAttachment}
          onSend={sendMessage}
          onStop={stopGeneration}
          busySending={busySending}
          textareaRef={textareaRef}
          expanded={expanded}
          onToggleTool={toggleTool}
          onApprove={handleApprove}
          onZoom={setLightboxSrc}
          onHeroPick={pickHeroPrompt}
          scrollSignal={scrollSignal}
          search={search}
          onSearch={setSearch}
          onNewChat={startNewChat}
          onOpenChat={(id) => {
            void openChat(id)
          }}
          onDeleteChat={handleDeleteChat}
          onOpenSettings={() => {
            closeSidebarIfMobile()
            setSettingsOpen(true)
          }}
          onSelectModel={(v) => {
            void handleSelectModel(v)
          }}
          sidebarOpen={sidebarOpen}
          onToggleSidebar={toggleSidebar}
          onCloseSidebar={closeSidebar}
        />
      )}
      </div>

      {state && !shutdown && (
        <SettingsDialog
          open={settingsOpen}
          onOpenChange={setSettingsOpen}
          state={state}
          runtime={runtime}
          chat={chat}
          refreshState={refreshState}
          onAskConfirm={askConfirm}
          onShutdown={handleShutdown}
          onPermissionChange={handlePermissionChange}
          onApprovalModeChange={handleApprovalModeChange}
          onVisionChange={handleVisionChange}
          onGlassTouchChange={(v) => {
            const next = clampTouch(v)
            glassCooldownUntilRef.current = performance.now() + 120000
            if (glassAutoRef.current.active) {
              dismissGlassAutoToast()
              syncGlassAuto({ active: false, previous: next > 0 ? next : 60 })
            }
            patchSettingsLocal({ glass_touch: next })
          }}
          glassAutoFallback={glassAuto.active ? { previous: glassAuto.previous } : null}
          onRestoreGlassTouch={() => {
            void restoreGlassTouch()
          }}
          onLogout={handleLogout}
        />
      )}

      {!shutdown && (
        <GlassDialog
          alert
          open={confirmOpen}
          onOpenChange={(open, details) => {
            if (open) {
              setConfirmOpen(true)
              return
            }
            setConfirmOpen(false)
            if (details?.returnValue === 'confirm' && confirmState) {
              const action = confirmState.action
              void Promise.resolve()
                .then(action)
                .catch((e: any) => {
                  toast.error('操作失败', { description: e?.message || '未知错误' })
                })
            }
          }}
        >
          <GlassDialogContent dim={feel.surface === 'frosted' ? 0 : undefined}>
            <GlassDialogTitle>{confirmState?.title || ''}</GlassDialogTitle>
            {confirmState?.description && (
              <GlassDialogDescription>{confirmState.description}</GlassDialogDescription>
            )}
            <GlassDialogFooter>
              <GlassDialogClose value="cancel">取消</GlassDialogClose>
              <GlassDialogClose variant="solid" value="confirm">
                {confirmState?.confirmLabel || '确定'}
              </GlassDialogClose>
            </GlassDialogFooter>
          </GlassDialogContent>
        </GlassDialog>
      )}

      {lightboxSrc && !shutdown && <Lightbox src={lightboxSrc} onClose={() => setLightboxSrc(null)} />}

      <GlassToaster
        side="top"
        align="end"
        title="通知"
        aria-label="通知"
        labels={{ less: '收起', clear: '清空' }}
      />
    </GlassSurfaceProvider>
  )
}