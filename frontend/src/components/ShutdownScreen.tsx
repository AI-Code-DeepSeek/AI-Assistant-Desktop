import { BrandMark } from '@/components/BrandMark'

export function ShutdownScreen() {
  return (
    <div className="nova-view-enter relative z-10 flex h-full items-center justify-center px-6">
      <div className="nova-shutdown-card nova-panel w-full max-w-[420px] rounded-[28px] border px-6 py-8 text-center">
        <span className="nova-shutdown-mark mx-auto flex size-12 items-center justify-center rounded-full border border-white/15 bg-white/5 text-[#eef3f9]">
          <BrandMark size={24} />
        </span>
        <h1 className="mt-4 text-[22px] font-semibold tracking-[-0.02em] text-[#f2f5f9]">AI Assistant 已退出</h1>
        <p className="mt-2 text-[13.5px] leading-relaxed text-[#93a1b3]">后台服务已停止，可以关闭这个窗口了。</p>
      </div>
    </div>
  )
}