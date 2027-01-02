# AI Assistant v1.14.14.15 — 严格按 Liquid Glass UI 插件重修液态玻璃

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.14.14.15**：主版本 1（无大改）、累计新增功能 14 项（本版新增 0 项）、累计修复 14 项（本版修复 1 项：液态玻璃未严格遵循 Liquid Glass UI 插件）、界面变化 15 次（本版界面调整 1 次）。

## 本版变更

### 液态玻璃重修（只改液态玻璃）

- 严格按已安装的 `liquid-glass`（bilalgursen/liquid-glass）官方技能重做液态玻璃一侧：`frontend/src/components/liquid-glass/` 上游 44 个组件文件逐字节未改，全部使用插件原版 WebGL2 引擎与默认光学。
- 移除了此前叠加在应用层玻璃组件上的自研 `optics`、`tint`、`blur`、`refraction`、`lensScale`、`knobBounce`、`swell`、`cardTint`、`cardBlur` 等自定义参数；液态玻璃不再用自研参数模拟色散、形变或通透感。
- 液态玻璃一侧通过插件文档化的 `GlassSurfaceProvider surface="liquid"` 全局设定表面；API Key 页、余额卡片与支持页的玻璃卡片改用官方 `GlassCard surface="clear"`，呈现原版锐利透明、边缘弯折与分色；设置弹窗、Toast 与选择器沿用插件自带的官方玻璃面板。
- 「玻璃质感」滑块仍保留两端定义：最左端（0–25）是完全透明形状加 15px 模糊的毛玻璃，无色散、无形变；拨过 25 进入右侧后切回插件原版液态玻璃。由于插件液态玻璃使用固定官方光学，26–100 档外观一致，不再叠加自研强度变化；状态文字只显示「毛玻璃 / 液态玻璃」。
- 毛玻璃一侧保持既有透明加 15px 模糊实现，未改动动画、API 充值、插件安装等其他功能。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.14.14.15-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.14.14.15-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.14.14.15-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.14.14.15-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
