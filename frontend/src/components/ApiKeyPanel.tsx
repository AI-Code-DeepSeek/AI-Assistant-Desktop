'use client'

import { useEffect, useRef, useState } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { PlusSignIcon } from '@hugeicons/core-free-icons'
import { GlassButton } from '@/components/liquid-glass'
import { api } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import type { GlassFeel } from '@/lib/glass-feel'
import type { AccountBalance, Provider } from '@/types'

type Props = {
  providers: Provider[]
  activeProviderId?: string | null
  activeModel?: string | null
  feel: GlassFeel
  testingId: string | null
  onAddProvider: () => void
  onEditProvider: (p: Provider) => void
  onTestProvider: (p: Provider) => void
}

function pickDefault(providers: Provider[], activeProviderId?: string | null): Provider | null {
  return (
    providers.find((p) => p.id === activeProviderId) ||
    providers.find((p) => p.models?.length) ||
    providers[0] ||
    null
  )
}

export function ApiKeyPanel({
  providers,
  activeProviderId,
  activeModel,
  feel,
  testingId,
  onAddProvider,
  onEditProvider,
  onTestProvider,
}: Props) {
  const [selectedId, setSelectedId] = useState<string>(() => pickDefault(providers, activeProviderId)?.id || '')
  const [balance, setBalance] = useState<{ loading: boolean; data: AccountBalance | null; error: string }>({
    loading: false,
    data: null,
    error: '',
  })
  const balanceReqRef = useRef(0)

  useEffect(() => {
    if (!providers.length) {
      setSelectedId('')
      return
    }
    if (!providers.some((p) => p.id === selectedId)) {
      setSelectedId(pickDefault(providers, activeProviderId)?.id || '')
    }
  }, [providers, activeProviderId, selectedId])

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

  useEffect(() => {
    if (!selectedId) return
    void loadBalance(selectedId)
    return () => {
      balanceReqRef.current += 1
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId])

  const selected = providers.find((p) => p.id === selectedId) || pickDefault(providers, activeProviderId)
  const data = balance.data
  const balances = data?.balances || []
  const timeText = data?.fetched_at
    ? new Date(data.fetched_at * 1000).toLocaleTimeString('zh-CN', { hour12: false })
    : ''

  return (
    <div className="flex flex-col gap-3.5">
      <p className="text-[12.5px] leading-relaxed text-[#8492a5]">
        API Key 单独列在这里：每个模型提供商的密钥都经系统安全加密后仅保存在本机，界面只显示掩码，完整密钥不会回传界面。
        余额查询只读取账户信息，不消耗模型 token。
      </p>

      {providers.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-white/12 bg-[#0a0f16]/35 px-4 py-8 text-center">
          <div className="text-[13px] text-[#9aa8ba]">还没有接入 API Key。</div>
          <p className="max-w-[28rem] text-[12px] leading-relaxed text-[#7f8da0]">
            点击下方按钮进入「提供商」页，填写模型名称、Base URL、API Key 和可用模型即可完成接入；保存后会回到这里单独列出。
          </p>
          <GlassButton
            size="md"
            material="tinted"
            className={ACCENT_TINT}
            icon={<HugeiconsIcon icon={PlusSignIcon} />}
            iconPosition="start"
            onClick={onAddProvider}
          >
            添加 API Key
          </GlassButton>
        </div>
      ) : (
        <>
          <section className="flex flex-col gap-3 rounded-2xl border border-white/10 bg-[#0a0f16]/45 px-4 py-3.5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[13px] font-medium text-[#dfe6ef]">已接入的 API Key</span>
                  <span className="rounded-full border border-white/10 px-2 py-0.5 text-[10.5px] tabular-nums text-[#8fa3bb]">
                    {providers.length} 个
                  </span>
                </div>
                <p className="mt-0.5 text-[11.5px] leading-relaxed text-[#8492a5]">
                  每个模型提供商对应一个 API Key；点击「编辑 API Key」可修改密钥、Base URL 与模型。
                </p>
              </div>
              <GlassButton
                size="sm"
                material="tinted"
                className={ACCENT_TINT}
                icon={<HugeiconsIcon icon={PlusSignIcon} />}
                iconPosition="start"
                onClick={onAddProvider}
              >
                添加 API Key
              </GlassButton>
            </div>

            <div className="flex flex-col gap-2.5">
              {providers.map((p) => {
                const isActive = p.id === activeProviderId
                const isSelected = p.id === selectedId
                const keyText = p.has_key ? p.key_hint || '已保存' : '未填写'
                return (
                  <div
                    key={p.id}
                    className={`rounded-2xl border px-3.5 py-3 transition-colors ${
                      isActive
                        ? 'border-[#5b9bd5]/35 bg-[#0d1824]/55'
                        : 'border-white/10 bg-[#070b11]/40'
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[14px] font-semibold text-[#eef2f7]">{p.name}</span>
                      <span className="rounded-full border border-white/10 px-2 py-0.5 text-[11px] text-[#9fb0c4]">
                        OpenAI 兼容
                      </span>
                      {isActive && (
                        <span className="rounded-full border border-[#3f6d8e]/60 bg-[#13334a]/40 px-2 py-0.5 text-[11px] text-[#b6d4ea]">
                          当前使用{activeModel ? ` · ${activeModel}` : ''}
                        </span>
                      )}
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <span className="text-[11.5px] text-[#8492a5]">API Key</span>
                      <span
                        className={`rounded-lg border px-2.5 py-1 font-mono text-[12.5px] ${
                          p.has_key
                            ? 'border-white/10 bg-[#070b11]/55 text-[#dbe4ee]'
                            : 'border-[#6b3a3a]/60 bg-[#3a1f1f]/30 text-[#e6b0b0]'
                        }`}
                      >
                        {keyText}
                      </span>
                      <span className="text-[11px] text-[#6f7d90]">仅显示掩码</span>
                    </div>

                    <div className="mt-1.5 break-all text-[11.5px] leading-relaxed text-[#7f8da0]">
                      {p.base_url} · {(p.models || []).length} 个模型
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center gap-2">
                      <GlassButton size="sm" tint={feel.buttonTint} onClick={() => onEditProvider(p)}>
                        编辑 API Key
                      </GlassButton>
                      <GlassButton
                        size="sm"
                        tint={feel.buttonTint}
                        disabled={!!testingId}
                        onClick={() => onTestProvider(p)}
                      >
                        {testingId === p.id ? '测试中…' : '测试连接'}
                      </GlassButton>
                      <GlassButton
                        size="sm"
                        tint={feel.buttonTint}
                        disabled={isSelected}
                        onClick={() => setSelectedId(p.id)}
                      >
                        {isSelected ? '正在查看余额' : '查看余额'}
                      </GlassButton>
                    </div>
                  </div>
                )
              })}
            </div>
          </section>

          {selected && (
            <section className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[14px] font-semibold text-[#eef2f7]">API Key 剩余额度</span>
                    <span className="rounded-full border border-white/10 px-2 py-0.5 text-[11px] text-[#9fb0c4]">
                      {selected.name}
                    </span>
                  </div>
                  <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
                    向 {selected.name} 查询当前 Key 的余额，仅读取账户信息，不消耗模型 token。
                  </p>
                </div>
                <GlassButton
                  size="sm"
                  tint={feel.buttonTint}
                  disabled={balance.loading}
                  onClick={() => void loadBalance(selected.id)}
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
                      余额数据来自 {selected.name} 的余额接口，仅供参考，以提供商控制台为准。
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
          )}
        </>
      )}
    </div>
  )
}
