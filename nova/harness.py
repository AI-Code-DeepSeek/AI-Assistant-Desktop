"""Harness 基础设施：上下文预算、压缩、工具输出截断、追踪日志与错误分类。

设计目标（面向国内主流 OpenAI 兼容模型）：
- 不依赖任何 Claude / Anthropic 接口；
- 静态前缀稳定、历史只追加，超过预算阈值时才压缩旧内容；
- 每次模型调用和工具调用都留下可归因的 JSONL 追踪记录。
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

from .paths import LOG_DIR

_TRACE_LOCK = threading.Lock()
DEFAULT_CONTEXT_WINDOW = 128_000
DEFAULT_COMPACT_THRESHOLD = 0.78
OUTPUT_RESERVE_TOKENS = 8192
TOOL_OUTPUT_LIMIT_CHARS = 12_000


def estimate_text_tokens(text: Any) -> int:
    """保守估算 token：中日韩字符约 1 字 1 token，其他字符约 3.2 字符 1 token。"""
    if not text:
        return 0
    s = str(text)
    cjk = len(re.findall(r"[\u3000-\u9fff\uf900-\ufaff\uff00-\uffef]", s))
    other = max(0, len(s) - cjk)
    return cjk + (other + 3) // 4 + 1


def estimate_tools_tokens(tool_schemas: list[dict]) -> int:
    if not tool_schemas:
        return 0
    try:
        raw = json.dumps(tool_schemas, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        raw = str(tool_schemas)
    return estimate_text_tokens(raw)


def estimate_message_tokens(m: dict) -> int:
    role = m.get("role") or ""
    total = 4 + estimate_text_tokens(role)
    total += estimate_text_tokens(m.get("content") or "")
    total += estimate_text_tokens(m.get("reasoning") or "")
    for tc in m.get("tool_calls") or []:
        total += 8 + estimate_text_tokens(tc.get("name") or "")
        total += estimate_text_tokens(tc.get("raw_arguments") or tc.get("args") or "")
    # 图片按固定预算估算，避免把大段 base64 当文本计数。
    total += 1100 * len(m.get("images") or [])
    return total


def estimate_messages_tokens(messages: list[dict]) -> int:
    return sum(estimate_message_tokens(m) for m in messages)


def estimate_context_tokens(system_prompt: str, tool_schemas: list[dict], messages: list[dict]) -> int:
    return (
        estimate_text_tokens(system_prompt)
        + estimate_tools_tokens(tool_schemas)
        + estimate_messages_tokens(messages)
        + 16
    )


def _tool_placeholder(msg: dict, chat_id: str, reason: str = "已归档") -> str:
    name = msg.get("name") or "tool"
    cid = msg.get("tool_call_id") or "unknown"
    return (
        f"【工具输出{reason}：{name}（{cid}）。为节省上下文，原始内容已移出本次请求；"
        f"完整记录保存在会话 {chat_id or '当前会话'} 的 data/chats 记录中。"
        "如确需内容，请重新调用该工具，或改为读取具体文件/日志。】"
    )


def prepare_context(
    messages: list[dict],
    system_prompt: str,
    tool_schemas: list[dict],
    settings: dict,
    chat_id: str = "",
) -> tuple[list[dict], dict]:
    """在发送给模型前按预算整理上下文，返回 (messages, meta)。

    未超过阈值时原样返回，保证前缀缓存稳定；超过阈值时优先清理最旧的工具输出与
    推理文本，仍不够再按完整「用户回合」丢弃最旧历史，保留目标与最近消息。
    """
    try:
        window = int(settings.get("context_window") or DEFAULT_CONTEXT_WINDOW)
    except Exception:
        window = DEFAULT_CONTEXT_WINDOW
    window = max(8192, min(2_000_000, window))
    try:
        threshold = float(settings.get("compact_threshold") or DEFAULT_COMPACT_THRESHOLD)
    except Exception:
        threshold = DEFAULT_COMPACT_THRESHOLD
    threshold = max(0.5, min(0.92, threshold))
    budget = max(4096, int(window * threshold) - OUTPUT_RESERVE_TOKENS)

    before = estimate_context_tokens(system_prompt, tool_schemas, messages)
    meta: dict[str, Any] = {
        "context_window": window,
        "budget_tokens": budget,
        "tokens_before": before,
        "tokens_after": before,
        "compacted_tool_outputs": 0,
        "stripped_reasoning": 0,
        "dropped_turns": 0,
    }
    if before <= budget:
        return messages, meta

    work = copy.deepcopy(messages)
    # 当前用户回合：从最后一条 user 消息开始，原样保留。
    last_user = -1
    for i in range(len(work) - 1, -1, -1):
        if work[i].get("role") == "user":
            last_user = i
            break

    # 第一轮：清理旧推理文本与较长的旧工具输出，不改动当前回合。
    for i, m in enumerate(work):
        if last_user >= 0 and i >= last_user:
            break
        if m.get("role") == "assistant" and m.get("reasoning"):
            m["reasoning"] = ""
            meta["stripped_reasoning"] += 1
        elif m.get("role") == "tool":
            content = str(m.get("content") or "")
            if len(content) > 500 or m.get("images"):
                m["content"] = _tool_placeholder(m, chat_id)
                m["images"] = []
                meta["compacted_tool_outputs"] += 1

    after = estimate_context_tokens(system_prompt, tool_schemas, work)
    if after > budget:
        # 第二轮：把剩余的旧工具输出全部换成占位符，并截断超长旧助手正文。
        for i, m in enumerate(work):
            if last_user >= 0 and i >= last_user:
                break
            if m.get("role") == "tool" and not str(m.get("content") or "").startswith("【工具输出"):
                m["content"] = _tool_placeholder(m, chat_id)
                m["images"] = []
                meta["compacted_tool_outputs"] += 1
            elif m.get("role") == "assistant" and len(str(m.get("content") or "")) > 1500:
                m["content"] = str(m.get("content"))[:1200] + "\n…（历史回复已压缩）"
            elif m.get("role") == "user" and len(str(m.get("content") or "")) > 6000:
                m["content"] = str(m.get("content"))[:5000] + "\n…（较早的用户消息已压缩）"

    after = estimate_context_tokens(system_prompt, tool_schemas, work)
    if after > budget and last_user > 0:
        # 第三轮：以「用户回合」为单位丢弃最旧历史，保留最近完整回合。
        chunks: list[list[dict]] = []
        cur: list[dict] = []
        for m in work:
            if m.get("role") == "user" and cur:
                chunks.append(cur)
                cur = []
            cur.append(m)
        if cur:
            chunks.append(cur)
        dropped = 0
        while len(chunks) > 1 and after > budget:
            removed = chunks.pop(0)
            dropped += 1
            work = [m for chunk in chunks for m in chunk]
            after = estimate_context_tokens(system_prompt, tool_schemas, work)
        meta["dropped_turns"] = dropped
        if dropped:
            # 被丢弃的部分不伪装成模型上下文，只在首条消息前不加任何东西，避免破坏前缀。
            pass

    meta["tokens_after"] = estimate_context_tokens(system_prompt, tool_schemas, work)
    return work, meta


def truncate_tool_output(
    text: str,
    chat_id: str,
    call_id: str,
    tool_name: str,
    limit: int = TOOL_OUTPUT_LIMIT_CHARS,
) -> str:
    """超过上限时保留头尾并写入截断标记，完整输出落盘供后续追查。"""
    text = text or ""
    if len(text) <= limit:
        return text
    path = ""
    try:
        out_dir = LOG_DIR / "tool_outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_chat = re.sub(r"[^A-Za-z0-9_.-]", "_", chat_id or "chat")
        safe_call = re.sub(r"[^A-Za-z0-9_.-]", "_", call_id or "call")
        safe_tool = re.sub(r"[^A-Za-z0-9_.-]", "_", tool_name or "tool")
        p = out_dir / f"{safe_chat}_{safe_call}_{safe_tool}.txt"
        p.write_text(text, encoding="utf-8")
        path = str(p)
    except Exception:
        path = ""
    head_len = int(limit * 0.6)
    tail_len = int(limit * 0.35)
    marker = (
        f"\n\n…【输出已截断：原始 {len(text)} 字符，当前保留开头 {head_len} 字符与结尾 {tail_len} 字符；"
        f"完整输出保存在 {path or '会话工具日志'}】…\n\n"
    )
    return text[:head_len] + marker + text[-tail_len:]


def request_hash(system_prompt: str, messages: list[dict], model: str) -> str:
    """生成请求指纹（不含 base64 图片和 API Key），用于追踪与复现。"""
    slim: list[dict] = []
    for m in messages:
        item = {
            "role": m.get("role"),
            "content": m.get("content"),
            "reasoning": m.get("reasoning"),
            "tool_call_id": m.get("tool_call_id"),
            "tool_calls": m.get("tool_calls"),
            "images": len(m.get("images") or []),
        }
        slim.append(item)
    raw = json.dumps(
        {"model": model, "system": system_prompt, "messages": slim},
        ensure_ascii=False, sort_keys=True, default=str,
    )
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:32]


def trace_event(event: str, **fields: Any) -> None:
    """追加写入 data/logs/harness.jsonl；追踪失败不影响主流程。"""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        rec = {"ts": round(time.time(), 3), "event": event, **fields}
        line = json.dumps(rec, ensure_ascii=False, default=str)
        if len(line) > 200_000:
            line = line[:200_000] + "…(trace truncated)"
        with _TRACE_LOCK:
            with (LOG_DIR / "harness.jsonl").open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        pass


_TRANSIENT_RE = re.compile(
    r"(HTTP (408|409|425|429|500|502|503|504)\b|请求过多|限流|服务器内部错误|网关错误|"
    r"服务暂不可用|超时|连接中断|无法连接模型服务|网络错误|Connection reset|timed out)",
    re.IGNORECASE,
)


def is_transient_error(message: str) -> bool:
    return bool(_TRANSIENT_RE.search(message or ""))


def retry_delay(attempt: int) -> float:
    """指数退避 + 抖动，单位秒；attempt 从 1 开始。"""
    base = min(8.0, 0.8 * (2 ** max(0, attempt - 1)))
    return base + random.uniform(0, 0.35)


def normalize_usage(usage: dict | None) -> dict[str, int]:
    """把国内各家 OpenAI 兼容接口的 usage 字段归一化为分项统计。"""
    u = usage if isinstance(usage, dict) else {}
    prompt = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
    completion = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
    total = int(u.get("total_tokens") or (prompt + completion))
    pdetails = u.get("prompt_tokens_details") if isinstance(u.get("prompt_tokens_details"), dict) else {}
    cdetails = u.get("completion_tokens_details") if isinstance(u.get("completion_tokens_details"), dict) else {}
    cache_read = int(
        u.get("prompt_cache_hit_tokens")
        or u.get("cache_read_input_tokens")
        or u.get("cached_tokens")
        or pdetails.get("cached_tokens")
        or 0
    )
    cache_write = int(u.get("prompt_cache_miss_tokens") or u.get("cache_creation_input_tokens") or 0)
    reasoning = int(u.get("reasoning_tokens") or cdetails.get("reasoning_tokens") or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "cache_read_tokens": cache_read,
        "cache_write_or_miss_tokens": cache_write,
        "reasoning_tokens": reasoning,
    }


def add_usage(totals: dict[str, int], usage: dict | None) -> dict[str, int]:
    norm = normalize_usage(usage)
    for k, v in norm.items():
        totals[k] = int(totals.get(k) or 0) + int(v or 0)
    return totals
