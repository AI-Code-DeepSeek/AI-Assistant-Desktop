# AI Assistant v1.12.9.9 — 玻璃质感与卡顿自动毛玻璃

AI Assistant 是一个免费开源的本地自控 AI Agent：不内置模型、不携带 API Key，由你接入自己的 OpenAI 兼容模型提供商，在授权范围内操作电脑。

本版采用四段式版本号 **1.12.9.9**：主版本 1（无大改）、累计新增功能 12 项（本版新增 1 项）、累计修复 9 项（本版修复 1 项）、界面变化 9 次（本版界面调整 1 次）。

## 本版变更

### 新增功能（1 项）

- 主界面运行卡顿时自动把「玻璃质感」切到 0（毛玻璃），目标是最左端的毛玻璃效果。
- 自动切换时弹出通知，提供「调回来」按钮，可一键恢复用户之前的值。
- 设置页显示「已因运行卡顿自动切换到毛玻璃」提示卡，同样提供「调回来」按钮，也可以直接把滑块往右拖。
- 自动降级会记住用户原值（保存在本地 `nova.glass_auto_frosted`），刷新后仍可恢复；用户手动调回后有 120 秒冷却期，不会刚调回就被再次切走。
- 检测在设置弹窗/确认框/灯箱打开、窗口失焦或隐藏、启动预热 3.5 秒内暂停，不会在交互时误判。

### 修复（1 项）

- 移除「账号与安全」页里面向迁移/开发视角的「API Key 与余额已单独成页」提示卡，普通用户不再看到迁移说明。

### 界面变化（1 次）

- 设置页「Liquid Glass」选项改名为「玻璃质感」。
- 滑块最左端明确标为「毛玻璃」、最右端标为「液态玻璃」；隐藏原始数字，改为显示「当前：毛玻璃 / 均衡 / 液态玻璃」；两端参数重新标定为更接近毛玻璃与液态玻璃，60 默认值保持上游组件默认参数不变。
- 说明文案改为普通用户能直接看懂的话，不再展示「原生 Apple Liquid Glass」「标签页与下拉框的材质固定」等开发视角说明。
- 未修改 `frontend/src/components/liquid-glass/` 上游文件；账号、API Key、历史设置、GitHub Star 授权与数据格式不变。

## 下载文件

| 系统 | 文件 | 说明 |
| --- | --- | --- |
| Windows 10/11 x64 | `AI-Assistant-1.12.9.9-Windows-x64.exe` | 单文件 EXE，双击运行；未签名，SmartScreen 提示时点「更多信息 → 仍要运行」 |
| Linux x64（免安装） | `AI-Assistant-1.12.9.9-Linux-x64.tar.gz` | 解压后执行 `./run.sh` |
| Linux x64（Debian / Ubuntu） | `AI-Assistant-1.12.9.9-Linux-amd64.deb` | `sudo dpkg -i` 安装，终端执行 `ai-assistant` 或从应用菜单打开 |
| macOS 11+（Intel，经 Rosetta 2 支持 Apple Silicon） | `AI-Assistant-1.12.9.9-macOS-x64.dmg` | 如构建 runner 可用则随 Release 发布；未单独提供 arm64 DMG |
| 校验文件 | `SHA256SUMS.txt` | 全部发行包的 SHA-256 |

## 开源许可

MIT License，完全免费。源码、问题反馈：https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
