'use client'

import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { GlassButton, GlassTabs } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { BrandMark } from '@/components/BrandMark'
import { api } from '@/lib/api'
import { ACCENT_TINT } from '@/lib/data'
import type { AuthStatus } from '@/types'

type Props = {
  status: AuthStatus
  onAuthed: () => Promise<void> | void
}

type Mode = 'login' | 'setup' | 'forgot'

function Notice({ kind, children }: { kind: 'error' | 'info' | 'warn' | 'ok'; children: ReactNode }) {
  const cls =
    kind === 'error'
      ? 'border-[#6b3a3a]/60 bg-[#3a1f1f]/30 text-[#e6b0b0]'
      : kind === 'warn'
        ? 'border-[#6b6040]/60 bg-[#2a2518]/45 text-[#d8c99a]'
        : kind === 'ok'
          ? 'border-[#3f6d8e]/60 bg-[#13334a]/35 text-[#b6d4ea]'
          : 'border-white/10 bg-white/5 text-[#9aa8ba]'
  return <div className={`nova-notice-enter rounded-xl border px-3.5 py-3 text-[12.5px] leading-relaxed ${cls}`}>{children}</div>
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex min-w-0 flex-col gap-2">
      <span className="flex flex-wrap items-baseline justify-between gap-x-2">
        <span className="text-sm font-medium text-[#dfe6ef]">{label}</span>
        {hint && <span className="text-[11.5px] font-normal text-[#7f8da0]">{hint}</span>}
      </span>
      {children}
    </label>
  )
}

