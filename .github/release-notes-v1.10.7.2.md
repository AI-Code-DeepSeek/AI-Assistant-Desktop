# AI Assistant v1.10.7.2 — 独立「插件」设置页与设置页切换动画修复

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.10.7.2**：主版本 1（无大改）、新增功能 10 项（沿用，未新增功能）、修复 7 项（本版修复 1 项）、界面变化 2 次（本版界面变化 1 次）。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.10.7.2-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| macOS 11+（Intel 与经 Rosetta 2 的 Apple Silicon） | `AI-Assistant-1.10.7.2-macOS-x64.dmg` | ad-hoc 签名、未公证；首次打开右键「打开」或 `xattr -dr com.apple.quarantine "/Applications/AI Assistant.app"`。未单独发布 arm64 DMG，M 系列请先安装 Rosetta 2 |
| Linux x64（免安装） | `AI-Assistant-1.10.7.2-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.10.7.2-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

> 零预算项目不购买代码签名证书与 Apple 公证。所有发行包由 GitHub Actions 从公开源码构建；请用 `SHA256SUMS.txt` 核对完整性。若 macOS 构建 runner 排队超时，本次 Release 将只包含 Windows 与 Linux 资产，不阻止发布。

## 本版变更

### 界面变化（1 次）

- **「插件」独立为设置页**：原来放在「自由度」页底部的整套插件管理（本地插件数量、插件列表、启停开关、新建/编辑/删除、提示词与自定义终端工具编辑器）整体拆到独立的「插件」页签；「自由度」页只保留自定义系统指令与工具开关，页面顶部文案同步说明插件已独立成页。

### 修复（1 项）

- **修复设置页签切换僵硬、没有过渡动画**：
  - 内容区改为方向感知入场动画：切到右侧页签时新页从右侧滑入，切回左侧页签从左侧滑入，同时伴随淡入、轻微缩放与去模糊，子卡片交错出现（约 0.46 秒），并自动回到内容顶部。
  - 定位到根因：Windows 关闭「动画效果」（`MinAnimate=0`）时 Chromium 会把 `prefers-reduced-motion` 报告为 `reduce`，旧样式把所有 CSS 动画压缩到 `0.01ms`，液态玻璃组件也会把弹簧动画瞬间归位，导致设置页切换看起来瞬间跳页。
  - 应用运行时把 reduced-motion 查询覆写为 `false`，并移除样式表中的降级压缩规则；不修改 Windows 系统设置，只保证 AI Assistant 自身的界面动画正常播放。

## 升级与兼容

- 版本号升级为 **1.10.7.2**；源码、EXE 版本资源与 macOS Bundle 版本同步从 `nova/__init__.py` 读取。
- 内部包名 `nova/`、环境变量 `NOVA_*`、Cookie `nova_session`、`/api/ping` 的 `app: "nova"` 保持不变。
- 设置数据、账号目录、模型提供商与 API Key 存储格式不变，可直接覆盖升级；源码版与旧 EXE 数据目录不同的问题请按 `使用教程.md` 迁移账号目录。
- 历史版本 v1.0.0 / v2.0.0 / v1.10.6.1 的 Release 保留不变；请优先使用本版本。

## 已验证

- 前端 TypeScript 构建通过，产物写入 `web/`。
- 在模拟 `prefers-reduced-motion: reduce` 的 Edge 中验收：设置页有 8 个页签（新增「插件」），「自由度」页不含插件管理，插件页可正常新建/编辑/删除插件，设置页切换时 `nova-tab-in-forward` 动画实际运行。

## 已知限制

- 所有安装包均未签名/未公证；macOS 首次打开需右键「打开」或移除 quarantine 属性，Apple Silicon 需 Rosetta 2。
- macOS 与 Linux 的 `computer` 工具目前不支持鼠标移动/点击/拖拽/滚动与窗口级动作。
- 模型必须支持工具调用（function calling）；模型费用由你与模型提供商结算，AI Assistant 本身免费。

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
