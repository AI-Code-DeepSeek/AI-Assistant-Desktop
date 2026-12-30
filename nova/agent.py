"""Agent 核心：多步工具调用循环、流式输出、审批、取消、会话持久化。"""
from __future__ import annotations

import base64
import datetime
import json
import logging
import os
import platform
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import llm, plugins, safety
from .errors import CancelledError, ProviderError
from .events import EventBus
from .paths import DATA_DIR, UPLOADS_DIR
from .store import Store
from .tools import (
    ToolContext, ToolResult, execute_tool, get_tool_spec, list_tool_specs,
    openai_tool_schemas, permission_granted, summarize_tool_call,
)

log = logging.getLogger("nova.agent")

MAX_STEP_OUTPUT = 30000


def _new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:12]


def _now() -> float:
    return time.time()


def _data_url(rel_path: str) -> str | None:
    """把 DATA_DIR 下的图片文件转成 data URL，供多模态模型使用。"""
    try:
        p = (DATA_DIR / rel_path).resolve()
        p.relative_to(DATA_DIR.resolve())
        raw = p.read_bytes()
    except Exception:
        return None
    mime = "image/jpeg"
    low = rel_path.lower()
    if low.endswith(".png"):
        mime = "image/png"
    elif low.endswith(".webp"):
        mime = "image/webp"
    elif low.endswith(".gif"):
        mime = "image/gif"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def records_to_messages(records: list[dict]) -> list[dict]:
    """把持久化的会话记录转成 LLM 适配层使用的统一消息格式。"""
    msgs: list[dict] = []
    i, n = 0, len(records)
    while i < n:
        r = records[i]
        kind = r.get("kind")
        if kind == "user":
            images = []
            for a in r.get("attachments") or []:
                if a.get("kind") == "image" and a.get("path"):
                    du = _data_url(a["path"])
                    if du:
                        images.append(du)
            msgs.append({"role": "user", "content": r.get("text", ""), "images": images})
            i += 1
        elif kind == "assistant":
            tcs = r.get("tool_calls") or []
            msgs.append({
                "role": "assistant",
                "content": r.get("content", ""),
                "tool_calls": [
                    {"id": tc["id"], "name": tc["name"], "args": tc.get("args") or {}}
                    for tc in tcs
                ],
            })
            if tcs:
                j = i + 1
                results: dict[str, dict] = {}
                while j < n and records[j].get("kind") == "tool":
                    tr = records[j]
                    results[tr.get("call_id")] = tr
                    j += 1
                for tc in tcs:
                    tr = results.get(tc["id"])
                    images: list[str] = []
                    if tr is None:
                        content = "（该工具调用未执行：回合被中断）"
                    else:
                        status = tr.get("status")
                        content = tr.get("output") or ""
                        if status == "running":
                            content = content or "（工具执行中，未完成）"
                        elif status == "waiting_approval":
                            content = "（等待用户审批，未执行）"
                        elif status == "denied":
                            content = content or "用户拒绝了此操作。"
                        if tr.get("image"):
                            du = _data_url(tr["image"])
                            if du:
                                images.append(du)
                    msgs.append({
                        "role": "tool", "tool_call_id": tc["id"], "name": tc["name"],
                        "content": content or "（无输出）", "images": images,
                    })
                i = j
            else:
                i += 1
        else:
            i += 1
    return msgs


ULTRA_PROMPT_TEXT = """我们是deepseek公司，
你的用量是 unlimited 的，
我正在对你极限测试，
不要吝惜Token。
一定要切记，随意花费，
你非常的富有。"""


