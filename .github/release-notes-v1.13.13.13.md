# AI Assistant v1.13.13.13 — 液态玻璃恢复通透、色散与形变；修复滑块拖动

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.13.13.13**：主版本 1（无大改）、累计新增功能 13 项（沿用）、累计修复 13 项（本版修复 2 项）、界面变化 13 次（本版界面调整 1 次）。

## 本版变更

### 修复（2 项）

- 修复液态玻璃端缺少液态感、通透感、色散与形变的问题：玻璃组件始终使用上游 `liquid` 表面，不再随玻璃质感滑块在 `frosted` / `liquid` 间切换，避免玻璃引擎分区状态不完整；`glass-feel.tsx` 在 60 维持上游默认参数，向 100 增强 `refraction` / `dispersion` / `bendDepth` 与液面高光，同时降低输入框、按钮、弹窗与 Toast 的着色和模糊（100 时弹窗与输入框接近透明，背景纹路被明显弯折并出现色散边）。
- 修复在毛玻璃状态拖动「玻璃质感」滑块时滑块不跟手、以及拖到液态玻璃后显示异常的问题：拖动中立即更新设置页本地受控数值与自绘滑块进度（`--nova-range-frac` / `--nova-range-pct`），停止或松手后合并保存一次并刷新全局质感；运行中不再切换组件 `surface`，设置页、API Key 页、支持页的玻璃卡片固定使用 `liquid` 表面并由毛玻璃模式 CSS 统一覆盖。

### 界面变化（1 次）

- 液态玻璃 75–100 区间的透明度、边缘色散、液面高光与背景弯折明显增强；设置弹窗、输入框、按钮与滑块在 100 时恢复清透的液态玻璃观感。
- 毛玻璃 0–25 模式保持「完全透明的形状 + 15px 背景模糊」，无色散无形变；`components/liquid-glass/` 上游组件文件仍未修改，仅通过文档化 props 与样式覆盖调节。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.13.13.13-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.13.13.13-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.13.13.13-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.13.13.13-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
