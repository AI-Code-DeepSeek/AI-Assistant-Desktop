# AI Assistant v1.13.11.12 — 插件页新增「添加插件」

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.13.11.12**：主版本 1（无大改）、累计新增功能 13 项（本版新增 1 项）、累计修复 11 项（沿用）、界面变化 12 次（本版界面调整 1 次）。

## 本版变更

### 新增功能（1 项）

- 插件页右上角在「新建插件」之外新增「添加插件」按钮：点击后输入插件地址、插件名称，或 `@作者名称/作品名称@版本号`（不写版本号时自动取最新版，按 npm 包解析）。
- 同时支持 `https://` 链接、GitHub 仓库地址，以及本机目录、`.json`、`.zip`、`.tgz`、`.tar.gz` / `.tar` 文件。
- 新增 `POST /api/plugins/install` 接口与 `nova/plugin_install.py`，可识别并安装：
  - AI Assistant 原生插件 JSON；
  - Claude Code 插件（`.claude-plugin/plugin.json` 与 skills / commands / agents 合并为提示词）；
  - Kimi Code / Work 插件（`kimi.plugin.json` 或 `.kimi-plugin/plugin.json` 转为提示词；旧式 `plugin.json` 的 tools 数组注册为本地终端工具，参数 JSON 经 stdin 传入脚本，多个工具拆成多个插件条目）；
  - 只包含 `SKILL.md` / `skills/` 的技能包。
- 下载/解压的插件资源保存在当前账号目录的 `plugins/_sources/`；下载上限 40 MB，解压上限 80 MB / 3000 个文件，并拦截压缩包路径穿越与符号链接。
- Claude / Kimi 插件中当前不能直接运行的 hooks、MCP servers、LSP servers 等组件会跳过，并在添加后以提示显示；DSH 插件（`package.json` 的 `dsh.bundle` / `dsh.client`）依赖 Cordis 与 React 运行时，会明确报错说明无法直接运行。
- 终端执行器新增可选的标准输入（stdin）支持，用于把工具参数 JSON 传给 Kimi 旧式工具脚本；插件工具 schema 同步保存 `stdin_json` 标记，现有插件与调用方式不受影响。

### 界面变化（1 次）

- 插件页加入「添加插件」按钮与输入面板（使用官方 `GlassButton` / `GlassInput` 组件），包含空输入校验、添加中状态、错误提示与添加成功后的列表刷新；空状态文案同步更新。
- 插件输入说明使用面向普通用户的中文文案，不暴露开发/迁移细节。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.13.11.12-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.13.11.12-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.13.11.12-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.13.11.12-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
