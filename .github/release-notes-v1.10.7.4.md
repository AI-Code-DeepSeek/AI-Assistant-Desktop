# AI Assistant v1.10.7.4 — API Key 独立设置页并设为默认

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.10.7.4**：主版本 1（无大改）、新增功能 10 项（沿用）、修复 7 项（沿用）、界面变化 4 次（本版新增独立 API Key 页并调整默认入口，界面变化 1 次）。

## 本版变更

### 界面变化（1 次）

- 设置新增独立的 **「API Key」页签**，排在第一位；每次打开设置都默认进入这一页。
- 「API Key」页单独列出所有已接入模型提供商的密钥信息：名称、接口类型、API Key 掩码、Base URL、可用模型数和当前使用标记。
- 每个 API Key 卡片提供「编辑 API Key」「测试连接」「查看余额」三个操作；余额区显示所选 API Key 的剩余额度与更新时间，可手动刷新，查询不消耗模型 token。
- 没有接入 API Key 时显示空状态和「添加 API Key」入口；点击添加或编辑会进入「提供商」页完成表单。
- 原「账号与余额」页更名为 **「账号与安全」**，只保留 AI Assistant 本地账号、资料与密码安全操作，并提供前往 API Key 页的入口。
- 设置页签顺序：API Key、账号与安全、提供商、权限与行为、背景与触感、自由度、插件、高级、关于（共 9 个，原有切页过渡动画保留）。

## 升级与兼容

- 版本号升级为 **1.10.7.4**；账号、提供商与加密 API Key 的存储格式不变，升级后原有登录状态与 Key 继续有效。
- 原「账号与余额」页的余额查询与 API Key 掩码展示全部迁移到「API Key」页，没有删除任何数据。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.10.7.4-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.10.7.4-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.10.7.4-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.10.7.4-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
