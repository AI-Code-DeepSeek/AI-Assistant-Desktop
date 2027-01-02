'use client'

import { useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { toast } from '@/components/liquid-glass/glass-toast'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { api } from '@/lib/api'
import { ACCENT_COLOR, ACCENT_TINT } from '@/lib/data'
import type { Settings, StatePayload, ToolLabel } from '@/types'

const TEXTAREA_CLASS =
  'nova-scroll w-full resize-y rounded-xl border border-white/12 bg-[#0a0f16]/55 px-3 py-2.5 text-[13px] leading-relaxed text-[#e7eef7] outline-none transition-colors placeholder:text-[#6f7d90] focus:border-[#5b9bd5]/65'

const BASIC_TOOL_NAMES = new Set(['shell', 'read_file', 'write_file', 'edit_file', 'list_dir', 'find_files', 'file_op'])

const CATEGORY_NAMES: Record<string, string> = {
  files: '文件',
  shell: '终端',
  computer: '电脑',
  network: '联网',
  system: '系统',
  plugin: '插件工具',
}

type AdvMsg = { text: string; kind: '' | 'ok' | 'err' }

type Props = {
  settings: Settings
  toolLabels?: Record<string, ToolLabel>
  refreshState: (silent?: boolean) => Promise<StatePayload | null>
}

export function FreedomPanel({ settings, toolLabels, refreshState }: Props) {
  const [customPrompt, setCustomPrompt] = useState(settings.custom_prompt || '')
  const [disabledTools, setDisabledTools] = useState<string[]>(
    Array.isArray(settings.disabled_tools) ? [...settings.disabled_tools] : [],
  )
  const [freedomMsg, setFreedomMsg] = useState<AdvMsg>({ text: '', kind: '' })
  const [savingFreedom, setSavingFreedom] = useState(false)

  const toolEntries = Object.entries(toolLabels || {})
  const enabledToolCount = toolEntries.filter(([name]) => !disabledTools.includes(name)).length

  function toggleTool(name: string, enabled: boolean) {
    setFreedomMsg({ text: '', kind: '' })
    setDisabledTools((prev) => {
      if (enabled) return prev.filter((n) => n !== name)
      return prev.includes(name) ? prev : [...prev, name]
    })
  }

  function keepBasicTools() {
    const next = toolEntries.map(([name]) => name).filter((name) => !BASIC_TOOL_NAMES.has(name))
    setDisabledTools(next)
    setFreedomMsg({ text: '', kind: '' })
  }

  async function saveFreedom() {
    if (savingFreedom) return
    setSavingFreedom(true)
    setFreedomMsg({ text: '', kind: '' })
    try {
      const r = await api<{ ok: boolean; settings: Settings }>('/api/settings', {
        method: 'POST',
        body: { custom_prompt: customPrompt, disabled_tools: disabledTools },
      })
      setCustomPrompt(r.settings.custom_prompt || '')
      setDisabledTools(Array.isArray(r.settings.disabled_tools) ? r.settings.disabled_tools : [])
      setFreedomMsg({ text: '已保存，对下一次模型请求生效', kind: 'ok' })
      toast.success('自由度设置已保存')
      await refreshState(true)
    } catch (e: any) {
      setFreedomMsg({ text: e?.message || '保存失败', kind: 'err' })
    } finally {
      setSavingFreedom(false)
    }
  }

  return (
    <div className="flex flex-col gap-3.5">
      <p className="text-[12.5px] leading-relaxed text-[#8492a5]">
        把 AI Assistant 拆成可以自由拼装的积木：自己写系统指令、随时停用任意工具。
        修改后点「保存自由度设置」生效；插件管理已经独立到「插件」页。标准用户与禁止提权的硬边界仍然有效。
      </p>

      <section className="flex flex-col gap-2.5 rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-3.5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="text-[13px] font-medium text-[#dfe6ef]">自定义系统指令</div>
            <div className="mt-0.5 text-[11.5px] leading-relaxed text-[#8492a5]">
              追加在系统提示词末尾，拥有高于 AI Assistant 默认偏好的优先级。可以写人格、说话风格、固定流程或领域规则。
            </div>
          </div>
          <span className="shrink-0 pt-0.5 text-[11px] tabular-nums text-[#6f7d90]">{customPrompt.length}/100000</span>
        </div>
        <textarea
          aria-label="自定义系统指令"
          className={TEXTAREA_CLASS}
          rows={5}
          maxLength={100000}
          spellCheck={false}
          placeholder="例如：你叫小星，回答时简洁直接；遇到代码问题先给结论再给代码；每次做决定前先列出两条备选方案……"
          value={customPrompt}
          onChange={(e) => {
            setCustomPrompt(e.target.value)
            setFreedomMsg({ text: '', kind: '' })
          }}
        />
        <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
          支持多段 Markdown 指令；留空恢复 AI Assistant 默认提示。仍然受标准用户硬边界约束（禁止 UAC 提权与系统级修改）。
        </p>
      </section>

      <section className="flex flex-col gap-3 rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-3.5">
        <div className="flex flex-wrap items-start justify-between gap-2.5">
          <div>
            <div className="text-[13px] font-medium text-[#dfe6ef]">工具开关</div>
            <div className="mt-0.5 text-[11.5px] leading-relaxed text-[#8492a5]">
              关掉后模型看不到也调不动这个工具；插件注册的工具会出现在同一张清单里。
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11.5px] tabular-nums text-[#7f8da0]">
              {enabledToolCount}/{toolEntries.length} 启用
            </span>
            <GlassButton
              size="sm"
              disabled={disabledTools.length === 0}
              onClick={() => {
                setDisabledTools([])
                setFreedomMsg({ text: '', kind: '' })
              }}
            >
              全部启用
            </GlassButton>
            <GlassButton size="sm" onClick={keepBasicTools}>
              仅保留基础工具
            </GlassButton>
          </div>
        </div>
        {toolEntries.length > 0 ? (
          <div className="grid gap-2 sm:grid-cols-2">
            {toolEntries.map(([name, info]) => (
              <div key={name} className="rounded-xl border border-white/8 bg-[#0a0f16]/35 px-3 py-2">
                <Checkbox
                  size="sm"
                  color={ACCENT_COLOR}
                  label={info?.label || name}
                  description={`${name} · ${CATEGORY_NAMES[info?.category || ''] || '工具'}`}
                  checked={!disabledTools.includes(name)}
                  onChange={(v) => toggleTool(name, v)}
                />
              </div>
            ))}
          </div>
        ) : (
          <p className="text-[12px] text-[#8c9aad]">未读取到工具清单。</p>
        )}
        <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
          「仅保留基础工具」会停用电脑操控、联网和插件工具，只留下文件与终端工具，适合想省 token 或想收紧权限的场景。
          自定义插件工具复用「终端命令」权限；在多一步的「权限与行为」里关闭 shell 后，插件工具同样会被拒绝。
        </p>
      </section>

      <div className="flex flex-wrap items-center gap-3">
        <GlassButton
          size="md"
          material="tinted"
          className={ACCENT_TINT}
          disabled={savingFreedom}
          onClick={() => void saveFreedom()}
        >
          {savingFreedom ? '保存中…' : '保存自由度设置'}
        </GlassButton>
        {freedomMsg.text && (
          <span
            className={`text-[13px] ${freedomMsg.kind === 'ok' ? 'text-[#a6d2bd]' : 'text-[#e6a8a8]'}`}
            role="status"
          >
            {freedomMsg.text}
          </span>
        )}
      </div>
    </div>
  )
}
