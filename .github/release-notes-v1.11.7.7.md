# AI Assistant v1.11.7.7 — 资助付款方式仅支持支付宝

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.11.7.7**：主版本 1（无大改）、新增功能 11 项（沿用）、修复 7 项（沿用）、界面变化 7 次（本版调整资助弹窗界面）。

## 本版变更

### 界面变化（1 次）

- 设置页 → 支持 → 资助：付款方式收窄为仅支持**支付宝**，移除微信与第三方平台选项，弹窗只显示已选择的支付宝付款方式。
- 资助弹窗新增付款金额输入：提供 ¥5、¥10、¥20、¥50 预设金额，并支持输入自定义金额（大于 0、最多两位小数、上限 100000 元）。
- 支付宝收款信息尚未配置前，「去支付宝付款」按钮保持禁用并显示原因说明；监护人提供支付宝收款码或收款链接后填入配置即可启用。
- 支持页继续使用官方 `GlassCard` 与 `GlassDialog` 液态玻璃组件，不修改 `frontend/src/components/liquid-glass/` 上游文件。

## 升级与兼容

- 版本号升级为 **1.11.7.7**；账号、API Key、历史设置、GitHub Star 授权与数据格式不变。
- 本版仅调整支持页资助弹窗的界面与文案，不影响其他设置。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.11.7.7-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.11.7.7-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.11.7.7-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.11.7.7-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
