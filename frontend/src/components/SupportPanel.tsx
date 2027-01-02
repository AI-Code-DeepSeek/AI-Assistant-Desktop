'use client'

import { useEffect, useRef, useState } from 'react'
import { GlassButton, GlassCard } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogFooter,
  GlassDialogTitle,
} from '@/components/liquid-glass/glass-dialog'
import { toast } from '@/components/liquid-glass/glass-toast'
import { api } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import type { GlassFeel } from '@/lib/glass-feel'

type Props = {
  feel: GlassFeel
}

/** 资助付款方式仅支持支付宝。监护人提供支付宝收款链接后填入此处即可启用付款按钮。 */
const ALIPAY_PAYMENT_URL = ''
const FUNDING_PRESETS = ['5', '10', '20', '50']

type StarStatus = {
  ok: boolean
  configured?: boolean
  repo?: string
  authorized: boolean
  login?: string
  starred: boolean
  error?: string
}

type AuthView = {
  status: 'starting' | 'pending' | 'authorized' | 'expired' | 'denied' | 'error'
  flow_id?: string
  user_code?: string
  verification_uri?: string
  expires_in?: number
  interval?: number
  error?: string
  login?: string
}

type AuthStart = {
  ok: boolean
  flow_id?: string
  user_code?: string
  verification_uri?: string
  expires_in?: number
  interval?: number
  error?: string
}

type AuthPoll = {
  ok: boolean
  status?: 'pending' | 'authorized' | 'expired' | 'denied' | 'error'
  retry_after?: number
  login?: string
  error?: string
}

type StarResult = {
  ok: boolean
  starred?: boolean
  already?: boolean
  login?: string
  error?: string
  needs_auth?: boolean
}

/** 线条组成的爱心（设置页页签图标；不是 emoji）。 */
export function SupportHeartIcon({ className = '' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M12 20.2 5 13.6a4.45 4.45 0 0 1 0-6.35 4.5 4.5 0 0 1 6.35 0l.65.65.65-.65a4.5 4.5 0 0 1 6.35 0 4.45 4.45 0 0 1 0 6.35L12 20.2Z" />
    </svg>
  )
}

function StarLineIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="19"
      height="19"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m12 3.4 2.65 5.37 5.93.86-4.29 4.18 1.01 5.9L12 16.93l-5.3 2.78 1.01-5.9-4.29-4.18 5.93-.86L12 3.4Z" />
    </svg>
  )
}

function YuanLineIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="19"
      height="19"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="8.5" />
      <path d="m8.8 8.4 3.2 3.6 3.2-3.6M12 12v5.1M9.1 12.9h5.8M9.1 15.1h5.8" />
    </svg>
  )
}

function errorText(e: any, fallback: string): string {
  return (e && typeof e.message === 'string' && e.message) || fallback
}

