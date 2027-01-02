# AI Assistant v1.14.13.14 — 全站动效增强；API 余额处支持直达官方充值页

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.14.13.14**：主版本 1（无大改）、累计新增功能 14 项（本版新增 1 项）、累计修复 13 项（本版修复 0 项）、界面变化 14 次（本版界面与动效调整 1 次）。

## 本版变更

### 新增功能（1 项）

- API 余额处支持一键充值：在 API Key 页每个模型提供商的圆角卡片与「API Key 剩余额度」卡片右上角新增「充值」按钮，点击后直接打开该提供商的官方充值 / 账单页面。已按官方文档或官网核实地址的提供商包括：Moonshot Kimi（`platform.kimi.com/console/recharge`）、DeepSeek、阿里云百炼、智谱 GLM、豆包 火山方舟、腾讯混元、百度千帆、MiniMax、阶跃星辰、硅基流动、OpenAI、OpenRouter、Google Gemini、Groq；Ollama / LM Studio 等本地模型和无法确认地址的自定义提供商不显示充值按钮，避免跳转到非官方页面。

### 界面与动效变化（1 次）

- 思考动画：思考过程中显示跳动的音柱、带呼吸光的思考边线、流式光标、等待时的扫光骨架条；AI 头像出现旋转光环与外扩脉冲，实时状态行带呼吸效果。
- 操控电脑动画：顶部状态栏显示跳动的运行音柱；运行中的工具卡片带顶部进度条与扫光，电脑操控额外显示雷达扩散、光标移动轨迹与点击停顿动画；操作完成后的屏幕截图带向下展开揭示与循环扫描线、四角取景框。
- 页面切换动画：应用级页面（启动 / 登录 / 引导 / 主界面 / 退出）切换时整体滑入、放大并去模糊；切换聊天任务时消息区与输入区同步过渡；设置页签切换时内容按方向大幅滑入并带顶部扫光；登录 / 建号 / 找回模式切换增加位移、缩放与去模糊。
- 菜单开合动画：侧栏展开时内容滑入并去模糊；插件「添加插件」与「新建 / 编辑插件」面板支持收起退场动画；提供商卡片与输入区入场时依次浮现。
- 保持了既有的液态玻璃 / 毛玻璃规则：`components/liquid-glass/` 上游组件文件未改动，全部动效均为应用层 CSS 与页面状态。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.14.13.14-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.14.13.14-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.14.13.14-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.14.13.14-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
