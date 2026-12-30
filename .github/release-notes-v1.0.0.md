# AI Assistant v1.0.0 — 首个公开版本

AI Assistant 是一个**免费开源、本地运行**的个人 AI Agent 桌面应用：不内置模型、不携带 API Key，由你接入任意 OpenAI 兼容或 Anthropic 原生接口，在你的授权范围内操作自己的电脑。本版本首次同时提供 **Windows EXE** 与 **macOS DMG**，全部由 GitHub Actions 公开构建。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.0.0-Windows-x64.exe` | 单文件 EXE，双击运行，无需安装 Python |
| macOS 11+（Apple Silicon） | `AI-Assistant-1.0.0-macOS-arm64.dmg` | M 系列芯片 |
| macOS 11+（Intel） | `AI-Assistant-1.0.0-macOS-x64.dmg` | Intel 芯片 |
| 校验文件 | `SHA256SUMS.txt` | 三个发行包的 SHA-256 |

## 首次安装提示（未签名）

本项目零预算、未购买代码签名证书与 Apple 公证，因此系统可能拦截。**这不是文件损坏**，可任选以下方式打开，并用 `SHA256SUMS.txt` 核对文件完整性：

- **Windows SmartScreen**：点「更多信息 → 仍要运行」。
- **macOS Gatekeeper**：在「应用程序」中右键（Control-点击）AI Assistant →「打开」；或执行一次：
  ```bash
  xattr -dr com.apple.quarantine "/Applications/AI Assistant.app"
  ```

## 本版内容

- **Windows EXE**：PyInstaller 单文件应用，内置全部后端、前端静态资源、使用教程与许可证；自动使用 Edge 应用模式打开独立窗口（缺失时回退默认浏览器）。
- **macOS 适配**：原生 `.app` + DMG（含 `/Applications` 拖放快捷方式），首次支持 macOS 运行：
  - 账号按 macOS 用户绑定（uid + GeneratedUID，沿用 `win-` 前缀的哈希目录名以兼容旧数据）。
  - API Key 在 macOS 使用本机 AES-256-GCM 加密（`.secret.key` 权限 600，账号目录权限 700）；Windows 继续使用系统 DPAPI。
  - 终端工具在 macOS 使用 zsh，插件命令模板与参数占位符自动使用 `shlex` 安全引用。
  - 电脑工具在 macOS 首版支持 **截图、键盘输入、按键、等待、启动应用/文件/URL、读写剪贴板**；鼠标移动/点击/拖拽/滚动与窗口级动作暂不支持，会在工具说明中向模型明确告知。
  - macOS 无法非交互确认系统账号是否设密，首版一律按「无系统密码」的保守策略处理：每次启动都要求输入 AI Assistant 密码。
- **账号与隐私**：按 Windows 账号（SID）或 macOS 用户严格隔离数据目录；每个账号必须设置独立密码；电脑账号无密码时强制每次输入密码（AI Assistant 不会也不能修改系统登录密码）；改用户名无需任何验证；改密码支持旧密码 / 邮箱验证码 / 中国大陆短信验证码三选一；忘记密码可通过邮箱（配置 SMTP 后）或短信网关重置。
- **万物皆插件**：自定义系统指令、内置工具逐个开关、自定义插件可携带提示词并注册 PowerShell（Windows）/ zsh（macOS）工具，即时生效。
- **液态玻璃界面**：默认深色，使用 `bilalgursen/liquid-glass` 上游组件，支持自定义图片/视频背景（单文件 ≤4GB）与 0–100 触感调节。
- **轻量桌面外壳**：界面由本地 HTTP 服务 + Edge/Chrome 的 `--app` 独立窗口呈现（找不到 Chromium 系浏览器时回退默认浏览器），不需要 Electron 或 Node 运行时。
- 应用包内附带 `docs/使用教程.md`、`docs/README.md`、`LICENSE` 与 `THIRD-PARTY-NOTICES.md`。

## 数据目录

- Windows：`%LOCALAPPDATA%\AI Assistant\accounts\win-<16位哈希>\`
- macOS：`~/Library/Application Support/AI Assistant/accounts/win-<16位哈希>\`
- 源码运行：项目根 `data/accounts/win-<16位哈希>\`

## 已知限制

- 未签名/未公证：按上面的提示手动放行。
- macOS 首版不支持鼠标/窗口级电脑控制动作，且每次启动都需输入 AI Assistant 密码（见上）。
- macOS 的截屏与键盘输入需在「系统设置 → 隐私与安全性」中授予「屏幕录制」与「辅助功能」权限。
- 模型必须支持工具调用（function calling）；模型费用由你与模型提供商结算，AI Assistant 本身免费。

## 开源许可

MIT License，完全免费。源码与问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
