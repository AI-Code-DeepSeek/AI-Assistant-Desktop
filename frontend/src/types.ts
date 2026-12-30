// AI Assistant 仅支持 OpenAI 兼容协议，禁用任何 Claude / Anthropic API。
export type ProviderType = 'openai'

export type Provider = {
  id: string
  name: string
  type: ProviderType
  base_url: string
  models: string[]
  has_key: boolean
  key_hint?: string
  created?: number
}

export type Permissions = {
  files: boolean
  shell: boolean
  computer: boolean
  network: boolean
}

export type BackgroundSetting = {
  kind: 'none' | 'image' | 'video'
  file?: string
  name?: string
  size?: number
  mime?: string
  version?: number
}

export type Settings = {
  permissions: Permissions
  approval_mode: 'auto' | 'confirm'
  vision: boolean
  max_steps: number
  context_window: number
  screenshot_max_side: number
  use_system_proxy: boolean
  insecure_tls: boolean
  workspace_dir: string
  glass_touch: number
  background: BackgroundSetting
  ultra: boolean
  custom_prompt: string
  disabled_tools: string[]
}

export type PluginTool = {
  name: string
  label: string
  description: string
  command: string
  parameters: Record<string, unknown>
  timeout: number
}

export type Plugin = {
  id: string
  name: string
  description: string
  enabled: boolean
  prompt: string
  tool: PluginTool | null
  created?: number
  updated?: number
}

export type ChatSummary = {
  id: string
  title: string
  updated?: number
  created?: number
}

export type ActiveModel = {
  active_provider_id: string | null
  active_model: string | null
}

export type SystemInfo = {
  admin?: boolean
  user?: string
  platform?: string
  port?: number | string
  data_dir?: string
  workspace?: string
  python?: string
}

export type ToolLabel = {
  label?: string
  icon?: string
  category?: string
}

export type NovaAccount = {
  account_id: string
  username: string
  email: string
  phone: string
  windows_user: string
  windows_domain?: string
  windows_passwordless?: boolean
  created?: number
  updated?: number
  last_login?: number
  password_updated?: number
  auto_login?: boolean
}

export type AccountPreview = {
  username: string
  initial: string
  email_masked: string
  phone_masked: string
  has_email: boolean
  has_phone: boolean
}

export type AuthStatus = {
  ok: boolean
  setup_required: boolean
  authenticated: boolean
  account: NovaAccount | null
  account_preview: AccountPreview | null
  windows: {
    user?: string
    domain?: string
    account_id?: string
    passwordless?: boolean
  }
  mail_configured: boolean
  sms_configured: boolean
  dev_codes: boolean
  mail_config_path?: string
  sms_config_path?: string
}

export type StatePayload = {
  ok: boolean
  version: string
  account?: NovaAccount | null
  providers: Provider[]
  active: ActiveModel
  settings: Settings
  chats: ChatSummary[]
  running: string[]
  system: SystemInfo
  tool_labels?: Record<string, ToolLabel>
  plugins?: Plugin[]
}

export type AttachmentPayload =
  | { kind: 'image'; name: string; data: string }
  | { kind: 'text'; name: string; content: string }

export type Attachment = {
  kind: 'image' | 'text'
  name: string
  data?: string
  content?: string
  preview?: string
}

export type MsgAttachment = {
  kind: 'image' | 'text' | string
  name?: string
  path?: string
}

export type ToolMessage = {
  id: string
  kind: 'tool'
  name: string
  args?: Record<string, unknown>
  output?: string
  status?: 'running' | 'done' | 'error' | 'denied' | 'waiting_approval' | string
  duration_ms?: number
  image?: string
  approval_id?: string
  approval_reason?: string
  ts?: number
}

export type Message = {
  id: string
  kind: 'user' | 'assistant' | 'tool' | 'error' | 'notice' | string
  text?: string
  content?: string
  reasoning?: string
  attachments?: MsgAttachment[]
  ts?: number
  model?: string
  name?: string
  args?: Record<string, unknown>
  output?: string
  status?: string
  duration_ms?: number
  image?: string
  approval_id?: string
  approval_reason?: string
}

export type ChatRecord = {
  id: string
  title?: string
  provider_id?: string | null
  model?: string | null
  messages?: Message[]
  updated?: number
  created?: number
  last_stats?: {
    llm_calls?: number
    tool_calls?: number
    elapsed?: number
  }
}

export type Runtime = {
  status?: string
  partial_text?: string
  partial_reasoning?: string
  started?: number
  llm_calls?: number
  tool_calls?: number
}

export type ChatDetail = {
  ok: boolean
  chat: ChatRecord
  runtime: Runtime | null
  running?: boolean
  seq?: number
}

export type BalanceInfo = {
  currency: string
  total: string
  granted: string
  topped_up: string
}

export type AccountBalance = {
  ok: boolean
  supported?: boolean
  message?: string
  error?: string
  is_available?: boolean
  balances?: BalanceInfo[]
  provider?: Provider
  fetched_at?: number
}

export type Draft = {
  text: string
  reasoning: string
}

export type ConfirmState = {
  title: string
  description?: string
  confirmLabel: string
  destructive?: boolean
  action: () => void | Promise<void>
}