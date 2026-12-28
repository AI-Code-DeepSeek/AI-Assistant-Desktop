"""LLM 适配层：OpenAI 兼容协议 + Anthropic 原生协议（流式 + 工具调用）。

AI Assistant 不内置任何模型；这里只负责把统一的内部消息格式翻译成各家 API。
"""
from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable, Iterator

from . import netutil
from .errors import CancelledError, ProviderError

# --------------------------------------------------------------------------- #
# URL / 错误处理辅助
# --------------------------------------------------------------------------- #
def openai_base(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    if b.endswith("/chat/completions"):
        b = b[: -len("/chat/completions")].rstrip("/")
    try:
        path = urllib.parse.urlparse(b).path
    except Exception:
        path = ""
    if path in ("", "/"):
        b += "/v1"
    return b


def anthropic_root(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/") or "https://api.anthropic.com"
    for suffix in ("/v1/messages", "/messages"):
        if b.endswith(suffix):
            b = b[: -len(suffix)].rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3].rstrip("/")
    return b


def _extract_error(body: bytes, status: int) -> str:
    text = body.decode("utf-8", "replace") if body else ""
    msg = ""
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            err = obj.get("error")
            if isinstance(err, dict):
                msg = str(err.get("message") or err.get("msg") or err)
            elif isinstance(err, str):
                msg = err
            if not msg:
                msg = str(obj.get("message") or obj.get("detail") or obj.get("msg") or "")
    except Exception:
        msg = text[:400]
    msg = (msg or text[:400]).strip()
    hint = {
        400: "请求被拒绝（参数/模型名可能不正确）",
        401: "API Key 无效或已过期",
        402: "账户余额不足",
        403: "无权访问（Key 权限、地区限制或内容被拦截）",
        404: "接口地址不存在，请检查 Base URL 与模型名（OpenAI 兼容地址通常以 /v1 结尾）",
        408: "请求超时",
        413: "请求体过大",
        429: "请求过多或免费额度已用尽（429 限流）",
        500: "提供商服务器内部错误",
        502: "提供商网关错误",
        503: "提供商服务暂不可用",
        504: "提供商网关超时",
    }.get(status, "")
    prefix = f"HTTP {status}" + (f" · {hint}" if hint else "")
    return f"{prefix}：{msg}" if msg else prefix


def _open(req: urllib.request.Request, settings: dict, timeout: float):
    opener = netutil.build_opener(req.full_url, settings)
    try:
        return opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        raise ProviderError(_extract_error(body, e.code)) from None
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, ssl.SSLError):
            raise ProviderError(f"TLS 证书校验失败：{reason}。可在设置里开启「跳过 TLS 证书校验」（不推荐）") from None
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise ProviderError("连接模型服务超时，请检查网络或代理设置") from None
        raise ProviderError(f"无法连接模型服务：{reason}。请检查 Base URL、网络或系统代理设置") from None
    except (socket.timeout, TimeoutError):
        raise ProviderError("连接模型服务超时，请检查网络或代理设置") from None
    except OSError as e:
        raise ProviderError(f"网络错误：{e}") from None


