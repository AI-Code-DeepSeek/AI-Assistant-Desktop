export type Template = {
  name: string
  type: 'openai'
  base: string
  noKey?: boolean
}

export type HeroChip = {
  title: string
  desc: string
  prompt: string
}

export const TOOL_GLYPH: Record<string, string> = {
  shell: '终',
  read_file: '读',
  write_file: '写',
  edit_file: '改',
  list_dir: '目',
  find_files: '寻',
  file_op: '档',
  computer: '控',
  web_fetch: '页',
  web_search: '搜',
  system_info: '系',
}

export const FALLBACK_LABELS: Record<string, string> = {
  shell: '终端命令',
  read_file: '读取文件',
  write_file: '写入文件',
  edit_file: '编辑文件',
  list_dir: '浏览目录',
  find_files: '搜索文件',
  file_op: '文件操作',
  computer: '电脑操控',
  web_fetch: '网页抓取',
  web_search: '联网搜索',
  system_info: '系统信息',
}

export const HERO_CHIPS: HeroChip[] = [
  { title: '截屏并描述我的桌面', desc: '截取当前屏幕，看看有哪些窗口', prompt: '截图看看我现在的桌面，告诉我屏幕上有什么窗口。' },
  { title: '打开记事本输入一段话', desc: '启动应用并键入中文', prompt: '打开记事本，输入“你好，我是 AI Assistant，这是通过模拟键鼠输入的中文。”' },
  { title: '看看工作区里有什么', desc: '浏览目录与文件', prompt: '列出工作区目录里都有什么文件。' },
  { title: '检查这台电脑', desc: '系统版本、CPU、内存、磁盘、屏幕', prompt: '查看这台电脑的系统信息（系统版本、CPU、内存、磁盘、屏幕分辨率）。' },
]

export const TEMPLATES: Template[] = [
  { name: 'DeepSeek', type: 'openai', base: 'https://api.deepseek.com/v1' },
  { name: '阿里云百炼 Qwen', type: 'openai', base: 'https://dashscope.aliyuncs.com/compatible-mode/v1' },
  { name: 'Moonshot Kimi', type: 'openai', base: 'https://api.moonshot.cn/v1' },
  { name: '智谱 GLM', type: 'openai', base: 'https://open.bigmodel.cn/api/paas/v4' },
  { name: '豆包 火山方舟', type: 'openai', base: 'https://ark.cn-beijing.volces.com/api/v3' },
  { name: '腾讯混元', type: 'openai', base: 'https://api.hunyuan.cloud.tencent.com/v1' },
  { name: '百度千帆', type: 'openai', base: 'https://qianfan.baidubce.com/v2' },
  { name: 'MiniMax', type: 'openai', base: 'https://api.minimaxi.com/v1' },
  { name: '阶跃星辰 StepFun', type: 'openai', base: 'https://api.stepfun.com/v1' },
  { name: '硅基流动 SiliconFlow', type: 'openai', base: 'https://api.siliconflow.cn/v1' },
  { name: 'OpenAI', type: 'openai', base: 'https://api.openai.com/v1' },
  { name: 'OpenRouter', type: 'openai', base: 'https://openrouter.ai/api/v1' },
  { name: 'Google Gemini', type: 'openai', base: 'https://generativelanguage.googleapis.com/v1beta/openai' },
  { name: 'Groq', type: 'openai', base: 'https://api.groq.com/openai/v1' },
  { name: 'Ollama 本地', type: 'openai', base: 'http://localhost:11434/v1', noKey: true },
  { name: 'LM Studio 本地', type: 'openai', base: 'http://localhost:1234/v1', noKey: true },
]

/** 低饱和蓝：主按钮着色、开关/复选框选中色（与液态玻璃的克制配色一致） */
export const ACCENT_TINT = 'bg-[#235d8c] text-white'
export const ACCENT_COLOR = '#5b9bd5'

/** GlassActionButton 的液面扫过颜色：冷色低饱和，不用高饱和彩虹色 */
export const SWEEP_COLORS = ['#12374f', '#1f5f87', '#4e94bd', '#d3e6ef']

export const PERMISSION_ROWS: { key: 'files' | 'shell' | 'computer' | 'network'; label: string; desc: string }[] = [
  { key: 'files', label: '文件访问', desc: '读写工作区与本机普通文件' },
  { key: 'shell', label: '终端命令', desc: '运行终端命令与命令行程序' },
  { key: 'computer', label: '电脑操控', desc: '截屏、鼠标、键盘、窗口、剪贴板' },
  { key: 'network', label: '联网访问', desc: '抓取网页与联网搜索' },
]

export const STATUS_TEXT: Record<string, string> = {
  running: '执行中',
  done: '完成',
  error: '失败',
  denied: '已拒绝',
  waiting_approval: '等待授权',
}