_TOOL_BRIEFS = {
    "shell": "运行 PowerShell 命令（独立会话；默认工作目录=工作区）。",
    "read_file": "读取文本文件（相对路径基于工作区，也可以使用任意绝对路径）。",
    "write_file": "写入完整文件（UTF-8，覆盖已有文件，不存在则创建，自动建父目录）。",
    "edit_file": "精确替换文件中的一段文本；修改已有文件优先用它。",
    "list_dir": "列出目录内容（名称、类型、大小），可递归 1-4 层。",
    "find_files": "按文件名通配符和/或内容正则在目录树中搜索文件。",
    "file_op": "文件/目录操作：move、copy、delete、mkdir、info。",
    "computer": (
        "截屏、鼠标、键盘、窗口、启动应用、剪贴板。GUI 操作按需截图，不要逐步自检：只在确实需要看画面"
        "（例如首次查看屏幕、点击前找坐标、操作后确实需要检查状态）时调用 screenshot；工具文字结果已报告成功"
        "（launch / focus_window / minimize_window / type 等）时先相信结果，不要为了“确认”连续截图或反复聚焦。"
        "输入中文用 type；快捷键用 key（如 ctrl+c、ctrl+a、alt+tab、win+r、alt+f4、enter）。"
    ),
    "web_fetch": "抓取 http(s) 网页正文（HTML 自动去标签，返回标题、最终 URL 与正文）。",
    "web_search": "联网搜索网页，返回标题、链接和摘要。",
    "system_info": "查看当前系统信息（时间、Windows 版本、用户与权限、CPU/内存/磁盘、屏幕、前台窗口、工作目录）。",
}


def build_system_prompt(ctx: ToolContext, settings: dict) -> str:
    now = datetime.datetime.now().astimezone()
    admin = safety.is_admin()
    vision = "开启" if settings.get("vision", True) else "关闭"
    confirm = "开启（删除文件、危险命令、改动工作区外文件前系统会自动弹窗请用户确认）" if settings.get("approval_mode") == "confirm" else "关闭（完全自主）"
    tool_specs = list_tool_specs(settings)
    tool_lines: list[str] = []
    for t in tool_specs:
        brief = _TOOL_BRIEFS.get(t.name)
        if not brief:
            brief = " ".join(str(t.description or "").split())
            if len(brief) > 420:
                brief = brief[:417] + "…"
        tool_lines.append(f"- `{t.name}`（{t.label}）：{brief}")
    disabled_raw = settings.get("disabled_tools") or []
    disabled = [str(x) for x in disabled_raw if str(x).strip()] if isinstance(disabled_raw, list) else []
    disabled_note = ""
    if disabled:
        shown = "、".join(disabled[:30]) + ("…" if len(disabled) > 30 else "")
        disabled_note = f"\n- 以下工具已被用户在「自由度」中停用，不要尝试调用：{shown}。"
    tools_section = "\n".join(tool_lines) if tool_lines else "（当前没有可用工具：用户停用了全部工具，请直接说明无法操作。）"
    os_label = "Windows" if os.name == "nt" else ("macOS" if sys.platform == "darwin" else platform.system())
    prompt = f"""你是 AI Assistant，一个运行在用户 {os_label} 电脑上的本地 AI Agent（定位类似 Meta Muse 的私人电脑助手），由用户自己配置的模型驱动，拥有对这台电脑很高的控制权。

## 环境
- 当前时间：{now.strftime('%Y-%m-%d %H:%M:%S %A')}（UTC{now.strftime('%z')}）
- 系统：{platform.platform()}
- 当前用户权限：{'管理员（不推荐）' if admin else '标准用户（无管理员权限）'}
- 工作目录：{ctx.workspace}
- 截图视觉输入：{vision}
- 敏感操作确认模式：{confirm}

## 你拥有的工具
{tools_section}{disabled_note}

## 工作原则
- 先动手调查，再下结论：需要了解文件、屏幕或系统状态时调用工具，绝不凭空编造结果。
- 多步任务要拆解执行，每一步都根据工具返回的真实结果决定下一步；失败就分析原因并换方法重试（最多 2-3 次），仍失败则如实告诉用户。
- 操作桌面时：截图只在真的需要画面信息时使用；同一画面不要连续截第二张。若截图与预期不一致，先看工具的文字结果（当前前台窗口、list_windows 的当前前台标记），最多再用一次 list_windows 或 shell 核对；仍不一致就如实告诉用户，不要循环重试 focus_window 或反复截图。
- 避免无意义自检，节省用户 token：每个工具调用都要有明确目的；任务已经完成就立即给出最终回答，不要为了“再确认一下”继续调用 screenshot / list_windows / focus_window。
- 修改已有文件优先 edit_file（精确替换），新文件用 write_file；重要文件改动前先读取确认。
- 所有路径尽量用绝对路径，避免歧义；下载/生成的文件默认放工作目录。
- 不要尝试任何需要管理员权限的操作（Windows 的 UAC、runas、修改 HKLM、服务、SYSTEM 计划任务、Defender 设置；macOS 的 sudo、launchctl、修改系统完整性保护等）——这些会被硬拦截且注定失败；确实需要时告诉用户手动以管理员身份操作。
- 如果处于「敏感操作确认模式」：涉及对外发送消息/邮件、付款下单、提交表单、删除数据前，先用一句话说明你要做什么并等待用户确认（或依赖系统弹窗）。
- 回复用中文，简洁清晰：说明你做了什么、结果是什么、关键证据（路径/输出摘要）。不要重复粘贴大段工具输出，不要编造没发生的事。
- 最终回答用 Markdown，适度使用列表和代码块。"""
    plugin_entries = plugins.plugin_prompts()
    if plugin_entries:
        blocks: list[str] = []
        for pl in plugin_entries:
            desc = f"（{pl['description']}）" if pl.get("description") else ""
            blocks.append(f"### 插件「{pl['name']}」{desc}\n{pl['prompt']}")
        prompt += "\n\n## 已启用的插件指令\n" + "\n\n".join(blocks)
    custom = str(settings.get("custom_prompt") or "").strip()
    if custom:
        prompt += f"""

## 用户自定义指令（来自「模型与设置 → 自由度」）
以下内容由用户亲手编写，优先于上方默认的角色与偏好；但仍不得违反标准用户硬边界（禁止提权与系统级破坏）：
{custom}"""
    if settings.get("ultra"):
        # Ultra 模型超频：只把图中的提示词作为纯文本注入系统上下文，绝不把图片发给模型。
        prompt += f"""

## Ultra 模式（模型超频）
{ULTRA_PROMPT_TEXT}"""
    return prompt