export function AuthScreen({ status, onAuthed }: Props) {
  const [mode, setMode] = useState<Mode>(status.setup_required ? 'setup' : 'login')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(status.setup_required ? '' : '')

  // 首次建号
  const winUser = status.windows.user || ''
  const winPasswordless = !!status.windows.passwordless
  const [username, setUsername] = useState(winUser)
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')

  // 登录
  const [loginPassword, setLoginPassword] = useState('')

  // 忘记密码
  const [channel, setChannel] = useState<'email' | 'phone'>('email')
  const [resetCode, setResetCode] = useState('')
  const [resetPassword, setResetPassword] = useState('')
  const [resetConfirm, setResetConfirm] = useState('')
  const [resetSent, setResetSent] = useState('')
  const [resetDevCode, setResetDevCode] = useState('')
  const [cool, setCool] = useState(0)

  useEffect(() => {
    if (cool <= 0) return
    const iv = window.setInterval(() => setCool((c) => (c <= 1 ? 0 : c - 1)), 1000)
    return () => window.clearInterval(iv)
  }, [cool])

  function switchMode(next: Mode) {
    setMode(next)
    setError('')
    setNotice('')
    setPassword('')
    setConfirm('')
    setLoginPassword('')
    setResetCode('')
    setResetPassword('')
    setResetConfirm('')
    setResetSent('')
    setResetDevCode('')
  }

  function inputProps() {
    return {
      size: 'lg' as const,
      className: 'w-full',
      spellCheck: false,
      autoComplete: 'off',
    }
  }

  async function submitSetup(e: FormEvent) {
    e.preventDefault()
    setError('')
    setNotice('')
    const uname = username.trim()
    const mail = email.trim()
    const ph = phone.trim()
    if (!uname) return setError('用户名不能为空')
    if (!mail) return setError('请填写邮箱，用于找回密码')
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(mail)) return setError('邮箱格式不正确')
    if (ph) {
      const norm = ph.replace(/[\s-]+/g, '').replace(/^\+86/, '')
      if (!/^1[3-9]\d{9}$/.test(norm)) return setError('请输入 11 位中国大陆手机号（1 开头，第二位 3–9），或留空')
    }
    if (password.length < 8) return setError('密码至少需要 8 位')
    if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return setError('密码必须同时包含字母和数字')
    if (password !== confirm) return setError('两次输入的密码不一致')
    setBusy(true)
    try {
      await api('/api/auth/setup', { method: 'POST', body: { username: uname, email: mail, phone: ph, password } })
      await onAuthed()
    } catch (err: any) {
      setError(err?.message || '创建账号失败')
    } finally {
      setBusy(false)
    }
  }

  async function submitLogin(e: FormEvent) {
    e.preventDefault()
    setError('')
    setNotice('')
    if (!loginPassword) return setError('请输入 AI Assistant 密码')
    setBusy(true)
    try {
      await api('/api/auth/login', { method: 'POST', body: { password: loginPassword } })
      await onAuthed()
    } catch (err: any) {
      setError(err?.message || '登录失败')
    } finally {
      setBusy(false)
    }
  }

  async function sendResetCode() {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const r = await api<{ ok: boolean; message: string; masked?: string; dev_code?: string }>('/api/auth/forgot/send-code', {
        method: 'POST',
        body: { channel },
      })
      setResetSent(r.message || '验证码已发送')
      setResetDevCode(r.dev_code || '')
      setCool(45)
    } catch (err: any) {
      setError(err?.message || '验证码发送失败')
    } finally {
      setBusy(false)
    }
  }

  async function submitReset(e: FormEvent) {
    e.preventDefault()
    setError('')
    setNotice('')
    if (!/^\d{6}$/.test(resetCode.trim())) return setError('请输入 6 位数字验证码')
    if (resetPassword.length < 8) return setError('新密码至少需要 8 位')
    if (!/[A-Za-z]/.test(resetPassword) || !/\d/.test(resetPassword)) return setError('新密码必须同时包含字母和数字')
    if (resetPassword !== resetConfirm) return setError('两次输入的新密码不一致')
    setBusy(true)
    try {
      await api('/api/auth/forgot/reset', { method: 'POST', body: { channel, code: resetCode.trim(), new_password: resetPassword } })
      setMode('login')
      setLoginPassword('')
      setResetCode('')
      setResetPassword('')
      setResetConfirm('')
      setResetSent('')
      setResetDevCode('')
      setNotice('密码已重置，请使用新密码登录。')
    } catch (err: any) {
      setError(err?.message || '重置密码失败')
    } finally {
      setBusy(false)
    }
  }

  const sidePoints = [
    { n: '01', title: '按电脑账号自动绑定', desc: '每个电脑用户第一次启动 AI Assistant 时，只创建并进入自己的本地账号与独立数据目录。' },
    { n: '02', title: '密码强制设置', desc: '每个 AI Assistant 账号都必须设置密码；系统账号没有可用密码保护时，每次启动都要输入 AI Assistant 密码。' },
    { n: '03', title: '用户名随时改，改密要验证', desc: '用户名无需额外验证即可修改；改密码必须验证旧密码、邮箱或中国大陆手机号。' },
  ]

  return (
    <div className="nova-view-enter nova-scroll relative z-10 h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto flex min-h-full w-full max-w-[1180px] flex-col px-5 py-4 sm:px-8">
        <header className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <span className="flex size-8 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#f1f5f9]">
              <BrandMark size={17} />
            </span>
            <span className="text-[17px] font-semibold tracking-[-0.01em] text-[#f4f7fa]">AI Assistant</span>
            <span className="ml-0.5 rounded-full border border-white/10 px-2 py-0.5 text-[10.5px] font-medium tracking-[0.12em] text-[#96a4b6]">
              LOCAL AGENT
            </span>
          </div>
          <span className="text-[12px] text-[#8e9cae]">
            {mode === 'setup' ? '首次建号' : mode === 'forgot' ? '找回密码' : '账号锁定'}
          </span>
        </header>

        <div className="grid flex-1 items-center gap-7 py-2 lg:grid-cols-[minmax(0,1fr)_minmax(0,540px)] lg:gap-10">
          <section className="hidden lg:block">
            <p className="text-[12px] font-medium tracking-[0.2em] text-[#8fa3b8]">一个电脑账号，一份独立的 AI Assistant</p>
            <h1 className="mt-3 text-[42px] leading-[1.06] font-semibold tracking-[-0.04em] text-[#f5f7fa] xl:text-[50px]">
              你的账号，
              <br />
              只属于这台电脑上的你。
            </h1>
            <p className="mt-4 max-w-[30rem] text-[14px] leading-[1.75] text-[#9aa8ba]">
              下载或安装包本身不会上传账号信息；AI Assistant 在首次启动时读取当前电脑账号并绑定，每个系统用户拥有独立的聊天、密钥、插件与设置。
            </p>
            <div className="mt-5 max-w-[33rem] border-t border-white/10">
              {sidePoints.map((p, i) => (
                <div
                  key={p.n}
                  style={{ animationDelay: `${120 + i * 70}ms` }}
                  className="nova-auth-side-point flex gap-4 border-b border-white/10 py-2.5"
                >
                  <span className="w-7 shrink-0 pt-0.5 font-mono text-[12px] text-[#7f93a8]">{p.n}</span>
                  <div>
                    <div className="text-[14px] font-semibold text-[#eef2f7]">{p.title}</div>
                    <div className="mt-0.5 text-[12.5px] leading-relaxed text-[#93a1b3]">{p.desc}</div>
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-4 max-w-[33rem] text-[12px] leading-relaxed text-[#7f8da0]">
              使用前可先阅读随包的《使用教程.md》；忘记密码时可通过绑定邮箱重置。
            </p>
          </section>

          <section className="nova-panel rounded-[26px] border p-5 sm:p-6">
            {mode === 'setup' && (
              <form key="setup" className="nova-mode-enter flex flex-col gap-3.5" onSubmit={submitSetup} noValidate>
                <div>
                  <h2 className="text-[20px] font-semibold tracking-[-0.015em] text-[#f2f5f9]">为当前电脑账号创建 AI Assistant 账号</h2>
                  <p className="mt-1 text-[12.5px] leading-relaxed text-[#93a0b2]">
                    已读取电脑账号 <span className="font-medium text-[#dbe4ee]">{winUser || '当前用户'}</span>
                    （{status.windows.account_id || '本地账号'}）。以下姓名是 AI Assistant 内的用户名，可随时修改。
                  </p>
                </div>

                {winPasswordless && (
                  <Notice kind="warn">
                    <strong className="font-semibold">当前电脑账号可能没有系统登录密码保护。</strong>
                    你必须为 AI Assistant 设置独立密码（强制要求），且每次启动都要输入它；同时建议尽快在系统设置里为电脑账号设置登录密码。AI Assistant
                    不会也不能在后台替你修改系统密码。
                  </Notice>
                )}

                <Field label="AI Assistant 用户名" hint="可随时修改">
                  <GlassInput
                    {...inputProps()}
                    aria-label="AI Assistant 用户名"
                    placeholder="输入显示名"
                    clearable={false}
                    value={username}
                    onValueChange={(v) => setUsername(String(v ?? ''))}
                  />
                </Field>

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="邮箱" hint="必填">
                    <GlassInput
                      {...inputProps()}
                      aria-label="邮箱"
                      placeholder="name@example.com"
                      clearable={false}
                      value={email}
                      onValueChange={(v) => setEmail(String(v ?? ''))}
                    />
                  </Field>
                  <Field label="中国大陆手机号" hint="选填">
                    <GlassInput
                      {...inputProps()}
                      aria-label="手机号"
                      placeholder="11 位手机号"
                      clearable={false}
                      value={phone}
                      onValueChange={(v) => setPhone(String(v ?? ''))}
                    />
                  </Field>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="AI Assistant 密码" hint="字母+数字，至少 8 位">
                    <GlassInput
                      {...inputProps()}
                      aria-label="AI Assistant 密码"
                      type="password"
                      autoComplete="new-password"
                      placeholder="设置密码"
                      clearable={false}
                      value={password}
                      onValueChange={(v) => setPassword(String(v ?? ''))}
                    />
                  </Field>
                  <Field label="确认密码">
                    <GlassInput
                      {...inputProps()}
                      aria-label="确认密码"
                      type="password"
                      autoComplete="new-password"
                      placeholder="再次输入密码"
                      clearable={false}
                      value={confirm}
                      onValueChange={(v) => setConfirm(String(v ?? ''))}
                    />
                  </Field>
                </div>

                {error && <Notice kind="error">{error}</Notice>}
                {notice && <Notice kind="ok">{notice}</Notice>}

                <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
                  <p className="max-w-[17rem] text-[11.5px] leading-relaxed text-[#7f8da0]">
                    密码只以 scrypt 哈希保存在本机账号目录；数据目录按电脑账号隔离。
                  </p>
                  <GlassButton
                    type="submit"
                    size="lg"
                    material="tinted"
                    className={ACCENT_TINT}
                    disabled={busy}
                  >
                    {busy ? '正在创建…' : '创建账号并进入 AI Assistant'}
                  </GlassButton>
                </div>
              </form>
            )}

            {mode === 'login' && (
              <form key="login" className="nova-mode-enter flex flex-col gap-4" onSubmit={submitLogin} noValidate>
                <div>
                  <h2 className="text-[21px] font-semibold tracking-[-0.015em] text-[#f2f5f9]">输入 AI Assistant 密码</h2>
                  <p className="mt-1 text-[12.5px] leading-relaxed text-[#93a0b2]">
                    此 AI Assistant 账号与此电脑账号绑定，聊天记录、API Key 与插件只保存在对应的独立目录中。
                  </p>
                </div>

                {winPasswordless && (
                  <Notice kind="warn">
                    当前电脑账号未确认设置系统登录密码：AI Assistant 不会长期记住登录状态，每次启动或关闭窗口后重新打开都需要输入 AI Assistant
                    密码。建议为电脑账号设置系统登录密码。
                  </Notice>
                )}

                <Field label="AI Assistant 密码">
                  <GlassInput
                    {...inputProps()}
                    aria-label="AI Assistant 密码"
                    type="password"
                    autoComplete="current-password"
                    placeholder="输入 AI Assistant 密码"
                    clearable={false}
                    value={loginPassword}
                    onValueChange={(v) => setLoginPassword(String(v ?? ''))}
                  />
                </Field>

                {error && <Notice kind="error">{error}</Notice>}
                {notice && <Notice kind="ok">{notice}</Notice>}

                <div className="flex flex-wrap items-center gap-2">
                  <GlassButton
                    type="submit"
                    size="lg"
                    material="tinted"
                    className={`${ACCENT_TINT} flex-1`}
                    disabled={busy}
                  >
                    {busy ? '正在验证…' : '进入 AI Assistant'}
                  </GlassButton>
                  <GlassButton type="button" size="lg" disabled={busy} onClick={() => switchMode('forgot')}>
                    忘记密码
                  </GlassButton>
                </div>
                <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                  想切换电脑用户？请退出当前系统账号，用另一个系统账号登录后再重新打开 AI Assistant，两个账号的数据互不相通。
                </p>
              </form>
            )}

            {mode === 'forgot' && (
              <form key="forgot" className="nova-mode-enter flex flex-col gap-3.5" onSubmit={submitReset} noValidate>
                <div>
                  <h2 className="text-[20px] font-semibold tracking-[-0.015em] text-[#f2f5f9]">找回 AI Assistant 密码</h2>
                  <p className="mt-1 text-[12.5px] leading-relaxed text-[#93a0b2]">
                    通过绑定邮箱重置密码；如果已绑定中国大陆手机号并配置了短信网关，也可以用短信验证码。
                  </p>
                </div>

                <div className="flex flex-col gap-2">
                  <span className="text-sm font-medium text-[#dfe6ef]">验证方式</span>
                  <GlassTabs
                    aria-label="找回密码验证方式"
                    size="md"
                    value={channel}
                    onValueChange={(v) => {
                      setChannel(v as 'email' | 'phone')
                      setResetSent('')
                      setResetDevCode('')
                      setError('')
                      setCool(0)
                    }}
                    options={[
                      { value: 'email', label: '邮箱验证' },
                      { value: 'phone', label: '短信验证' },
                    ]}
                    className="self-start"
                  />
                </div>

                {status.dev_codes && (
                  <Notice kind="info">
                    开发模式已开启（NOVA_AUTH_DEV_CODES=1）：验证码会直接显示在界面上，仅用于本机测试。
                  </Notice>
                )}

                {!status.dev_codes && (
                  <p className="text-[11.5px] leading-relaxed text-[#7f8da0]">
                    {channel === 'email'
                      ? '邮件验证码需要在账号数据目录配置 auth_mail.json（SMTP 服务器与授权码），具体写法见《使用教程.md》。'
                      : '短信验证码不会默认开通：需要在账号数据目录配置 auth_sms.json，把验证码发送请求转发给你选择的中国大陆短信网关（可能产生费用）。'}
                  </p>
                )}

                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <Field label="验证码" hint="6 位数字">
                      <GlassInput
                        {...inputProps()}
                        aria-label="验证码"
                        placeholder="输入验证码"
                        clearable={false}
                        value={resetCode}
                        onValueChange={(v) => setResetCode(String(v ?? '').replace(/\D+/g, '').slice(0, 6))}
                      />
                    </Field>
                  </div>
                  <GlassButton
                    type="button"
                    size="lg"
                    disabled={busy || cool > 0}
                    onClick={() => void sendResetCode()}
                  >
                    {cool > 0 ? `${cool} 秒后重发` : '发送验证码'}
                  </GlassButton>
                </div>

                {resetSent && (
                  <Notice kind={resetDevCode ? 'warn' : 'ok'}>
                    {resetSent}
                    {resetDevCode && (
                      <div className="mt-1 text-[15px] font-semibold tracking-[0.16em] tabular-nums text-[#f0e4bd]">
                        {resetDevCode}
                      </div>
                    )}
                  </Notice>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="新密码" hint="字母+数字，至少 8 位">
                    <GlassInput
                      {...inputProps()}
                      aria-label="新密码"
                      type="password"
                      autoComplete="new-password"
                      placeholder="设置新密码"
                      clearable={false}
                      value={resetPassword}
                      onValueChange={(v) => setResetPassword(String(v ?? ''))}
                    />
                  </Field>
                  <Field label="确认新密码">
                    <GlassInput
                      {...inputProps()}
                      aria-label="确认新密码"
                      type="password"
                      autoComplete="new-password"
                      placeholder="再次输入新密码"
                      clearable={false}
                      value={resetConfirm}
                      onValueChange={(v) => setResetConfirm(String(v ?? ''))}
                    />
                  </Field>
                </div>

                {error && <Notice kind="error">{error}</Notice>}
                {notice && <Notice kind="ok">{notice}</Notice>}

                <div className="flex flex-wrap items-center gap-2">
                  <GlassButton
                    type="submit"
                    size="lg"
                    material="tinted"
                    className={`${ACCENT_TINT} flex-1`}
                    disabled={busy}
                  >
                    {busy ? '正在重置…' : '重置密码'}
                  </GlassButton>
                  <GlassButton type="button" size="lg" disabled={busy} onClick={() => switchMode('login')}>
                    返回登录
                  </GlassButton>
                </div>
              </form>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}