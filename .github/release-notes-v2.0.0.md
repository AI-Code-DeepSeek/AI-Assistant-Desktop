# AI Assistant v2.0.0 — 全平台操作动画与四端适配

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的模型提供商，在授权范围内操作电脑。v2.0.0 为**每一个操作加上对应动画**，并把适配范围扩展到 **Windows、macOS、Linux、Android、iOS**（手机端通过局域网连接电脑端服务，另提供 PWA）。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-2.0.0-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| macOS 11+（Intel 与经 Rosetta 2 的 Apple Silicon） | `AI-Assistant-2.0.0-macOS-x64.dmg` | ad-hoc 签名、未公证；首次打开右键「打开」或 `xattr -dr com.apple.quarantine "/Applications/AI Assistant.app"`。本版未单独发布 arm64 DMG，M 系列请先安装 Rosetta 2 |
| Linux x64（免安装） | `AI-Assistant-2.0.0-Linux-x64.tar.gz` | 解压后执行 `./run.sh`；含启动烟测 |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-2.0.0-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| Android 8.0+ | `AI-Assistant-2.0.0-Android.apk` | 原生 WebView 客户端，debug 签名、未上架应用商店；填电脑端 `--lan` 地址连接 |
| iOS / iPadOS 15+ | `AI-Assistant-2.0.0-iOS-unsigned.ipa` | 未签名 IPA，用免费 Apple ID 经 AltStore / Sideloadly / Xcode 自签；也可用 Safari「添加到主屏幕」PWA |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

> 零预算项目不购买代码签名证书与 Apple 公证。所有发行包由 GitHub Actions 从公开源码构建；请用 `SHA256SUMS.txt` 核对完整性。

## 本版亮点

### 1. 每个操作都有对应动画（纯 CSS，无动画库）

- **侧栏 / 菜单**：收起与展开不再瞬间消失——桌面端宽度平滑过渡（258px ↔ 0），内层内容同步淡出位移；窄屏为滑入式抽屉 + 遮罩淡入淡出；菜单按钮在展开状态旋转 90°。
- **发送消息**：新消息气泡滑入上浮；发送/停止按钮状态切换带缩放反馈；输入框聚焦轻微上浮；运行时顶部显示流动进度条；运行中的会话圆点呼吸闪烁。
- **流式回复**：实时输出区域带柔和入场与光标动效；等待首字时显示三点跳动；复制按钮点击弹出「已复制」反馈。
- **思考与工具卡片**：思考块平滑展开/收起、箭头旋转；工具卡片错峰入场，悬停抬升、箭头旋转，详情区使用同一套折叠动画；授权面板滑入；图片消息缩放出现，点击进入灯箱（淡入 + 缩放，关闭延迟 190ms 播放退出动画）。
- **弹窗与面板**：删除任务确认、设置、模型提供商表单等弹窗统一淡入 + 缩放 + 模糊遮罩过渡；通知与错误提示从上方滑入。
- **页签切换**：设置内「账号与余额 / 提供商 / 权限与行为 / 背景与触感 / 自由度 / 高级 / 关于」切换时内容面板重新入场；改密区展开收起、验证方式切换、插件卡片与编辑器、工具区展开均有过渡。
- **首屏与引导**：启动页品牌图形呼吸、三点加载；首次配置卡片与首页快捷提示错峰入场。
- **可访问性**：完整支持 `prefers-reduced-motion`，系统开启「减少动态效果」时自动降级为无动画/短过渡；移动端输入区适配安全区（刘海屏与 Home 指示条）。
- 上游 `frontend/src/components/liquid-glass/` 组件目录逐字节未改动，动画全部写在业务组件与 `styles.css` 中。

### 2. Windows / macOS / Linux 桌面端