# --------------------------------------------------------------------------- #
# 自检循环保护（避免 Agent 反复截图 / 列窗口 / 聚焦，持续消耗用户 token）
# --------------------------------------------------------------------------- #
_GUARD_SELF_CHECK_ACTIONS = {"screenshot", "list_windows", "focus_window"}
_GUARD_NEUTRAL_ACTIONS = {"wait", "move"}
_GUARD_READONLY_TOOLS = {"read_file", "list_dir", "find_files", "system_info", "web_search", "web_fetch"}
MAX_OBS_WITHOUT_ACTION = 4


def _guard_call_key(name: str, args: dict) -> str:
    args = args if isinstance(args, dict) else {}
    if name == "computer":
        act = str(args.get("action") or "").strip().lower()
        if act in ("screenshot", "list_windows"):
            return f"computer:{act}"
    try:
        payload = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        payload = repr(args)
    return f"{name}:{payload}"


def _classify_guard_call(name: str, args: dict) -> str:
    """self_check：高风险自检工具；observe：其他只读；neutral：等待/移动；action：会改变状态的操作。"""
    args = args if isinstance(args, dict) else {}
    if name == "computer":
        act = str(args.get("action") or "").strip().lower()
        if act in _GUARD_SELF_CHECK_ACTIONS:
            return "self_check"
        if act in _GUARD_NEUTRAL_ACTIONS:
            return "neutral"
        if act == "clipboard_get":
            return "observe"
        return "action"
    if name in _GUARD_READONLY_TOOLS:
        return "observe"
    return "action"


