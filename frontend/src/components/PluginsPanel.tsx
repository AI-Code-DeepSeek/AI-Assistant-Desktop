'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { PlusSignIcon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { toast } from '@/components/liquid-glass/glass-toast'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import { api } from '@/lib/api'
import { ACCENT_COLOR, ACCENT_TINT } from '@/lib/data'
import type { GlassFeel } from '@/lib/glass-feel'
import type { ConfirmState, Plugin, StatePayload } from '@/types'

const TEXTAREA_CLASS =
  'nova-scroll w-full resize-y rounded-xl border border-white/12 bg-[#0a0f16]/55 px-3 py-2.5 text-[13px] leading-relaxed text-[#e7eef7] outline-none transition-colors placeholder:text-[#6f7d90] focus:border-[#5b9bd5]/65'

const DEFAULT_TOOL_PARAMS = JSON.stringify(
  {
    type: 'object',
    properties: {
      text: { type: 'string', description: '要处理的文本' },
    },
    required: ['text'],
  },
  null,
  2,
)

type PluginDraft = {
  isNew: boolean
  id: string
  name: string
  description: string
  prompt: string
  enabled: boolean
  hasTool: boolean
  toolName: string
  toolLabel: string
  toolDesc: string
  toolCommand: string
  toolParams: string
  toolTimeout: string
}

type Props = {
  plugins: Plugin[]
  refreshState: (silent?: boolean) => Promise<StatePayload | null>
  onAskConfirm: (confirm: ConfirmState) => void
  feel: GlassFeel
}

function newDraft(): PluginDraft {
  const suffix = `${Date.now().toString(36).slice(-4)}${Math.random().toString(36).slice(2, 5)}`
  return {
    isNew: true,
    id: `plugin-${suffix}`,
    name: '',
    description: '',
    prompt: '',
    enabled: true,
    hasTool: false,
    toolName: `my_tool_${suffix.slice(-4)}`,
    toolLabel: '',
    toolDesc: '',
    toolCommand: '',
    toolParams: DEFAULT_TOOL_PARAMS,
    toolTimeout: '30',
  }
}

function draftFromPlugin(p: Plugin): PluginDraft {
  const t = p.tool
  return {
    isNew: false,
    id: p.id,
    name: p.name,
    description: p.description || '',
    prompt: p.prompt || '',
    enabled: p.enabled,
    hasTool: !!t,
    toolName: t?.name || '',
    toolLabel: t?.label || '',
    toolDesc: t?.description || '',
    toolCommand: t?.command || '',
    toolParams: t ? JSON.stringify(t.parameters || { type: 'object', properties: {} }, null, 2) : DEFAULT_TOOL_PARAMS,
    toolTimeout: String(t?.timeout ?? 30),
  }
}

function validateDraft(d: PluginDraft): string {
  if (!d.name.trim()) return '请填写插件名称'
  if (!/^[a-z][a-z0-9_-]{1,31}$/.test(d.id.trim())) {
    return '插件 ID 需为 2–32 位小写字母、数字、- 或 _，且以字母开头'
  }
  if (d.name.trim().length > 60) return '插件名称上限 60 字符'
  if (d.description.trim().length > 300) return '插件简介上限 300 字符'
  if (d.hasTool) {
    if (!/^[a-z][a-z0-9_]{2,39}$/.test(d.toolName.trim())) {
      return '工具名需为 3–40 位小写字母、数字或下划线，并以字母开头'
    }
    if (!d.toolDesc.trim()) return '请填写工具说明，让模型知道什么时候该调用它'
    if (!d.toolCommand.trim()) return '请填写终端命令模板'
    try {
      const obj = JSON.parse(d.toolParams || '{}')
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return '参数 Schema 必须是 JSON 对象'
    } catch {
      return '参数 Schema 不是合法的 JSON'
    }
    const timeout = Number(d.toolTimeout)
    if (!Number.isFinite(timeout) || timeout < 1 || timeout > 600) return '命令超时需在 1–600 秒之间'
  }
  return ''
}

