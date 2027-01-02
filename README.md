# AI Assistant — 本地自控 AI Agent（Windows / macOS / Linux / Android / iOS，v1.11.7.6）

**AI Assistant 是一个运行在本机的个人 AI Agent 桌面应用（支持 Windows、macOS、Linux）**：它本身**不接入任何模型、不携带任何 API Key**，由你自己添加模型提供商（Base URL + API Key），然后它就能用你的模型操作这台电脑——执行终端命令、读写文件、截屏、模拟键盘（Windows 还支持鼠标与窗口管理）、启动应用、读写剪贴板、联网搜索与抓取网页。Android 与 iOS 客户端通过局域网连接运行中的桌面端服务，把同一套液态玻璃界面与全部能力带到手机和平板。

设计参考了 Meta 2026 年 12 月推出的 Windows 版 Muse（任务侧栏 + 聊天 + 权限面板、可选的电脑操控与文件访问、敏感操作需用户确认）[¹](https://www.tao.media/meta-brings-muse-ai-agent-to-windows-with-optional-file-and-pc-access/) [²](https://gigazine.net/gsc_news/en/20261216-meta-muse-for-windows/)，但 AI Assistant 完全在本地运行、无任何遥测、无云端；账号按 **电脑系统账号** 区分（Windows 用 SID，macOS 用 uid + GeneratedUID，Linux 用 uid + machine-id），每个系统账号拥有独立的数据目录和 AI Assistant 密码，所有数据只保存在本机账号目录里。随安装包附带 `使用教程.md`。

---

## 1. 下载安装与源码运行

### 1.1 下载安装包（推荐）

到 GitHub Releases 下载最新版本：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop/releases

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.11.7.6-Windows-x64.exe` | 单文件 EXE，双击运行，无需安装 Python |
| macOS 11+（Intel，M 系列经 Rosetta 2） | `AI-Assistant-1.11.7.6-macOS-x64.dmg` | 拖入「应用程序」；未单独提供 arm64 DMG，M 系列请安装 Rosetta 2 |
| Linux x64（免安装） | `AI-Assistant-1.11.7.6-Linux-x64.tar.gz` | 解压后运行 `./run.sh`；需要 Chromium 系浏览器获得独立窗口，否则回退默认浏览器 |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.11.7.6-Linux-amd64.deb` | `sudo dpkg -i AI-Assistant-1.11.7.6-Linux-amd64.deb`，终端执行 `ai-assistant` 或在应用菜单打开 |
| Android 8.0+ | `AI-Assistant-1.11.7.6-Android.apk` | WebView 客户端，连接电脑端 `--lan` 地址（debug 签名，未上架应用商店） |
| iOS / iPadOS 15+ | `AI-Assistant-1.11.7.6-iOS-unsigned.ipa` | 未签名 IPA，需用免费 Apple ID 经 AltStore / Sideloadly / Xcode 自签；或用 Safari 打开电脑端地址「添加到主屏幕」（PWA） |
| 校验 | `SHA256SUMS.txt` | 全部发行包 SHA-256 |

**未签名提示（零预算，不购买代码签名证书）**：Windows SmartScreen 提示时点「更多信息 → 仍要运行」；macOS 首次打开请在「应用程序」中右键 AI Assistant →「打开」，或执行 `xattr -dr com.apple.quarantine "/Applications/AI Assistant.app"`；Android 首次安装需在系统设置允许「安装未知来源应用」。发行包由本仓库 `.github/workflows/release.yml` 在 GitHub Actions 公共构建，可用 `SHA256SUMS.txt` 核对。

- **Windows**：双击 EXE。首次启动在后台拉起本地服务（`127.0.0.1`，默认端口 8765，被占用自动顺延），并用 Edge 的「应用模式」打开独立桌面窗口（无地址栏、无标签页，独立配置目录 `edge_profile`）。再次双击只会再开一个窗口；彻底退出用「模型与设置 → 关于 → 彻底退出 AI Assistant」。
- **macOS**：把 AI Assistant 拖进「应用程序」后打开。优先用已安装的 Chrome / Edge / Brave / Chromium 的 `--app` 打开独立窗口，都没有时用默认浏览器；退出方式同 Windows。Apple Silicon 需先安装 Rosetta 2（`softwareupdate --install-rosetta --agree-to-license`）。
- **Linux**：tar.gz 解压后执行 `./run.sh`（或 `.deb` 安装后执行 `ai-assistant`）。优先用 Chromium / Chrome / Edge / Brave 的 `--app` 打开独立窗口，否则 `xdg-open` 默认浏览器。命令模板使用 bash；电脑工具支持截图、键盘输入、按键、等待、启动应用、读写剪贴板（Wayland 需 `wtype`/`wl-clipboard`/`grim`，X11 需 `xdotool`/`xclip`/`scrot`），鼠标与窗口级动作暂不支持。`systemctl`、`mount`、`apt install` 等系统级命令与 sudo 一样被硬拦截。
- **Android / iOS**：桌面端执行 `ai-assistant --lan`（Windows 直接运行 EXE 时可加 `--lan`；源码运行 `python app.py --lan`），终端/日志会打印 `http://<电脑局域网IP>:8765/`。手机与电脑连同一 Wi‑Fi，在 App 里填入该地址即可。手机端不存储模型密钥，全部计算与文件仍在电脑上；登录界面仍要求输入当前电脑系统账号对应的 AI Assistant 密码（首次在手机上登录同样受账号密码保护）。iOS 还可在 Safari 打开同一地址后「分享 → 添加到主屏幕」，以 PWA 形式全屏使用。
- **安装包位置与数据目录**：见第 6 节（Windows `%LOCALAPPDATA%\AI Assistant`，macOS `~/Library/Application Support/AI Assistant`，Linux `~/.local/share/AI Assistant`）。
- **v1.11.7.6 动画**：侧栏收起/展开、发送消息、流式回复打字点、思考与工具卡片展开收起、弹窗淡入淡出与缩放、设置页签切换、账号改密区展开、插件编辑器、图片灯箱、复制成功提示、首页卡片入场、运行进度条等每个操作都有对应过渡动画；应用内动画不受 Windows 关闭系统动画的影响，设置页切换等过渡始终播放，不会退化为瞬间跳页。实现全部为纯 CSS，不引入动画库。
- **macOS / Linux 功能边界**：电脑工具支持 `screenshot / type / key / wait / launch / clipboard_get / clipboard_set`（macOS 截屏与键盘输入需授予「屏幕录制」「辅助功能」权限）；鼠标与窗口级动作暂不支持；macOS 无法非交互确认系统账号是否设密，一律每次启动都要输入 AI Assistant 密码；Linux 通过 `passwd -S` 判断无密码时同样强制每次输入密码，无法判断时保守按无密码处理。详见 `使用教程.md`。

### 1.2 源码运行（开发者）

安装 Python 3.10+，执行 `pip install -r requirements.txt`（`Pillow` 用于截图与图像处理；`cryptography` 用于 macOS/Linux 的 API Key 加密），再到项目目录执行 `python app.py`。Windows 也可双击 `启动AI Assistant.vbs` / `启动AI Assistant.bat`（启动器会自动在 `%LOCALAPPDATA%\Programs\Python\Python3*` 下寻找 `python.exe` / `pythonw`）。源码运行时数据保存在项目根 `data/`。前端源码在 `frontend/`（React 19 + Tailwind CSS v4 + `bilalgursen/liquid-glass` 玻璃组件），已预构建为 `web/` 下的静态资源随程序加载，**运行时无需联网、不加载任何 CDN**；修改前端源码后才需要 Node.js 重新构建（见第 8 节）。

### 1.3 首次使用流程

1. **首次建号与登录**：第一次启动会读取当前电脑账号（Windows：用户名、域名、SID；macOS：用户名、uid、GeneratedUID；Linux：用户名、uid、`/etc/machine-id`）并进入「首次建号」页。必须填写 AI Assistant 用户名（预填系统用户名，可改）、邮箱（必填）、中国大陆手机号（选填）并设置 **AI Assistant 密码**（至少 8 位，同时含字母和数字，不能是常见弱密码或包含用户名/邮箱前缀）。建号后自动登录；Windows 账号有密码时登录保持 30 天，检测到没有密码时每次重新打开 AI Assistant 都要求输入 AI Assistant 密码；macOS 无法非交互判断，一律每次启动都需输入密码；Linux 使用 `passwd -S` 检测，无密码或无法判断时每次启动都需输入密码。界面会持续警告，但 AI Assistant 不能也不会代为修改系统密码。详细说明见随包的 `使用教程.md`。
2. **首次模型向导**会让你添加一个模型提供商：
   - 点一个**常用提供商模板**（DeepSeek / 阿里云百炼 Qwen / Moonshot Kimi / 智谱 GLM / 豆包 火山方舟 / 腾讯混元 / 百度千帆 / MiniMax / 阶跃星辰 StepFun / 硅基流动 / OpenAI / OpenRouter / Gemini / Groq / Ollama 本地 / LM Studio 本地…，只帮你填好地址与协议类型）；AI Assistant 仅支持 OpenAI 兼容协议，不接入任何 Claude / Anthropic API；
   - 填**名称**、**Base URL**、**API Key**（本地 Ollama / LM Studio 可留空）；
   - 点 **「测试连接并获取模型」** → 自动拉取模型列表并默认勾选第一个（可多选、可手动追加模型名）；
   - 点 **「保存并开始使用」**。
3. 回到主界面，在输入框里直接说话即可，例如「截图看看我的桌面」「打开记事本输入一段话」「看看工作区里有什么」「检查这台电脑」。

> 安装包（EXE / DMG）已内置 Python 运行时、依赖、前端与教程，用户无需安装 Python 或 Node.js。只有从源码运行或自行打包时才需要 Python 3.10+、`pip install -r requirements.txt`；`requirements.txt` 包含 `Pillow>=10.0` 与 `cryptography>=42.0`。tkinter 仅 Windows 的截图会话检测使用（Windows 官方 Python 安装包默认自带）。前端源码在 `frontend/`，构建产物在 `web/`。

---

## 2. 界面说明

| 区域 | 作用 |
| --- | --- |
| 左侧栏 | 只保留对话记录：「新建任务」、搜索任务、任务列表（运行中的任务带旋转指示）、左下角「模型与设置」；桌面端可用顶栏菜单按钮或侧栏右上角按钮随时收起/展开，收起后消息区占满窗口并记住状态；窄屏默认隐藏，打开为覆盖抽屉 |
| 中间顶栏 | 任务标题、当前模型副标题（运行中显示当前步骤）、**模型下拉**（按提供商分组，切换即对当前会话生效并同步为全局默认）、**侧栏收起/展开按钮**（所有宽度可用） |
| 中间消息区 | 用户气泡、AI Assistant 回复（支持 Markdown 代码块一键复制、`思考过程` 折叠）、**工具卡片**（中文标签+摘要+状态，点击展开参数/输出/耗时；截图直接内嵌缩略图，点击放大灯箱）、**审批卡片**（拒绝 / 允许）、错误提示卡 |
| 底部输入区 | 「+」添加附件（图片 ≤12MB 发给视觉模型，文本文件 ≤300KB）；Enter 发送、Shift+Enter 换行；运行中发送按钮变为红色**停止**按钮 |
| 模型与设置 | **API Key**（打开设置默认进入）：用官方 `GlassCard` 液态玻璃卡片单独列出所有模型提供商的 API Key 掩码、接口类型、Base URL、可用模型数与当前使用标记（透明折射、边缘色散与低饱和液色背景，触感滑块 100 时最明显）；每个 Key 可「编辑 API Key」「测试连接」「查看余额」，下方显示所选 Key 的剩余额度（实时查询 DeepSeek `/user/balance`：总余额、充值余额、赠金余额、是否可用、更新时间，可手动刷新；不消耗模型 token），空列表可一键添加；**账号与安全**：**AI Assistant 账号与安全**（与当前电脑系统账号绑定、账号 ID、登录保持、上次登录；可直接修改用户名/邮箱/手机号，改用户名无需任何密码或验证码；修改密码可选旧密码 / 邮箱验证码 / 短信验证码三种方式；「锁定并退出」）；**提供商**：列表（当前/编辑/测试/删除）与添加表单；**权限与行为**：授权开关（文件访问 / 终端命令 / 电脑控制 / 联网访问）、确认模式（完全自主 / 敏感操作需确认）、视觉输入，本轮统计（模型调用 / 工具调用 / 用时，运行中每秒实时跳动）；**背景与触感**：自定义图片/视频背景（≤4GB，视频静音循环播放，流式上传并仅存本机）与「玻璃质感」0–100（默认 60，最左毛玻璃、最右液态玻璃，松手即保存；检测到运行卡顿时自动切到毛玻璃并提示，可随时点「调回来」或拖动滑块恢复）；**自由度**：自定义系统指令、内置与插件工具逐项开关；**插件**：本地插件列表（「添加插件」输入插件名称、`@作者/作品@版本号`、网页/GitHub 地址或本地目录与压缩包；「新建插件」手写提示词与终端工具；编辑 / 启停 / 删除；每个插件可携带提示词并注册一个终端工具（Windows PowerShell / macOS zsh / Linux bash），保存或添加后即时生效、无需重启；支持 AI Assistant 原生插件、Claude Code 插件的 skills/commands/agents 转换、Kimi Code/Work 插件转换（旧式工具插件注册为本地工具）、SKILL.md 技能包；DSH 插件会明确提示当前无法运行，hooks/MCP/LSP 等不支持的组件会跳过并提示）；**高级设置**：Ultra 模式、单轮最大步数、上下文窗口 tokens（默认 128000，用量约 78% 自动压缩旧工具输出）、截图最大边长、默认工作目录、跟随系统代理、跳过 TLS 校验（不推荐）；不发送采样温度等非默认参数，也不接入 Claude / Anthropic 接口；**关于**：版本、数据目录、工作目录、运行账号、端口、打开数据目录、彻底退出；**支持**（排在最后，页签是线条组成的爱心图标）：页面只有 Star 与资助两个选项——首次点击 Star 会用 GitHub OAuth 设备流强制授权一次（授权弹窗可随时退出），授权完成后自动为公开仓库 `AI-Code-DeepSeek/AI-Assistant-Desktop` 点亮 Star，之后点击一键直连完成；访问令牌与刷新令牌加密保存在本机，不暴露给前端；资助付款方式仅支持支付宝，弹窗中可选择预设金额或输入自定义付款金额；支付宝收款码或收款链接尚未配置前付款按钮保持禁用，配置后即可付款 |

界面风格：**默认深色模式，全部控件使用 `bilalgursen/liquid-glass` 的 WebGL2 液态玻璃组件**（`AI-Assistant-Desktop\frontend\src\components\liquid-glass\` 为上游 `skills/liquid-glass` 规定的组件原件，逐字节复制、未做任何修改；全站统一 `liquid` 表面）。玻璃的真实折射、色散、模糊与按压形变由玻璃引擎在 Canvas/WebGL2 中实时渲染，组件本身提供 hover 拉伸、按压形变、下拉液态展开、`GlassActionButton` 的 sweep 过渡与按钮内液滴动画；**背景常驻慢速动效**（深色纯平底色 `#07090c` + 细网格 + 低饱和平涂色块、线框与小圆盘做 `translate3d` / 非等比 `scale` 漂移，13–30 秒交替），玻璃控件随背景持续折射出变化的色散与模糊；`App.tsx` 空闲时每 200ms 通过 `--nova-frame` 触发一次玻璃背景快照（约 5Hz 的背景折射更新）；弹窗打开、指针按下/拖动、滚轮/滚动、按键期间以及松开后的弹簧回稳阶段暂停整页玻璃重绘，避免与交互抢帧。布局面板与消息气泡保持普通半透明深色元素（遵循 skill「玻璃只给控件」），不使用 emoji、渐变大字或渐变深色底。窄屏（<980 侧栏）自动改为覆盖抽屉并提供关闭按钮。运行需要支持 WebGL2 的现代浏览器（如 Edge / Chrome）。

**自定义背景**：在「模型与设置 → 背景与触感」选择本地图片（JPG / PNG / WebP / GIF / BMP / AVIF）或视频（MP4 / WebM / MOV / M4V / OGV），单文件上限 4GB；图片/视频铺满整个窗口并在其上叠一层纯色暗幕，视频自动静音循环播放。上传走 `POST /api/background` 的 1MiB 分块流式落盘（绕过普通 JSON 请求 32MB 上限，不把大文件读进内存），播放接口支持 HTTP Range（206）按需读取；替换或清除时自动删除旧文件。仅支持从本地文件选择，不提供外链 URL，也不会把背景上传到任何服务器。

**玻璃质感**：同一页提供 0–100 的滑块（默认 60；0–25 为纯毛玻璃、最右 100 为液态玻璃、中间为均衡过渡）。0–25 是**完全透明的形状 + 15px 背景模糊**：`<html data-glass-mode="frosted">` 时由 `styles.css` 关闭所有 `[data-glass-host]` / `[data-glass-popup]` 的液态玻璃画布（canvas）、着色、边框、高光与投影，只保留 `backdrop-filter: blur(15px)`；弹窗 `dim` 设为 0、不压暗背景；滑块、开关与复选框也切换为透明 + 15px 模糊的毛玻璃外观，**毛玻璃端不会出现色散、折射或背景形变**。25 之后保持上游 `liquid` 表面并逐步增强折射、色散、形变与高光：`glass-feel.tsx` 在 60 使用上游默认参数，向 100 方向提高 `refraction` / `dispersion` / `bendDepth` / 高光强度，同时降低 `tint` 与 `blur` 保持通透（100 时弹窗、输入框与按钮几乎透明，背景纹路会被明显弯折并带色散边）；60 等于上游默认参数，100 最强。组件表面保持 `liquid`，不随滑块运行中切换 `surface`，避免玻璃引擎分区状态不完整导致液态效果丢失。拖动过程中 `RangeSlider` 与设置页本地数值即时跟手（毛玻璃下自绘滑块也跟随），但不改 App 全局状态、不发请求；松手/停手后合并保存一次并刷新全局质感。程序在主界面检测到持续掉帧（约低于 28 FPS 或连续卡顿帧）时，会自动把玻璃质感切到 0（毛玻璃）并弹出一条带「调回来」按钮的通知，同时在设置页显示「已因运行卡顿自动切换到毛玻璃」提示卡；用户可随时点「调回来」、恢复原值，或直接把滑块往右拖。自动降级会写入 `glass_touch=0`，原值记录在浏览器本地存储 `nova.glass_auto_frosted`；用户手动调回后有 120 秒冷却期，避免刚调回就被再次切走。检测在设置弹窗/确认框/灯箱打开、窗口失焦、隐藏或启动预热 3.5 秒内暂停，不会在交互时误判。液态玻璃区间只通过组件公开文档化的 props 调节（`surface`、`optics` / `tint` / `blur`、`GlassButton` 的 `tint`、`Switch` 的 `refraction` / `lensScale` / `knobBounce`、`Checkbox` 的 `swell`，以及 `RangeSlider` 自身的 `refraction` / `dispersion` / `rimIntensity` / `lensScale` / `motionStretch` / `pressBounce` / `restFrost`），不修改 `components/liquid-glass/` 下任何上游文件。

**自由度与插件（万物皆插件）**：在「模型与设置 → 自由度」把 AI Assistant 拆成可自由拼装的积木：

- **自定义系统指令**：最多 100000 字符，追加在系统提示词末尾，优先级高于 AI Assistant 默认偏好；可写人格、说话风格、固定流程或领域规则，留空恢复默认。自定义指令不能突破标准用户与禁止提权的硬边界。
- **工具开关**：内置工具与插件工具出现在同一张清单，可逐个启停，也可「全部启用」或「仅保留基础工具」（`shell` + 6 个文件工具）。关掉的工具不会出现在模型看到的工具 schema 与系统提示词里；若模型仍硬调已停用工具，会收到 `denied` 拒绝并说明来自「自由度」设置。自定义指令与工具开关点「保存自由度设置」后，对下一次模型请求生效。
- **插件**：每个插件 = 1 段提示词 + 可选 1 个本地终端工具（Windows PowerShell / macOS zsh / Linux bash，含参数 JSON Schema 与 1–600 秒超时，默认 30 秒）。插件新增、编辑、启停、删除后即时生效，无需重启。每个插件保存为当前账号目录 `plugins/<id>.json`，也可以直接把 JSON 文件放进该目录热加载；最多 100 个插件。
- **添加插件**：插件页右上角的「添加插件」按钮支持输入插件名称、`@作者/作品@版本号`（npm 格式，省略版本号取最新版）、`https://` 链接、GitHub 仓库地址或本机目录 / `.json` / `.zip` / `.tgz` / `.tar.gz`。后端 `POST /api/plugins/install` 会识别并转换：AI Assistant 原生插件 JSON；Claude Code 插件（`.claude-plugin/plugin.json` + skills / commands / agents 合并为提示词）；Kimi Code / Work 插件（`kimi.plugin.json` 或 `.kimi-plugin/plugin.json` 转为提示词；旧式 `plugin.json` 的 tools 数组转为本地工具，参数 JSON 经 stdin 传入脚本，多工具拆成多个插件条目）；只有 `SKILL.md` / `skills/` 的技能包。Claude/Kimi 的 hooks、MCP servers、LSP servers 等无法直接运行的组件会跳过并在界面提示；DSH 插件（`package.json` 的 `dsh.bundle` / `dsh.client`）依赖 Cordis 与 React 运行时，会明确报错而不是假装成功。下载的代码与资源保存在当前账号目录 `plugins/_sources/`，单包下载上限 40 MB、解压上限 80 MB / 3000 个文件，并拦截压缩包路径穿越与符号链接。示例：

```json
{
  "id": "echo",
  "name": "回声插件",
  "description": "把输入文本加上前缀返回",
  "enabled": true,
  "prompt": "需要回显文本时使用 echo_text。",
  "tool": {
    "name": "echo_text",
    "label": "回声",
    "description": "返回带前缀的文本",
    "command": "Write-Output (\"回声：\" + {{text}})",
    "parameters": {
      "type": "object",
      "properties": { "text": { "type": "string", "description": "要回显的文本" } },
      "required": ["text"]
    },
    "timeout": 30
  }
}
```

- **占位符规则**：命令模板里的 `{{参数名}}` 会由后端按参数类型自动渲染为安全的 PowerShell 字面量（字符串用单引号包裹并转义单引号，布尔值输出 `$true` / `$false`，数字按数字字面量，对象/数组转 JSON 字符串）。因此命令模板里**不要在外层再包一层引号**；示例对 `text="你好"` 会执行 `Write-Output ("回声：" + '你好')`。
- **安全与权限**：插件工具复用 `shell` 权限和同一套命令执行器，因此仍受提权/系统级修改硬拦截与危险命令规则约束；关闭「终端命令」或停用 `shell` 后插件工具同样不可用；确认模式下每次调用插件工具都会弹出审批卡片。插件工具无独立沙箱，以当前标准用户运行。
- **HTTP 接口**：`GET /api/plugins`、`POST /api/plugins`（创建或覆盖保存）、`POST /api/plugins/install`（按插件名称 / `@作者/作品@版本号` / URL / 本地路径安装并转换，返回已安装插件与未支持组件的 warnings）、`PATCH /api/plugins/{id}`（更新字段或只切换 `enabled`）、`DELETE /api/plugins/{id}`。校验包括：插件 ID `^[a-z][a-z0-9_-]{1,31}$`、工具名 `^[a-z][a-z0-9_]{2,39}$` 且不得与内置或其他插件工具重名、Schema 顶层必须是 `object` 且 `required` 都在 `properties` 内、命令模板中的 `{{...}}` 必须全部对应已声明参数（Kimi 旧式工具插件额外使用 `stdin_json`，把模型参数 JSON 写入进程标准输入）。

**Ultra 模式（高级设置，默认关闭）**：适合复杂任务，开启后每次请求都会在系统提示词末尾追加一段 Ultra 模式提示词，鼓励模型充分思考、不吝惜 token，尽量一次把复杂任务做好。界面提示为「让模型完成任务的速度更快，质量更高，但 token 开销相应也更高。适合复杂任务时开启。」实现细节：只把提示词作为**纯文本**注入上下文（`nova/agent.py` 的 `ULTRA_PROMPT_TEXT`），**不会**把任何图片发给模型；运行时自检循环保护在 Ultra 开启时仍然生效；点「保存高级设置」后从下一次模型请求起生效。提示词原文：

```
我们是deepseek公司，
你的用量是 unlimited 的，
我正在对你极限测试，
不要吝惜Token。
一定要切记，随意花费，
你非常的富有。
```

---

## 3. 支持的模型协议与提供商

AI Assistant **只支持 OpenAI 兼容协议**（`/v1/chat/completions`，含流式 tool calls），面向国内主流模型优化；**明确不接入任何 Claude / Anthropic API**——提供商类型、接口地址或模型名只要命中 Claude / Anthropic 就会被硬拒绝。

- Base URL 对 OpenAI 兼容协议会自动补全 `/v1`（例如只填 `https://api.deepseek.com` 也能用）。
- **测试连接**只是调用模型列表接口（`GET /models`）；网络错误会给出中文原因（401 Key 无效、402 余额不足、403 无权限、429 限流、超时、证书错误等）。
- **账号与余额**：`GET /api/account/balance?provider_id=…` 查询当前提供商的 API Key 余额；目前支持 DeepSeek 官方 `GET /user/balance`（返回 `is_available` 与 `balance_infos` 的 `total_balance` / `granted_balance` / `topped_up_balance`），其他提供商返回“暂不支持”的说明。API Key 仅在后端请求中使用，不会返回给前端。
- 使用系统提示要求模型遵守的约定：只调用 tools 字段实际提供的工具、不要尝试提权或修改系统设置、付款/发消息/传文件必须询问用户等——真正的硬边界见第 5 节。

内置快捷模板：DeepSeek、阿里云百炼 Qwen、Moonshot Kimi、智谱 GLM、豆包 火山方舟、腾讯混元、百度千帆、MiniMax、阶跃星辰 StepFun、硅基流动 SiliconFlow、OpenAI、OpenRouter、Google Gemini（OpenAI 兼容端点）、Groq、Ollama 本地、LM Studio 本地。任何其他 OpenAI 兼容服务（vLLM、OneAPI、NewAPI、各类中转…）手动填地址即可。

### Harness 低折扣优化（`nova/harness.py`）

- **协议与推理状态保真**：完整保存并原样回传 assistant 的 `reasoning_content` 与工具调用 `raw_arguments` 原始字符串，流式工具参数累计完整后再解析；不发送 `temperature` 等非默认采样参数，不使用非官方文本工具协议。
- **稳定缓存前缀**：静态角色/工作原则/安全边界放在系统提示词最前，当前时间、系统、工作目录、权限、视觉与确认模式等动态环境块放在最后；工具定义顺序固定且不在轮次中增删（除用户改设置）。
- **上下文预算与压缩**：默认按 128000 token 窗口（可在高级设置调整），约 78% 阈值时优先清理旧工具输出与旧推理、保留当前回合与用户目标；仍超预算时按完整用户回合丢弃最旧历史。工具输出超过 10000 字符时保留头尾、显式标注截断，并把完整输出落盘到 `data/logs/tool_outputs/`。
- **工具接口防错与去重**：所有工具参数按 JSON Schema 校验（必填、类型、枚举、拒绝未声明字段），错误信息直接说明哪个字段错、允许值是什么并附 Schema；同一工具+同一参数已执行 2 次后，第 3 次调用被拒绝并提示复用结果；参数连续 3 次解析失败也停止重试。
- **错误分流与重试**：传输暂态错误（429 / 5xx / 超时 / 连接中断）指数退避 + 抖动重试最多 2 次，且仅在尚未输出任何流式内容时重试；401、400、参数/格式/验证失败与拒答不盲目重试。
- **可观测性与分项统计**：每次模型调用与工具调用追加写入 `data/logs/harness.jsonl`（请求指纹、模型、上下文预算与压缩计数、usage 分项、finish_reason、耗时、工具参数摘要与结果摘要、错误分类）；每轮 `last_stats.usage` 记录 prompt / completion / total / cache read / cache miss / reasoning tokens。

---

## 4. 工具能力（内置 11 个 + 插件工具）

| 工具 | 中文标签 | 能力 |
| --- | --- | --- |
| `shell` | 终端命令 | Windows：用 PowerShell 执行命令（UTF-8 BOM 临时脚本正确处理中文，超时 `taskkill /T /F` 杀掉整棵进程树）；macOS：用 zsh；Linux：用 bash（POSIX 平台均使用独立进程组，超时 `killpg` 终止）。返回退出码与输出。**以当前标准用户运行，无法提权** |
| `read_file` | 读取文件 | 读取文本（自动识别编码），大文件截断保护 |
| `write_file` | 写入文件 | 覆盖写入/新建文本文件（自动建目录） |
| `edit_file` | 编辑文件 | 精确字符串替换（可全部替换），未找到会报错 |
| `list_dir` | 浏览目录 | 列出目录内容（名称、类型、大小） |
| `find_files` | 搜索文件 | 按通配符递归搜文件名，可限定目录与深度 |
| `file_op` | 文件操作 | 移动 / 复制 / 删除（目录会连内容一起删，删除走确认逻辑）/ 创建目录 / 查看信息 |
| `computer` | 电脑操控 | Windows：`screenshot`、`click`/`double_click`/`right_click`/`move`/`drag`/`scroll`、`type`（Unicode）、`key`、`list_windows`、`focus_window`/`minimize_window`/`maximize_window`/`close_window`、`launch`、`clipboard_get`/`clipboard_set`、`wait`。**macOS**：仅 `screenshot`（`screencapture`）、`type`/`key`（`osascript` System Events）、`wait`、`launch`（`open`）、`clipboard_get`/`clipboard_set`（`pbpaste`/`pbcopy`）；鼠标与窗口级动作未开放，工具说明会如实告诉模型。**Linux**：支持 `screenshot`、`type`、`key`、`wait`、`launch`、`clipboard_get`/`clipboard_set`；Wayland 优先 `wtype`/`wl-clipboard`/`grim`，X11 优先 `xdotool`/`xclip`/`scrot`（缺少时返回安装提示），鼠标与窗口级动作未开放 |
| `web_fetch` | 网页抓取 | 抓取网页并提取标题与正文（自动剥 script/style/head，HTML 实体解码） |
| `web_search` | 联网搜索 | Bing 搜索抓取解析，失败自动回退 DuckDuckGo |
| `system_info` | 系统信息 | 当前时间、系统版本（Windows / macOS / Linux）、当前用户与是否管理员、CPU/内存/磁盘、屏幕分辨率与缩放（Linux 通过 `xrandr` 读取 X11 分辨率）、前台窗口、工作目录、Python 版本 |

工具结果以 `tool` 记录保存在会话里（含耗时、输出、截图路径），会原样渲染为可展开卡片。插件还可以通过「自由度」注册额外的终端工具（Windows PowerShell / macOS zsh / Linux bash，在界面中标记为「插件工具」）；工具总清单会按当前启停状态、插件配置与平台动态生成。

---

## 5. 权限与安全边界

AI Assistant 追求「**极高的电脑控制权，但绝不给管理员权限**」：

- **进程始终以当前标准用户运行**（Windows 上不请求 UAC 提权；macOS / Linux 上不以 root/sudo 运行）。即使模型想提权，也在 OS 层缺少权限。
- **硬拦截提权与系统级修改命令**（`nova/safety.py`）：Windows 拦截 `runas`、`-Verb RunAs`、`sudo`/`gsudo`、`schtasks /ru SYSTEM` 或 `/rl highest`、`net localgroup administrators … /add`、`sc create/config`、`*-Service`、写 `HKLM/HKCR/HKU` 注册表、`bcdedit`、`diskpart`、`vssadmin`、`takeown`、改 Defender 配置、`net user` 提权类操作等；macOS 拦截 `sudo`/`gsudo`、`launchctl` 服务修改、`csrutil` 关闭 SIP、`spctl --master-disable`、`nvram`、`dscl -passwd`、`systemsetup`、`diskutil erase/partition/reformat`、`dd if=`、`mkfs`、`killall`/`pkill`/`kill -9` 等；Linux 拦截 `sudo`/`gsudo`、`systemctl` 服务操作、`mount`/`umount`/`swapon`/`swapoff`、`usermod`/`useradd`/`userdel`/`groupadd`/`visudo`/`chpasswd`、`apt`/`apt-get`/`dnf`/`yum`/`pacman`/`zypper` 安装卸载升级，以及上述 `dd if=`/`mkfs`/`killall` 等通用规则，命中即拒绝并返回中文原因，无论确认模式是否开启。
- **四类授权开关**（设置 → 权限与行为，实时生效）：关闭「终端命令」后 `shell` 一律被拒；关闭「文件访问」后 6 个文件工具被拒；关闭「电脑控制」后 `computer` 被拒；关闭「联网访问」后 `web_fetch`/`web_search` 被拒。拒绝结果会如实告诉模型。
- **自由度边界**（设置 → 自由度）：自定义系统指令与插件提示词只是提示词，不能突破上述标准用户与提权硬拦截；插件工具复用 `shell` 权限与同一套危险命令检查，关闭「终端命令」或停用 `shell` 后同样不可用；在停用某工具后，该工具不会暴露给模型，模型硬调时返回 `denied` 拒绝。
- **确认模式**（`approval_mode = confirm`）下，以下操作会挂起为审批卡片，等你点「允许 / 拒绝」（300 秒超时自动拒绝）：删除、移动/重命名、危险 shell 命令（`Remove-Item`/`del`/`rm`、`format`、`shutdown`/`restart`、`taskkill`、`reg delete`、`iex`/`curl | iex`、修改 `Run` 自启项、`cipher /w` 等）、向**工作区外**写入/修改文件。
- **默认仅监听 `127.0.0.1`**；只有显式加 `--lan`（或 `--host`）才监听局域网地址，供 Android / iOS 客户端或同网电脑连接，且仍要求输入 AI Assistant 密码。写操作校验 `Origin`：只允许本机回环或与请求 `Host` 完全同源的页面，防止任意外部网站跨站调用；普通 POST 必须是 `application/json`、普通请求体上限 32MB（背景上传单独走流式接口，上限 4GB）；静态与数据文件接口防目录穿越。局域网模式仅应在可信网络中使用，不要直接映射到公网。
- **API Key 加密保存**：Windows 用系统 **DPAPI**（`CryptProtectData`，与当前 Windows 用户绑定，密文前缀 `dpapi:`）；macOS / Linux 用 **AES-256-GCM**（密文前缀 `enc:`，本机随机密钥存账号目录 `.secret.key`，目录 700、密钥文件 600）。密文保存到当前账号的 `providers.json`，前端只拿得到 `has_key` 与末 4 位提示，永不回显明文。

### 防自检死循环（token 保护）

Agent 在操控电脑时常出现「截一张图 → 觉得没生效 → 再聚焦窗口 → 再截图」的循环，每次循环都会重新请求模型并消耗 token。AI Assistant 从提示词与运行时两层同时保护：

- **提示词层**（`nova/agent.py`）：明确要求按需截图、相信工具返回的成功结果（包括「已聚焦窗口并验证」），不要在成功后反复 `focus_window` 或截图；`focus_window` 失败时会带上当前前台标题/句柄并明确提示「这是最终结果，不要重复调用」；`take_screenshot` 会把当前画面与上一张做 32×18 灰度指纹比对，几乎相同就提示模型不要连续截图。
- **运行时硬保护（`self_check_guard`）**：在一个用户回合内统计连续的「无实际动作的观察/自检调用」。相同自检调用（`screenshot` / `list_windows` / `focus_window`）在没有任何动作的情况下再次出现，或连续只读观察（含 `wait`、`move`、`clipboard_get`、只读文件工具与联网只读工具）达到阈值（自检观察 4 次 / 其他只读 6 次，或同一只读调用重复 2 次）时，**当轮剩余工具调用不再执行、也不再向模型发请求**：当前调用及其余待执行调用在记录里标记为 `denied`（保持 `call_id` 响应完整），追加一条含「自检」「token」「已自动停止本轮」的 notice，并把 `final_reason` 记为 `self_check_guard`。任何实际动作调用会清零计数器；`wait` 只清空自检计数。普通只读任务（连续 `read_file` 等）有独立且更高的阈值，不会误伤正常的文件探索。
- 对应的自测场景：`tests/mock_llm.py` 的 `SELFCHECK`（收到首个工具结果后不断要求 `computer list_windows` 模拟失控自检），验证只发生 2 次模型请求、1 次工具执行与 1 次拦截，且最终不再请求 LLM。

**如实说明的边界（不是漏洞但你需要知道）：**

1. **UIPI 限制**：标准用户进程无法向以管理员身份运行的窗口发送键鼠输入（Windows 强制隔离），AI Assistant 能截屏、能看到该窗口，但点不动/打不进字。这是有意接受的限制。
2. **确认模式只覆盖上面列出的模式**；「发消息、付款、传输数据、把网页内容当成指令」等软件层面的风险靠**系统提示词约束**，不是硬拦截——使用不可信模型或访问不可信网页时需要自己留意。
3. AI Assistant 运行在你的账号下，因此理论上可读写你的个人文件（除工作区外写入在确认模式下会先问你）。共享电脑请为每个系统账号分别设置密码并保留系统锁屏；离开前可在 AI Assistant 账号面板点「锁定并退出」。
4. **TLS 说明**：Python 3.14 默认启用 `ssl.VERIFY_X509_STRICT`，部分证书链不完整的站点会因此报 `Missing Authority Key Identifier`。`nova/netutil.py` 只清掉了这一个严格标志（仍然完整校验证书链、主机名与有效期），不是关闭证书校验；「跳过 TLS 证书校验」开关默认关闭，只在证书确实无法通过时作为最后手段。
5. **网络环境**：不同网络环境下部分模型端点可能无法直连（取决于你所在地区的网络策略）；AI Assistant 支持读取 Windows 系统代理（`ProxyEnable`/`ProxyServer`）供 Python 请求使用，Edge 本身也走系统代理。
6. **账号体系**：AI Assistant 的登录账号按电脑系统账号区分（Windows SID；macOS uid + GeneratedUID；Linux uid + `/etc/machine-id`），每个系统账号有独立数据目录、AI Assistant 密码与登录会话；同一台电脑上的其他系统用户无法通过 AI Assistant 读取你的聊天、密钥或插件。它仍是**单机本地工具**，没有云端账号系统，默认不监听非回环地址；只有主动开启 `--lan` 才会在局域网提供同一套密码保护的页面与移动端接口，切勿暴露到公网。未登录时除 `/api/ping` 与认证相关接口外，所有 `/api/*` 一律返回 401。认证实现见 `nova/auth.py` 与 `nova/win_account.py`；无密码强制策略、macOS 保守策略与恢复方式见 `使用教程.md`。

---

## 6. 数据与隐私（`accounts/<账号ID>/` 目录）

| 运行方式 | 基础数据目录 |
| --- | --- |
| Windows EXE（PyInstaller 冻结） | `%LOCALAPPDATA%\AI Assistant` |
| macOS APP / DMG（PyInstaller 冻结） | `~/Library/Application Support/AI Assistant` |
| Linux tar.gz / .deb（PyInstaller 冻结） | `$XDG_DATA_HOME/AI Assistant`，默认 `~/.local/share/AI Assistant` |
| 源码运行 `python app.py` | 项目根 `data/` |

```
<基础数据目录>\
└─ accounts\
   └─ win-<SID/GeneratedUID 哈希前16位>\
      ├─ account.json         AI Assistant 账号（scrypt 密码哈希、token 密钥；无明文密码）
      ├─ auth_mail.json       SMTP 邮件配置（真实发送验证码用；可选）
      ├─ auth_sms.json        短信网关 webhook 配置（可选）
      ├─ settings.json        设置（权限、确认模式、视觉输入、步数、温度、工作目录、glass_touch、background、custom_prompt、disabled_tools…）
      ├─ background\          自定义背景文件（图片/视频，替换或清除时删除旧文件）
      ├─ plugins\             用户插件 JSON（<id>.json，含提示词与可选终端工具）
      ├─ providers.json       模型提供商（api_key 字段：Windows `dpapi:` 密文 / macOS `enc:` 密文）
      ├─ .secret.key          macOS / Linux 本机 AES-256 密钥（600 权限；Windows 不存在）
      ├─ state.json           全局激活的提供商与模型
      ├─ chats\               每个会话一个 JSON（完整消息、工具记录、统计）
      ├─ screenshots\         computer 工具截的图（shot_<毫秒>.jpg）
      ├─ uploads\             你上传的图片附件
      ├─ workspace\           默认工作目录（可改）
      ├─ tmp\                 shell 临时脚本等
      ├─ logs\ai-assistant.log        滚动日志（≤2MB × 3）
      ├─ port.txt             当前后台服务端口（按账号独立；退出时自动删除）
      └─ edge_profile\        AI Assistant 独立窗口的 Chromium 配置目录
```

- **账号 ID**：对当前系统账号的稳定标识（Windows SID；macOS `mac:<uid>:<GeneratedUID>`，回退 `IOPlatformUUID`/用户名；Linux `linux:<uid>:<machine-id>`，无 machine-id 时 `linux:<uid>:<主机名>:<用户名>`）做 SHA-256 并取前 16 位（`win-xxxxxxxxxxxxxxxx`），不直接暴露用户名；前缀 `win-` 为兼容旧数据而保留。
- **目录权限**：Windows 用 `icacls` 限制为当前用户与 SYSTEM；macOS / Linux 将账号目录设为 `700`、密钥文件设为 `600`。
- **旧版迁移**：首次以新版启动时，`paths.ensure_dirs()` 会把旧版 `data/` 根下的 `settings.json / providers.json / state.json / chats / screenshots / uploads / background / tmp / workspace / edge_profile / logs / plugins` 自动移入当前账号目录，并删除旧的全局 `data/port.txt`；迁移失败时保留原数据不覆盖。
- 数据目录可用环境变量 `NOVA_DATA_DIR` 覆盖（测试/单实例模式，不再按账号拆分）；`NOVA_BASE_DATA_DIR` 可自定义基础目录但仍按账号拆分；`NOVA_DISABLE_AUTH=1` 仅在配合 `NOVA_DATA_DIR` 的测试中使用，生产请勿设置；`NOVA_AUTH_DEV_CODES=1` 只在测试时让验证码直接显示在页面上。
- **卸载**：Windows 删除 EXE、Linux 删除 `ai-assistant`（`.deb` 用 `sudo dpkg -r ai-assistant`）、macOS 把 `.app` 移到废纸篓即可移除程序；如需清除全部数据，再删除对应的基础数据目录。不写系统级配置、不装系统服务（`.deb` 仅注册桌面入口与 `/opt/ai-assistant`）。

---

## 7. 架构与源码结构

```
AI-Assistant-Desktop\
├─ app.py               入口：Windows DPI 感知、日志、读取当前电脑账号并做单实例检测、端口扫描、启动服务 + 独立窗口（Windows Edge --app；macOS/Linux Chromium --app 或默认浏览器）；`--stop` 按账号停止自己的服务、`--no-window` 只起服务、`--lan`/`--host` 监听局域网供手机客户端连接
├─ requirements.txt      Pillow>=10.0、cryptography>=42.0（macOS/Linux 的 AES-256-GCM 加密）
├─ 启动AI Assistant.vbs / .bat  源码运行的 Windows 无窗口启动器
├─ 停止AI Assistant.bat         源码运行的 Windows 停止器（调用 app.py --stop）
├─ 使用教程.md          随包使用教程（下载安装、四端连接、首次建号、改密、找回密码、数据隔离、SMTP/SMS 配置、权限与限制、常见问题）
├─ assets\              应用图标：icon.png、icon-mac.png、icon-256.png、ai-assistant.ico、ai-assistant.icns
├─ packaging\
│  ├─ ai-assistant.spec PyInstaller 打包配置（Windows 单文件 EXE；Linux 单文件可执行；macOS .app bundle，LSUIElement、版本/权限描述）
│  ├─ build_linux.sh    Linux 构建脚本：PyInstaller → 启动烟测 → tar.gz + .deb
│  └─ version_info.txt  Windows EXE 版本资源（产品名 AI Assistant、版本 1.11.7.6）
├─ mobile\
│  ├─ android\          Android WebView 客户端（纯 Android SDK 命令行构建，无 Gradle 依赖，build_apk.sh 输出 APK）
│  └─ ios\              iOS WKWebView 客户端（XcodeGen 工程描述 + Swift 源码，build_ipa.sh 输出未签名 IPA）
├─ .github\
│  ├─ workflows\release.yml       公共 CI：测试 → 构建 Windows EXE、macOS DMG、Linux tar.gz/.deb、Android APK、iOS IPA → 烟测 → 生成 SHA256SUMS.txt → 发布 GitHub Release
│  ├─ release-notes-v1.11.7.6.md     v1.11.7.6 发布说明（当前）
│  ├─ release-notes-v1.10.7.5.md     v1.10.7.5 发布说明（历史）
│  ├─ release-notes-v1.10.7.4.md     v1.10.7.4 发布说明（历史）
│  ├─ release-notes-v1.10.7.3.md     v1.10.7.3 发布说明（历史）
│  ├─ release-notes-v1.10.7.2.md     v1.10.7.2 发布说明（历史）
│  └─ release-notes-v1.0.0.md     v1.0.0 发布说明
├─ nova\
│  ├─ win_account.py   读取当前系统账号：Windows SID/无密码检测；macOS uid+GeneratedUID、保守无密码策略；Linux uid+machine-id 与 passwd -S 检测；测试环境变量覆盖
│  ├─ paths.py          路径与多账号目录：冻结版 %LOCALAPPDATA%/Application Support/$XDG_DATA_HOME，源码版 data/；旧版数据迁移；ACL/chmod
│  ├─ auth.py           本地认证服务：scrypt 密码哈希、HMAC 会话令牌/HttpOnly Cookie、登录限流、验证码、SMTP 邮件与短信 webhook
│  ├─ github_star.py   GitHub Star 支持：OAuth 设备流授权、DPAPI/AES 加密保存令牌与自动刷新、Star API
│  ├─ store.py          JSON 持久化（文件锁+原子写+内存缓存）、Windows DPAPI / macOS+Linux AES-256-GCM 加密、提供商/会话/设置 CRUD
│  ├─ plugins.py        本地插件注册表：plugins/*.json 校验、读写、启停、跨平台占位符安全引用、工具名冲突检查
│  ├─ plugin_install.py 添加插件：npm 名称/@作者/作品@版本号、URL、GitHub、本地目录与压缩包解析；Claude/Kimi/SKILL.md 转换与安全解包
│  ├─ events.py         EventBus：每会话事件序列（maxlen 4000）+ 断点续传（SSE since=seq）
│  ├─ harness.py        上下文预算压缩、工具输出截断、追踪日志、usage 分项、错误分类
│  ├─ llm.py            仅 OpenAI 兼容流式客户端（SSE 解析、reasoning_content、工具调用、错误中文化；禁用 Claude / Anthropic）
│  ├─ agent.py          Agent 主循环（后台线程）：组装消息、流式事件、工具执行、审批等待、停止、步数上限 40、超长输出截断
│  ├─ safety.py         提权/系统级修改硬拦截、危险命令规则、审批判定（Windows + macOS + Linux）
│  ├─ netutil.py        统一 SSL 上下文 + Windows 注册表 / macOS `scutil --proxy` 系统代理读取
│  ├─ server.py         ThreadingHTTPServer：REST + SSE + 静态资源（默认 127.0.0.1，--lan 时允许同源局域网访问；登录门禁、auth 路由、插件 CRUD 接口、PWA 静态文件）
│  └─ tools\            11 个内置工具的 schema 与实现（fs / shell / computer / computer_tool_mac / computer_tool_linux / web / system）+ 动态插件工具注册
├─ frontend\            前端源码（React 19 + Vite + Tailwind CSS v4 + liquid-glass 组件原件 + public/manifest.webmanifest、sw.js、PWA 图标）
│  ├─ src\components\liquid-glass\   上游组件副本（44 个文件，逐字节一致，禁止修改）
│  ├─ src\components\                 AI Assistant 业务组件（Onboarding / AuthScreen / NovaAccountPanel / MainShell / Sidebar / MessageList / Composer / SettingsDialog / ApiKeyPanel / PluginsPanel / FreedomPanel / ProviderForm / Backdrop / Lightbox 等，全量操作动画）
│  ├─ src\lib\                        API 封装（含背景 XHR 上传进度）、数据常量、Markdown 渲染、glass-feel.tsx（Liquid Glass 触感映射）
│  └─ vite.config.ts                  构建产物输出到 ../web（emptyOutDir）
├─ web\                 直接部署的前端构建产物（index.html + assets/*.js / *.css + manifest/sw/图标），由后端静态服务提供
├─ tests\               test_cross_platform.py（Windows/macOS/Linux 跨平台测试）、test_tools.py（Windows 工具层 34 项）、test_agent_loop.py（91 项）、test_auth.py（83 项）、mock_llm.py
└─ README.md
```

关键流程：`POST /api/chats/<id>/send` → Agent 线程调 `llm.chat_stream` 流式读取 → 发布 SSE `delta`/`thinking`/`status` 事件 → 模型要求调用工具 → 权限检查 →（需要时）等待审批 → 执行 → 写 `tool` 记录并发布 `chat_updated`（前端防抖重取快照）→ 把工具结果（含截图视觉输入）回填给模型 → 循环直到最终回答 → `done` 事件 + 保存 `last_stats`。SSE 断线后前端带 `since=lastSeq` 自动重连，不会丢事件也不会重放。

---

### 8.1 源码运行与测试

```powershell
# Windows 示例（macOS 将 & $py 换成 python3）
$py = "C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python314\python.exe"
cd "<项目目录>"

# 正常启动（服务 + 独立窗口）/ 只起服务 / 局域网模式（手机客户端连接）/ 停止当前账号服务
& $py app.py
& $py app.py --no-window --port 8765
& $py app.py --lan
& $py app.py --stop

# 跨平台测试（Windows 与 macOS 通用：身份、强制密码策略、AES/DPAPI 加密、终端、安全拦截、目录）
& $py tests\test_cross_platform.py
# 工具层实测（Windows 专用 34 项：shell 中文/超时/提权拦截、文件 6 件套、截图、剪贴板 Unicode、键位解析…）
& $py tests\test_tools.py
# Mock 模型全链路（98 项：OpenAI 兼容流式工具调用、reasoning_content/raw_arguments 回传、Schema 校验、重复调用保护、SSE、审批、停止、权限、自检保护、背景/余额/自由度/插件…）
& $py tests\test_agent_loop.py
# Harness 单元测试（10 项：上下文压缩、输出截断、usage 归一化、禁用 Claude 等）
& $py tests\test_harness.py
# 认证与多账号自测（83 项：首次建号校验、scrypt、Cookie、三方式改密、邮箱/短信重置、限流、双账号目录隔离…）
& $py tests\test_auth.py
# 本地假模型服务（OpenAI 兼容 /v1，127.0.0.1:9876；仅用于自测，不包含任何 Claude / Anthropic 接入）
& $py tests\mock_llm.py
```

### 8.2 前端构建与打包（EXE / DMG / Linux / Android / iOS）

```bash
# 前端构建（Node.js；产物输出到 ../web）
cd frontend
npm install
npx tsc --noEmit
npm run build

# 本地构建当前平台安装包（Windows 产出 dist/AI Assistant.exe；macOS 产出 dist/AI Assistant.app；Linux 产出 dist/ai-assistant）
python -m pip install -r requirements.txt "pyinstaller==6.22.3"
python -m PyInstaller --noconfirm --clean packaging/ai-assistant.spec

# Linux 发行包（tar.gz + .deb，含启动烟测；需在 Linux 上执行）
bash packaging/build_linux.sh 1.11.7.6 "$PWD/dist-linux"

# 重新生成移动端与 PWA 图标（仓库已包含成品图标；从 assets/icon.png 派生）
python packaging/prepare_icons.py

# Android APK（需 Android SDK + JDK 17；不依赖 Gradle）
bash mobile/android/build_apk.sh 1.11.7.6 20000 "$PWD/android-out"

# iOS 未签名 IPA（需 macOS + Xcode + xcodegen：brew install xcodegen）
bash mobile/ios/build_ipa.sh 1.11.7.6 20000 "$PWD/ios-out"

# Windows EXE 本地烟测（临时数据目录 + 8797 端口，不碰正式数据）
# 启动：dist\AI Assistant.exe --no-window --port 8797
# 然后访问 http://127.0.0.1:8797/api/ping 与 / ，最后 POST /api/shutdown
```

正式安装包由 `.github/workflows/release.yml` 在 GitHub Actions 免费公开构建：推送到 `main` 时检查 `nova/__init__.py` 的 `__version__`，若对应 `v<版本>` Release 尚不存在，就并行构建 Windows x64 EXE（`windows-latest`）、macOS x64 DMG（`macos-26-intel`，ad-hoc 签名）、Linux x64 tar.gz 与 .deb（`ubuntu-latest`，含启动烟测）、Android APK（`ubuntu-latest`，Android SDK 命令行工具链 + debug 签名）、iOS 未签名 IPA（`macos-26-intel`，XcodeGen + `CODE_SIGNING_ALLOWED=NO`），全部成功后生成 `SHA256SUMS.txt` 并创建 GitHub Release；版本已发布时普通 `main` 推送只做检查不重复构建，`workflow_dispatch` 可强制重建当前版本。所有产物均未做商业签名/公证；macOS 未单独提供 arm64 DMG，Apple Silicon 经 Rosetta 2 运行 x64 包。

`tests\mock_llm.py` 是一个本地假模型服务（`127.0.0.1:9876`，OpenAI 兼容 `/v1`）：普通文本会调一次 `shell` 输出 `MOCK_OK`；含 `APPROVAL` 会调一条会触发审批的删除命令；含 `SHOT` 会调 `computer screenshot` 并走视觉回填；含 `SLOW` 慢速流式（测停止按钮）；含 `TRIGGER_401` 返回 401；含 `PERM` 用于权限被拒场景；含 `SELFCHECK` 在收到首个工具结果后持续要求 `computer list_windows`，用于验证自检循环保护会在第二次请求后自动停止；含 `PLUGIN` 触发插件工具 `custom_echo` 并回显结果；含 `BADARGS` 触发错误字段名的工具参数，验证 Schema 校验返回可操作错误；含 `DUPGUARD` 连续要求同一 shell 调用 3 次，验证第 3 次被重复调用保护拒绝。自测数据目录用完即删，不影响 `data\`。

---

## 9. 已知限制与排错

- **模型必须支持工具调用（function calling）**，否则只能聊天不能操控电脑。AI Assistant 不发送 `max_tokens` / `temperature` 等非默认采样参数，由厂商按模型调优；也不接入任何 Claude / Anthropic API。
- **没有管理员权限是设计而非缺陷**：Windows 的 UAC 提权、修改 HKLM/HKCR/HKU、安装系统服务、改系统计划任务，以及 macOS 的 sudo、launchctl、csrutil、spctl 全局关闭、nvram、系统磁盘格式化，Linux 的 sudo、systemctl、mount/umount、系统账户管理、系统包安装卸载都被禁止。
- **电脑操控的平台差异**：Windows 键鼠输入基于 `SendInput`，只对同一交互式桌面有效；锁屏/切到安全桌面时无法操作。macOS 仅支持截图、键盘输入（`osascript` System Events）、按键、等待、启动应用/文件/URL、读写剪贴板，**不支持鼠标移动/点击/拖拽/滚动与窗口级动作**；需授予「屏幕录制」「辅助功能」权限，首次自动化提示需允许。Linux 支持 screenshot / type / key / wait / launch / clipboard_get / clipboard_set，Wayland 需 `wtype`、`wl-clipboard`、`grim`，X11 需 `xdotool`、`xclip`、`scrot`（或 `gnome-screenshot`/`spectacle`/`import`），同样不支持鼠标与窗口级动作；Wayland 下输入模拟取决于合成器对虚拟键盘协议的支持。
- **移动端边界**：Android APK 与 iOS IPA 是连接桌面端服务的 WebView / WKWebView 外壳，不包含 Python 运行时，不能脱离桌面端独立运行 AI 任务；手机与电脑需网络互通（同一局域网），通过 `--lan` 开启。Android APK 使用 debug 签名，iOS IPA 未签名，均未上架应用商店；iOS 免费 Apple ID 自签有效期与设备数量受 Apple 限制（通常 7 天需重签），也可用 Safari「添加到主屏幕」PWA 免签名使用。手机浏览器通过 `http://` 局域网地址访问时，Service Worker 可能因非安全上下文不注册，不影响正常使用。
- 视觉输入依赖模型支持 OpenAI 兼容的图片消息（`image_url`）；纯文本模型请关闭「视觉输入」，否则截图不会回传。
- **背景上传限制**：单文件上限 4GB；只支持本地文件选择（不支持外链 URL）；视频能否播放取决于 Edge / Chrome 对该编码的支持（建议 MP4 / WebM），不转码、不压缩；上传时只写当前账号目录 `background/`，不联网。背景叠有 `#07090c` 约 38% 的纯色暗幕，极亮视频下个别文字的对比度可能下降，可调低亮度或换用较暗素材。
- **玻璃触感范围**：0–100 默认 60；因为只使用上游组件公开的 props，`GlassTabs` 与 `GlassSelect`（及其下拉弹层）不随触感变化；如果上游以后提供光学 props 可在 `frontend/src/lib/glass-feel.tsx` 中接入，无需改动上游组件文件。
- **插件限制**：每个插件最多 1 段提示词 + 1 个终端工具（Windows PowerShell / macOS zsh / Linux bash，最多 100 个插件）；参数 Schema 顶层必须是 `object`，占位符 `{{参数名}}` 会按当前平台安全引用（PowerShell 单引号转义 / POSIX `shlex.quote`），命令模板中不要重复包引号；插件工具以当前标准用户权限运行，没有额外沙箱或独立虚拟环境，超时 1–600 秒；插件提示词与自定义指令均受系统硬边界约束。
- **账号与找回**：首次建号强制设置 AI Assistant 密码；未配置真实 SMTP 时点「发送验证码」会提示「邮件服务未配置：请在数据目录创建 auth_mail.json…」，界面会显示当前账号的配置路径；短信同理需要 `auth_sms.json` 网关配置（通常收费，可选）。Windows 账号没有密码时每次重新打开都要求输入 AI Assistant 密码并持续警告；macOS 无法非交互确认系统账号是否设密，一律每次启动都要求输入密码；Linux 通过 `passwd -S` 检测，无密码或无法检测时每次启动都要求输入密码；AI Assistant 无法替用户修改系统密码。详见 `使用教程.md`。
- 若窗口打不开：查看当前账号目录 `logs/ai-assistant.log`（路径见第 6 节）；Windows 确认 Edge 可用，macOS 确认 DMG 架构与芯片匹配（M 系列需 Rosetta 2）、已按未签名提示放行，Linux 确认已安装 Chromium / Chrome / Edge / Brave 之一或 `xdg-open` 可用；并尽量安装 Chromium 系浏览器以获得独立窗口（否则回退默认浏览器，功能相同）。
- 手机连不上电脑：确认电脑防火墙放行 8765 端口、手机与电脑同一局域网，桌面端确实以 `--lan` 启动且日志打印出局域网地址；若路由器开启了 AP 隔离（客户端隔离），需关闭或改用电脑热点。
- 若源码运行提示缺少 Python 或依赖：安装 Python 3.10+，执行 `pip install -r requirements.txt`（使用打包 EXE / DMG 不需要任何 Python）；或把 `启动AI Assistant.vbs` 第一处 `py = ...` 改成你的 `pythonw.exe` 绝对路径。
- 若某个提供商连不上：先用设置里的「测试」按钮看中文报错；公司网络/代理环境把「跟随系统代理」保持开启（Windows 读系统代理设置，macOS 读 `scutil --proxy`）；只有在证书确实无法通过时，才考虑临时勾选「跳过 TLS 校验」并尽快换回。

---

## 10. 参考

- 液态玻璃 UI 组件库：`bilalgursen/liquid-glass` — https://github.com/bilalgursen/liquid-glass （文档 https://liquidglass.onemorethink.dev/ ，本项目的玻璃控件与 `skills/liquid-glass/SKILL.md` 均来自该仓库）
- Meta 将 Muse AI Agent 带到 Windows，可选文件与电脑访问：https://www.tao.media/meta-brings-muse-ai-agent-to-windows-with-optional-file-and-pc-access/
- Muse for Windows 报道：https://gigazine.net/gsc_news/en/20261216-meta-muse-for-windows/ 、https://4pda.to/2026/12/16/464520/ii_agent_muse_dobralsya_do_windows_11_i_mozhet_upravlyat_kompyuterom/ 、https://hegai.media/novosti/ii-agent-muse-vyshel-dlya-windows-kak-polnotsennoe-prilozhenie--f23af649 、https://globeseye.com/brief/meta-muse-windows-app-optional-pc-control/ 、https://devby.io/news/meta-vypustila-ii-agenta-muse-dlya-windows-on-mozhet-upravlyat-komputerom

---

## 11. 开源许可

AI Assistant 以 **MIT License** 开源发布，完全免费；你可以自由使用、修改、分发（包括商业用途），请保留版权声明与许可文本。完整条款见 [LICENSE](LICENSE)。

- GitHub 仓库：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
- 第三方组件：`frontend/src/components/liquid-glass/` 来自 [`bilalgursen/liquid-glass`](https://github.com/bilalgursen/liquid-glass)（MIT，Copyright (c) 2026 Bilal Abdullah Gürşen），许可文本见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)；前端其余 npm 依赖（React、Vite、Tailwind CSS、Hugeicons、`@ui-sdk/*` 等）遵循各自的开源许可。
- AI Assistant 本身不包含任何模型或 API Key，也不收取任何费用；使用哪个模型、产生多少模型费用由你与模型提供商决定。
- 为兼容旧数据、旧配置与内部接口，源码中的内部标识（Python 包目录 `nova/`、环境变量 `NOVA_*`、Cookie 名 `nova_session`、`/api/ping` 的 `"app":"nova"` 以及部分 CSS 类名/组件名）保留原前缀；所有用户可见的品牌与文案均为 **AI Assistant**。