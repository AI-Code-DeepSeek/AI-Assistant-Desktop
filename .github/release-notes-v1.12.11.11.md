# AI Assistant v1.12.11.11 — 毛玻璃改为完全透明 + 15px 模糊

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.12.11.11**：主版本 1（无大改）、累计新增功能 12 项（沿用）、累计修复 11 项（本版修复 1 项）、界面变化 11 次（本版界面调整 1 次）。

## 本版变更

### 修复（1 项）

- 修复毛玻璃区间仍残留液态玻璃元素的问题：0–25 不再使用乳白色 `frosted` 材质或液态玻璃画布，改为**完全透明的形状 + 15px 背景模糊**。
- 毛玻璃模式下隐藏所有玻璃组件的 WebGL 液态玻璃画布，去掉着色、边框、高光与投影，只保留 `backdrop-filter: blur(15px)`。
- 弹窗遮罩在毛玻璃模式下设为 0，不再压暗背景；Settings、账号确认、支持页弹窗同步生效。
- 滑块、开关与复选框在毛玻璃模式下改为透明 + 15px 模糊的扁平控件外观，不再出现液态折射透镜。
- 下拉菜单弹层同步改为透明 + 15px 模糊。
- 25 之后切回液态玻璃效果，60 保持上游默认参数，100 最强。

### 界面变化（1 次）

- 毛玻璃说明更新为「最左是纯毛玻璃：完全透明的形状加上 15px 模糊，不会有色散或形变」。
- 未修改 `frontend/src/components/liquid-glass/` 上游组件文件；账号、API Key、历史设置、GitHub Star 授权与数据格式不变。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.12.11.11-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.12.11.11-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.12.11.11-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.12.11.11-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
