"""LLM 适配层：OpenAI 兼容协议（流式 + 工具调用），面向国内主流模型。

AI Assistant 不内置任何模型，也**不接入任何 Claude / Anthropic API**；
这里只负责把统一的内部消息格式翻译成 OpenAI 兼容接口，并尽量保留模型原生字段
（reasoning_content、原始工具参数、usage 分项、finish_reason）以降低性能折扣。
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


def _host_of(url: str) -> str:
    try:
        return (urllib.parse.urlparse(url or "").hostname or "").lower()
    except Exception:
        return ""


def ensure_supported_provider(provider: dict, model: str = "") -> None:
    """硬性拒绝任何 Claude / Anthropic 接口，无论它通过哪种配置写入。"""
    ptype = str((provider or {}).get("type") or "openai").strip().lower()
    base = str((provider or {}).get("base_url") or "")
    host = _host_of(base)
    if ptype != "openai":
        raise ProviderError("AI Assistant 仅支持 OpenAI 兼容接口，且已禁用任何 Claude / Anthropic API。请把提供商类型改为「OpenAI 兼容」并填写国内模型的接口地址。")
    if host == "anthropic.com" or host.endswith(".anthropic.com") or host == "claude.ai" or host.endswith(".claude.ai"):
        raise ProviderError("已禁用 Claude / Anthropic API：请改用 DeepSeek、通义千问、Kimi、智谱 GLM、豆包、腾讯混元、百度文心、MiniMax、阶跃星辰、硅基流动等国内模型的 OpenAI 兼容接口。")
    if model and "claude" in str(model).lower():
        raise ProviderError("AI Assistant 不接入任何 Claude 模型。请选择国内主流模型（如 DeepSeek、Qwen、Kimi、GLM、豆包等）。")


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
    ensure_supported_provider(provider)
    base = provider.get("base_url", "")
    url = openai_base(base) + "/models"
    headers: dict[str, str] = {}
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
        if mid and "claude" not in mid.lower() and mid not in ids:
            ids.append(mid)
    return ids[:500]


# --------------------------------------------------------------------------- #
# 账号余额查询（当前支持 DeepSeek 官方 API：GET /user/balance）
# --------------------------------------------------------------------------- #
def is_deepseek_provider(provider: dict) -> bool:
    name = str(provider.get("name") or "").lower()
    base = str(provider.get("base_url") or "")
    host = _host_of(base)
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
# 消息格式转换（只做 OpenAI 兼容协议）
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
            tcs = m.get("tool_calls") or []
            msg: dict[str, Any] = {"role": "assistant", "content": m.get("content") or (None if tcs else "")}
            # 推理内容必须原样回传（DeepSeek / Qwen / Kimi / GLM 等思考模型的工具循环依赖它）。
            reasoning = m.get("reasoning") or ""
            if reasoning:
                msg["reasoning_content"] = reasoning
            if tcs:
                calls = []
                for tc in tcs:
                    raw = tc.get("raw_arguments")
                    if isinstance(raw, str) and raw and not tc.get("parse_error"):
                        arguments = raw
                    else:
                        arguments = json.dumps(tc.get("args") or {}, ensure_ascii=False)
                    calls.append({
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": arguments},
                    })
                msg["tool_calls"] = calls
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
    ensure_supported_provider(provider, model)
    return _chat_openai(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event)


def _empty_result() -> dict[str, Any]:
    return {
        "content": "", "reasoning": "", "tool_calls": [],
        "finish_reason": "stop", "raw_finish_reason": "", "usage": {}, "request_id": "",
    }


def _append_tool_chunk(acc: dict, item: dict) -> None:
    fn = item.get("function") or {}
    if isinstance(fn, dict):
        nm = str(fn.get("name") or "")
        if nm:
            if not acc["name"]:
                acc["name"] = nm
            elif not acc["name"].endswith(nm):
                acc["name"] += nm
        arg = fn.get("arguments")
        if isinstance(arg, str) and arg:
            acc["args"] += arg
        elif isinstance(arg, dict) and arg:
            # 极少数网关直接给对象而不是 JSON 字符串
            acc["args"] += json.dumps(arg, ensure_ascii=False)


def _finish_tool_calls(tool_acc: dict[int, dict]) -> list[dict]:
    tcs_out: list[dict] = []
    for idx in sorted(tool_acc):
        acc = tool_acc[idx]
        raw = acc["args"] if acc["args"] else "{}"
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
            "raw_arguments": raw,
            "parse_error": parse_error,
        })
    return tcs_out


def _chat_openai(provider, model, system_prompt, messages, tool_schemas, settings, api_key, on_delta, on_thinking, cancel_event):
    url = openai_base(provider.get("base_url", "")) + "/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "messages": to_openai_messages(system_prompt, messages),
        "stream": True,
    }
    # 不发送 temperature / top_p / max_tokens 等非默认采样参数：默认参数由厂商针对模型调优。
    if tool_schemas:
        body["tools"] = [
            {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
            for t in tool_schemas
        ]
        body["tool_choice"] = "auto"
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
    try:
        hdrs = getattr(resp, "headers", None)
        if hdrs is not None:
            res["request_id"] = str(hdrs.get("x-request-id") or hdrs.get("request-id") or "")
        ctype = str((hdrs.get("Content-Type") if hdrs is not None else "") or "").lower()
        if "application/json" in ctype and "event-stream" not in ctype:
            # 少数网关忽略 stream=True，直接返回普通 JSON。
            raw_body = resp.read()
            obj = json.loads(raw_body.decode("utf-8", "replace")) if raw_body else {}
            if isinstance(obj, dict) and obj.get("error"):
                err = obj["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise ProviderError(f"模型服务返回错误：{msg}")
            if isinstance(obj, dict) and isinstance(obj.get("usage"), dict):
                usage = obj["usage"]
            choices = obj.get("choices") if isinstance(obj, dict) else None
            if choices:
                ch = choices[0] or {}
                if ch.get("finish_reason"):
                    finish_reason = str(ch["finish_reason"])
                msg = ch.get("message") or {}
                if isinstance(msg, dict):
                    r = msg.get("reasoning_content") or msg.get("reasoning")
                    if isinstance(r, str) and r:
                        reasoning_parts.append(r)
                        if on_thinking:
                            on_thinking(r)
                    c = msg.get("content")
                    if isinstance(c, str) and c:
                        content_parts.append(c)
                        if on_delta:
                            on_delta(c)
                    for tk_idx, item in enumerate(msg.get("tool_calls") or []):
                        if not isinstance(item, dict):
                            continue
                        idx = int(item.get("index", tk_idx) or tk_idx)
                        acc = tool_acc.setdefault(idx, {"id": "", "name": "", "args": ""})
                        if item.get("id"):
                            acc["id"] = str(item["id"])
                        _append_tool_chunk(acc, item)
            resp.close()
        else:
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
                    usage.update(obj["usage"])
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
                if not r:
                    r = delta.get("thinking")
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
                        idx_raw = item.get("index")
                        if idx_raw is not None:
                            idx = int(idx_raw or 0)
                        else:
                            item_id = str(item.get("id") or "")
                            existing = next((k for k, v in tool_acc.items() if item_id and v["id"] == item_id), None)
                            if existing is not None:
                                idx = existing
                            elif item_id or not tool_acc:
                                idx = len(tool_acc)
                            else:
                                idx = max(tool_acc)
                        acc = tool_acc.setdefault(idx, {"id": "", "name": "", "args": ""})
                        if item.get("id"):
                            acc["id"] = str(item["id"])
                        _append_tool_chunk(acc, item)
                # 旧式 function_call 兼容
                fc = delta.get("function_call")
                if isinstance(fc, dict):
                    acc = tool_acc.setdefault(0, {"id": "call_" + uuid.uuid4().hex[:12], "name": "", "args": ""})
                    _append_tool_chunk(acc, {"function": fc})
    except CancelledError:
        raise
    except ProviderError:
        raise
    except (ConnectionResetError, socket.timeout, TimeoutError):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError()
        raise ProviderError("流式连接中断")
    finally:
        try:
            resp.close()
        except Exception:
            pass

    res["content"] = "".join(content_parts)
    res["reasoning"] = "".join(reasoning_parts)
    res["usage"] = usage or {}
    tcs_out = _finish_tool_calls(tool_acc)
    res["tool_calls"] = tcs_out
    res["raw_finish_reason"] = finish_reason
    fr = finish_reason.lower()
    if tcs_out:
        res["finish_reason"] = "tool_calls"
    elif fr in ("length", "max_tokens", "max_output_tokens"):
        res["finish_reason"] = "length"
    elif fr in ("content_filter", "safety", "sensitive", "refusal", "blocked"):
        res["finish_reason"] = "content_filter"
    else:
        res["finish_reason"] = "stop"
    return res