def _json_request(method: str, url: str, headers: dict, settings: dict, timeout: float = 25, body: dict | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    h = {"User-Agent": netutil.DEFAULT_UA, "Accept": "application/json", **headers}
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    resp = _open(req, settings, timeout)
    try:
        raw = resp.read()
    finally:
        resp.close()
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise ProviderError(f"接口返回的不是合法 JSON：{raw[:200]!r}") from None


# --------------------------------------------------------------------------- #
# 模型列表 / 连接测试
# --------------------------------------------------------------------------- #
def list_models(provider: dict, api_key: str, settings: dict) -> list[str]:
    ptype = provider.get("type", "openai")
    base = provider.get("base_url", "")
    if ptype == "anthropic":
        url = anthropic_root(base) + "/v1/models?limit=100"
        headers = {"anthropic-version": "2023-06-01"}
        if api_key:
            headers["x-api-key"] = api_key
    else:
        url = openai_base(base) + "/models"
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
    data = _json_request("GET", url, headers, settings, timeout=25)
    items: list = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for k in ("data", "models", "result"):
            if isinstance(data.get(k), list):
                items = data[k]
                break
    ids: list[str] = []
    for it in items:
        if isinstance(it, str):
            mid = it
        elif isinstance(it, dict):
            mid = it.get("id") or it.get("name") or it.get("model") or ""
        else:
            mid = ""
        mid = str(mid).strip()
        if mid and mid not in ids:
            ids.append(mid)
    return ids[:500]


# --------------------------------------------------------------------------- #
# 账号余额查询（当前支持 DeepSeek 官方 API：GET /user/balance）
# --------------------------------------------------------------------------- #
def is_deepseek_provider(provider: dict) -> bool:
    name = str(provider.get("name") or "").lower()
    base = str(provider.get("base_url") or "")
    try:
        host = (urllib.parse.urlparse(base).hostname or "").lower()
    except Exception:
        host = ""
    return "deepseek" in name or host == "deepseek.com" or host.endswith(".deepseek.com")


def deepseek_balance_url(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    if not b:
        return "https://api.deepseek.com/user/balance"
    if b.endswith("/user/balance"):
        return b
    parsed = urllib.parse.urlparse(b)
    host = (parsed.hostname or "").lower()
    if host == "deepseek.com" or host.endswith(".deepseek.com"):
        # 官方余额接口固定在根路径，不带 /v1
        return f"{parsed.scheme or 'https'}://{parsed.netloc}/user/balance"
    for suffix in ("/chat/completions",):
        if b.endswith(suffix):
            b = b[: -len(suffix)].rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3].rstrip("/")
    return b + "/user/balance"


def get_balance(provider: dict, api_key: str, settings: dict) -> dict:
    """查询当前提供商的 API Key 余额。不支持的提供商返回 supported=False。"""
    if not is_deepseek_provider(provider):
        return {
            "supported": False,
            "message": "当前提供商未提供统一的余额查询接口；目前支持 DeepSeek 官方 API 的余额查询。",
        }
    if not api_key:
        raise ProviderError("该提供商还没有保存 API Key，请先在「提供商」中填写。")
    url = deepseek_balance_url(str(provider.get("base_url") or ""))
    headers = {"Authorization": f"Bearer {api_key}"}
    data = _json_request("GET", url, headers, settings, timeout=20)
    if not isinstance(data, dict):
        raise ProviderError("余额接口返回格式异常")
    infos = data.get("balance_infos")
    balances: list[dict] = []
    if isinstance(infos, list):
        for item in infos:
            if not isinstance(item, dict):
                continue
            def _s(key: str) -> str:
                v = item.get(key)
                return "—" if v is None or str(v).strip() == "" else str(v).strip()
            balances.append({
                "currency": str(item.get("currency") or "—").strip().upper() or "—",
                "total": _s("total_balance"),
                "granted": _s("granted_balance"),
                "topped_up": _s("topped_up_balance"),
            })
    return {
        "supported": True,
        "is_available": bool(data.get("is_available")),
        "balances": balances,
    }


# --------------------------------------------------------------------------- #
# 消息格式转换
# --------------------------------------------------------------------------- #
def _split_data_url(url: str) -> tuple[str, str]:
    """'data:image/jpeg;base64,xxxx' -> ('image/jpeg', 'xxxx')"""
    if url.startswith("data:") and ";base64," in url:
        head, b64 = url.split(";base64,", 1)
        return head[5:] or "image/jpeg", b64
    return "image/jpeg", url


def to_openai_messages(system_prompt: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system_prompt}]
    i, n = 0, len(messages)
    while i < n:
        m = messages[i]
        role = m.get("role")
        if role == "user":
            imgs = m.get("images") or []
            text = m.get("content") or ""
            if imgs:
                parts: list[dict] = [{"type": "text", "text": text or "（见图片）"}]
                for img in imgs:
                    parts.append({"type": "image_url", "image_url": {"url": img}})
                out.append({"role": "user", "content": parts})
            else:
                out.append({"role": "user", "content": text})
            i += 1
        elif role == "assistant":
            msg: dict[str, Any] = {"role": "assistant", "content": m.get("content") or None}
            tcs = m.get("tool_calls") or []
            if tcs:
                msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc.get("args") or {}, ensure_ascii=False),
                        },
                    }
                    for tc in tcs
                ]
            out.append(msg)
            i += 1
        elif role == "tool":
            pending_images: list[str] = []
            while i < n and messages[i].get("role") == "tool":
                tm = messages[i]
                out.append({
                    "role": "tool",
                    "tool_call_id": tm["tool_call_id"],
                    "content": tm.get("content") or "(无输出)",
                })
                pending_images.extend(tm.get("images") or [])
                i += 1
            if pending_images:
                parts = [{"type": "text", "text": "（以上工具返回的屏幕截图。坐标请直接使用图片像素，先看图再行动。）"}]
                for img in pending_images:
                    parts.append({"type": "image_url", "image_url": {"url": img}})
                out.append({"role": "user", "content": parts})
        else:
            i += 1
    return out


