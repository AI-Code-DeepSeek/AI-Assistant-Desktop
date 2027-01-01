# AI Assistant v1.10.7.3 — 「Ultra 模式」文案更新

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.10.7.3**：主版本 1（无大改）、新增功能 10 项（沿用）、修复 7 项（沿用）、界面变化 3 次（本版界面文案变化 1 次）。

## 本版变更

### 界面变化（1 次）

- 高级设置里的「Ultra 模型超频」更名为「Ultra 模式」。
- 开关提示改为：「让模型完成任务的速度更快，质量更高，但 token 开销相应也更高。适合复杂任务时开启。」
- 移除旧的「简单任务千万不要打开 / 更适合复杂任务时打开，这样基本能一次过」两行提示，保留「仅以纯文本注入系统上下文、不发送图片」的实现说明。
- 同步调整后端注入的系统提示词标题为「Ultra 模式」，不改变实际提示词内容与 `ultra` 设置字段。

## 升级与兼容

- 版本号升级为 **1.10.7.3**；`ultra` 设置项、历史设置与提示词行为保持兼容。
- 设置页签、插件数据、账号与 API Key 存储格式不变。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.10.7.3-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.10.7.3-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.10.7.3-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.10.7.3-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