export function SupportPanel({ feel }: Props) {
  const [status, setStatus] = useState<StarStatus | null>(null)
  const [loadingStatus, setLoadingStatus] = useState(true)
  const [starring, setStarring] = useState(false)
  const [fundingOpen, setFundingOpen] = useState(false)
  const [fundingAmount, setFundingAmount] = useState('10')
  const [authOpen, setAuthOpen] = useState(false)
  const [auth, setAuth] = useState<AuthView | null>(null)
  const authSeq = useRef(0)
  const authRef = useRef<AuthView | null>(null)
  const pollTimer = useRef<number | null>(null)
  const fundingAmountValue = Number(fundingAmount.trim())
  const fundingAmountValid =
    /^\d+(\.\d{1,2})?$/.test(fundingAmount.trim()) &&
    Number.isFinite(fundingAmountValue) &&
    fundingAmountValue > 0 &&
    fundingAmountValue <= 100000
  const flowIdRef = useRef('')
  const aliveRef = useRef(true)

  useEffect(() => {
    authRef.current = auth
  }, [auth])

  const cardTint = Math.max(0.34, Math.min(0.58, feel.dialogTint - 0.22))
  const cardBlur = Math.max(2.5, Math.min(8, feel.dialogBlur - 4.5))

  function clearPollTimer() {
    if (pollTimer.current !== null) {
      window.clearTimeout(pollTimer.current)
      pollTimer.current = null
    }
  }

  async function refreshStatus() {
    setLoadingStatus(true)
    try {
      const r = await api<StarStatus>('/api/github/star/status')
      if (!aliveRef.current) return
      setStatus(r)
    } catch (e: any) {
      if (!aliveRef.current) return
      setStatus({
        ok: false,
        authorized: false,
        starred: false,
        error: errorText(e, '无法读取 GitHub Star 状态'),
      })
    } finally {
      if (aliveRef.current) setLoadingStatus(false)
    }
  }

  useEffect(() => {
    aliveRef.current = true
    void refreshStatus()
    return () => {
      aliveRef.current = false
      authSeq.current += 1
      clearPollTimer()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function beginAuth() {
    authSeq.current += 1
    const seq = authSeq.current
    clearPollTimer()
    flowIdRef.current = ''
    setAuthOpen(true)
    setAuth({ status: 'starting' })
    try {
      const r = await api<AuthStart>('/api/github/auth/start', { method: 'POST', body: {} })
      if (seq !== authSeq.current) {
        if (r.flow_id) {
          void api('/api/github/auth/cancel', { method: 'POST', body: { flow_id: r.flow_id } }).catch(() => {})
        }
        return
      }
      if (!r.ok || !r.flow_id || !r.user_code) {
        setAuth({ status: 'error', error: r.error || '无法开始 GitHub 授权，请稍后重试。' })
        return
      }
      const interval = Math.max(5, Math.round(Number(r.interval) || 5))
      flowIdRef.current = r.flow_id
      setAuth({
        status: 'pending',
        flow_id: r.flow_id,
        user_code: r.user_code,
        verification_uri: r.verification_uri || 'https://github.com/login/device',
        expires_in: r.expires_in || 900,
        interval,
      })
      try {
        await navigator.clipboard.writeText(r.user_code)
      } catch {
        // 浏览器可能拒绝自动复制，界面仍提供「复制授权码」按钮。
      }
      pollTimer.current = window.setTimeout(() => {
        void pollAuth(r.flow_id!, seq)
      }, interval * 1000)
    } catch (e: any) {
      if (seq === authSeq.current) {
        setAuth({ status: 'error', error: errorText(e, '无法连接 GitHub 授权服务，请检查网络后重试。') })
      }
    }
  }

  async function performStar(source: 'direct' | 'auth') {
    if (starring) return
    setStarring(true)
    try {
      const r = await api<StarResult>('/api/github/star', { method: 'POST', body: {} })
      if (r.ok) {
        setStatus({
          ok: true,
          authorized: true,
          starred: true,
          login: r.login || status?.login || authRef.current?.login || '',
          repo: status?.repo || 'AI-Code-DeepSeek/AI-Assistant-Desktop',
        })
        authSeq.current += 1
        clearPollTimer()
        flowIdRef.current = ''
        setAuthOpen(false)
        setAuth(null)
        toast.success(r.already ? '已在 GitHub 上为仓库点亮 Star' : '已为 GitHub 仓库点亮 Star', {
          description: r.login ? `GitHub 账号：${r.login}` : undefined,
        })
        return
      }
      if (r.needs_auth) {
        setStatus({ ok: true, authorized: false, starred: false, error: r.error || 'GitHub 授权已失效，请重新授权。' })
        if (source === 'auth') {
          setAuth((prev) => (prev ? { ...prev, status: 'error', error: r.error || 'GitHub 授权已失效，请重新授权。' } : prev))
        } else {
          await beginAuth()
        }
        return
      }
      if (source === 'auth') {
        setAuth((prev) => (prev ? { ...prev, status: 'error', error: r.error || 'GitHub Star 失败' } : prev))
      } else {
        toast.error('Star 失败', { description: r.error || '未知错误' })
      }
    } catch (e: any) {
      const msg = errorText(e, 'GitHub Star 失败')
      if (source === 'auth') {
        setAuth((prev) => (prev ? { ...prev, status: 'error', error: msg } : prev))
      } else {
        toast.error('Star 失败', { description: msg })
      }
    } finally {
      if (aliveRef.current) setStarring(false)
    }
  }

  async function pollAuth(flowId: string, seq: number) {
    if (seq !== authSeq.current) return
    try {
      const r = await api<AuthPoll>('/api/github/auth/poll', {
        method: 'POST',
        body: { flow_id: flowId },
      })
      if (seq !== authSeq.current) return
      if (r.status === 'authorized') {
        setAuth((prev) => (prev ? { ...prev, status: 'authorized', login: r.login || '' } : prev))
        await performStar('auth')
        return
      }
      if (r.status === 'pending') {
        const wait = Math.max(1, Math.round(Number(r.retry_after) || 5))
        pollTimer.current = window.setTimeout(() => {
          if (seq === authSeq.current) void pollAuth(flowId, seq)
        }, wait * 1000)
        return
      }
      const nextStatus: AuthView['status'] =
        r.status === 'denied' ? 'denied' : r.status === 'expired' ? 'expired' : 'error'
      setAuth((prev) =>
        prev ? { ...prev, status: nextStatus, error: r.error || 'GitHub 授权未完成，请重试。' } : prev,
      )
    } catch (e: any) {
      if (seq !== authSeq.current) return
      setAuth((prev) =>
        prev
          ? { ...prev, status: 'error', error: errorText(e, '无法连接 GitHub，请检查网络后重试。') }
          : prev,
      )
    }
  }

  function closeAuth() {
    authSeq.current += 1
    const flowId = flowIdRef.current || authRef.current?.flow_id || ''
    clearPollTimer()
    flowIdRef.current = ''
    if (flowId) {
      void api('/api/github/auth/cancel', { method: 'POST', body: { flow_id: flowId } }).catch(() => {})
    }
    setAuthOpen(false)
    setAuth(null)
    if (aliveRef.current) setStarring(false)
  }

  async function handleStarClick() {
    if (loadingStatus || starring || status?.starred) return
    if (status?.authorized) {
      await performStar('direct')
      return
    }
    await beginAuth()
  }

  async function copyCode() {
    const code = authRef.current?.user_code
    if (!code) return
    try {
      await navigator.clipboard.writeText(code)
      toast.success('授权码已复制')
    } catch {
      toast.error('复制失败，请手动选择授权码')
    }
  }

  function openVerifyPage() {
    const url = authRef.current?.verification_uri || 'https://github.com/login/device'
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  const starText = loadingStatus
    ? '正在检查 GitHub 授权与 Star 状态…'
    : status?.starred
      ? '已为 GitHub 仓库点亮 Star，感谢你的支持。'
      : status?.authorized
        ? `已授权${status.login ? ` GitHub 账号 ${status.login}` : ' GitHub'}，点击 Star 会直接完成，不再跳转。`
        : '首次点击会先打开 GitHub 授权一次，授权完成后自动点亮 Star；授权界面可随时退出。'

  const authFailed = auth?.status === 'expired' || auth?.status === 'denied' || auth?.status === 'error'

  return (
    <div className="relative flex flex-col gap-3.5">
      <div aria-hidden className="nova-support-decor">
        <span className="nova-support-orb nova-support-orb-a" />
        <span className="nova-support-orb nova-support-orb-b" />
        <span className="nova-support-orb nova-support-orb-c" />
      </div>

      <p className="relative z-10 text-[12.5px] leading-relaxed text-[#a7b5c7]">
        支持 AI Assistant 的方式只有两个：在 GitHub 上为仓库点 Star，或按自己的意愿资助。
      </p>

      <div className="relative z-10 grid grid-cols-1 gap-3.5 sm:grid-cols-2">
        <GlassCard
          surface={feel.surface}
          live
          tint={cardTint}
          blur={cardBlur}
          optics={feel.optics}
          className="flex flex-col justify-between gap-4 rounded-2xl px-4 py-4"
        >
          <div className="flex flex-col gap-3">
            <div className="flex items-center gap-2.5">
              <span className="nova-support-icon">
                <StarLineIcon />
              </span>
              <div>
                <div className="text-[15px] font-semibold text-[#f2f6fb]">Star</div>
                <div className="mt-0.5 text-[11.5px] text-[#8fa1b7]">GitHub 仓库</div>
              </div>
            </div>
            <p className="text-[12.5px] leading-relaxed text-[#a8b8cb]">{starText}</p>
            {status?.error && (
              <p className="text-[11.5px] leading-relaxed text-[#e2aaaa]" role="status">
                {status.error}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <GlassButton
              size="md"
              material="tinted"
              className={ACCENT_TINT}
              disabled={loadingStatus || starring || !!status?.starred}
              onClick={() => void handleStarClick()}
            >
              {loadingStatus ? '检查中…' : starring ? (authOpen ? '正在 Star…' : 'Star 中…') : status?.starred ? '已 Star' : 'Star'}
            </GlassButton>
            {status?.authorized && status.login && (
              <span className="text-[11.5px] text-[#8fa1b7]">@{status.login}</span>
            )}
          </div>
        </GlassCard>

        <GlassCard
          surface={feel.surface}
          live
          tint={cardTint}
          blur={cardBlur}
          optics={feel.optics}
          className="flex flex-col justify-between gap-4 rounded-2xl px-4 py-4"
        >
          <div className="flex flex-col gap-3">
            <div className="flex items-center gap-2.5">
              <span className="nova-support-icon">
                <YuanLineIcon />
              </span>
              <div>
                <div className="text-[15px] font-semibold text-[#f2f6fb]">资助</div>
                <div className="mt-0.5 text-[11.5px] text-[#8fa1b7]">自愿支持</div>
              </div>
            </div>
            <p className="text-[12.5px] leading-relaxed text-[#a8b8cb]">
              付款方式仅支持支付宝，输入付款金额后即可资助 AI Assistant 的持续开发。
            </p>
            <p className="text-[11.5px] leading-relaxed text-[#7f90a5]">支付宝收款信息尚未配置，需由监护人提供支付宝收款码或收款链接。</p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <GlassButton size="md" tint={feel.buttonTint} onClick={() => setFundingOpen(true)}>
              资助
            </GlassButton>
          </div>
        </GlassCard>
      </div>

      <GlassDialog open={fundingOpen} onOpenChange={setFundingOpen}>
        <GlassDialogContent dim={feel.surface === 'frosted' ? 0 : undefined} tint={feel.dialogTint} blur={feel.dialogBlur} optics={feel.paneOptics}>
          <GlassDialogTitle>资助 AI Assistant</GlassDialogTitle>
          <GlassDialogDescription>付款方式仅支持支付宝</GlassDialogDescription>
          <div className="flex flex-col gap-3.5">
            <div>
              <div className="text-[11.5px] text-[#8fa1b7]">付款方式</div>
              <GlassCard
                surface={feel.surface}
                live
                tint={cardTint}
                blur={cardBlur}
                optics={feel.optics}
                className="relative mt-1.5 flex items-center justify-between gap-3 rounded-2xl px-3.5 py-3"
              >
                <div className="flex items-center gap-2.5">
                  <span className="nova-support-icon">
                    <YuanLineIcon />
                  </span>
                  <div>
                    <div className="text-[13px] font-medium text-[#eef5fc]">支付宝</div>
                    <div className="mt-0.5 text-[11px] text-[#8fa1b7]">唯一支持的付款方式</div>
                  </div>
                </div>
                <span className="rounded-full border border-[#8cc4ec]/35 bg-[#315d7d]/25 px-2 py-0.5 text-[10.5px] text-[#cfe7fa]">
                  已选择
                </span>
              </GlassCard>
            </div>

            <div>
              <div className="text-[11.5px] text-[#8fa1b7]">付款金额</div>
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                {FUNDING_PRESETS.map((amount) => (
                  <GlassButton
                    key={amount}
                    size="sm"
                    tint={feel.buttonTint}
                    aria-pressed={fundingAmount === amount}
                    onClick={() => setFundingAmount(amount)}
                  >
                    ¥{amount}
                  </GlassButton>
                ))}
              </div>
              <GlassInput
                size="md"
                className="mt-2.5 w-full"
                tint={feel.inputTint}
                blur={feel.inputBlur}
                optics={feel.optics}
                start={<span className="text-[12.5px] text-[#9fb0c4]">¥</span>}
                aria-label="支付宝付款金额"
                inputMode="decimal"
                placeholder="输入付款金额"
                value={fundingAmount}
                onValueChange={(value) => setFundingAmount(String(value ?? ''))}
              />
              {fundingAmount.trim() !== '' && !fundingAmountValid && (
                <p className="mt-1.5 text-[11.5px] text-[#efb4b4]">请输入大于 0 且不超过 100000、最多两位小数的金额。</p>
              )}
            </div>

            <GlassCard
              surface={feel.surface}
              live
              tint={cardTint}
              blur={cardBlur}
              optics={feel.optics}
              className="relative rounded-2xl px-3.5 py-3 text-[12px] leading-relaxed text-[#a8b8cb]"
            >
              支付宝收款信息尚未配置。请先由监护人提供支付宝收款码或收款链接；配置完成后即可用支付宝付款。
            </GlassCard>
          </div>
          <GlassDialogFooter>
            <GlassDialogClose>关闭</GlassDialogClose>
            <GlassDialogClose
              variant="solid"
              disabled={!fundingAmountValid || !ALIPAY_PAYMENT_URL}
              title={ALIPAY_PAYMENT_URL ? undefined : '支付宝收款信息尚未配置'}
              onClick={() => {
                if (!ALIPAY_PAYMENT_URL || !fundingAmountValid) return
                window.open(ALIPAY_PAYMENT_URL, '_blank', 'noopener,noreferrer')
              }}
            >
              去支付宝付款
            </GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>

      <GlassDialog
        open={authOpen}
        onOpenChange={(next) => {
          if (!next) closeAuth()
        }}
      >
        <GlassDialogContent dim={feel.surface === 'frosted' ? 0 : undefined} tint={feel.dialogTint} blur={feel.dialogBlur} optics={feel.paneOptics}>
          <GlassDialogTitle>连接 GitHub 并 Star</GlassDialogTitle>
          <GlassDialogDescription>
            只需授权一次。授权完成后会自动继续为仓库点亮 Star，窗口可以随时退出。
          </GlassDialogDescription>

          {auth?.status === 'starting' && (
            <GlassCard
              surface={feel.surface}
              live
              tint={cardTint}
              blur={cardBlur}
              optics={feel.optics}
              className="relative rounded-2xl px-3.5 py-4 text-center text-[13px] text-[#b8c7d9]"
            >
              正在向 GitHub 申请授权码…
            </GlassCard>
          )}

          {auth?.status === 'pending' && (
            <div className="flex flex-col gap-3">
              <GlassCard
                surface={feel.surface}
                live
                tint={cardTint}
                blur={cardBlur}
                optics={feel.optics}
                className="relative rounded-2xl px-3.5 py-3.5 text-center"
              >
                <div className="text-[11.5px] text-[#8fa1b7]">GitHub 设备授权码</div>
                <div className="mt-1.5 font-mono text-[27px] font-semibold tracking-[0.16em] text-[#eef5fc] select-all">
                  {auth.user_code}
                </div>
              </GlassCard>
              <p className="text-[12.5px] leading-relaxed text-[#a8b8cb]">
                点击「打开 GitHub 授权页」，登录后输入上面的授权码并批准；授权完成后这里会自动继续。退出授权窗口即取消本次 Star。
              </p>
              <div className="flex flex-wrap items-center gap-2.5">
                <GlassButton size="md" tint={feel.buttonTint} onClick={() => void copyCode()}>
                  复制授权码
                </GlassButton>
                <GlassButton
                  size="md"
                  material="tinted"
                  className="bg-[#315d7d] text-white"
                  onClick={openVerifyPage}
                >
                  打开 GitHub 授权页
                </GlassButton>
              </div>
              <p className="text-[11.5px] leading-relaxed text-[#7f90a5]">
                也可以手动打开 github.com/login/device 并输入授权码；授权码约 15 分钟内有效。
              </p>
            </div>
          )}

          {auth?.status === 'authorized' && (
            <GlassCard
              surface={feel.surface}
              live
              tint={cardTint}
              blur={cardBlur}
              optics={feel.optics}
              className="relative rounded-2xl px-3.5 py-4 text-center text-[13px] text-[#b8c7d9]"
            >
              授权成功，正在为 GitHub 仓库点亮 Star…
            </GlassCard>
          )}

          {authFailed && (
            <div className="flex flex-col gap-3">
              <GlassCard
                surface={feel.surface}
                live
                tint={cardTint}
                blur={cardBlur}
                optics={feel.optics}
                className="relative rounded-2xl px-3.5 py-3.5 text-[12.5px] leading-relaxed text-[#efc5c5]"
              >
                {auth?.error || 'GitHub 授权未完成，请重试。'}
              </GlassCard>
              <div>
                <GlassButton size="md" material="tinted" className={ACCENT_TINT} onClick={() => void beginAuth()}>
                  重新获取授权码
                </GlassButton>
              </div>
            </div>
          )}

          <GlassDialogFooter>
            <GlassDialogClose disabled={starring && auth?.status === 'authorized'}>退出授权</GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>
    </div>
  )
}