function Field({ label, children, className = '' }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <span className="text-[12px] font-medium text-[#cfdae7]">{label}</span>
      {children}
    </div>
  )
}

export function PluginsPanel({ plugins, refreshState, onAskConfirm, feel }: Props) {
  const [draft, setDraft] = useState<PluginDraft | null>(null)
  const [pluginErr, setPluginErr] = useState('')
  const [savingPlugin, setSavingPlugin] = useState(false)
  const [busyId, setBusyId] = useState('')
  const [installOpen, setInstallOpen] = useState(false)
  const [installClosing, setInstallClosing] = useState(false)
  const [installSpec, setInstallSpec] = useState('')
  const [installErr, setInstallErr] = useState('')
  const [installing, setInstalling] = useState(false)
  const [draftClosing, setDraftClosing] = useState(false)
  const installTimerRef = useRef<number | null>(null)
  const draftTimerRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (installTimerRef.current) window.clearTimeout(installTimerRef.current)
      if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current)
    }
  }, [])

  function clearInstallExit() {
    if (installTimerRef.current) {
      window.clearTimeout(installTimerRef.current)
      installTimerRef.current = null
    }
    setInstallClosing(false)
  }

  function clearDraftExit() {
    if (draftTimerRef.current) {
      window.clearTimeout(draftTimerRef.current)
      draftTimerRef.current = null
    }
    setDraftClosing(false)
  }

  function closeDraft() {
    if (!draft || draftClosing) return
    setDraftClosing(true)
    draftTimerRef.current = window.setTimeout(() => {
      setDraft(null)
      setDraftClosing(false)
      setPluginErr('')
      draftTimerRef.current = null
    }, 240)
  }

  function animateCloseInstall(resetSpec = false) {
    if (installTimerRef.current) window.clearTimeout(installTimerRef.current)
    setInstallClosing(true)
    installTimerRef.current = window.setTimeout(() => {
      setInstallOpen(false)
      setInstallClosing(false)
      setInstallErr('')
      if (resetSpec) setInstallSpec('')
      installTimerRef.current = null
    }, 240)
  }

  function openNewPlugin() {
    clearInstallExit()
    clearDraftExit()
    setPluginErr('')
    setInstallOpen(false)
    setInstallErr('')
    setDraft(newDraft())
  }

  function openEditPlugin(p: Plugin) {
    clearInstallExit()
    clearDraftExit()
    setPluginErr('')
    setInstallOpen(false)
    setInstallErr('')
    setDraft(draftFromPlugin(p))
  }

  function openAddPlugin() {
    clearInstallExit()
    clearDraftExit()
    setDraft(null)
    setPluginErr('')
    setInstallErr('')
    setInstallOpen(true)
  }

  function closeAddPlugin() {
    if (installing) return
    animateCloseInstall(true)
  }

  async function submitAddPlugin() {
    const spec = installSpec.trim()
    if (!spec) {
      setInstallErr('请输入插件地址、插件名称，或 @作者/作品@版本号')
      return
    }
    if (installing) return
    setInstalling(true)
    setInstallErr('')
    try {
      const res: any = await api('/api/plugins/install', { method: 'POST', body: { spec } })
      const installed: Plugin[] = Array.isArray(res?.installed) ? res.installed : res?.plugin ? [res.plugin] : []
      const warnings: string[] = Array.isArray(res?.warnings) ? res.warnings : []
      await refreshState(true)
      animateCloseInstall(true)
      const first = installed[0]
      const title = installed.length > 1
        ? `已添加 ${installed.length} 个插件`
        : first ? `插件「${first.name}」已添加` : '插件已添加'
      if (warnings.length) {
        toast(title, { description: warnings.join('；') })
      } else {
        toast.success(title)
      }
    } catch (e: any) {
      setInstallErr(e?.message || '添加插件失败')
    } finally {
      setInstalling(false)
    }
  }

  function updateDraft(patch: Partial<PluginDraft>) {
    setPluginErr('')
    setDraft((d) => (d ? { ...d, ...patch } : d))
  }

  function toggleToolOption(value: boolean) {
    setPluginErr('')
    setDraft((d) => {
      if (!d) return d
      if (value && !d.toolCommand.trim()) {
        return {
          ...d,
          hasTool: true,
          toolLabel: d.toolLabel || '我的工具',
          toolDesc: d.toolDesc || '把输入文本原样输出（示例工具，可按需要修改）',
          toolCommand: d.toolCommand || 'Write-Output ("结果：" + {{text}})',
          toolParams: d.toolParams || DEFAULT_TOOL_PARAMS,
        }
      }
      return { ...d, hasTool: value }
    })
  }

  async function savePlugin() {
    if (!draft || savingPlugin) return
    const err = validateDraft(draft)
    if (err) {
      setPluginErr(err)
      return
    }
    let parameters: Record<string, unknown> | undefined
    if (draft.hasTool) {
      try {
        parameters = JSON.parse(draft.toolParams || '{}')
      } catch {
        setPluginErr('参数 Schema 不是合法的 JSON')
        return
      }
    }
    const body = {
      id: draft.id.trim(),
      name: draft.name.trim(),
      description: draft.description.trim(),
      enabled: draft.enabled,
      prompt: draft.prompt,
      tool: draft.hasTool
        ? {
            name: draft.toolName.trim(),
            label: draft.toolLabel.trim() || draft.name.trim(),
            description: draft.toolDesc.trim(),
            command: draft.toolCommand,
            parameters,
            timeout: Number(draft.toolTimeout),
          }
        : null,
    }
    setSavingPlugin(true)
    setPluginErr('')
    try {
      await api('/api/plugins', { method: 'POST', body })
      toast.success(draft.isNew ? '插件已创建' : '插件已保存')
      closeDraft()
      await refreshState(true)
    } catch (e: any) {
      setPluginErr(e?.message || '保存插件失败')
    } finally {
      setSavingPlugin(false)
    }
  }

  async function togglePlugin(p: Plugin, enabled: boolean) {
    if (busyId) return
    setBusyId(p.id)
    try {
      await api(`/api/plugins/${encodeURIComponent(p.id)}`, { method: 'PATCH', body: { enabled } })
      await refreshState(true)
    } catch (e: any) {
      toast.error('切换插件状态失败', { description: e?.message || '未知错误' })
      await refreshState(true)
    } finally {
      setBusyId('')
    }
  }

  function deletePlugin(p: Plugin) {
    onAskConfirm({
      title: `删除插件「${p.name}」？`,
      description: p.tool
        ? `插件提示词与自定义工具「${p.tool.name}」会一起删除，无法恢复。`
        : '插件的提示词与配置会一起删除，无法恢复。',
      confirmLabel: '删除插件',
      destructive: true,
      action: async () => {
        try {
          await api(`/api/plugins/${encodeURIComponent(p.id)}`, { method: 'DELETE' })
          if (draft && draft.id === p.id) closeDraft()
          await refreshState(true)
          toast('插件已删除')
        } catch (e: any) {
          toast.error('删除插件失败', { description: e?.message || '未知错误' })
        }
      },
    })
  }

  return (
    <div className="flex flex-col gap-3.5">
      <p className="text-[12.5px] leading-relaxed text-[#8492a5]">
        万物皆插件：每个插件都可以携带提示词，也可以同时注册一个终端工具（Windows PowerShell / macOS zsh / Linux bash）。
        插件修改即时生效，保存后会自动进入「自由度」的工具开关清单；标准用户与禁止提权的硬边界仍然有效。
      </p>

      <section className="flex flex-col gap-3 rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-3.5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[13px] font-medium text-[#dfe6ef]">本地插件</span>
              <span className="rounded-full border border-white/10 px-2 py-0.5 text-[10.5px] tabular-nums text-[#8fa3bb]">
                {plugins.length} 个
              </span>
            </div>
            <p className="mt-0.5 max-w-[30rem] text-[11.5px] leading-relaxed text-[#8492a5]">
              可以只写一段提示词，也可以顺便注册一个本地工具；也可以直接把 JSON 文件放进 data/plugins，AI Assistant 无需重启就会读取。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <GlassButton
              size="sm"
              tint={feel.buttonTint}
              onClick={openAddPlugin}
            >
              添加插件
            </GlassButton>
            <GlassButton
              size="sm"
              material="tinted"
              className={ACCENT_TINT}
              icon={<HugeiconsIcon icon={PlusSignIcon} />}
              iconPosition="start"
              onClick={openNewPlugin}
            >
              新建插件
            </GlassButton>
          </div>
        </div>

        {plugins.length === 0 && !draft && !installOpen && (
          <div className="rounded-xl border border-dashed border-white/10 bg-[#0a0f16]/25 px-4 py-5 text-center text-[12.5px] leading-relaxed text-[#8492a5]">
            还没有插件。点击右上角「添加插件」输入插件地址或名称，或点「新建插件」自己写一段提示词 / 注册一个本地工具。
          </div>
        )}

        {installOpen && (
          <div
            data-closing={installClosing ? 'true' : 'false'}
            aria-hidden={installClosing || undefined}
            className={`${installClosing ? 'nova-editor-leave' : 'nova-editor-enter'} flex flex-col gap-3 rounded-xl border border-[#5b9bd5]/30 bg-[#0c131c]/60 p-3.5`}
          >
            <div className="text-[13px] font-medium text-[#e7eef7]">添加插件</div>
            {installErr && (
              <div
                role="alert"
                className="rounded-lg border border-[#7a3a3a]/60 bg-[#3a1f1f]/45 px-3 py-2 text-[12px] leading-relaxed text-[#f0b6b6]"
              >
                {installErr}
              </div>
            )}
            <Field label="插件地址、插件名称或 @作者/作品@版本号">
              <GlassInput
                size="md"
                className="w-full"
                tint={feel.inputTint}
                blur={feel.inputBlur}
                optics={feel.optics}
                aria-label="插件地址"
                spellCheck={false}
                placeholder="例如：插件名、@作者/作品@版本号，或 https:// 插件地址"
                value={installSpec}
                onValueChange={(v) => {
                  setInstallErr('')
                  setInstallSpec(String(v ?? ''))
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    void submitAddPlugin()
                  }
                }}
              />
            </Field>
            <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
              可以直接输入插件名称，或 <span className="font-mono text-[#cbd6e3]">@作者/作品@版本号</span>（不写版本号时自动取最新版）；
              也支持网页链接、GitHub 仓库地址，以及本机目录或压缩包。添加后立即生效。
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <GlassButton
                size="md"
                material="tinted"
                className={ACCENT_TINT}
                disabled={installing}
                onClick={() => void submitAddPlugin()}
              >
                {installing ? '添加中…' : '添加'}
              </GlassButton>
              <GlassButton
                size="md"
                tint={feel.buttonTint}
                disabled={installing}
                onClick={closeAddPlugin}
              >
                取消
              </GlassButton>
            </div>
          </div>
        )}

        {plugins.map((p) => (
          <div
            key={p.id}
            style={{ animationDelay: `${Math.min(plugins.indexOf(p), 10) * 24}ms` }}
            className={`nova-plugin-card nova-card-hover flex flex-col gap-2 rounded-xl border px-3 py-2.5 ${
              p.enabled ? 'border-white/10 bg-[#0a0f16]/35' : 'border-white/6 bg-[#0a0f16]/20 opacity-75'
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-[13px] font-medium text-[#e7eef7]">{p.name}</span>
                  <span className="rounded-md border border-white/10 px-1.5 py-0.5 text-[10.5px] text-[#8fa3bb]">
                    {p.enabled ? '已启用' : '已停用'}
                  </span>
                  {!!p.prompt.trim() && (
                    <span className="rounded-md border border-white/10 px-1.5 py-0.5 text-[10.5px] text-[#8fa3bb]">
                      提示词
                    </span>
                  )}
                  {p.tool && (
                    <span className="rounded-md border border-white/10 px-1.5 py-0.5 text-[10.5px] text-[#8fa3bb]">
                      工具 {p.tool.name}
                    </span>
                  )}
                </div>
                <div className="mt-1 break-all text-[11.5px] leading-relaxed text-[#7f8da0]">
                  {p.description || p.id}
                </div>
              </div>
              <Switch
                size="sm"
                color={ACCENT_COLOR}
                label="启用"
                checked={p.enabled}
                disabled={busyId === p.id}
                onChange={(v) => void togglePlugin(p, v)}
                refraction={feel.switchRefraction}
                lensScale={feel.switchLensScale}
                knobBounce={feel.switchKnobBounce}
              />
            </div>
            <div className="flex items-center gap-2">
              <GlassButton size="sm" tint={feel.buttonTint} onClick={() => openEditPlugin(p)}>
                编辑
              </GlassButton>
              <GlassButton
                size="sm"
                material="tinted"
                className="bg-[#5a3030] text-white"
                onClick={() => deletePlugin(p)}
              >
                删除
              </GlassButton>
              <span className="ml-auto truncate font-mono text-[10.5px] text-[#65758a]">{p.id}</span>
            </div>
          </div>
        ))}

        {draft && (
          <div
            key={draft.id || 'new-plugin'}
            data-closing={draftClosing ? 'true' : 'false'}
            aria-hidden={draftClosing || undefined}
            className={`${draftClosing ? 'nova-editor-leave' : 'nova-editor-enter'} flex flex-col gap-3 rounded-xl border border-[#5b9bd5]/30 bg-[#0c131c]/60 p-3.5`}
          >
            <div className="text-[13px] font-medium text-[#e7eef7]">
              {draft.isNew ? '新建插件' : `编辑插件「${draft.name || draft.id}」`}
            </div>
            {pluginErr && (
              <div
                role="alert"
                className="rounded-lg border border-[#7a3a3a]/60 bg-[#3a1f1f]/45 px-3 py-2 text-[12px] leading-relaxed text-[#f0b6b6]"
              >
                {pluginErr}
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="插件名称">
                <GlassInput
                  size="md"
                  className="w-full"
                  tint={feel.inputTint}
                  blur={feel.inputBlur}
                  optics={feel.optics}
                  aria-label="插件名称"
                  placeholder="例如：天气助手"
                  value={draft.name}
                  onValueChange={(v) => updateDraft({ name: String(v ?? '') })}
                />
              </Field>
              <Field label={draft.isNew ? '插件 ID（小写字母、数字、-、_）' : '插件 ID（不可修改）'}>
                <GlassInput
                  size="md"
                  className="w-full"
                  tint={feel.inputTint}
                  blur={feel.inputBlur}
                  optics={feel.optics}
                  aria-label="插件 ID"
                  spellCheck={false}
                  disabled={!draft.isNew}
                  value={draft.id}
                  onValueChange={(v) => updateDraft({ id: String(v ?? '').toLowerCase() })}
                />
              </Field>
              <Field label="简介（可选）" className="sm:col-span-2">
                <GlassInput
                  size="md"
                  className="w-full"
                  tint={feel.inputTint}
                  blur={feel.inputBlur}
                  optics={feel.optics}
                  aria-label="插件简介"
                  placeholder="一句话说明这个插件做什么"
                  value={draft.description}
                  onValueChange={(v) => updateDraft({ description: String(v ?? '') })}
                />
              </Field>
            </div>

            <Field label="插件提示词（可选，启用后追加到系统提示词）">
              <textarea
                aria-label="插件提示词"
                className={TEXTAREA_CLASS}
                rows={4}
                spellCheck={false}
                placeholder="例如：你擅长把复杂概念讲给小学生听；回答时先举一个生活例子，再给结论。"
                value={draft.prompt}
                onChange={(e) => updateDraft({ prompt: e.target.value })}
              />
            </Field>

            <div className="rounded-xl border border-white/8 bg-[#0a0f16]/30 px-3 py-2.5">
              <Checkbox
                size="sm"
                color={ACCENT_COLOR}
                swell={feel.checkboxSwell}
                label="同时注册自定义工具（终端命令）"
                description="模型会像调用内置工具一样调用它；需要「终端命令」权限，在确认模式下每次调用都会请求你授权。"
                checked={draft.hasTool}
                onChange={toggleToolOption}
              />
            </div>

            {draft.hasTool && (
              <div className="nova-inline-enter flex flex-col gap-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="工具名（模型调用名，小写字母/数字/_）">
                    <GlassInput
                      size="md"
                      className="w-full"
                      tint={feel.inputTint}
                      blur={feel.inputBlur}
                      optics={feel.optics}
                      aria-label="工具名"
                      spellCheck={false}
                      placeholder="my_tool"
                      value={draft.toolName}
                      onValueChange={(v) => updateDraft({ toolName: String(v ?? '').toLowerCase() })}
                    />
                  </Field>
                  <Field label="工具显示名（在对话卡片里显示）">
                    <GlassInput
                      size="md"
                      className="w-full"
                      tint={feel.inputTint}
                      blur={feel.inputBlur}
                      optics={feel.optics}
                      aria-label="工具显示名"
                      placeholder="我的工具"
                      value={draft.toolLabel}
                      onValueChange={(v) => updateDraft({ toolLabel: String(v ?? '') })}
                    />
                  </Field>
                  <Field label="工具说明（告诉模型什么时候调用它）" className="sm:col-span-2">
                    <GlassInput
                      size="md"
                      className="w-full"
                      tint={feel.inputTint}
                      blur={feel.inputBlur}
                      optics={feel.optics}
                      aria-label="工具说明"
                      placeholder="例如：把输入文本转换为大写并返回结果"
                      value={draft.toolDesc}
                      onValueChange={(v) => updateDraft({ toolDesc: String(v ?? '') })}
                    />
                  </Field>
                  <Field label="命令超时（秒，1–600）">
                    <GlassInput
                      size="md"
                      className="w-full"
                      tint={feel.inputTint}
                      blur={feel.inputBlur}
                      optics={feel.optics}
                      aria-label="命令超时"
                      inputMode="numeric"
                      value={draft.toolTimeout}
                      onValueChange={(v) => updateDraft({ toolTimeout: String(v ?? '') })}
                    />
                  </Field>
                </div>
                <Field label="参数 Schema（JSON Schema 对象，模型按它传入参数）">
                  <textarea
                    aria-label="参数 Schema"
                    className={`${TEXTAREA_CLASS} font-mono text-[12px]`}
                    rows={7}
                    spellCheck={false}
                    value={draft.toolParams}
                    onChange={(e) => updateDraft({ toolParams: e.target.value })}
                  />
                </Field>
                <Field label="终端命令模板（Windows PowerShell / macOS zsh / Linux bash）">
                  <textarea
                    aria-label="终端命令模板"
                    className={`${TEXTAREA_CLASS} font-mono text-[12px]`}
                    rows={5}
                    spellCheck={false}
                    placeholder={'echo "结果：{{text}}"'}
                    value={draft.toolCommand}
                    onChange={(e) => updateDraft({ toolCommand: e.target.value })}
                  />
                </Field>
                <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                  用 <span className="font-mono text-[#cbd6e3]">{'{{参数名}}'}</span>{' '}
                  插入参数；占位符会自动变成对应平台的安全字面量（Windows PowerShell 单引号转义，macOS 与 Linux 用 shlex 引号），数字与布尔值按字面量输出，
                  所以外面不要再包一层引号。命令以当前标准用户运行，提权与系统级修改仍会被硬拦截。
                </p>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <GlassButton
                size="md"
                material="tinted"
                className={ACCENT_TINT}
                disabled={savingPlugin}
                onClick={() => void savePlugin()}
              >
                {savingPlugin ? '保存中…' : draft.isNew ? '创建插件' : '保存插件'}
              </GlassButton>
              <GlassButton
                size="md"
                tint={feel.buttonTint}
                disabled={savingPlugin || draftClosing}
                onClick={() => {
                  closeDraft()
                }}
              >
                取消
              </GlassButton>
              <span className="text-[11.5px] text-[#7f8da0]">保存后立即生效，并进入「自由度」的工具开关清单。</span>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
