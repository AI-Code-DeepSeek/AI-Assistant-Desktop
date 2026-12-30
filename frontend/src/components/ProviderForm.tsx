'use client'

import { useRef, useState } from 'react'
import {
  GlassActionButton,
  GlassButton,
  GlassButtonGroup,
  GlassButtonGroupItem,
  GlassTabs,
} from '@/components/liquid-glass'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { api } from '@/lib/api'
import { ACCENT_COLOR, ACCENT_TINT, SWEEP_COLORS, TEMPLATES } from '@/lib/data'
import { useGlassFeel } from '@/lib/glass-feel'
import type { Provider, ProviderType, StatePayload } from '@/types'

type MsgKind = '' | 'ok' | 'err'

type Props = {
  /** onboarding：首次配置，保存后扫屏进入主界面；settings：设置弹窗中的新增/编辑 */
  mode: 'onboarding' | 'settings'
  existing?: Provider | null
  onSaved: (provider: Provider) => Promise<void> | void
  onCancel?: () => void
}

const MSG_COLOR: Record<MsgKind, string> = {
  '': 'text-[#9aa8ba]',
  ok: 'text-[#a6d2bd]',
  err: 'text-[#e6a8a8]',
}

export function ProviderForm({ mode, existing, onSaved, onCancel }: Props) {
  const feel = useGlassFeel()
  const isEdit = !!existing
  const [type, setType] = useState<ProviderType>(existing?.type || 'openai')
  const [name, setName] = useState(existing?.name || '')
  const [base, setBase] = useState(existing?.base_url || '')
  const [apiKey, setApiKey] = useState('')
  const [keyPlaceholder, setKeyPlaceholder] = useState(
    existing?.has_key
      ? `已保存 ${existing.key_hint || ''}（留空表示不修改）`
      : 'sk-...（本地 Ollama / LM Studio 可留空）',
  )
  const [template, setTemplate] = useState<string | null>(null)
  const modelsRef = useRef<string[]>([...(existing?.models || [])])
  const selectedRef = useRef<Set<string>>(new Set(existing?.models || []))
  const [models, setModels] = useState<string[]>(modelsRef.current)
  const [selected, setSelected] = useState<Set<string>>(() => new Set(selectedRef.current))
  const [manual, setManual] = useState('')
  const [testing, setTesting] = useState(false)
  const testingRef = useRef(false)
  const [msg, setMsg] = useState<{ text: string; kind: MsgKind }>({ text: '', kind: '' })
  const errorDetailRef = useRef('')
  const pendingProvRef = useRef<Provider | null>(null)

  const setMsgText = (text: string, kind: MsgKind = '') => setMsg({ text, kind })

  const updateModels = (next: string[]) => {
    modelsRef.current = next
    setModels(next)
  }
  const updateSelected = (next: Set<string>) => {
    selectedRef.current = new Set(next)
    setSelected(new Set(next))
  }

  const tplOptions = TEMPLATES.map((t, i) => ({
    value: String(i),
    label: t.noKey ? `${t.name}（免 Key）` : t.name,
  }))

  function pickTemplate(v: string | null) {
    setTemplate(v)
    if (v == null) return
    const t = TEMPLATES[Number(v)]
    if (!t) return
    setType(t.type)
    setName(t.name)
    setBase(t.base)
    setKeyPlaceholder(t.noKey ? '本地服务一般无需 Key，可直接留空' : '粘贴你的 API Key')
    setMsgText(`已填入 ${t.name} 的模板，请填写 API Key 后点「测试连接并获取模型」`, '')
  }

  function toggleModel(m: string, checked: boolean) {
    const next = new Set(selectedRef.current)
    if (checked) next.add(m)
    else next.delete(m)
    updateSelected(next)
  }

  function checkAll() {
    updateSelected(new Set(modelsRef.current))
  }

  function clearAll() {
    updateSelected(new Set())
  }

  function addManualModel() {
    const m = manual.trim()
    if (!m) return
    if (!modelsRef.current.includes(m)) updateModels([...modelsRef.current, m])
    const next = new Set(selectedRef.current)
    next.add(m)
    updateSelected(next)
    setManual('')
    if (msg.kind === 'err') setMsgText('')
  }

  async function doTest(): Promise<boolean> {
    if (testingRef.current) return false
    const b = base.trim()
    if (!b) {
      setMsgText('请先填写 Base URL', 'err')
      return false
    }
    testingRef.current = true
    setTesting(true)
    setMsgText('')
    errorDetailRef.current = ''
    try {
      const body: Record<string, unknown> = { type, base_url: b, api_key: apiKey.trim() }
      if (existing) body.provider_id = existing.id
      const r = await api<{ ok: boolean; models?: string[]; elapsed?: number; error?: string }>('/api/providers/test', {
        method: 'POST',
        body,
      })
      if (r.ok) {
        const fetched = r.models || []
        if (!existing) {
          const previous = selectedRef.current
          const nextSelected = fetched.filter((m) => previous.has(m))
          if (!nextSelected.length && fetched.length) nextSelected.push(fetched[0])
          updateModels(fetched.slice())
          updateSelected(new Set(nextSelected))
        } else {
          const merged = [...modelsRef.current]
          for (const m of fetched) if (!merged.includes(m)) merged.push(m)
          for (const m of selectedRef.current) if (!merged.includes(m)) merged.push(m)
          updateModels(merged)
        }
        setMsgText(
          `连接成功！获取到 ${fetched.length} 个模型（${r.elapsed ?? '?'}s）${fetched.length ? '，已默认勾选第一个，可继续勾选其他' : ''}`,
          'ok',
        )
        return true
      }
      const text = `连接失败：${r.error || '未知错误'}`
      errorDetailRef.current = text
      setMsgText(text, 'err')
      return false
    } catch (e: any) {
      const text = `连接失败：${e?.message || '未知错误'}`
      errorDetailRef.current = text
      setMsgText(text, 'err')
      return false
    } finally {
      testingRef.current = false
      setTesting(false)
    }
  }

  async function doSave(): Promise<Provider> {
    const nm = name.trim()
    const b = base.trim()
    const key = apiKey.trim()
    if (!b) throw new Error('请填写 Base URL')
    if (!nm) throw new Error('请填写名称')
    if (!modelsRef.current.length) {
      const ok = await doTest()
      if (!ok) {
        const detail = errorDetailRef.current || '连接失败，未获取到模型'
        throw new Error(`${detail} —— 也可以手动添加模型名后再保存`)
      }
    }
    const chosen = modelsRef.current.filter((m) => selectedRef.current.has(m))
    if (!chosen.length) throw new Error('请至少勾选（或手动添加）一个模型')
    const payload: Record<string, unknown> = { name: nm, type, base_url: b, models: chosen }
    if (key) payload.api_key = key
    let prov: Provider
    if (existing) {
      const r = await api<{ provider: Provider }>(`/api/providers/${existing.id}`, { method: 'PUT', body: payload })
      prov = r.provider
    } else {
      const r = await api<{ provider: Provider }>('/api/providers', {
        method: 'POST',
        body: { ...payload, api_key: key },
      })
      prov = r.provider
    }
    try {
      const st = await api<StatePayload>('/api/state')
      const activeOk =
        !!st.active?.active_model &&
        st.providers.some(
          (p) => p.id === st.active.active_provider_id && (p.models || []).includes(st.active.active_model as string),
        )
      if (!activeOk) {
        await api('/api/active', { method: 'POST', body: { provider_id: prov.id, model: chosen[0] } })
      }
    } catch {
      /* 激活模型失败不阻断保存 */
    }
    return prov
  }

  const useSweep = mode === 'onboarding'

  const onAction = async (): Promise<void> => {
    setMsgText('')
    errorDetailRef.current = ''
    try {
      const prov = await doSave()
      pendingProvRef.current = prov
      if (!useSweep) await onSaved(prov)
    } catch (e: any) {
      const text = e?.message || '保存失败'
      setMsgText(text, 'err')
      throw e
    }
  }

  const saveLabel = isEdit ? '保存修改' : mode === 'onboarding' ? '保存并开始使用' : '保存提供商'
  const actionButton = useSweep ? (
    <GlassActionButton
      size="lg"
      material="tinted"
      className={ACCENT_TINT}
      pendingLabel="保存中"
      successLabel="已就绪"
      errorLabel="保存失败，重试"
      onAction={onAction}
      onActionError={(e: any) => {
        if (!msg.text) setMsgText(e?.message || '保存失败', 'err')
      }}
      sweep={{
        change: () => {
          const p = pendingProvRef.current
          return p ? onSaved(p) : undefined
        },
        from: 'top',
        colors: SWEEP_COLORS,
      }}
    >
      {saveLabel}
    </GlassActionButton>
  ) : (
    <GlassActionButton
      size="lg"
      material="tinted"
      className={ACCENT_TINT}
      pendingLabel="保存中"
      successLabel="已保存"
      errorLabel="保存失败，重试"
      onAction={onAction}
      onActionError={(e: any) => {
        if (!msg.text) setMsgText(e?.message || '保存失败', 'err')
      }}
    >
      {saveLabel}
    </GlassActionButton>
  )

  return (
    <div className="flex flex-col gap-3.5">
      <div>
        <h3 className="text-[18px] font-semibold tracking-[-0.01em] text-[#f2f5f9]">
          {isEdit ? '编辑提供商' : '添加模型提供商'}
        </h3>
        <p className="mt-1 text-[12.5px] leading-relaxed text-[#93a0b2]">
          AI Assistant 不内置任何模型。填入你自己的接口地址与 Key，密钥只保存在这台电脑上。
        </p>
      </div>

      <div className={`grid gap-3 ${isEdit ? '' : 'sm:grid-cols-[minmax(0,256px)_minmax(0,1fr)]'}`}>
        <div className="flex min-w-0 flex-col gap-2">
          <span className="text-sm font-medium text-[#dfe6ef]">接口类型</span>
          <GlassTabs
            aria-label="接口类型"
            size="lg"
            value={type}
            onValueChange={(v) => setType(v as ProviderType)}
            options={[
              { value: 'openai', label: 'OpenAI 兼容' },
              { value: 'anthropic', label: 'Anthropic 原生' },
            ]}
          />
        </div>
        {!isEdit && (
          <div className="min-w-0">
            <GlassSelect
              label="快速填入"
              placeholder="选择模板"
              search="搜索提供商"
              empty="没有匹配的提供商"
              options={tplOptions}
              value={template}
              onValueChange={pickTemplate}
              className="w-full min-w-0"
            />
          </div>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-2">
          <span className="text-sm font-medium text-[#dfe6ef]">名称</span>
          <GlassInput
            size="lg"
            className="w-full"
            tint={feel.inputTint}
            blur={feel.inputBlur}
            optics={feel.optics}
            aria-label="名称"
            placeholder="例如 DeepSeek / 我的 OpenRouter"
            autoComplete="off"
            value={name}
            onValueChange={(v) => setName(String(v ?? ''))}
          />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <span className="text-sm font-medium text-[#dfe6ef]">Base URL</span>
          <GlassInput
            size="lg"
            className="w-full"
            tint={feel.inputTint}
            blur={feel.inputBlur}
            optics={feel.optics}
            aria-label="Base URL"
            placeholder="https://api.deepseek.com/v1"
            spellCheck={false}
            autoComplete="off"
            value={base}
            onValueChange={(v) => setBase(String(v ?? ''))}
          />
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium text-[#dfe6ef]">API Key</span>
        <GlassInput
          size="lg"
          className="w-full"
          aria-label="API Key"
          type="password"
          placeholder={keyPlaceholder}
          autoComplete="new-password"
          spellCheck={false}
          clearLabel="清空 API Key"
          value={apiKey}
          onValueChange={(v) => setApiKey(String(v ?? ''))}
        />
        <p className="text-[12px] leading-relaxed text-[#8492a5]">
          Key 经系统安全加密（Windows DPAPI / macOS 与 Linux AES-256-GCM）后只保存本机，不回显、不上传。
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
          <span className="text-sm font-medium text-[#dfe6ef]">模型列表</span>
          <span className="text-[12px] text-[#8492a5]">测试连接自动拉取 · 勾选要保留的模型</span>
        </div>
        <div className="rounded-2xl border border-white/10 bg-[#0a0f16]/50">
          <div className="flex items-center justify-between gap-3 border-b border-white/8 px-3 py-1">
            <span className="text-[12.5px] tabular-nums text-[#98a5b7]">
              已选 {selected.size} / 共 {models.length}
            </span>
            <GlassButtonGroup aria-label="模型选择操作" size="sm">
              <GlassButtonGroupItem onClick={checkAll}>全选</GlassButtonGroupItem>
              <GlassButtonGroupItem onClick={clearAll}>清空</GlassButtonGroupItem>
            </GlassButtonGroup>
          </div>
          <div className="nova-scroll flex max-h-[104px] min-h-[46px] flex-col gap-0.5 overflow-y-auto overflow-x-hidden px-3 py-1.5">
            {models.length === 0 ? (
              <div className="px-1 py-1.5 text-[12.5px] leading-relaxed text-[#8592a4]">
                还没有模型。点「测试连接并获取模型」自动拉取，或在下方手动添加。
              </div>
            ) : (
              models.map((m) => (
                <Checkbox
                  key={m}
                  label={m}
                  size="sm"
                  color={ACCENT_COLOR}
                  swell={feel.checkboxSwell}
                  checked={selected.has(m)}
                  onChange={(checked) => toggleModel(m, checked)}
                />
              ))
            )}
          </div>
          <div className="flex items-center gap-2 border-t border-white/8 px-2 py-2">
            <GlassInput
              size="md"
              className="min-w-0 w-full flex-1"
              tint={feel.inputTint}
              blur={feel.inputBlur}
              optics={feel.optics}
              aria-label="手动添加模型名"
              placeholder="手动添加模型名，如 deepseek-chat"
              spellCheck={false}
              autoComplete="off"
              clearable={false}
              value={manual}
              onValueChange={(v) => setManual(String(v ?? ''))}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  addManualModel()
                }
              }}
            />
            <GlassButton size="md" tint={feel.buttonTint} onClick={addManualModel}>
              添加
            </GlassButton>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {onCancel && (
          <GlassButton size="lg" tint={feel.buttonTint} onClick={onCancel}>
            取消
          </GlassButton>
        )}
        <GlassButton
          size="lg"
          tint={feel.buttonTint}
          disabled={testing}
          onClick={() => {
            void doTest()
          }}
        >
          {testing ? '测试中…' : '测试连接并获取模型'}
        </GlassButton>
        {actionButton}
      </div>

      {msg.text && (
        <div key={msg.text} className={`nova-notice-enter text-[13px] leading-relaxed ${MSG_COLOR[msg.kind]}`} role="status" aria-live="polite">
          {msg.text}
        </div>
      )}
    </div>
  )
}