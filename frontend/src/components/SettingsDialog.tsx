'use client'

import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { Folder01Icon, PlusSignIcon, ShutDownIcon } from '@hugeicons/core-free-icons'
import {
  GlassButton,
  GlassButtonGroup,
  GlassButtonGroupItem,
  GlassTabs,
} from '@/components/liquid-glass'
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogFooter,
  GlassDialogTitle,
} from '@/components/liquid-glass/glass-dialog'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { toast } from '@/components/liquid-glass/glass-toast'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { RangeSlider } from '@/components/liquid-glass/controls/RangeSlider'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import { BrandMark } from '@/components/BrandMark'
import { FreedomPanel } from '@/components/FreedomPanel'
import { NovaAccountPanel } from '@/components/NovaAccountPanel'
import { ProviderForm } from '@/components/ProviderForm'
import { api, uploadBackground } from '@/lib/api'
import { ACCENT_COLOR, ACCENT_TINT, PERMISSION_ROWS } from '@/lib/data'
import { buildGlassFeel } from '@/lib/glass-feel'
import type {
  AccountBalance,
  ChatRecord,
  ConfirmState,
  Permissions,
  Provider,
  Runtime,
  Settings,
  StatePayload,
} from '@/types'

const MAX_BG_BYTES = 4 * 1024 * 1024 * 1024