def to_anthropic_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []

    def push(role: str, blocks: list[dict]) -> None:
        if not blocks:
            return
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": list(blocks)})

    for m in messages:
        role = m.get("role")
        if role == "user":
            blocks: list[dict] = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for img in m.get("images") or []:
                mt, b64 = _split_data_url(img)
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}})
            if not blocks:
                blocks = [{"type": "text", "text": "（空）"}]
            push("user", blocks)
        elif role == "assistant":
            blocks = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for tc in m.get("tool_calls") or []:
                blocks.append({
                    "type": "tool_use",
                    "id": tc["id"],
                    "name": tc["name"],
                    "input": tc.get("args") if isinstance(tc.get("args"), dict) else {},
                })
            if blocks:
                push("assistant", blocks)
        elif role == "tool":
            content: list[dict] = [{"type": "text", "text": m.get("content") or "(无输出)"}]
            for img in m.get("images") or []:
                mt, b64 = _split_data_url(img)
                content.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}})
            push("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": content}])
    return out


# --------------------------------------------------------------------------- #
# SSE 读取
# --------------------------------------------------------------------------- #
def _iter_sse(resp, cancel_event) -> Iterator[str]:
    data_lines: list[str] = []
    try:
        for raw in resp:
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError()
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line == "":
                if data_lines:
                    yield "\n".join(data_lines)
                    data_lines = []
                continue
            if line.startswith(":"):
                continue
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
            # event: / id: / retry: 行忽略，JSON 内部自带类型
        if data_lines:
            yield "\n".join(data_lines)
    except (ConnectionResetError, socket.timeout, TimeoutError):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError()
        raise ProviderError("流式连接中断")
    finally:
        try:
            resp.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# 流式对话
# --------------------------------------------------------------------------- #
def chat_stream(
    provider: dict,
    model: str,
    system_prompt: str,
    messages: list[dict],
    tool_schemas: list[dict],
    settings: dict,
    api_key: str,
    on_delta: Callable[[str], None] | None = None,
    on_thinking: Callable[[str], None] | None = None,
    cancel_event=None,
) -> dict[str, Any]:
    if provider.get("type") == "anthropic":
        return _chat_anthropic(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event)
    return _chat_openai(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event)


def _empty_result() -> dict[str, Any]:
    return {"content": "", "reasoning": "", "tool_calls": [], "finish_reason": "stop", "usage": {}}


