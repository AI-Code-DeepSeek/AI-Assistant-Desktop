# AI Assistant v1.11.7.6 — 设置页新增「支持」页：首次授权 GitHub 后一键 Star

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.11.7.6**：主版本 1（无大改）、新增功能 11 项（本版新增 1 项：GitHub Star 支持）、修复 7 项（沿用）、界面变化 6 次（本版新增独立「支持」页，界面变化 1 次）。

## 本版变更

### 新增功能（1 项）：GitHub 一键 Star

- 设置弹窗最后新增「支持」页，页签图标是由线条组成的爱心（SVG 线条，不是 emoji）；页面只有 **Star** 和 **资助** 两个选项。
- **Star** 真实调用 GitHub API 为公开仓库 `AI-Code-DeepSeek/AI-Assistant-Desktop` 点亮 Star：首次点击会强制通过 GitHub OAuth **设备流**授权一次，弹窗显示 8 位授权码并自动复制，提供「打开 GitHub 授权页」按钮；授权界面可随时点「退出授权」或关闭按钮退出并取消本次授权。
- 授权成功后自动继续调用 Star 接口并关闭弹窗，不需要再点一次；之后再次点击直接使用本机加密保存的令牌完成，不再跳转 GitHub。
- OAuth App 使用公开 Client ID，设备流不包含也不保存 Client Secret；用户访问令牌与刷新令牌使用 Windows DPAPI / 其他平台 AES-256-GCM 加密保存在当前账号目录的 `github_auth.json`，不会返回给前端；访问令牌过期时自动用刷新令牌续期，刷新令牌失效才要求重新授权一次。
- 已 Star 时按钮显示「已 Star」并禁用；Star 调用为幂等操作（成功 204、已 Star 304）。

### 界面变化（1 次）

- 设置页签顺序更新为：API Key、账号与安全、提供商、权限与行为、背景与触感、自由度、插件、高级、关于、支持（共 10 个），默认打开仍为「API Key」页。
- 「支持」页沿用官方 `GlassCard` 液态玻璃卡片、`GlassDialog` 授权弹窗与低饱和漂移液色装饰，不修改 `frontend/src/components/liquid-glass/` 上游组件文件。
- 资助选项目前只提供说明弹窗：收款方式（支付宝/微信个人收款码或第三方平台链接）尚未配置，待确定并向程序提供收款方式后，再接入选择付款方式与输入金额的流程。

## 升级与兼容

- 版本号升级为 **1.11.7.6**；账号、API Key、历史设置与数据格式不变，原有登录状态与 Key 继续有效。
- 新增的 GitHub 授权仅保存在当前账号目录的 `github_auth.json`，不影响其他设置。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.11.7.6-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.11.7.6-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.11.7.6-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.11.7.6-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
