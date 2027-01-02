'use client'

import { useEffect, useState, type ReactNode } from 'react'
import { GlassButton, GlassTabs } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { toast } from '@/components/liquid-glass/glass-toast'
import { api } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import type { NovaAccount, StatePayload } from '@/types'

type Props = {
  account: NovaAccount
  state: StatePayload
  refreshState: (silent?: boolean) => Promise<StatePayload | null>
  onLogout: () => void | Promise<void>
}

type Msg = { text: string; kind: '' | 'ok' | 'err' | 'warn' }
type PwMethod = 'password' | 'email' | 'phone'

function fmtDate(ts?: number): string {
  if (!ts) return '—'
  try {
    return new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false })
  } catch {
    return '—'
  }
}

function Notice({ kind, children }: { kind: 'error' | 'info' | 'warn' | 'ok'; children: ReactNode }) {
  const cls =
    kind === 'error'
      ? 'border-[#6b3a3a]/60 bg-[#3a1f1f]/30 text-[#e6b0b0]'
      : kind === 'warn'
        ? 'border-[#6b6040]/60 bg-[#2a2518]/45 text-[#d8c99a]'
        : kind === 'ok'
          ? 'border-[#3f6d8e]/60 bg-[#13334a]/35 text-[#b6d4ea]'
          : 'border-white/10 bg-white/5 text-[#9aa8ba]'
  return <div className={`nova-notice-enter rounded-xl border px-3.5 py-2.5 text-[12px] leading-relaxed ${cls}`}>{children}</div>
}