def _chat_openai(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event):
    url = openai_base(provider.get("base_url", "")) + "/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "messages": to_openai_messages(system_prompt, messages),
        "stream": True,
    }
    if tool_schemas:
        body["tools"] = [
            {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
            for t in tool_schemas
        ]
        body["tool_choice"] = "auto"
    temp = settings.get("temperature")
    if temp is not None:
        body["temperature"] = temp
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream", "User-Agent": netutil.DEFAULT_UA}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    resp = _open(req, settings, timeout=300)

    res = _empty_result()
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tool_acc: dict[int, dict] = {}
    finish_reason = ""
    usage: dict = {}

    for data in _iter_sse(resp, cancel_event):
        s = data.strip()
        if not s:
            continue
        if s == "[DONE]":
            break
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if isinstance(obj, dict) and obj.get("error"):
            err = obj["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise ProviderError(f"模型服务返回错误：{msg}")
        if isinstance(obj, dict) and isinstance(obj.get("usage"), dict):
            usage = obj["usage"]
        choices = obj.get("choices") if isinstance(obj, dict) else None
        if not choices:
            continue
        ch = choices[0] or {}
        if ch.get("finish_reason"):
            finish_reason = str(ch["finish_reason"])
        delta = ch.get("delta") or ch.get("message") or {}
        if not isinstance(delta, dict):
            continue
        r = delta.get("reasoning_content")
        if not r:
            r = delta.get("reasoning")
        if isinstance(r, str) and r:
            reasoning_parts.append(r)
            if on_thinking:
                on_thinking(r)
        c = delta.get("content")
        if isinstance(c, str) and c:
            content_parts.append(c)
            if on_delta:
                on_delta(c)
        elif isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") in ("text", "output_text"):
                    t = part.get("text") or ""
                    if t:
                        content_parts.append(t)
                        if on_delta:
                            on_delta(t)
        tcs = delta.get("tool_calls")
        if isinstance(tcs, list):
            for item in tcs:
                if not isinstance(item, dict):
                    continue
                idx = int(item.get("index", 0) or 0)
                acc = tool_acc.setdefault(idx, {"id": "", "name": "", "args": ""})
                if item.get("id"):
                    acc["id"] = str(item["id"])
                fn = item.get("function") or {}
                if isinstance(fn, dict):
                    if fn.get("name"):
                        acc["name"] += str(fn["name"])
                    if fn.get("arguments"):
                        acc["args"] += str(fn["arguments"])

    res["content"] = "".join(content_parts)
    res["reasoning"] = "".join(reasoning_parts)
    res["usage"] = usage or {}
    tcs_out = []
    for idx in sorted(tool_acc):
        acc = tool_acc[idx]
        raw = acc["args"] or "{}"
        try:
            args = json.loads(raw)
            if not isinstance(args, dict):
                raise ValueError("arguments 不是 JSON 对象")
            parse_error = False
        except Exception:
            args = {}
            parse_error = True
        tcs_out.append({
            "id": acc["id"] or ("call_" + uuid.uuid4().hex[:12]),
            "name": acc["name"] or "unknown_tool",
            "args": args,
            "raw_arguments": raw if parse_error else "",
            "parse_error": parse_error,
        })
    res["tool_calls"] = tcs_out
    if tcs_out:
        res["finish_reason"] = "tool_calls"
    elif finish_reason == "length":
        res["finish_reason"] = "length"
    elif finish_reason == "content_filter":
        res["finish_reason"] = "content_filter"
    else:
        res["finish_reason"] = "stop"
    return res


def _chat_anthropic(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event):
    url = anthropic_root(provider.get("base_url", "")) + "/v1/messages"
    try:
        max_tokens = int(settings.get("anthropic_max_tokens") or 8192)
    except Exception:
        max_tokens = 8192
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": to_anthropic_messages(messages),
        "stream": True,
    }
    if tool_schemas:
        body["tools"] = [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in tool_schemas
        ]
    temp = settings.get("temperature")
    if temp is not None:
        body["temperature"] = temp
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "anthropic-version": "2023-06-01",
        "User-Agent": netutil.DEFAULT_UA,
    }
    if api_key:
        headers["x-api-key"] = api_key
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    resp = _open(req, settings, timeout=300)

    blocks: dict[int, dict] = {}
    res = _empty_result()
    stop_reason = ""
    usage: dict = {}

    for data in _iter_sse(resp, cancel_event):
        s = data.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        typ = obj.get("type")
        if typ == "error":
            err = obj.get("error") or {}
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise ProviderError(f"模型服务返回错误：{msg}")
        if typ == "message_start":
            u = (obj.get("message") or {}).get("usage")
            if isinstance(u, dict):
                usage.update(u)
        elif typ == "content_block_start":
            idx = int(obj.get("index", 0) or 0)
            cb = obj.get("content_block") or {}
            btype = cb.get("type")
            if btype == "tool_use":
                blocks[idx] = {"type": "tool_use", "id": cb.get("id") or ("toolu_" + uuid.uuid4().hex[:12]), "name": cb.get("name") or "", "json": ""}
            elif btype == "thinking":
                blocks[idx] = {"type": "thinking", "text": cb.get("thinking") or ""}
            else:
                blocks[idx] = {"type": "text", "text": cb.get("text") or ""}
                if cb.get("text") and on_delta:
                    on_delta(cb["text"])
        elif typ == "content_block_delta":
            idx = int(obj.get("index", 0) or 0)
            b = blocks.setdefault(idx, {"type": "text", "text": ""})
            d = obj.get("delta") or {}
            dt = d.get("type")
            if dt == "text_delta":
                t = d.get("text") or ""
                if t:
                    b["text"] = b.get("text", "") + t
                    if on_delta:
                        on_delta(t)
            elif dt == "thinking_delta":
                t = d.get("thinking") or ""
                if t:
                    b["text"] = b.get("text", "") + t
                    if on_thinking:
                        on_thinking(t)
            elif dt == "input_json_delta":
                b["json"] = b.get("json", "") + (d.get("partial_json") or "")
        elif typ == "message_delta":
            d = obj.get("delta") or {}
            if d.get("stop_reason"):
                stop_reason = str(d["stop_reason"])
            u = obj.get("usage")
            if isinstance(u, dict):
                usage.update(u)

    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tcs_out: list[dict] = []
    for idx in sorted(blocks):
        b = blocks[idx]
        if b["type"] == "text":
            content_parts.append(b.get("text", ""))
        elif b["type"] == "thinking":
            reasoning_parts.append(b.get("text", ""))
        elif b["type"] == "tool_use":
            raw = b.get("json") or "{}"
            try:
                args = json.loads(raw)
                if not isinstance(args, dict):
                    raise ValueError("input 不是 JSON 对象")
                parse_error = False
            except Exception:
                args = {}
                parse_error = True
            tcs_out.append({
                "id": b["id"],
                "name": b["name"] or "unknown_tool",
                "args": args,
                "raw_arguments": raw if parse_error else "",
                "parse_error": parse_error,
            })
    res["content"] = "".join(content_parts)
    res["reasoning"] = "".join(reasoning_parts)
    res["tool_calls"] = tcs_out
    res["usage"] = usage
    if tcs_out:
        res["finish_reason"] = "tool_calls"
    elif stop_reason == "max_tokens":
        res["finish_reason"] = "length"
    else:
        res["finish_reason"] = "stop"
    return res