- **Linux 原生适配**：
  - 账号身份使用 Linux 用户名、uid 与 `/etc/machine-id`（无 machine-id 时回退主机名+用户名），按 `linux:<uid>:<machine-id>` 哈希隔离数据；`passwd -S` 判断系统账号是否设密，无密码或无法判断时强制每次启动输入 AI Assistant 密码（AI Assistant 仍不会代为修改系统密码）。
  - 终端工具在 Linux 使用 bash；插件占位符使用 `shlex.quote` 安全引用；新增 Linux 版 `computer` 工具（screenshot / type / key / wait / launch / clipboard_get / clipboard_set，Wayland 优先 `wtype`/`wl-clipboard`/`grim`，X11 优先 `xdotool`/`xclip`/`scrot`，否则返回安装提示）。
  - 安全拦截新增 Linux 系统级规则：`systemctl` 服务操作、`mount`/`umount`/`swapoff`、`usermod`/`useradd`/`passwd` 管理、`apt`/`apt-get`/`dnf`/`pacman`/`zypper` 系统包安装卸载等与 `sudo` 一样硬拦截。
  - 启动入口支持 Linux：优先 Chromium / Chrome / Edge / Brave 的 `--app` 独立窗口，否则 `xdg-open` 默认浏览器；数据保存在 `$XDG_DATA_HOME/AI Assistant`（默认 `~/.local/share/AI Assistant`），目录权限 700、密钥文件 600。
  - 新增 Linux tar.gz 与 `.deb` 两种发行包，CI 中对单文件可执行程序做真实启动烟测（验证 `/api/ping` 返回版本 2.0.0 与 `/api/shutdown` 干净退出）。
- **macOS**：沿用 v1 原生适配并更新至 2.0.0；继续提供 x64 DMG（Intel 原生、Apple Silicon 经 Rosetta 2），未单独发布 arm64 DMG。

### 3. Android / iOS / PWA 移动端

- **桌面端 `--lan` 局域网模式**：`ai-assistant --lan`（或 `python app.py --lan`）监听 `0.0.0.0`，终端打印 `http://<电脑局域网IP>:8765/`；默认仍只监听 `127.0.0.1`。写请求的 `Origin` 校验扩展为「本机回环或与请求 `Host` 完全同源」，外部网站无法跨站调用。远程登录仍受 AI Assistant 密码、限流与账号隔离保护，请仅在可信局域网使用、不要映射到公网。
- **Android APK**：原生 Android WebView 客户端（包名 `com.aicode.aiassistant.mobile`，minSdk 26 / Android 8.0+），零第三方依赖、无需 Gradle，由 Android SDK 命令行工具链（aapt2 / javac / d8 / zipalign / apksigner）构建；首启填写电脑端局域网地址并记住，自动补全默认端口 8765，支持返回键网页后退、文件选择上传、外部协议跳转、错误页可编辑地址重连。
- **iOS 未签名 IPA**：原生 WKWebView Swift 客户端（最低 iOS 15），支持局域网地址记忆、自动补全端口 8765、前进后退手势、JS 弹窗/确认框桥接、外链用 Safari 打开、键盘遮挡自动调整、加载失败回到连接页；ATS 允许本地 HTTP，含本地网络/相册/相机/麦克风权限说明。附 XcodeGen `project.yml` 与 `build_ipa.sh`，CI 用 `CODE_SIGNING_ALLOWED=NO` 生成未签名 IPA。
- **PWA**：`manifest.webmanifest`、Service Worker、192/512 图标与 Apple Touch Icon；在 Safari / Chrome 中可「添加到主屏幕」全屏使用（HTTP 局域网环境下 Service Worker 因非安全上下文可能不注册，不影响使用）。后端已补齐 `.webmanifest` MIME 类型与静态路由。

## 升级与兼容

- 版本号升级为 **2.0.0**；源码包、EXE 版本资源、macOS Bundle 版本、Android versionCode 20000 同步更新。
- 内部包名 `nova/`、环境变量 `NOVA_*`、Cookie `nova_session`、`/api/ping` 的 `app: "nova"` 保持不变以兼容旧数据；旧版 `data/` 数据会在首次启动时自动迁入当前电脑账号目录。
- v1.0.0 的 Release 与资产保持原样不变。

## 已知限制

- 所有安装包均未签名/未公证；Android APK 为 debug 签名，iOS IPA 未签名。iOS 免费 Apple ID 签名通常 7 天过期需重签；iPad/iPhone 也可直接用 PWA 免签名。
- Android / iOS 是电脑端服务的移动外壳，不内置 Python 运行时，不能脱离电脑端独立执行 AI 任务；需与电脑处于同一可互通的局域网。
- macOS 与 Linux 的 `computer` 工具目前不支持鼠标移动/点击/拖拽/滚动与窗口级动作；Wayland 下键盘模拟依赖合成器支持 `wtype`；Linux 屏幕尺寸在 X11 下通过 `xrandr` 获取。
- macOS 仍无法非交互判断系统账号是否设密，一律每次启动要求输入 AI Assistant 密码；Linux 在无法判断时采用同样保守策略。
- 模型必须支持工具调用（function calling）；模型费用由你与模型提供商结算，AI Assistant 本身免费。

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