export function NovaAccountPanel({ account, state, refreshState, onLogout }: Props) {
  const [username, setUsername] = useState(account.username || '')
  const [email, setEmail] = useState(account.email || '')
  const [phone, setPhone] = useState(account.phone || '')
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileMsg, setProfileMsg] = useState<Msg>({ text: '', kind: '' })

  useEffect(() => {
    setUsername(account.username || '')
    setEmail(account.email || '')
    setPhone(account.phone || '')
  }, [account.username, account.email, account.phone])

  const [pwOpen, setPwOpen] = useState(false)
  const [pwMethod, setPwMethod] = useState<PwMethod>('password')
  const [oldPw, setOldPw] = useState('')
  const [code, setCode] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmPw, setConfirmPw] = useState('')
  const [pwBusy, setPwBusy] = useState(false)
  const [pwSending, setPwSending] = useState(false)
  const [pwMsg, setPwMsg] = useState<Msg>({ text: '', kind: '' })
  const [codeMsg, setCodeMsg] = useState<Msg>({ text: '', kind: '' })
  const [pwDevCode, setPwDevCode] = useState('')
  const [pwCool, setPwCool] = useState(0)

  useEffect(() => {
    if (pwCool <= 0) return
    const iv = window.setInterval(() => setPwCool((c) => (c <= 1 ? 0 : c - 1)), 1000)
    return () => window.clearInterval(iv)
  }, [pwCool])

  const dataDir = state.system.data_dir || '（见关于页）'
  const passwordless = !!account.windows_passwordless
  const profileDirty =
    username.trim() !== (account.username || '') ||
    email.trim().toLowerCase() !== (account.email || '') ||
    phone.replace(/[\s-]+/g, '') !== (account.phone || '')

  const inputProps = {
    size: 'md' as const,
    className: 'w-full',
    spellCheck: false,
    autoComplete: 'off',
  }

  async function saveProfile() {
    setProfileMsg({ text: '', kind: '' })
    if (!username.trim()) {
      setProfileMsg({ text: '用户名不能为空', kind: 'err' })
      return
    }
    if (!email.trim()) {
      setProfileMsg({ text: '邮箱必填，用于找回密码', kind: 'err' })
      return
    }
    setProfileBusy(true)
    try {
      await api('/api/auth/update-profile', {
        method: 'POST',
        body: { username: username.trim(), email: email.trim(), phone: phone.trim() },
      })
      await refreshState(true)
      setProfileMsg({ text: '账号资料已保存（修改用户名不需要密码或验证码）', kind: 'ok' })
      toast.success('账号资料已保存')
    } catch (e: any) {
      setProfileMsg({ text: e?.message || '保存失败', kind: 'err' })
    } finally {
      setProfileBusy(false)
    }
  }

  function openPasswordSection() {
    setPwOpen((v) => !v)
    setPwMsg({ text: '', kind: '' })
    setCodeMsg({ text: '', kind: '' })
    setPwDevCode('')
    setOldPw('')
    setCode('')
    setNewPw('')
    setConfirmPw('')
  }

  function resetCodeState() {
    setCode('')
    setCodeMsg({ text: '', kind: '' })
    setPwDevCode('')
    setPwCool(0)
  }

  async function sendPwCode() {
    setCodeMsg({ text: '', kind: '' })
    setPwDevCode('')
    if (pwMethod === 'email' && !account.email) {
      setCodeMsg({ text: '尚未绑定邮箱，请先在上方资料里填写邮箱并保存', kind: 'err' })
      return
    }
    if (pwMethod === 'phone' && !account.phone) {
      setCodeMsg({ text: '尚未绑定手机号，请先在上方资料里填写手机号并保存', kind: 'err' })
      return
    }
    setPwSending(true)
    try {
      const r = await api<{ ok: boolean; message: string; masked?: string; dev_code?: string }>('/api/auth/change-password/send-code', {
        method: 'POST',
        body: { channel: pwMethod },
      })
      setCodeMsg({ text: r.message || '验证码已发送', kind: r.dev_code ? 'warn' : 'ok' })
      setPwDevCode(r.dev_code || '')
      setPwCool(45)
    } catch (e: any) {
      setCodeMsg({ text: e?.message || '验证码发送失败', kind: 'err' })
    } finally {
      setPwSending(false)
    }
  }

  async function submitChangePassword() {
    setPwMsg({ text: '', kind: '' })
    if (newPw.length < 8) {
      setPwMsg({ text: '新密码至少需要 8 位', kind: 'err' })
      return
    }
    if (!/[A-Za-z]/.test(newPw) || !/\d/.test(newPw)) {
      setPwMsg({ text: '新密码必须同时包含字母和数字', kind: 'err' })
      return
    }
    if (newPw !== confirmPw) {
      setPwMsg({ text: '两次输入的新密码不一致', kind: 'err' })
      return
    }
    if (pwMethod === 'password' && !oldPw) {
      setPwMsg({ text: '请输入旧密码', kind: 'err' })
      return
    }
    if (pwMethod !== 'password' && !/^\d{6}$/.test(code.trim())) {
      setPwMsg({ text: '请输入 6 位数字验证码', kind: 'err' })
      return
    }
    const body: Record<string, string> = {
      method: pwMethod,
      new_password: newPw,
    }
    if (pwMethod === 'password') body.old_password = oldPw
    else body.code = code.trim()
    setPwBusy(true)
    try {
      await api('/api/auth/change-password', { method: 'POST', body })
      await refreshState(true)
      setOldPw('')
      setCode('')
      setNewPw('')
      setConfirmPw('')
      setPwDevCode('')
      setPwCool(0)
      setCodeMsg({ text: '', kind: '' })
      setPwMsg({ text: '密码已修改。其他窗口或设备上的旧登录状态已全部失效。', kind: 'ok' })
      toast.success('AI Assistant 密码已修改')
    } catch (e: any) {
      setPwMsg({ text: e?.message || '修改密码失败', kind: 'err' })
    } finally {
      setPwBusy(false)
    }
  }

  const methodAvailable = pwMethod === 'password' || (pwMethod === 'email' ? !!account.email : !!account.phone)
  const methodLabel = pwMethod === 'password' ? '旧密码' : pwMethod === 'email' ? '绑定邮箱' : '绑定手机号'

  return (
    <div className="flex flex-col gap-4">
      <section className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[14px] font-semibold text-[#eef2f7]">AI Assistant 账号与安全</span>
            <span className="rounded-full border border-[#3f6d8e]/60 bg-[#13334a]/40 px-2 py-0.5 text-[11px] text-[#b6d4ea]">
              与系统账号绑定
            </span>
          </div>
          <GlassButton size="md" disabled={pwBusy || profileBusy} onClick={() => void onLogout()}>
            锁定并退出
          </GlassButton>
        </div>
        <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
          这个 AI Assistant 账号只属于当前系统用户；聊天、API Key、插件、背景与设置都保存在独立目录，其他系统账号看不到。
        </p>

        <div className="mt-3.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2">
            <span className="shrink-0 text-[12px] text-[#8492a5]">系统账号</span>
            <span className="min-w-0 truncate text-right text-[12.5px] text-[#dbe4ee]" title={`${account.windows_user}${account.windows_domain ? ` @ ${account.windows_domain}` : ''}`}>
              {account.windows_user || '—'}
              {account.windows_domain ? ` @ ${account.windows_domain}` : ''}
            </span>
          </div>
          <div className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2">
            <span className="shrink-0 text-[12px] text-[#8492a5]">账号 ID</span>
            <span className="min-w-0 truncate text-right font-mono text-[12px] text-[#cbd6e3]" title={account.account_id}>
              {account.account_id}
            </span>
          </div>
          <div className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2">
            <span className="shrink-0 text-[12px] text-[#8492a5]">登录保持</span>
            <span className="min-w-0 truncate text-right text-[12.5px] text-[#dbe4ee]">
              {passwordless ? '每次启动都要输入 AI Assistant 密码' : '此系统账号下保持登录（30 天）'}
            </span>
          </div>
          <div className="flex items-baseline justify-between gap-3 rounded-xl border border-white/8 bg-[#070b11]/35 px-3 py-2">
            <span className="shrink-0 text-[12px] text-[#8492a5]">上次登录</span>
            <span className="min-w-0 truncate text-right text-[12.5px] text-[#dbe4ee]">{fmtDate(account.last_login)}</span>
          </div>
        </div>

        {passwordless && (
          <div className="mt-3">
            <Notice kind="warn">
              当前电脑账号未确认设置系统登录密码。AI Assistant 已强制你设置独立密码，并且不会长期记住登录状态；建议尽快在系统设置里为电脑账号设置登录密码。AI Assistant 不会也不能在后台修改系统密码。
            </Notice>
          </div>
        )}

        <div className="mt-4 border-t border-white/8 pt-3.5">
          <div className="text-[13px] font-semibold text-[#e7edf4]">账号资料</div>
          <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
            用户名修改无需任何密码或验证码，直接保存即可；邮箱用于找回密码，中国大陆手机号用于短信验证（选填）。
          </p>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex min-w-0 flex-col gap-1.5">
              <span className="text-[12.5px] font-medium text-[#dfe6ef]">AI Assistant 用户名</span>
              <GlassInput
                {...inputProps}
                aria-label="AI Assistant 用户名"
                placeholder="显示名"
                clearable={false}
                value={username}
                onValueChange={(v) => setUsername(String(v ?? ''))}
              />
            </label>
            <label className="flex min-w-0 flex-col gap-1.5">
              <span className="text-[12.5px] font-medium text-[#dfe6ef]">中国大陆手机号（选填）</span>
              <GlassInput
                {...inputProps}
                aria-label="手机号"
                placeholder="11 位手机号，可留空"
                clearable={false}
                value={phone}
                onValueChange={(v) => setPhone(String(v ?? ''))}
              />
            </label>
            <label className="flex min-w-0 flex-col gap-1.5 sm:col-span-2">
              <span className="text-[12.5px] font-medium text-[#dfe6ef]">邮箱（找回密码）</span>
              <GlassInput
                {...inputProps}
                aria-label="邮箱"
                placeholder="name@example.com"
                clearable={false}
                value={email}
                onValueChange={(v) => setEmail(String(v ?? ''))}
              />
            </label>
          </div>
          {profileMsg.text && (
            <div className="mt-3">
              <Notice kind={profileMsg.kind === 'ok' ? 'ok' : profileMsg.kind === 'err' ? 'error' : 'info'}>{profileMsg.text}</Notice>
            </div>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <GlassButton
              size="md"
              material="tinted"
              className={ACCENT_TINT}
              disabled={profileBusy || !profileDirty}
              onClick={() => void saveProfile()}
            >
              {profileBusy ? '保存中…' : '保存账号资料'}
            </GlassButton>
            {profileDirty && (
              <GlassButton
                size="md"
                className="nova-inline-enter"
                disabled={profileBusy}
                onClick={() => {
                  setUsername(account.username || '')
                  setEmail(account.email || '')
                  setPhone(account.phone || '')
                  setProfileMsg({ text: '', kind: '' })
                }}
              >
                还原
              </GlassButton>
            )}
            <span className="text-[11.5px] text-[#7f8da0]">改用户名无需验证</span>
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-white/10 bg-[#0a0f16]/45 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-[14px] font-semibold text-[#eef2f7]">修改 AI Assistant 密码</div>
          <GlassButton size="md" onClick={openPasswordSection}>
            {pwOpen ? '收起改密' : '修改密码'}
          </GlassButton>
        </div>
        <p className="mt-1 text-[12px] leading-relaxed text-[#8492a5]">
          改密码必须先通过以下三种方式之一：输入旧密码、绑定邮箱验证码、或绑定中国大陆手机号验证码。修改成功后旧登录状态全部失效。
        </p>

        <div className="nova-collapse" data-open={pwOpen ? 'true' : 'false'}>
          <div className="nova-collapse-inner">
          <div className="mt-3.5 flex flex-col gap-3 border-t border-white/8 pt-3.5">
            <GlassTabs
              aria-label="修改密码验证方式"
              size="md"
              value={pwMethod}
              onValueChange={(v) => {
                setPwMethod(v as PwMethod)
                setOldPw('')
                resetCodeState()
                setPwMsg({ text: '', kind: '' })
              }}
              options={[
                { value: 'password', label: '旧密码' },
                { value: 'email', label: '邮箱验证码' },
                { value: 'phone', label: '短信验证码' },
              ]}
              className="self-start"
            />

            {!methodAvailable && (
              <Notice kind="warn">
                {pwMethod === 'email'
                  ? '尚未绑定邮箱：请先在上方「账号资料」填写邮箱并保存。'
                  : '尚未绑定手机号：请先在上方「账号资料」填写中国大陆手机号并保存。'}
              </Notice>
            )}

            {pwMethod === 'password' ? (
              <label key="password" className="nova-mode-enter flex min-w-0 flex-col gap-1.5">
                <span className="text-[12.5px] font-medium text-[#dfe6ef]">旧密码</span>
                <GlassInput
                  {...inputProps}
                  aria-label="旧密码"
                  type="password"
                  autoComplete="current-password"
                  placeholder="输入当前 AI Assistant 密码"
                  clearable={false}
                  value={oldPw}
                  onValueChange={(v) => setOldPw(String(v ?? ''))}
                />
              </label>
            ) : (
              <div key={pwMethod} className="nova-mode-enter flex flex-col gap-3">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="flex min-w-[12rem] flex-1 flex-col gap-1.5">
                    <span className="text-[12.5px] font-medium text-[#dfe6ef]">{methodLabel}验证码</span>
                    <GlassInput
                      {...inputProps}
                      aria-label="验证码"
                      placeholder="6 位数字验证码"
                      clearable={false}
                      value={code}
                      onValueChange={(v) => setCode(String(v ?? '').replace(/\D+/g, '').slice(0, 6))}
                    />
                  </label>
                  <GlassButton
                    size="md"
                    disabled={pwSending || pwCool > 0 || !methodAvailable}
                    onClick={() => void sendPwCode()}
                  >
                    {pwSending ? '发送中…' : pwCool > 0 ? `${pwCool} 秒后重发` : '发送验证码'}
                  </GlassButton>
                </div>
                {codeMsg.text && (
                  <Notice kind={codeMsg.kind === 'ok' ? 'ok' : codeMsg.kind === 'err' ? 'error' : codeMsg.kind === 'warn' ? 'warn' : 'info'}>
                    {codeMsg.text}
                    {pwDevCode && (
                      <div className="mt-1 text-[15px] font-semibold tracking-[0.16em] tabular-nums text-[#f0e4bd]">{pwDevCode}</div>
                    )}
                  </Notice>
                )}
                <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                  {pwMethod === 'email'
                    ? `真实邮件发送需在账号数据目录配置 auth_mail.json：${dataDir}\\auth_mail.json（SMTP 服务器与授权码，示例见《使用教程.md》）。`
                    : `短信不会默认开通：需在账号数据目录配置 auth_sms.json：${dataDir}\\auth_sms.json，将验证码请求转发给你选择的中国大陆短信网关（可能产生费用）。`}
                </p>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="flex min-w-0 flex-col gap-1.5">
                <span className="text-[12.5px] font-medium text-[#dfe6ef]">新密码</span>
                <GlassInput
                  {...inputProps}
                  aria-label="新密码"
                  type="password"
                  autoComplete="new-password"
                  placeholder="至少 8 位，含字母和数字"
                  clearable={false}
                  value={newPw}
                  onValueChange={(v) => setNewPw(String(v ?? ''))}
                />
              </label>
              <label className="flex min-w-0 flex-col gap-1.5">
                <span className="text-[12.5px] font-medium text-[#dfe6ef]">确认新密码</span>
                <GlassInput
                  {...inputProps}
                  aria-label="确认新密码"
                  type="password"
                  autoComplete="new-password"
                  placeholder="再次输入新密码"
                  clearable={false}
                  value={confirmPw}
                  onValueChange={(v) => setConfirmPw(String(v ?? ''))}
                />
              </label>
            </div>

            {pwMsg.text && <Notice kind={pwMsg.kind === 'ok' ? 'ok' : pwMsg.kind === 'err' ? 'error' : 'info'}>{pwMsg.text}</Notice>}

            <div className="flex flex-wrap items-center gap-2">
              <GlassButton
                size="md"
                material="tinted"
                className={ACCENT_TINT}
                disabled={pwBusy}
                onClick={() => void submitChangePassword()}
              >
                {pwBusy ? '正在修改…' : '确认修改密码'}
              </GlassButton>
              <GlassButton size="md" disabled={pwBusy} onClick={openPasswordSection}>
                取消
              </GlassButton>
            </div>
          </div>
          </div>
        </div>

        <p className="mt-3 text-[11.5px] leading-relaxed text-[#7f8da0]">
          忘记 AI Assistant 密码时，在登录页点「忘记密码」，用绑定邮箱（或已配置短信网关的绑定手机号）验证码重置密码。账号数据目录：{dataDir}
        </p>
      </section>
    </div>
  )
}