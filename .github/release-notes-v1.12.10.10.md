# AI Assistant v1.12.10.10 — 毛玻璃端去掉色散与形变

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.12.10.10**：主版本 1（无大改）、累计新增功能 12 项（沿用）、累计修复 10 项（本版修复 1 项）、界面变化 10 次（本版界面调整 1 次）。

## 本版变更

### 修复（1 项）

- 修复「玻璃质感」拉到毛玻璃端仍能看到色散和背景形变的问题。
- 0–25 毛玻璃区间现在直接使用上游 `frosted` 毛玻璃材质（`GlassSurfaceProvider surface="frosted"`，界面卡片同步切换），只保留模糊与乳白着色。
- 毛玻璃区间把输入框、卡片、弹窗、Toast 的折射、色散、形变、高光、镜面反射与焦散参数全部归零；`GlassDialogContent` 内部固定 `liquid` 的问题通过清零 `paneOptics` 处理。
- 滑块、开关与复选框的透镜折射、色散与膨胀在毛玻璃区间同步降到零或最低；滑块按住时不再变形成透镜。
- 25 之后才逐步引入液态玻璃效果，60 保持上游默认参数，100 最强。

### 界面变化（1 次）

- 设置页说明改为「最左是纯毛玻璃，只保留模糊，不会有色散或形变；最右是液态玻璃，折射和色散最强」。
- 未修改 `frontend/src/components/liquid-glass/` 上游文件；账号、API Key、历史设置、GitHub Star 授权与数据格式不变。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.12.10.10-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.12.10.10-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.12.10.10-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.12.10.10-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
