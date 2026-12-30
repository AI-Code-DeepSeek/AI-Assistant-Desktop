'use client'

import { BrandMark } from '@/components/BrandMark'
import { ProviderForm } from '@/components/ProviderForm'
import type { Provider } from '@/types'

type Props = {
  onOnboarded: (provider: Provider) => Promise<void>
}

const POINTS = [
  { n: '01', title: '不内置任何模型', desc: '接口地址、API Key、模型清单全部由你自己填写，随时可换。' },
  { n: '02', title: '对这台电脑有完整控制权', desc: '终端、文件、网页、剪贴板与基础键鼠操作，都能在你的授权范围内直接操作。' },
  { n: '03', title: '本地优先，数据留在这里', desc: '聊天记录与密钥只存在本机账号目录；API Key 经系统安全加密保存。' },
]

export function Onboarding({ onOnboarded }: Props) {
  return (
    <div className="nova-view-enter nova-scroll relative z-10 h-full overflow-y-auto overflow-x-hidden">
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
          <span className="text-[12px] text-[#8e9cae]">首次配置</span>
        </header>

        <div className="grid flex-1 items-center gap-7 py-2 lg:grid-cols-[minmax(0,1fr)_minmax(0,600px)] lg:gap-10">
          <section>
            <p className="text-[12px] font-medium tracking-[0.2em] text-[#8fa3b8]">运行在你这台电脑上的自控 Agent</p>
            <h1 className="mt-3 text-[56px] leading-none font-semibold tracking-[-0.045em] text-[#f5f7fa] sm:text-[66px]">
              AI Assistant
            </h1>
            <p className="mt-4 max-w-[30rem] text-[22px] leading-[1.35] font-medium tracking-[-0.02em] text-[#dbe3ee] sm:text-[26px]">
              你自己的模型，操作你自己的电脑。
            </p>
            <p className="mt-3 max-w-[31rem] text-[14px] leading-[1.75] text-[#9aa8ba]">
              不绑定任何厂商，也不替你填 Key。接入一个 OpenAI 兼容接口（DeepSeek、通义千问、Kimi、智谱 GLM、豆包、腾讯混元、百度文心等国内主流模型均可），就可以让 AI Assistant
              在非管理员权限下操作终端、文件与基础系统功能，并把每一步结果交回给你。
            </p>

            <div className="mt-6 max-w-[33rem] border-t border-white/10">
              {POINTS.map((p, i) => (
                <div
                  key={p.n}
                  style={{ animationDelay: `${140 + i * 70}ms` }}
                  className="nova-onboarding-point flex gap-4 border-b border-white/10 py-2.5"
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
              AI Assistant 以当前系统标准用户权限运行，不请求管理员提权；涉及敏感操作时可按你的设置逐一确认。
            </p>
          </section>

          <section className="nova-onboarding-form nova-panel rounded-[26px] border p-5 sm:p-6">
            <ProviderForm mode="onboarding" onSaved={onOnboarded} />
          </section>
        </div>
      </div>
    </div>
  )
}