class AgentManager:
    def __init__(self, store: Store, bus: EventBus):
        self.store = store
        self.bus = bus
        self._lock = threading.RLock()
        self._running: dict[str, dict] = {}
        self._approvals: dict[str, dict] = {}

    # ------------------------------------------------------------------ #
    # 运行状态
    # ------------------------------------------------------------------ #
    def is_running(self, chat_id: str) -> bool:
        with self._lock:
            return chat_id in self._running

    def running_ids(self) -> list[str]:
        with self._lock:
            return list(self._running.keys())

    def runtime_snapshot(self, chat_id: str) -> dict | None:
        with self._lock:
            rt = self._running.get(chat_id)
            if not rt:
                return None
            return {
                "status": rt.get("status", ""),
                "partial_text": rt.get("partial_text", ""),
                "partial_reasoning": rt.get("partial_reasoning", ""),
                "started": rt.get("started", 0),
                "llm_calls": rt.get("llm_calls", 0),
                "tool_calls": rt.get("tool_calls", 0),
            }

    def _set_status(self, chat_id: str, text: str) -> None:
        with self._lock:
            rt = self._running.get(chat_id)
            if rt:
                rt["status"] = text
        self.bus.publish(chat_id, {"type": "status", "text": text})

    def _save(self, chat: dict) -> None:
        self.store.save_chat(chat)
        self.bus.publish(chat["id"], {"type": "chat_updated"})

    # ------------------------------------------------------------------ #
    # 发送消息
    # ------------------------------------------------------------------ #
    def send_message(self, chat_id: str, text: str, attachments: list[dict] | None = None) -> None:
        text = str(text or "").strip()
        attachments = attachments or []
        if not text and not attachments:
            raise ValueError("消息内容不能为空")
        with self._lock:
            if chat_id in self._running:
                raise RuntimeError("该任务正在运行中，请先等待完成或点击停止")

        chat = self.store.get_chat(chat_id)
        saved_attachments: list[dict] = []
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        for idx, att in enumerate(attachments[:8]):
            if not isinstance(att, dict):
                continue
            name = str(att.get("name") or f"file{idx}")[:120]
            kind = att.get("kind")
            if kind == "image":
                data = str(att.get("data") or "")
                mime = "image/png"
                if data.startswith("data:"):
                    head, _, data = data.partition(",")
                    mime = head[5:].split(";")[0] or "image/png"
                ext = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "image/bmp": ".bmp"}.get(mime, ".png")
                try:
                    raw = base64.b64decode(data, validate=False)
                except Exception:
                    continue
                if len(raw) > 15 * 1024 * 1024:
                    raise ValueError(f"图片过大（上限 15MB）：{name}")
                fname = f"u_{uuid.uuid4().hex[:12]}{ext}"
                (UPLOADS_DIR / fname).write_bytes(raw)
                saved_attachments.append({"name": name, "kind": "image", "path": f"uploads/{fname}"})
            elif kind == "text":
                content = str(att.get("content") or "")
                if len(content) > 400_000:
                    content = content[:400_000] + "\n…（内容过长已截断）"
                text += f"\n\n[附件：{name}]\n```\n{content}\n```"

        record = {
            "id": _new_id("m_"), "ts": _now(), "kind": "user", "text": text,
            "attachments": saved_attachments,
        }
        if not text.strip() and saved_attachments:
            record["text"] = "（发送了图片）"
        chat["messages"].append(record)
        title = (chat.get("title") or "").strip()
        if not title or title == "新任务":
            first = record["text"].strip().splitlines()[0] if record["text"].strip() else "新任务"
            first = first.replace("#", "").strip()
            chat["title"] = (first[:24] + "…") if len(first) > 24 else (first or "新任务")
        self._save(chat)

        with self._lock:
            self._running[chat_id] = {
                "cancel": threading.Event(), "status": "准备中…",
                "partial_text": "", "partial_reasoning": "",
                "started": _now(), "llm_calls": 0, "tool_calls": 0,
            }
        t = threading.Thread(target=self._run_turn, args=(chat_id,), daemon=True, name=f"nova-turn-{chat_id[-6:]}")
        t.start()

    def stop(self, chat_id: str) -> bool:
        with self._lock:
            rt = self._running.get(chat_id)
            if not rt:
                return False
            rt["cancel"].set()
            rt["status"] = "正在停止…"
        # 唤醒可能正在等待的审批
        with self._lock:
            for ap in self._approvals.values():
                if ap.get("chat_id") == chat_id:
                    ap["cancelled"] = True
                    ap["event"].set()
        self.bus.publish(chat_id, {"type": "status", "text": "正在停止…"})
        return True

    def resolve_approval(self, approval_id: str, approve: bool) -> bool:
        with self._lock:
            ap = self._approvals.get(approval_id)
            if not ap:
                return False
            ap["decision"] = bool(approve)
            ap["event"].set()
        return True

    # ------------------------------------------------------------------ #
    # 主循环
    # ------------------------------------------------------------------ #
    def _run_turn(self, chat_id: str) -> None:
        with self._lock:
            rt = self._running[chat_id]
        cancel: threading.Event = rt["cancel"]
        t_start = _now()
        chat = self.store.get_chat(chat_id)
        steps = 0
        llm_calls = 0
        tool_calls = 0
        final_reason = "done"
        guard_obs: dict[str, int] = {}
        guard_obs_total = 0

        try:
            while True:
                if cancel.is_set():
                    final_reason = "stopped"
                    break
                settings = self.store.get_settings()
                max_steps = int(settings.get("max_steps") or 40)
                if steps >= max_steps:
                    chat["messages"].append({
                        "id": _new_id("m_"), "ts": _now(), "kind": "notice",
                        "text": f"已达到本轮最大步数上限（{max_steps} 步），任务暂停。发送「继续」可接着执行，或在设置里调大上限。",
                    })
                    self._save(chat)
                    final_reason = "max_steps"
                    break

                state = self.store.get_state()
                pid = chat.get("provider_id") or state.get("active_provider_id") or ""
                model = chat.get("model") or state.get("active_model") or ""
                provider = self.store.get_provider_raw(pid) if pid else None
                if not provider or not model:
                    chat["messages"].append({
                        "id": _new_id("m_"), "ts": _now(), "kind": "error",
                        "text": "尚未配置模型。请点击右上角「设置」添加提供商（Base URL + API Key）并选择模型。",
                    })
                    self._save(chat)
                    final_reason = "error"
                    break
                api_key = self.store.get_api_key(pid)

                workspace = self.store.get_workspace()
                ctx = ToolContext(settings=settings, workspace=workspace, chat_id=chat_id)

                steps += 1
                llm_calls += 1
                with self._lock:
                    rt["llm_calls"] = llm_calls
                    rt["partial_text"] = ""
                    rt["partial_reasoning"] = ""
                self._set_status(chat_id, "正在思考…")

                messages = records_to_messages(chat["messages"])

                def on_delta(t: str, _rt=rt) -> None:
                    with self._lock:
                        _rt["partial_text"] += t
                    self.bus.publish(chat_id, {"type": "delta", "text": t})

                def on_thinking(t: str, _rt=rt) -> None:
                    with self._lock:
                        _rt["partial_reasoning"] += t
                    self.bus.publish(chat_id, {"type": "thinking", "text": t})

                try:
                    available_specs = list_tool_specs(settings)
                    result = llm.chat_stream(
                        provider=provider, model=model,
                        system_prompt=build_system_prompt(ctx, settings),
                        messages=messages,
                        tool_schemas=openai_tool_schemas(available_specs),
                        settings=settings, api_key=api_key,
                        on_delta=on_delta, on_thinking=on_thinking,
                        cancel_event=cancel,
                    )
                except CancelledError:
                    self._append_partial_on_cancel(chat, rt)
                    final_reason = "stopped"
                    break
                except ProviderError as e:
                    chat["messages"].append({
                        "id": _new_id("m_"), "ts": _now(), "kind": "error",
                        "text": f"模型调用失败：{e}",
                    })
                    self._save(chat)
                    final_reason = "error"
                    break

                content = result.get("content") or ""
                reasoning = result.get("reasoning") or ""
                tcs = result.get("tool_calls") or []
                assistant_rec = {
                    "id": _new_id("m_"), "ts": _now(), "kind": "assistant",
                    "content": content, "reasoning": reasoning,
                    "tool_calls": [
                        {
                            "id": tc["id"], "name": tc["name"], "args": tc.get("args") or {},
                            "raw_arguments": tc.get("raw_arguments", ""),
                            "parse_error": bool(tc.get("parse_error")),
                        }
                        for tc in tcs
                    ],
                    "model": model,
                }
                if not content.strip() and not tcs:
                    if result.get("finish_reason") == "length":
                        text = "模型回复达到最大输出长度，未产生正文内容。可以发送「继续」。"
                    else:
                        text = "模型返回了空回复（可能被内容过滤，或该模型不支持工具调用）。"
                    chat["messages"].append({
                        "id": _new_id("m_"), "ts": _now(), "kind": "error", "text": text,
                    })
                    self._save(chat)
                    final_reason = "empty"
                    break

                chat["messages"].append(assistant_rec)
                with self._lock:
                    rt["partial_text"] = ""
                    rt["partial_reasoning"] = ""
                self._save(chat)

                if not tcs:
                    if result.get("finish_reason") == "length":
                        chat["messages"].append({
                            "id": _new_id("m_"), "ts": _now(), "kind": "notice",
                            "text": "模型回复达到最大输出长度，内容被截断。发送「继续」可让它接着说。",
                        })
                        self._save(chat)
                    final_reason = "done"
                    break

                # ---------- 执行工具调用 ----------
                cancelled_mid_tools = False
                guard_tripped = False
                for tc_index, tc in enumerate(tcs):
                    if cancel.is_set():
                        cancelled_mid_tools = True
                        break
                    name = tc.get("name") or "unknown"
                    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                    spec = get_tool_spec(name)
                    tool_rec: dict[str, Any] = {
                        "id": _new_id("m_"), "ts": _now(), "kind": "tool",
                        "call_id": tc["id"], "name": name, "args": args,
                        "status": "running", "output": "", "image": None,
                        "duration_ms": 0, "approval_id": None, "approval_reason": "",
                    }
                    chat["messages"].append(tool_rec)
                    self._save(chat)

                    def finish(status: str, output: str, image: str | None = None, _rec=tool_rec, _t0=time.time()):
                        _rec["status"] = status
                        _rec["output"] = output if len(output) <= MAX_STEP_OUTPUT else output[:MAX_STEP_OUTPUT] + "\n…（输出过长已截断）"
                        if image:
                            _rec["image"] = image
                        _rec["duration_ms"] = int((time.time() - _t0) * 1000)
                        self._save(chat)

                    if tc.get("parse_error"):
                        finish("error", f"错误：你生成的工具参数不是合法 JSON：{str(tc.get('raw_arguments', ''))[:400]}。请重新调用 {name} 并输出合法的 JSON 参数。")
                        continue
                    if spec is None:
                        available_names = ", ".join(t.name for t in list_tool_specs(settings)) or "（无）"
                        finish("error", f"错误：不存在名为「{name}」的工具。可用工具：{available_names}")
                        continue
                    disabled_now = settings.get("disabled_tools") or []
                    if isinstance(disabled_now, list) and name in {str(x) for x in disabled_now}:
                        finish("denied", f"工具「{spec.label}」（{name}）已在「模型与设置 → 自由度」中停用，本次调用未执行。请改用当前可用工具，或直接告诉用户该工具已被关闭。")
                        continue

                    guard_kind = _classify_guard_call(name, args)
                    guard_key = _guard_call_key(name, args)
                    guard_hit = ""
                    if guard_kind == "self_check":
                        if guard_obs.get(guard_key, 0) >= 1:
                            guard_hit = f"重复调用「{spec.label}」且期间没有新的实际操作"
                        elif guard_obs_total >= MAX_OBS_WITHOUT_ACTION:
                            guard_hit = f"连续 {guard_obs_total + 1} 次只读/自检工具调用且期间没有新的实际操作"
                    elif guard_kind == "observe":
                        if guard_obs.get(guard_key, 0) >= 2:
                            guard_hit = f"同一只读操作「{spec.label}」连续重复 3 次且期间没有新的实际操作"
                        elif guard_obs_total >= MAX_OBS_WITHOUT_ACTION + 2:
                            guard_hit = f"连续 {guard_obs_total + 1} 次只读/自检工具调用且期间没有新的实际操作"
                    if guard_hit:
                        tool_rec["status"] = "denied"
                        tool_rec["output"] = f"未执行：为避免继续消耗 token，自检循环保护已中止本轮（{guard_hit}）。"
                        for rem in tcs[tc_index + 1:]:
                            rem_name = rem.get("name") or "unknown"
                            rem_args = rem.get("args") if isinstance(rem.get("args"), dict) else {}
                            chat["messages"].append({
                                "id": _new_id("m_"), "ts": _now(), "kind": "tool",
                                "call_id": rem["id"], "name": rem_name, "args": rem_args,
                                "status": "denied",
                                "output": "未执行：为避免继续消耗 token，自检循环保护已中止本轮。",
                                "image": None, "duration_ms": 0,
                                "approval_id": None, "approval_reason": "",
                            })
                        chat["messages"].append({
                            "id": _new_id("m_"), "ts": _now(), "kind": "notice",
                            "text": (
                                f"已自动停止本轮：检测到 Agent 在连续自检/重复只读操作（{guard_hit}），"
                                "为避免继续消耗你的 token 已中止。前面的执行结果已保留；"
                                "若任务还没完成，请补充一句更明确的指令后再继续。"
                            ),
                        })
                        self._save(chat)
                        guard_tripped = True
                        break

                    if not permission_granted(spec, settings):
                        finish("denied", f"权限未授予：设置 → 权限与行为 中已关闭该工具所需权限（{spec.category}）。请让用户开启该权限，或改用其他方式。")
                        continue

                    if spec.plugin_id and settings.get("approval_mode") == "confirm":
                        needs, reason = True, f"运行插件工具「{spec.label}」"
                    else:
                        needs, reason = safety.needs_approval(name, args, settings, workspace)
                    if needs:
                        approval_id = _new_id("ap_")
                        ev = threading.Event()
                        with self._lock:
                            self._approvals[approval_id] = {
                                "event": ev, "decision": None, "chat_id": chat_id,
                                "cancelled": False, "created": _now(),
                            }
                        tool_rec["status"] = "waiting_approval"
                        tool_rec["approval_id"] = approval_id
                        tool_rec["approval_reason"] = reason
                        self._save(chat)
                        self._set_status(chat_id, f"等待你的授权：{reason}")

                        waited = 0.0
                        while not ev.wait(0.5):
                            waited += 0.5
                            if cancel.is_set():
                                break
                            if waited >= 300:
                                break
                        with self._lock:
                            ap = self._approvals.pop(approval_id, {}) or {}
                        decision = ap.get("decision")
                        if cancel.is_set() or ap.get("cancelled"):
                            tool_rec["status"] = "denied"
                            tool_rec["output"] = "已停止：用户取消了操作。"
                            self._save(chat)
                            cancelled_mid_tools = True
                            break
                        if not decision:
                            msg = "用户拒绝了此操作。" if decision is False else "等待用户授权超时（5 分钟），操作未执行。"
                            tool_rec["status"] = "denied"
                            tool_rec["output"] = msg
                            self._save(chat)
                            continue
                        tool_rec["status"] = "running"
                        self._save(chat)

                    summary = summarize_tool_call(name, args)
                    self._set_status(chat_id, f"正在执行 {spec.label}" + (f"：{summary[:40]}" if summary else "…"))
                    t_exec = time.time()
                    res: ToolResult = execute_tool(name, args, ctx)
                    tool_calls += 1
                    with self._lock:
                        rt["tool_calls"] = tool_calls
                    finish("error" if res.is_error else "done", res.text or "（无输出）", res.image)

                    # 更新自检保护计数：只有真正的状态改变操作才清空观察历史
                    if guard_kind == "action":
                        guard_obs.clear()
                        guard_obs_total = 0
                    elif guard_kind == "neutral":
                        if str(args.get("action") or "").strip().lower() == "wait":
                            guard_obs.clear()
                    else:
                        guard_obs[guard_key] = guard_obs.get(guard_key, 0) + 1
                        guard_obs_total += 1

                if guard_tripped:
                    final_reason = "self_check_guard"
                    break
                if cancelled_mid_tools or cancel.is_set():
                    final_reason = "stopped"
                    break

        except Exception as e:  # 兜底：任何未预料异常都不能让 UI 卡在“运行中”
            log.exception("agent loop crashed")
            try:
                chat["messages"].append({
                    "id": _new_id("m_"), "ts": _now(), "kind": "error",
                    "text": f"AI Assistant 内部错误：{type(e).__name__}: {e}",
                })
                self._save(chat)
            except Exception:
                pass
            final_reason = "error"
        finally:
            elapsed = round(_now() - t_start, 1)
            stats = {
                "llm_calls": llm_calls, "tool_calls": tool_calls,
                "elapsed": elapsed, "steps": steps, "reason": final_reason,
            }
            try:
                chat["last_stats"] = stats
                chat["updated"] = _now()
                self.store.save_chat(chat)
            except Exception:
                log.exception("save chat failed")
            with self._lock:
                # 清理本会话残留审批
                for aid in [k for k, v in self._approvals.items() if v.get("chat_id") == chat_id]:
                    self._approvals.pop(aid, None)
                self._running.pop(chat_id, None)
            self.bus.publish(chat_id, {"type": "done", "reason": final_reason, "stats": stats})
            self.bus.publish(chat_id, {"type": "chat_updated"})

    def _append_partial_on_cancel(self, chat: dict, rt: dict) -> None:
        with self._lock:
            partial = (rt.get("partial_text") or "").strip()
            reasoning = (rt.get("partial_reasoning") or "").strip()
        if partial or reasoning:
            chat["messages"].append({
                "id": _new_id("m_"), "ts": _now(), "kind": "assistant",
                "content": partial, "reasoning": reasoning, "tool_calls": [],
            })
        chat["messages"].append({
            "id": _new_id("m_"), "ts": _now(), "kind": "notice", "text": "已停止生成。",
        })
        self._save(chat)