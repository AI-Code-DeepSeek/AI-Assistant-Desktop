# AI Assistant v1.10.6.1 — 自建 Harness 与国内主流模型优化

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.10.6.1**：主版本 1（无大改）、新增功能 10 项、修复 6 项、界面变化 1 次。**本版起硬性禁止接入任何 Claude / Anthropic API**，仅支持 OpenAI 兼容协议。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.10.6.1-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| macOS 11+（Intel 与经 Rosetta 2 的 Apple Silicon） | `AI-Assistant-1.10.6.1-macOS-x64.dmg` | ad-hoc 签名、未公证；首次打开右键「打开」或 `xattr -dr com.apple.quarantine "/Applications/AI Assistant.app"`。未单独发布 arm64 DMG，M 系列请先安装 Rosetta 2 |
| Linux x64（免安装） | `AI-Assistant-1.10.6.1-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.10.6.1-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

> 零预算项目不购买代码签名证书与 Apple 公证。所有发行包由 GitHub Actions 从公开源码构建；请用 `SHA256SUMS.txt` 核对完整性。若 macOS 构建 runner 排队超时，本次 Release 将只包含 Windows 与 Linux 资产，不阻止发布。

## 新增功能（10 项）

1. **上下文预算与自动压缩**：按模型上下文窗口（默认 128000 tokens，可在设置中调整）计算预算，约 78% 阈值时自动清理旧工具输出、旧推理和超长旧历史，保留当前用户回合与完整原始记录路径。
2. **工具输出头尾截断与完整落盘**：工具输出超过 10000 字符时保留前 60% 与后 35%，插入显式截断标记，完整输出保存到 `data/logs/tool_outputs/`。
3. **工具参数 Schema 严格校验**：执行前校验必填项、类型、枚举和未声明字段；错误返回可操作的字段说明与 Schema，不再原样重试。
4. **重复调用保护**：同一工具、同一参数第三次调用直接拒绝并提示复用之前结果，避免死循环。
5. **瞬态错误退避重试**：对限流、超时、5xx、连接中断等瞬态错误使用指数退避加抖动，最多重试 3 次，且仅在尚无部分流式输出时重试。
6. **全链路 Harness 追踪**：每次模型调用与工具调用追加写入 `data/logs/harness.jsonl`，记录请求指纹、上下文压缩统计、工具参数、结果摘要、耗时、结束原因、重试次数与 token 分项。
7. **token 用量分项归一化**：统一解析 DeepSeek（`prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`）、OpenAI（`prompt_tokens_details.cached_tokens` / `completion_tokens_details.reasoning_tokens`）等格式，分别统计缓存读取、缓存未命中、推理与输出 token。
8. **国内主流模型模板扩展**：仅保留 OpenAI 兼容类型，模板覆盖 DeepSeek、阿里云百炼 Qwen、Moonshot Kimi、智谱 GLM、豆包 火山方舟、腾讯混元、百度千帆、MiniMax、阶跃星辰 StepFun、硅基流动、OpenAI、OpenRouter、Gemini、Groq、Ollama 本地与 LM Studio 本地。
9. **设置页新增「上下文窗口（tokens）」**：支持 8192–2000000 范围调整，并移除采样温度等非默认参数设置。
10. **硬性禁用 Claude / Anthropic**：从提供商类型、接口域名和模型名称三层拦截，任何包含 Claude 的提供商、请求或模型列表均被拒绝。

## 修复（6 项）

1. 修复助手消息回传时丢失推理内容（`reasoning_content`）和工具调用原始参数字符串的问题，保持厂商要求的消息顺序与结构。
2. 修复发送非默认采样温度导致部分国内模型长时间超时或在单次调用内反复推理的问题，统一使用厂商默认采样参数。
3. 修复流式工具调用参数未累计完整就解析执行的问题，改为完整累计后再解析 JSON，并兼容缺失 index 的增量格式。
4. 修复未区分 `finish_reason`（长度截断、内容过滤、拒答、工具调用、正常停止）而误把截断回答当作完成的问题。
5. 修复工具报错信息过于简略导致模型原样重试，以及未校验参数类型和多余字段的问题。
6. 修复长会话上下文不断膨胀导致国内模型超限或表现不稳定的问题，并在压缩时保留用户原始目标与近期消息。

## 界面变化（1 次）

- 设置「高级」页改为「上下文窗口（tokens）」配置；模型提供商表单固定显示 OpenAI 兼容协议说明并移除 Anthropic 选项；首次配置向导与提供商模板列表同步更新为国内主流 OpenAI 兼容模型。

## 升级与兼容

- 版本号升级为 **1.10.6.1**；源码、EXE 版本资源与 macOS Bundle 版本同步从 `nova/__init__.py` 读取。
- 内部包名 `nova/`、环境变量 `NOVA_*`、Cookie `nova_session`、`/api/ping` 的 `app: "nova"` 保持不变。
- 历史版本 v1.0.0 / v2.0.0 的 Release 保留不变；请优先使用本版本。

## 已知限制

- 所有安装包均未签名/未公证；macOS 首次打开需右键「打开」或移除 quarantine 属性，Apple Silicon 需 Rosetta 2。
- macOS 与 Linux 的 `computer` 工具目前不支持鼠标移动/点击/拖拽/滚动与窗口级动作。
- 模型必须支持工具调用（function calling）；模型费用由你与模型提供商结算，AI Assistant 本身免费。

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
