'use client'

import { useEffect, useRef, useState } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import { PlusSignIcon } from '@hugeicons/core-free-icons'
import { GlassButton, GlassCard } from '@/components/liquid-glass'
import { api } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import { openRechargePage, rechargeUrlFor } from '@/lib/recharge'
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
  const selectedRechargeUrl = selected ? rechargeUrlFor(selected) : null
  const data = balance.data
  const balances = data?.balances || []
  const timeText = data?.fetched_at
    ? new Date(data.fetched_at * 1000).toLocaleTimeString('zh-CN', { hour12: false })
    : ''

  // 卡片沿用 Liquid Glass 触感滑块的档位：比弹窗更清透、模糊更轻，让背景色散与折射看得见。
  const cardTint = Math.max(0.34, Math.min(0.58, feel.dialogTint - 0.22))
  const cardBlur = Math.max(2.5, Math.min(8, feel.dialogBlur - 4.5))

  return (
    <div className="relative flex flex-col gap-3.5">
      <div aria-hidden className="nova-apikey-decor">
        <span className="nova-apikey-orb nova-apikey-orb-a" />
        <span className="nova-apikey-orb nova-apikey-orb-b" />
        <span className="nova-apikey-orb nova-apikey-orb-c" />
      </div>

      <p className="relative z-10 text-[12.5px] leading-relaxed text-[#a7b5c7]">
        API Key 单独列在这里：每个模型提供商的密钥都经系统安全加密后仅保存在本机，界面只显示掩码，完整密钥不会回传界面。
        余额查询只读取账户信息，不消耗模型 token。
      </p>

      {providers.length === 0 ? (
        <GlassCard
          surface="liquid"
          live
          tint={cardTint}
          blur={cardBlur}
          optics={feel.optics}
          className="relative z-10 flex flex-col items-center gap-3 rounded-2xl px-4 py-8 text-center"
        >
          <div className="text-[13px] text-[#c7d3e0]">还没有接入 API Key。</div>
          <p className="max-w-[28rem] text-[12px] leading-relaxed text-[#96a5b8]">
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
        </GlassCard>
      ) : (
        <>
          <div className="relative z-10 flex flex-wrap items-start justify-between gap-3 px-0.5">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[13px] font-medium text-[#eef2f7]">已接入的 API Key</span>
                <span className="rounded-full border border-white/15 bg-white/[0.06] px-2 py-0.5 text-[10.5px] tabular-nums text-[#b3c3d6]">
                  {providers.length} 个
                </span>
              </div>
              <p className="mt-0.5 text-[11.5px] leading-relaxed text-[#96a5b8]">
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

          <div className="relative z-10 flex flex-col gap-3">
            {providers.map((p, idx) => {
              const isActive = p.id === activeProviderId
              const isSelected = p.id === selectedId
              const keyText = p.has_key ? p.key_hint || '已保存' : '未填写'
              const rechargeUrl = rechargeUrlFor(p)
              return (
                <GlassCard
                  key={p.id}
                  surface="liquid"
                  live
                  tint={cardTint}
                  blur={cardBlur}
                  optics={feel.optics}
                  className={`nova-provider-card relative rounded-2xl px-3.5 py-3 ${
                    isActive ? 'ring-1 ring-[#8cc4ec]/35' : ''
                  }`}
                  style={{ animationDelay: `${Math.min(idx, 10) * 38}ms` }}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[14px] font-semibold text-[#f2f6fb]">{p.name}</span>
                    <span className="rounded-full border border-white/15 bg-white/[0.06] px-2 py-0.5 text-[11px] text-[#c3d0df]">
                      OpenAI 兼容
                    </span>
                    {isActive && (
                      <span className="rounded-full border border-[#7fb8e0]/45 bg-[#2f6388]/25 px-2 py-0.5 text-[11px] text-[#d6ecff]">
                        当前使用{activeModel ? ` · ${activeModel}` : ''}
                      </span>
                    )}
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <span className="text-[11.5px] text-[#a7b5c7]">API Key</span>
                    <span
                      className={`rounded-lg border px-2.5 py-1 font-mono text-[12.5px] ${
                        p.has_key
                          ? 'border-white/20 bg-white/[0.08] text-[#f2f6fb]'
                          : 'border-[#8b4a4a]/65 bg-[#5a2d2d]/30 text-[#f0c2c2]'
                      }`}
                    >
                      {keyText}
                    </span>
                    <span className="text-[11px] text-[#8f9eb1]">仅显示掩码</span>
                  </div>

                  <div className="mt-1.5 break-all text-[11.5px] leading-relaxed text-[#9aa9bc]">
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
                    {rechargeUrl && (
                      <GlassButton
                        size="sm"
                        material="tinted"
                        className={ACCENT_TINT}
                        onClick={() => openRechargePage(rechargeUrl)}
                      >
                        充值
                      </GlassButton>
                    )}
                  </div>
                </GlassCard>
              )
            })}
          </div>

          {selected && (
            <GlassCard
              surface="liquid"
              live
              tint={cardTint}
              blur={cardBlur}
              optics={feel.optics}
              className="relative z-10 rounded-2xl p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[14px] font-semibold text-[#f2f6fb]">API Key 剩余额度</span>
                    <span className="rounded-full border border-white/15 bg-white/[0.06] px-2 py-0.5 text-[11px] text-[#c3d0df]">
                      {selected.name}
                    </span>
                  </div>
                  <p className="mt-1 text-[12px] leading-relaxed text-[#a7b5c7]">
                    向 {selected.name} 查询当前 Key 的余额，仅读取账户信息，不消耗模型 token。
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {selectedRechargeUrl && (
                    <GlassButton
                      size="sm"
                      material="tinted"
                      className={ACCENT_TINT}
                      onClick={() => openRechargePage(selectedRechargeUrl)}
                    >
                      充值
                    </GlassButton>
                  )}
                  <GlassButton
                    size="sm"
                    tint={feel.buttonTint}
                    disabled={balance.loading}
                    onClick={() => void loadBalance(selected.id)}
                  >
                    {balance.loading ? '查询中…' : '刷新余额'}
                  </GlassButton>
                </div>
              </div>

              <div className="mt-4">
                {balance.loading && (
                  <div className="rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-3 text-[13px] text-[#b3c0d0]">
                    正在查询余额…
                  </div>
                )}
                {!balance.loading && balance.error && (
                  <div className="rounded-xl border border-[#8b4a4a]/60 bg-[#5a2d2d]/25 px-3.5 py-3 text-[12.5px] leading-relaxed text-[#f0c2c2]">
                    查询失败：{balance.error}
                  </div>
                )}
                {!balance.loading && !balance.error && data?.supported === false && (
                  <div className="rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-3 text-[12.5px] leading-relaxed text-[#b3c0d0]">
                    {data.message || '当前提供商暂不支持余额查询。'}
                  </div>
                )}
                {!balance.loading && !balance.error && data?.supported && (
                  <>
                    {balances.length > 0 ? (
                      <div className="grid gap-2.5 sm:grid-cols-2">
                        {balances.map((b) => (
                          <div key={b.currency} className="rounded-2xl border border-white/15 bg-white/[0.055] px-4 py-3.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[11.5px] tracking-[0.06em] text-[#a7b5c7]">
                                {b.currency === 'CNY' ? '人民币 · CNY' : b.currency === 'USD' ? '美元 · USD' : b.currency}
                              </span>
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[11px] ${
                                  data.is_available
                                    ? 'border-[#7fb8e0]/45 bg-[#2f6388]/25 text-[#d6ecff]'
                                    : 'border-[#8b4a4a]/65 bg-[#5a2d2d]/30 text-[#f0c2c2]'
                                }`}
                              >
                                {data.is_available ? '余额可用' : '余额不足'}
                              </span>
                            </div>
                            <div className="mt-2 text-[28px] leading-none font-semibold tracking-[-0.02em] tabular-nums text-[#f2f6fb]">
                              {b.total}
                            </div>
                            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[12px] text-[#a7b5c7]">
                              <span>
                                充值余额 <span className="tabular-nums text-[#e2ebf4]">{b.topped_up}</span>
                              </span>
                              <span>
                                赠金余额 <span className="tabular-nums text-[#e2ebf4]">{b.granted}</span>
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-3 text-[13px] text-[#b3c0d0]">
                        接口未返回余额明细。
                      </div>
                    )}
                    <p className="mt-3 text-[11.5px] leading-relaxed text-[#8f9eb1]">
                      {timeText ? `更新于 ${timeText} · ` : ''}
                      余额数据来自 {selected.name} 的余额接口，仅供参考，以提供商控制台为准。
                    </p>
                  </>
                )}
                {!balance.loading && !balance.error && !data && (
                  <div className="rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-3 text-[13px] text-[#b3c0d0]">
                    点击「刷新余额」查询 API Key 剩余额度。
                  </div>
                )}
              </div>
            </GlassCard>
          )}
        </>
      )}
    </div>
  )
}
