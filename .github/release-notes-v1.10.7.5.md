# AI Assistant v1.10.7.5 — API Key 页恢复 Liquid Glass 液态玻璃

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.10.7.5**：主版本 1（无大改）、新增功能 10 项（沿用）、修复 7 项（沿用）、界面变化 5 次（本版修复 API Key 页视觉，界面变化 1 次）。

## 本版变更

### 界面变化（1 次）

- 「API Key」设置页的密钥卡片、空状态卡片与「API Key 剩余额度」面板全部改用官方 `GlassCard` 液态玻璃组件（来自 `bilalgursen/liquid-glass`，组件文件未改动）。
- 卡片使用 `surface="liquid"`、`live`、更清透的 `tint` 与更轻的 `blur`，并传入液态玻璃触感滑块的 `optics`（折射、色散、边缘高光随 0–100 滑块变化）。
- 卡片背后加入三团低饱和冷色（钢蓝、青绿、灰紫）缓慢漂移的圆形液色，不涉及自定义着色器，只为官方玻璃提供可折射、可色散的背景。
- 「API Key」页全部文字在更清透的玻璃上重新校准对比度，保留「编辑 API Key」「测试连接」「查看余额」操作与界面动画。
- 「账号与安全」页新增的「API Key 与余额已单独成页」提示卡也同步改成官方 `GlassCard`。

## 升级与兼容

- 版本号升级为 **1.10.7.5**；功能、数据格式与账号/API Key 存储均不变，原有登录状态与 Key 继续有效。
- 组件目录 `frontend/src/components/liquid-glass/` 保持逐字节未改动，只通过文档化 props（`surface`、`live`、`tint`、`blur`、`optics`）与页面背景装饰实现。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.10.7.5-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.10.7.5-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.10.7.5-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.10.7.5-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