function fmtBytes(n?: number): string {
  if (!n || n <= 0) return '—'
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`
}

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  state: StatePayload
  runtime: Runtime | null
  chat: ChatRecord | null
  refreshState: (silent?: boolean) => Promise<StatePayload | null>
  onAskConfirm: (confirm: ConfirmState) => void
  onShutdown: () => void | Promise<void>
  onPermissionChange: (key: keyof Permissions, value: boolean) => void
  onApprovalModeChange: (mode: 'auto' | 'confirm') => void
  onVisionChange: (value: boolean) => void
  onGlassTouchChange: (value: number) => void
  onLogout: () => void | Promise<void>
}

type Tab = 'account' | 'providers' | 'control' | 'appearance' | 'freedom' | 'advanced' | 'about'
type AdvMsg = { text: string; kind: '' | 'ok' | 'err' }

export function SettingsDialog({
  open,
  onOpenChange,
  state,
  runtime,
  chat,
  refreshState,
  onAskConfirm,
  onShutdown,
  onPermissionChange,
  onApprovalModeChange,
  onVisionChange,
  onGlassTouchChange,
  onLogout,
}: Props) {
  const [tab, setTab] = useState<Tab>('account')

  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    if (!open || !runtime || tab !== 'control') return
    setNow(Date.now() / 1000)
    const iv = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => window.clearInterval(iv)
  }, [open, runtime, tab])

  const running = !!runtime
  const runStatus = running ? runtime?.status || '运行中…' : '就绪'
  let statCalls = 0
  let statTools = 0
  let statElapsed = 0
  if (runtime) {
    statCalls = runtime.llm_calls || 0
    statTools = runtime.tool_calls || 0
    statElapsed = Math.max(0, now - (runtime.started || now))
  } else if (chat?.last_stats) {
    statCalls = chat.last_stats.llm_calls || 0
    statTools = chat.last_stats.tool_calls || 0
    statElapsed = chat.last_stats.elapsed || 0
  }
  const statElapsedText =
    statElapsed >= 60
      ? `${Math.floor(statElapsed / 60)}m${Math.round(statElapsed % 60)}s`
      : `${Math.round(statElapsed)}s`
  const [editing, setEditing] = useState<'new' | Provider | null>(null)
  const [testingId, setTestingId] = useState<string | null>(null)

  const [touch, setTouch] = useState(60)
  const touchRef = useRef({ saved: 60, pending: null as number | null, timer: 0, saving: false })
  const bgInputRef = useRef<HTMLInputElement | null>(null)
  const [bgUploading, setBgUploading] = useState(false)
  const [bgProgress, setBgProgress] = useState(0)
  const feel = buildGlassFeel(touch)

  const [maxSteps, setMaxSteps] = useState('40')
  const [temp, setTemp] = useState('')
  const [anthMax, setAnthMax] = useState('8192')
  const [shotSide, setShotSide] = useState('1600')
  const [workspace, setWorkspace] = useState('')
  const [sysProxy, setSysProxy] = useState(true)
  const [insecureTls, setInsecureTls] = useState(false)
  const [ultra, setUltra] = useState(false)
  const [advMsg, setAdvMsg] = useState<AdvMsg>({ text: '', kind: '' })
  const [savingAdv, setSavingAdv] = useState(false)

  const accountProvider = (() => {
    const providers = state.providers || []
    const activeId = state.active?.active_provider_id
    return providers.find((p) => p.id === activeId) || providers.find((p) => p.models?.length) || providers[0] || null
  })()
  const accountPid = accountProvider?.id || ''
  const [balance, setBalance] = useState<{ loading: boolean; data: AccountBalance | null; error: string }>({
    loading: false,
    data: null,
    error: '',
  })
  const balanceReqRef = useRef(0)

  async function loadBalance(pid: string) {
    const seq = ++balanceReqRef.current
    setBalance({ loading: true, data: null, error: '' })
    try {
      const r = await api<AccountBalance>(`/api/account/balance?provider_id=${encodeURIComponent(pid)}`)
      if (seq !== balanceReqRef.current) return
      if (r.ok) {
        setBalance({ loading: false, data: r, error: '' })
      } else {
        setBalance({ loading: false, data: null, error: r.error || '查询余额失败' })
      }
    } catch (e: any) {
      if (seq !== balanceReqRef.current) return
      setBalance({ loading: false, data: null, error: e?.message || '查询余额失败' })
    }
  }

  function fillAdvanced(s: Settings) {
    setMaxSteps(String(s.max_steps ?? 40))
    setTemp(s.temperature === null || s.temperature === undefined ? '' : String(s.temperature))
    setAnthMax(String(s.anthropic_max_tokens ?? 8192))
    setShotSide(String(s.screenshot_max_side ?? 1600))
    setWorkspace(s.workspace_dir ?? '')
    setSysProxy(s.use_system_proxy !== false)
    setInsecureTls(!!s.insecure_tls)
    setUltra(!!s.ultra)
    setAdvMsg({ text: '', kind: '' })
  }

  useEffect(() => {
    if (open) {
      balanceReqRef.current += 1
      setBalance({ loading: false, data: null, error: '' })
      setTab('account')
      setEditing(null)
      setTestingId(null)
      fillAdvanced(state.settings)
      const nextTouch = Math.min(100, Math.max(0, Math.round(Number(state.settings.glass_touch ?? 60))))
      const tr = touchRef.current
      if (tr.timer) {
        window.clearTimeout(tr.timer)
        tr.timer = 0
      }
      tr.pending = null
      tr.saved = nextTouch
      setTouch(nextTouch)
      setBgUploading(false)
      setBgProgress(0)
    }
    // 只在弹窗打开时同步一次，避免 5 秒轮询覆盖正在编辑的表单
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (!open || tab !== 'account' || !accountPid) return
    void loadBalance(accountPid)
    // 打开设置或切换回本页签时刷新一次；轮询刷新 state 不重复请求
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, tab, accountPid])

  /* ------------------------------ 背景与触感 ------------------------------ */
  /* 拖动过程中只让 RangeSlider 自己跟手渲染，不逐帧改父级 state、不逐帧发请求；
     停手/松手后合并成一次保存，并只刷新一次全局状态。 */
  function queueTouch(v: number) {
    const tr = touchRef.current
    tr.pending = v
    if (tr.timer) window.clearTimeout(tr.timer)
    tr.timer = window.setTimeout(() => {
      tr.timer = 0
      flushTouch()
    }, 160)
  }

  function flushTouch() {
    const tr = touchRef.current
    if (tr.timer) {
      window.clearTimeout(tr.timer)
      tr.timer = 0
    }
    if (tr.pending === null) return
    const v = tr.pending
    tr.pending = null
    void saveTouchNow(v)
  }

  async function saveTouchNow(v: number) {
    const tr = touchRef.current
    if (tr.saving) {
      tr.pending = v
      return
    }
    if (v === tr.saved) return
    tr.saving = true
    const previous = tr.saved
    setTouch(v)
    onGlassTouchChange(v)
    try {
      await api('/api/settings', { method: 'POST', body: { glass_touch: v } })
      tr.saved = v
    } catch (e: any) {
      setTouch(previous)
      onGlassTouchChange(previous)
      toast.error('保存 Liquid Glass 触感失败', { description: e?.message || '未知错误' })
    } finally {
      tr.saving = false
      if (tr.pending !== null) {
        const next = tr.pending
        tr.pending = null
        void saveTouchNow(next)
      }
    }
  }

  async function onPickBackground(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file || bgUploading) return
    const isImage = file.type.startsWith('image/') || /\.(jpe?g|png|webp|gif|bmp|avif)$/i.test(file.name)
    const isVideo = file.type.startsWith('video/') || /\.(mp4|webm|mov|m4v|ogv)$/i.test(file.name)
    if (!isImage && !isVideo) {
      toast.error('只支持图片或视频文件')
      return
    }
    if (file.size > MAX_BG_BYTES) {
      toast.error('背景文件过大（上限 4 GB）', { description: `${file.name} · ${fmtBytes(file.size)}` })
      return
    }
    setBgUploading(true)
    setBgProgress(0)
    try {
      await uploadBackground(file, setBgProgress)
      await refreshState(true)
      toast.success('背景已更新', { description: `${file.name} · ${fmtBytes(file.size)}` })
    } catch (err: any) {
      toast.error('背景上传失败', { description: err?.message || '未知错误' })
    } finally {
      setBgUploading(false)
      setBgProgress(0)
    }
  }

  async function clearBackground() {
    if (bgUploading) return
    try {
      await api('/api/background', { method: 'DELETE' })
      await refreshState(true)
      toast('已恢复默认背景')
    } catch (e: any) {
      toast.error('清除背景失败', { description: e?.message || '未知错误' })
    }
  }

  async function onProviderSaved(_prov: Provider) {
    const wasNew = editing === 'new'
    await refreshState(true)
    setEditing(null)
    toast.success(wasNew ? '提供商已保存' : '修改已保存')
  }

  async function testProvider(p: Provider) {
    if (testingId) return
    setTestingId(p.id)
    try {
      const r = await api<{ ok: boolean; models?: string[]; error?: string }>('/api/providers/test', {
        method: 'POST',
        body: { type: p.type, base_url: p.base_url, api_key: '', provider_id: p.id },
      })
      if (r.ok) {
        const models = r.models || []
        toast.success('连接成功', { description: `获取到 ${models.length} 个模型` })
        if (!p.models.length && models.length) {
          await api(`/api/providers/${p.id}`, { method: 'PUT', body: { models } })
          await refreshState(true)
        }
      } else {
        toast.error('连接失败', { description: r.error || '未知错误' })
      }
    } catch (e: any) {
      toast.error('连接失败', { description: e?.message || '未知错误' })
    } finally {
      setTestingId(null)
    }
  }

  function deleteProvider(p: Provider) {
    onAskConfirm({
      title: `删除提供商「${p.name}」？`,
      description: '对应的 API Key 也会一起删除；使用该提供商的会话需要重新选择模型。',
      confirmLabel: '删除提供商',
      destructive: true,
      action: async () => {
        try {
          await api(`/api/providers/${p.id}`, { method: 'DELETE' })
          await refreshState(true)
          if (editing && editing !== 'new' && editing.id === p.id) setEditing(null)
          toast('已删除提供商')
        } catch (e: any) {
          toast.error('删除失败', { description: e?.message || '未知错误' })
        }
      },
    })
  }

  async function saveAdvanced() {
    const numOr = (v: string, fallback: number) => {
      const n = Number(v)
      return Number.isFinite(n) && v.trim() !== '' ? n : fallback
    }
    let temperature: number | null = null
    if (temp.trim() !== '') {
      const t = Number(temp)
      if (!Number.isFinite(t)) {
        setAdvMsg({ text: '采样温度必须是数字，或留空使用模型默认值', kind: 'err' })
        return
      }
      temperature = t
    }
    const body = {
      max_steps: numOr(maxSteps, 40),
      temperature,
      anthropic_max_tokens: numOr(anthMax, 8192),
      screenshot_max_side: numOr(shotSide, 1600),
      workspace_dir: workspace.trim(),
      use_system_proxy: sysProxy,
      insecure_tls: insecureTls,
      ultra,
    }
    setSavingAdv(true)
    setAdvMsg({ text: '', kind: '' })
    try {
      const r = await api<{ settings: Settings }>('/api/settings', { method: 'POST', body })
      fillAdvanced(r.settings)
      setAdvMsg({ text: '已保存', kind: 'ok' })
      toast.success('高级设置已保存')
      await refreshState(true)
    } catch (e: any) {
      setAdvMsg({ text: e?.message || '保存失败', kind: 'err' })
    } finally {
      setSavingAdv(false)
    }
  }

  async function openDataDir() {
    try {
      await api('/api/open_data_dir', { method: 'POST', body: {} })
    } catch (e: any) {
      toast.error('无法打开数据目录', { description: e?.message || '未知错误' })
    }
  }

  function shutdown() {
    onAskConfirm({
      title: '彻底退出 AI Assistant？',
      description: '后台服务将停止，未完成的任务会中断；需要重新打开 AI Assistant 才能再次使用。',
      confirmLabel: '彻底退出',
      destructive: true,
      action: onShutdown,
    })
  }

  const active = state.active || { active_provider_id: null, active_model: null }

  return (
    <GlassDialog open={open} onOpenChange={onOpenChange}>
      <GlassDialogContent
        className="w-[min(46rem,calc(100%-2rem))]"
        tint={feel.dialogTint}
        blur={feel.dialogBlur}
        optics={feel.paneOptics}
      >
        <GlassDialogTitle>模型与设置</GlassDialogTitle>

        <GlassTabs
          aria-label="设置分区"
          size="md"
          value={tab}
          onValueChange={(v) => setTab(v as Tab)}
          options={[
            { value: 'account', label: '账号与余额' },
            { value: 'providers', label: '提供商' },
            { value: 'control', label: '权限与行为' },
            { value: 'appearance', label: '背景与触感' },
            { value: 'freedom', label: '自由度' },
            { value: 'advanced', label: '高级' },
            { value: 'about', label: '关于' },
          ]}
          className="self-start"
        />

        <div className="nova-scroll min-h-0 max-h-[62vh] overflow-x-hidden overflow-y-auto pr-2.5">
          <div key={tab} className="nova-tab-panel">
          {tab === 'account' && (() => {
            const p = accountProvider
            const accountPanel = state.account ? (
              <NovaAccountPanel account={state.account} state={state} refreshState={refreshState} onLogout={onLogout} />
            ) : null
            if (!p) {
              return (
                <div className="flex flex-col gap-4">
                  {accountPanel}
                  <div className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-6 text-center text-[13px] text-[#8c9aad]">
                    还没有配置模型提供商。请到「提供商」页签添加后，再来查看账号与余额。
                  </div>
                </div>
              )
            }
            const isCurrentActive = state.active?.active_provider_id === p.id
            const model = isCurrentActive ? state.active.active_model || p.models[0] || '—' : p.models[0] || '—'
            const typeLabel = p.type === 'anthropic' ? 'Anthropic 原生' : 'OpenAI 兼容'
            const keyLabel = p.has_key ? p.key_hint || '已保存' : '未填写'
            const rows = [
              { k: '账号提供商', v: p.name },
              { k: '接口类型', v: typeLabel },
              { k: '当前模型', v: model },
              { k: 'API Key', v: keyLabel },
              { k: '本地用户', v: `${state.system.user || '—'}${state.system.admin ? '（管理员）' : '（标准用户）'}` },
              { k: '可用模型', v: `${(p.models || []).length} 个` },
            ]
            const data = balance.data
            const balances = data?.balances || []
            const timeText = data?.fetched_at
              ? new Date(data.fetched_at * 1000).toLocaleTimeString('zh-CN', { hour12: false })
              : ''
            return (
              <div className="flex flex-col gap-4">
                {accountPanel}
                <section className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4">
                  <div className="flex items-center gap-2">
                    <span className="text-[14px] font-semibold text-[#eef2f7]">模型提供商账号信息</span>
                    {isCurrentActive && (
                      <span className="rounded-full border border-[#3f6d8e]/60 bg-[#13334a]/40 px-2 py-0.5 text-[11px] text-[#b6d4ea]">
                        当前激活
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
                    以下为当前模型提供商的账号信息；AI Assistant 本地账号与当前系统账号绑定，数据独立保存，API Key 仅以掩码显示。
                  </p>
                  <div className="mt-3.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {rows.map((row) => (
                      <div
                        key={row.k}
                        className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2"
                      >
                        <span className="shrink-0 text-[12px] text-[#8492a5]">{row.k}</span>
                        <span className="min-w-0 truncate text-right text-[12.5px] text-[#dbe4ee]" title={row.v}>
                          {row.v}
                        </span>
                      </div>
                    ))}
                    <div className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2 sm:col-span-2">
                      <span className="shrink-0 text-[12px] text-[#8492a5]">Base URL</span>
                      <span className="min-w-0 truncate text-right font-mono text-[12px] text-[#cbd6e3]" title={p.base_url}>
                        {p.base_url}
                      </span>
                    </div>
                  </div>
                </section>

                <section className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-[14px] font-semibold text-[#eef2f7]">API Key 剩余额度</div>
                      <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
                        向 {p.name} 查询当前 Key 的余额，仅读取账户信息，不消耗模型 token。
                      </p>
                    </div>
                    <GlassButton
                      size="sm"
                      tint={feel.buttonTint}
                      disabled={balance.loading}
                      onClick={() => void loadBalance(p.id)}
                    >
                      {balance.loading ? '查询中…' : '刷新余额'}
                    </GlassButton>
                  </div>

                  <div className="mt-4">
                    {balance.loading && (
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3 text-[13px] text-[#93a1b3]">
                        正在查询余额…
                      </div>
                    )}
                    {!balance.loading && balance.error && (
                      <div className="rounded-xl border border-[#6b3a3a]/60 bg-[#3a1f1f]/30 px-3.5 py-3 text-[12.5px] leading-relaxed text-[#e6b0b0]">
                        查询失败：{balance.error}
                      </div>
                    )}
                    {!balance.loading && !balance.error && data?.supported === false && (
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3 text-[12.5px] leading-relaxed text-[#9aa8ba]">
                        {data.message || '当前提供商暂不支持余额查询。'}
                      </div>
                    )}
                    {!balance.loading && !balance.error && data?.supported && (
                      <>
                        {balances.length > 0 ? (
                          <div className="grid gap-2.5 sm:grid-cols-2">
                            {balances.map((b) => (
                              <div key={b.currency} className="rounded-2xl border border-white/10 bg-[#070b11]/50 px-4 py-3.5">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="text-[11.5px] tracking-[0.06em] text-[#8492a5]">
                                    {b.currency === 'CNY' ? '人民币 · CNY' : b.currency === 'USD' ? '美元 · USD' : b.currency}
                                  </span>
                                  <span
                                    className={`rounded-full border px-2 py-0.5 text-[11px] ${
                                      data.is_available
                                        ? 'border-[#3f6d8e]/60 bg-[#13334a]/40 text-[#b6d4ea]'
                                        : 'border-[#6b3a3a]/60 bg-[#3a1f1f]/30 text-[#e6b0b0]'
                                    }`}
                                  >
                                    {data.is_available ? '余额可用' : '余额不足'}
                                  </span>
                                </div>
                                <div className="mt-2 text-[28px] leading-none font-semibold tracking-[-0.02em] tabular-nums text-[#eef2f7]">
                                  {b.total}
                                </div>
                                <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[12px] text-[#8492a5]">
                                  <span>
                                    充值余额 <span className="tabular-nums text-[#cbd6e3]">{b.topped_up}</span>
                                  </span>
                                  <span>
                                    赠金余额 <span className="tabular-nums text-[#cbd6e3]">{b.granted}</span>
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3 text-[13px] text-[#93a1b3]">
                            接口未返回余额明细。
                          </div>
                        )}
                        <p className="mt-3 text-[11.5px] leading-relaxed text-[#7f8da0]">
                          {timeText ? `更新于 ${timeText} · ` : ''}
                          余额数据来自 {p.name} 的余额接口，仅供参考，以提供商控制台为准。
                        </p>
                      </>
                    )}
                    {!balance.loading && !balance.error && !data && (
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3 text-[13px] text-[#93a1b3]">
                        点击「刷新余额」查询 API Key 剩余额度。
                      </div>
                    )}
                  </div>
                </section>
              </div>
            )
          })()}

          {tab === 'providers' && (
            <div>
              {editing ? (
                <div className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4 sm:p-5">
                  <ProviderForm
                    key={editing === 'new' ? 'new' : editing.id}
                    mode="settings"
                    existing={editing === 'new' ? null : editing}
                    onSaved={onProviderSaved}
                    onCancel={() => setEditing(null)}
                  />
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-[14px] font-semibold text-[#eef2f7]">模型提供商</div>
                      <div className="mt-0.5 text-[12.5px] text-[#8492a5]">
                        接入你自己的接口；当前激活的提供商与模型会显示在这里。
                      </div>
                    </div>
                    <GlassButton
                      size="md"
                      material="tinted"
                      className={ACCENT_TINT}
                      icon={<HugeiconsIcon icon={PlusSignIcon} />}
                      iconPosition="start"
                      onClick={() => setEditing('new')}
                    >
                      添加提供商
                    </GlassButton>
                  </div>

                  {state.providers.length === 0 ? (
                    <div className="mt-4 rounded-2xl border border-white/10 bg-[#0a0f16]/35 px-4 py-6 text-center text-[13px] text-[#8c9aad]">
                      还没有配置任何提供商，点右上角「添加提供商」开始。
                    </div>
                  ) : (
                    <div className="mt-3.5 flex flex-col gap-2">
                      {state.providers.map((p) => {
                        const isCur = p.id === active.active_provider_id
                        const curModel = isCur ? active.active_model || '' : ''
                        const busy = testingId === p.id
                        return (
                          <div
                            key={p.id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-3.5 py-3"
                          >
                            <div className="min-w-0 flex-1 basis-[15rem]">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-[14px] font-semibold text-[#eef2f7]">{p.name}</span>
                                <span className="rounded-full border border-white/10 px-2 py-0.5 text-[11px] text-[#9fb0c4]">
                                  {p.type === 'anthropic' ? 'Anthropic 原生' : 'OpenAI 兼容'}
                                </span>
                                {isCur && (
                                  <span className="rounded-full border border-[#3f6d8e]/60 bg-[#13334a]/40 px-2 py-0.5 text-[11px] text-[#b6d4ea]">
                                    当前{curModel ? ` · ${curModel}` : ''}
                                  </span>
                                )}
                              </div>
                              <div className="mt-1 text-[12px] leading-relaxed break-all text-[#8492a5]">
                                {p.base_url} · {(p.models || []).length} 个模型 · Key {p.has_key ? p.key_hint || '已保存' : '未填'}
                              </div>
                            </div>
                            <GlassButtonGroup aria-label={`${p.name} 操作`} size="sm">
                              <GlassButtonGroupItem onClick={() => setEditing(p)}>编辑</GlassButtonGroupItem>
                              <GlassButtonGroupItem disabled={busy || !!testingId} onClick={() => void testProvider(p)}>
                                {busy ? '测试中…' : '测试'}
                              </GlassButtonGroupItem>
                              <GlassButtonGroupItem onClick={() => deleteProvider(p)}>删除</GlassButtonGroupItem>
                            </GlassButtonGroup>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {tab === 'control' && (() => {
            const perms = state.settings.permissions || {
              files: false,
              shell: false,
              computer: false,
              network: false,
            }
            return (
              <div className="flex flex-col gap-4">
                <section>
                  <div className="mb-2.5 flex items-center justify-between gap-3">
                    <div className="text-[11.5px] font-medium tracking-[0.08em] text-[#8593a6]">授权</div>
                    <span className="inline-flex min-w-0 items-center gap-1.5 text-[11.5px] text-[#8c9aad]" title={runStatus}>
                      <span
                        aria-hidden
                        className={`size-1.5 shrink-0 rounded-full ${running ? 'bg-[#8ec3ed]' : 'bg-[#8fb9a4]'}`}
                      />
                      <span className="truncate">{runStatus}</span>
                    </span>
                  </div>
                  <div className="flex flex-col gap-3.5">
                    {PERMISSION_ROWS.map((row) => (
                      <Switch
                        key={row.key}
                        size="md"
                        color={ACCENT_COLOR}
                        label={row.label}
                        description={row.desc}
                        checked={!!perms[row.key]}
                        onChange={(checked) => onPermissionChange(row.key, checked)}
                        refraction={feel.switchRefraction}
                        lensScale={feel.switchLensScale}
                        knobBounce={feel.switchKnobBounce}
                      />
                    ))}
                  </div>
                </section>

                <section className="border-t border-white/10 pt-4">
                  <div className="mb-2.5 text-[11.5px] font-medium tracking-[0.08em] text-[#8593a6]">行为</div>
                  <GlassSelect
                    label="确认模式"
                    className="w-full"
                    options={[
                      { value: 'auto', label: '完全自主' },
                      { value: 'confirm', label: '敏感操作需确认' },
                    ]}
                    value={state.settings.approval_mode || 'auto'}
                    onValueChange={(v) => {
                      if (v === 'auto' || v === 'confirm') onApprovalModeChange(v)
                    }}
                  />
                  <div className="mt-4">
                    <Switch
                      size="md"
                      color={ACCENT_COLOR}
                      label="视觉输入"
                      description="把截图作为图片发给模型（需多模态模型）"
                      checked={!!state.settings.vision}
                      onChange={(value) => onVisionChange(value)}
                      refraction={feel.switchRefraction}
                      lensScale={feel.switchLensScale}
                      knobBounce={feel.switchKnobBounce}
                    />
                  </div>
                </section>

                <section className="border-t border-white/10 pt-4">
                  <div className="mb-2.5 text-[11.5px] font-medium tracking-[0.08em] text-[#8593a6]">本轮统计</div>
                  <div className="grid grid-cols-3 gap-2">
                    {[
                      { label: '模型调用', value: String(statCalls) },
                      { label: '工具调用', value: String(statTools) },
                      { label: '运行耗时', value: statElapsedText },
                    ].map((s) => (
                      <div key={s.label} className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-3 py-2.5">
                        <div className="text-[19px] leading-none font-semibold tracking-[-0.02em] tabular-nums text-[#eef2f7]">
                          {s.value}
                        </div>
                        <div className="mt-1.5 text-[11.5px] text-[#8492a5]">{s.label}</div>
                      </div>
                    ))}
                  </div>
                </section>

                <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                  授权、确认模式与视觉输入修改后立即生效；本轮统计显示当前任务最近一轮的模型调用、工具调用与耗时。
                </p>
              </div>
            )
          })()}

          {tab === 'appearance' && (() => {
            const bg = state.settings.background || { kind: 'none' as const }
            const bgSrc = bg.kind !== 'none' && bg.file ? `/api/background/media?v=${bg.version ?? 0}` : ''
            return (
              <div className="flex flex-col gap-3">
                <section className="flex flex-col gap-2">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <div className="text-[14px] font-semibold text-[#eef2f7]">自定义背景</div>
                    <div className="text-[11.5px] text-[#7f8da0]">图片 / 视频 · 最大 4 GB · 仅存本机</div>
                  </div>
                  <div className="flex flex-wrap gap-3.5">
                    <div className="relative h-[100px] w-[206px] shrink-0 overflow-hidden rounded-2xl border border-white/10 bg-[#07090c]">
                      {bg.kind === 'image' && bgSrc && (
                        <img src={bgSrc} alt="" draggable={false} className="h-full w-full object-cover select-none" />
                      )}
                      {bg.kind === 'video' && bgSrc && (
                        <video
                          key={bgSrc}
                          src={bgSrc}
                          muted
                          loop
                          autoPlay
                          playsInline
                          preload="auto"
                          className="h-full w-full object-cover"
                        />
                      )}
                      {bg.kind === 'none' && (
                        <div className="flex h-full items-center justify-center text-[12px] text-[#7f8da0]">
                          默认深色动态背景
                        </div>
                      )}
                    </div>
                    <div className="flex min-w-0 flex-1 basis-[15rem] flex-col gap-2.5">
                      <div className="text-[12.5px] leading-relaxed break-all text-[#93a1b3]">
                        {bg.kind === 'none'
                          ? '当前：默认深色动态背景'
                          : `当前：${bg.name || (bg.kind === 'video' ? '视频背景' : '图片背景')} · ${fmtBytes(bg.size)}`}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          ref={bgInputRef}
                          type="file"
                          accept="image/*,video/*"
                          className="hidden"
                          onChange={(e) => void onPickBackground(e)}
                        />
                        <GlassButton
                          size="md"
                          tint={feel.buttonTint}
                          disabled={bgUploading}
                          onClick={() => {
                            if (!bgUploading) bgInputRef.current?.click()
                          }}
                        >
                          {bgUploading ? `上传中 ${bgProgress}%` : bg.kind === 'none' ? '选择图片或视频' : '更换背景'}
                        </GlassButton>
                        <GlassButton
                          size="md"
                          tint={feel.buttonTint}
                          disabled={bgUploading || bg.kind === 'none'}
                          onClick={() => void clearBackground()}
                        >
                          清除背景
                        </GlassButton>
                      </div>
                      {bgUploading ? (
                        <div className="flex items-center gap-2.5">
                          <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/10">
                            <div className="h-full rounded-full bg-[#5b9bd5]" style={{ width: `${bgProgress}%` }} />
                          </div>
                          <span className="w-9 text-right text-[11.5px] text-[#9fb0c4]">{bgProgress}%</span>
                        </div>
                      ) : (
                        <div className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                          支持 JPG / PNG / WebP / GIF / AVIF 与 MP4 / WebM / MOV 等；视频静音循环播放，大文件流式上传并保存在本机 data/background。
                        </div>
                      )}
                    </div>
                  </div>
                </section>

                <div className="h-px bg-white/8" />

                <section className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <div className="text-[14px] font-semibold text-[#eef2f7]">Liquid Glass</div>
                    <div className="text-[11.5px] text-[#7f8da0]">0 柔雾克制 · 60 默认 · 100 原生苹果</div>
                  </div>
                  <div
                    className="pt-1"
                    onPointerUp={flushTouch}
                    onPointerCancel={flushTouch}
                    onKeyUp={flushTouch}
                    onBlur={flushTouch}
                  >
                    <RangeSlider
                      label="玻璃触感"
                      value={touch}
                      onChange={queueTouch}
                      min={0}
                      max={100}
                      step={1}
                      color={ACCENT_COLOR}
                      size="md"
                      theme="dark"
                      {...feel.slider}
                    />
                  </div>
                  <p className="text-[12px] leading-normal text-[#8492a5]">
                    数值越大，玻璃越清透，边缘折射、色散、高光与按压回弹越强，越接近原生 Apple Liquid Glass。松手即保存，作用于输入框、弹窗、通知、开关、复选框、清透按钮与滑块本身；标签页与下拉框的材质由组件内部固定，不随此值变化。
                  </p>
                </section>
              </div>
            )
          })()}

          {tab === 'freedom' && (
            <FreedomPanel
              settings={state.settings}
              plugins={state.plugins || []}
              toolLabels={state.tool_labels}
              refreshState={refreshState}
              onAskConfirm={onAskConfirm}
              feel={feel}
            />
          )}

          {tab === 'advanced' && (
            <div className="flex flex-col gap-3.5">
              <p className="text-[12.5px] leading-relaxed text-[#8492a5]">
                这些参数对本机所有会话生效，保存后会立即用于新请求；留空表示使用默认值。
              </p>

              <div className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-3.5">
                <Switch
                  size="md"
                  color={ACCENT_COLOR}
                  label="Ultra 模型超频"
                  description="为复杂任务注入 Ultra 提示词，鼓励模型充分思考与使用工具。"
                  checked={ultra}
                  onChange={setUltra}
                  refraction={feel.switchRefraction}
                  lensScale={feel.switchLensScale}
                  knobBounce={feel.switchKnobBounce}
                />
                <div className="mt-3 border-t border-white/8 pt-2.5 text-[12px] leading-relaxed text-[#c7b18f]">
                  <div>1. 简单任务千万不要打开，否则会增加不必要的 token 消耗。</div>
                  <div>2. 更适合复杂任务时打开，这样基本能一次过。</div>
                </div>
                <p className="mt-1.5 text-[11.5px] leading-normal text-[#7f8da0]">
                  开启后仅把 Ultra 提示词作为纯文本注入系统上下文，不会把任何图片发给模型；点击下方「保存高级设置」后生效。
                </p>
              </div>

              <div className="grid gap-x-3.5 gap-y-3.5 sm:grid-cols-2">
                <div className="flex flex-col gap-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">最大步数（max_steps）</span>
                  <GlassInput
                    size="md"
                    className="w-full"
                    tint={feel.inputTint}
                    blur={feel.inputBlur}
                    optics={feel.optics}
                    aria-label="最大步数"
                    inputMode="numeric"
                    value={maxSteps}
                    onValueChange={(v) => setMaxSteps(String(v ?? ''))}
                  />
                </div>
                <div className="flex flex-col gap-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">采样温度（留空用模型默认）</span>
                  <GlassInput
                    size="md"
                    className="w-full"
                    tint={feel.inputTint}
                    blur={feel.inputBlur}
                    optics={feel.optics}
                    aria-label="采样温度"
                    inputMode="decimal"
                    placeholder="留空使用模型默认值"
                    value={temp}
                    onValueChange={(v) => setTemp(String(v ?? ''))}
                  />
                </div>
                <div className="flex flex-col gap-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">Anthropic 最大输出 tokens</span>
                  <GlassInput
                    size="md"
                    className="w-full"
                    tint={feel.inputTint}
                    blur={feel.inputBlur}
                    optics={feel.optics}
                    aria-label="Anthropic 最大输出 tokens"
                    inputMode="numeric"
                    value={anthMax}
                    onValueChange={(v) => setAnthMax(String(v ?? ''))}
                  />
                </div>
                <div className="flex flex-col gap-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">截图最长边（像素）</span>
                  <GlassInput
                    size="md"
                    className="w-full"
                    tint={feel.inputTint}
                    blur={feel.inputBlur}
                    optics={feel.optics}
                    aria-label="截图最长边"
                    inputMode="numeric"
                    value={shotSide}
                    onValueChange={(v) => setShotSide(String(v ?? ''))}
                  />
                </div>
                <div className="flex flex-col gap-2 sm:col-span-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">工作目录（留空使用默认工作区）</span>
                  <GlassInput
                    size="md"
                    className="w-full"
                    tint={feel.inputTint}
                    blur={feel.inputBlur}
                    optics={feel.optics}
                    aria-label="工作目录"
                    placeholder="例如 D:\AI-Assistant-Workspace"
                    spellCheck={false}
                    value={workspace}
                    onValueChange={(v) => setWorkspace(String(v ?? ''))}
                  />
                </div>
              </div>

              <div className="flex flex-col gap-2.5">
                <Checkbox
                  size="md"
                  color={ACCENT_COLOR}
                  swell={feel.checkboxSwell}
                  label="遵循系统代理（HTTP_PROXY / HTTPS_PROXY）"
                  checked={sysProxy}
                  onChange={setSysProxy}
                />
                <Checkbox
                  size="md"
                  color={ACCENT_COLOR}
                  swell={feel.checkboxSwell}
                  label="跳过 TLS 证书校验（不安全，仅用于自签本地服务）"
                  checked={insecureTls}
                  onChange={setInsecureTls}
                />
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <GlassButton
                  size="md"
                  material="tinted"
                  className={ACCENT_TINT}
                  disabled={savingAdv}
                  onClick={() => void saveAdvanced()}
                >
                  {savingAdv ? '保存中…' : '保存高级设置'}
                </GlassButton>
                {advMsg.text && (
                  <span
                    className={`text-[13px] ${advMsg.kind === 'ok' ? 'text-[#a6d2bd]' : 'text-[#e6a8a8]'}`}
                    role="status"
                  >
                    {advMsg.text}
                  </span>
                )}
              </div>
            </div>
          )}

          {tab === 'about' && (
            <div className="flex flex-col gap-4">
              <div className="flex items-start gap-3.5">
                <span className="flex size-11 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#eef3f9]">
                  <BrandMark size={23} />
                </span>
                <div>
                  <div className="text-[15px] font-semibold text-[#f1f5f9]">AI Assistant {state.version}</div>
                  <p className="mt-1 text-[13px] leading-relaxed text-[#93a1b3]">
                    运行在你这台电脑上的自控 AI Agent（支持 Windows、macOS 与 Linux，Android / iOS 可连接使用）。不内置任何模型，所有模型请求只发往你自己配置的提供商接口。
                    <br />
                    AI Assistant 以当前标准用户权限运行，不请求管理员提权；文件、终端、网页与系统操作全部在本机完成。
                  </p>
                </div>
              </div>

              <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#0a0f16]/45">
                {[
                  { k: '数据目录', v: state.system.data_dir || '—' },
                  { k: '工作区', v: state.system.workspace || '—' },
                  { k: '当前用户', v: state.system.user || '—' },
                  { k: '本地端口', v: String(state.system.port ?? '—') },
                ].map((row, i) => (
                  <div
                    key={row.k}
                    className={`flex flex-col gap-1 px-3.5 py-2.5 sm:flex-row sm:items-baseline sm:gap-4 ${
                      i ? 'border-t border-white/8' : ''
                    }`}
                  >
                    <span className="w-20 shrink-0 text-[12px] text-[#8492a5]">{row.k}</span>
                    <span className="font-mono text-[12px] leading-relaxed break-all text-[#cbd6e3]">{row.v}</span>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <GlassButton
                  size="md"
                  tint={feel.buttonTint}
                  icon={<HugeiconsIcon icon={Folder01Icon} />}
                  iconPosition="start"
                  onClick={() => void openDataDir()}
                >
                  打开数据目录
                </GlassButton>
                <GlassButton
                  size="md"
                  material="tinted"
                  className="bg-[#7a3a3a] text-white"
                  icon={<HugeiconsIcon icon={ShutDownIcon} />}
                  iconPosition="start"
                  onClick={shutdown}
                >
                  彻底退出 AI Assistant
                </GlassButton>
              </div>

              <p className="text-[12px] leading-relaxed text-[#7f8da0]">
                API Key 经系统安全加密（Windows DPAPI / macOS 与 Linux AES-256-GCM）后只保存在本机账号目录的 providers.json；聊天记录也只保存在本机。
              </p>
            </div>
          )}
          </div>
        </div>

        <GlassDialogFooter>
          <GlassDialogClose>关闭</GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}