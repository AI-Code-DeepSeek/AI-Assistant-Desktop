# AI Assistant v1.11.8.8 — 恢复支持弹窗的液态玻璃

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.11.8.8**：主版本 1（无大改）、新增功能 11 项（沿用）、修复 8 项（本版修复 1 项）、界面变化 8 次（本版界面调整 1 次）。

## 本版变更

### 修复（1 项）

- 修复设置页 → 支持 → 资助弹窗中付款方式块、说明块使用普通扁平 `<div>` 导致液态玻璃效果缺失的问题。

### 界面变化（1 次）

- 资助弹窗内的支付宝付款方式块与说明块改为官方 `GlassCard` 液态玻璃卡片（`surface="liquid"`、`live`、随「液态玻璃触感」滑块联动），恢复折射、边缘高光与背景液色。
- GitHub 授权弹窗内的授权码块、状态提示块同步改为官方 `GlassCard`，两个支持弹窗的玻璃效果保持一致。
- 「去支付宝付款」改用官方 `GlassDialogClose variant="solid"` 主操作按钮，未配置支付宝收款信息时保持禁用。
- 未修改 `frontend/src/components/liquid-glass/` 上游文件；账号、API Key、历史设置、GitHub Star 授权与数据格式不变。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.11.8.8-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.11.8.8-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.11.8.8-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.11.8.8-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
