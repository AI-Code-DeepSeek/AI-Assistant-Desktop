/**
 * 各模型提供商的官方充值 / 账单页面。
 *
 * 仅收录已经通过官方文档或官网链接核实过的地址；本地模型与无法确认的
 * 自定义地址不显示「充值」按钮，避免把用户带到非官方页面。
 */
type RechargeRule = {
  url: string
  matchName: RegExp
  matchHost: RegExp
}

const RECHARGE_RULES: RechargeRule[] = [
  {
    url: 'https://platform.kimi.com/console/recharge',
    matchName: /kimi|moonshot|月之暗面/i,
    matchHost: /(^|\.)(moonshot\.cn|kimi\.com|kimi\.ai)$/i,
  },
  {
    url: 'https://platform.deepseek.com/top_up',
    matchName: /deepseek|深度求索/i,
    matchHost: /(^|\.)deepseek\.com$/i,
  },
  {
    url: 'https://billing-cost.console.aliyun.com/home',
    matchName: /阿里云|百炼|qwen|通义|dashscope/i,
    matchHost: /(^|\.)(aliyuncs\.com|aliyun\.com)$/i,
  },
  {
    url: 'https://open.bigmodel.cn/finance/overview',
    matchName: /智谱|glm|bigmodel|zhipu/i,
    matchHost: /(^|\.)(bigmodel\.cn|zhipuai\.cn)$/i,
  },
  {
    url: 'https://console.volcengine.com/finance/funding/recharge',
    matchName: /豆包|火山方舟|火山引擎|volcengine|doubao/i,
    matchHost: /(^|\.)(volces\.com|volcengine\.com|bytedance\.net)$/i,
  },
  {
    url: 'https://console.cloud.tencent.com/expense/recharge',
    matchName: /腾讯混元|混元|hunyuan|tencent/i,
    matchHost: /(^|\.)(hunyuan\.cloud\.tencent\.com|tencentcloudapi\.com|tencent\.com)$/i,
  },
  {
    url: 'https://console.bce.baidu.com/finance/',
    matchName: /百度千帆|千帆|qianfan|baidu|文心/i,
    matchHost: /(^|\.)(baidubce\.com|baidu\.com)$/i,
  },
  {
    url: 'https://platform.minimaxi.com/user-center/payment/balance',
    matchName: /minimax|海螺|稀宇/i,
    matchHost: /(^|\.)(minimaxi\.com|minimax\.cn|minimax\.io)$/i,
  },
  {
    url: 'https://platform.stepfun.com/account-info',
    matchName: /阶跃|stepfun|stepfun/i,
    matchHost: /(^|\.)stepfun\.com$/i,
  },
  {
    url: 'https://cloud.siliconflow.cn/expensebill',
    matchName: /硅基流动|siliconflow/i,
    matchHost: /(^|\.)siliconflow\.(cn|com)$/i,
  },
  {
    url: 'https://platform.openai.com/settings/organization/billing/overview',
    matchName: /openai|chatgpt/i,
    matchHost: /(^|\.)openai\.com$/i,
  },
  {
    url: 'https://openrouter.ai/settings/credits',
    matchName: /openrouter/i,
    matchHost: /(^|\.)openrouter\.ai$/i,
  },
  {
    url: 'https://console.cloud.google.com/billing',
    matchName: /google|gemini|谷歌/i,
    matchHost: /(^|\.)(googleapis\.com|google\.com)$/i,
  },
  {
    url: 'https://console.groq.com/settings/billing',
    matchName: /groq/i,
    matchHost: /(^|\.)groq\.com$/i,
  },
]

const LOCAL_HOSTS = /^(localhost|127\.0\.0\.1|0\.0\.0\.0|::1|\[::1\]|host\.docker\.internal)$/i

function hostOf(baseUrl: string): string {
  try {
    const raw = String(baseUrl || '').trim()
    if (!raw) return ''
    return new URL(raw.includes('://') ? raw : `https://${raw}`).hostname
  } catch {
    return ''
  }
}

/** 返回提供商官方充值页；本地模型或无法确认的地址返回 null。 */
export function rechargeUrlFor(provider: { name?: string | null; base_url?: string | null }): string | null {
  const baseUrl = String(provider.base_url || '')
  const host = hostOf(baseUrl)
  if (host && LOCAL_HOSTS.test(host)) return null
  const name = String(provider.name || '')
  for (const rule of RECHARGE_RULES) {
    if ((host && rule.matchHost.test(host)) || (name && rule.matchName.test(name))) {
      return rule.url
    }
  }
  return null
}

export function openRechargePage(url: string): void {
  if (!url) return
  window.open(url, '_blank', 'noopener,noreferrer')
}
