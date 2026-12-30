"""Mock 模型服务：在本地模拟 OpenAI 兼容协议与 Anthropic 原生协议的流式 + 工具调用。

仅用于自测，不需要任何 API Key：
  py -3.14 tests/mock_llm.py            # 独立运行在 127.0.0.1:9876
  from mock_llm import start_mock_server  # 在测试中启动（端口 0 自动分配）
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse


class MockState:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.lock = threading.Lock()


def _extract_text(msg: dict) -> str:
    c = msg.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts = []
        for b in c:
            if isinstance(b, dict) and b.get("type") == "text":
                parts.append(str(b.get("text", "")))
        return "\n".join(parts)
    return ""


def _all_user_text(messages: list[dict]) -> str:
    return "\n".join(_extract_text(m) for m in messages if m.get("role") == "user")


def _has_tool_result_anthropic(messages: list[dict]) -> bool:
    for m in messages:
        c = m.get("content")
        if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return True
    return False


class MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    state: MockState = MockState()

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    # ------------------------------------------------------------------ #
    def _json(self, status: int, obj: Any) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def _start_sse(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _write(self, text: str) -> bool:
        try:
            self.wfile.write(text.encode("utf-8"))
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            return False

    # ------------------------------------------------------------------ #
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/v1/models"):
            if self.headers.get("anthropic-version"):
                self._json(200, {"data": [{"id": "claude-mock", "display_name": "Claude Mock"}]})
            else:
                self._json(200, {"object": "list", "data": [{"id": "mock-gpt"}, {"id": "mock-gpt-2"}]})
            return
        if path == "/user/balance":
            with self.state.lock:
                self.state.requests.append({
                    "path": path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "ts": time.time(),
                })
            self._json(200, {
                "is_available": True,
                "balance_infos": [{
                    "currency": "CNY",
                    "total_balance": "110.00",
                    "granted_balance": "10.00",
                    "topped_up_balance": "100.00",
                }],
            })
            return
        self._json(404, {"error": {"message": "not found"}})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:
            self._json(400, {"error": {"message": "bad json"}})
            return
        with self.state.lock:
            self.state.requests.append({
                "path": path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
                "ts": time.time(),
            })
        try:
            if path.endswith("/chat/completions"):
                self._openai(body)
            elif path.endswith("/messages"):
                self._anthropic(body)
            else:
                self._json(404, {"error": {"message": "unknown endpoint " + path}})
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            pass

    # ------------------------------------------------------------------ #
    # OpenAI 兼容协议
    # ------------------------------------------------------------------ #
    def _oa(self, obj: dict) -> bool:
        return self._write("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n")

    def _openai(self, body: dict) -> None:
        messages = body.get("messages") or []
        last = messages[-1] if messages else {}
        last_role = last.get("role")
        user_text = _all_user_text(messages)

        if "TRIGGER_401" in user_text and last_role == "user":
            self._json(401, {"error": {"message": "Incorrect API key provided (mock)", "type": "invalid_request_error"}})
            return

        self._start_sse()
        model = body.get("model", "mock-gpt")
        base_chunk = {"id": "chatcmpl-mock", "object": "chat.completion.chunk", "created": int(time.time()), "model": model}

        # 工具结果之后：OpenAI 纯文本工具结果是 role=tool；
        # 若工具返回了图片，Nova 会追加一条带图片的 user 消息，这里也要识别为“工具已返回”。
        image_followup = last_role == "user" and isinstance(last.get("content"), list)
        if last_role == "tool" or image_followup:
            if "SELFCHECK" in user_text:
                # 模拟失控的反复自检：收到工具结果后继续调用 list_windows，永不给出最终回答
                n = sum(1 for m in messages if m.get("role") == "tool") + 1
                cid = f"call_selfcheck_{n:03d}"
                args_json = json.dumps({"action": "list_windows"}, ensure_ascii=False)
                self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
                self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": cid, "type": "function", "function": {"name": "computer", "arguments": args_json}}]}, "finish_reason": None}]})
                self._oa({**base_chunk, "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
                self._write("data: [DONE]\n\n")
                return
            if "DUPGUARD" in user_text:
                n_tool = sum(1 for m in messages if m.get("role") == "tool")
                if n_tool < 3:
                    cid = f"call_dup_{n_tool:03d}"
                    args_json = json.dumps({"command": "Write-Output 'MOCK_OK'"}, ensure_ascii=False)
                    self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
                    self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": cid, "type": "function", "function": {"name": "shell", "arguments": args_json}}]}, "finish_reason": None}]})
                    self._oa({**base_chunk, "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60}, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
                    self._write("data: [DONE]\n\n")
                    return
                answer = "重复调用保护已生效（DUP_DONE）。"
            elif "PERM" in user_text:
                answer = "收到，shell 权限被关闭，我无法执行命令（PERM_DENIED_ACK）。"
            elif "APPROVAL" in user_text:
                answer = "审批已通过，命令执行完成（APPROVAL_DONE）。"
            elif "PLUGIN" in user_text:
                tool_content = _extract_text(last) if last_role == "tool" else ""
                answer = "插件工具结果：" + tool_content[-700:]
            elif "BADARGS" in user_text:
                tool_content = _extract_text(last) if last_role == "tool" else ""
                answer = "参数校验反馈已收到（BADARGS_ACK）：" + tool_content[-400:]
            elif "SHOT" in user_text:
                answer = "这是你的屏幕截图：可以看到当前桌面上的窗口，任务完成（SHOT_DONE）。"
            else:
                answer = "命令输出里看到了 MOCK_OK，任务完成。"
            self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
            for i in range(0, len(answer), 4):
                self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"content": answer[i:i + 4]}, "finish_reason": None}]})
                time.sleep(0.01)
            self._oa({**base_chunk, "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            self._write("data: [DONE]\n\n")
            return

        if "SLOW" in user_text:
            self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
            for i in range(40):
                if not self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"content": f"慢{i} "}, "finish_reason": None}]}):
                    return
                time.sleep(0.2)
            self._oa({**base_chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            self._write("data: [DONE]\n\n")
            return

        # 第一轮：先给一段思考 + 一段正文，再调用 shell / computer 工具
        if "APPROVAL" in user_text:
            command = "Remove-Item -LiteralPath \"$env:NOVA_WORKSPACE\\no_such_file_xyz\" -ErrorAction SilentlyContinue; Write-Output APPROVED_OK"
            tool_name = "shell"
            args_json = json.dumps({"command": command}, ensure_ascii=False)
        elif "PLUGIN" in user_text:
            tool_name = "custom_echo"
            args_json = json.dumps({"text": "你好插件"}, ensure_ascii=False)
        elif "SHOT" in user_text:
            tool_name = "computer"
            args_json = json.dumps({"action": "screenshot"}, ensure_ascii=False)
        elif "SELFCHECK" in user_text:
            tool_name = "computer"
            args_json = json.dumps({"action": "list_windows"}, ensure_ascii=False)
        elif "BADARGS" in user_text:
            # 故意使用错误字段名 cmd（正确字段应为 command），验证 Harness 的 Schema 校验会返回可操作错误。
            tool_name = "shell"
            args_json = json.dumps({"cmd": "Write-Output X"}, ensure_ascii=False)
        elif "DUPGUARD" in user_text:
            tool_name = "shell"
            args_json = json.dumps({"command": "Write-Output 'MOCK_OK'"}, ensure_ascii=False)
        else:
            command = "Write-Output 'MOCK_OK'"
            tool_name = "shell"
            args_json = json.dumps({"command": command}, ensure_ascii=False)
        call_id = "call_mock_001"

        self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
        self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"reasoning_content": "我需要先运行一条 PowerShell 命令验证。"}, "finish_reason": None}]})
        self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"content": "好的，我先调用工具看看。"}, "finish_reason": None}]})
        half = len(args_json) // 2
        self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": call_id, "type": "function", "function": {"name": tool_name, "arguments": args_json[:half]}}]}, "finish_reason": None}]})
        self._oa({**base_chunk, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": args_json[half:]}}]}, "finish_reason": None}]})
        self._oa({**base_chunk, "usage": {"prompt_tokens": 200, "completion_tokens": 30, "total_tokens": 230}, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
        self._write("data: [DONE]\n\n")

    # ------------------------------------------------------------------ #
    # Anthropic 原生协议
    # ------------------------------------------------------------------ #
    def _an(self, typ: str, obj: dict) -> bool:
        payload = {"type": typ, **obj}
        return self._write(f"event: {typ}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n")

    def _anthropic(self, body: dict) -> None:
        messages = body.get("messages") or []
        user_text = _all_user_text(messages)
        second = _has_tool_result_anthropic(messages)

        if "TRIGGER_401" in user_text and not second:
            self._json(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key (mock)"}})
            return

        self._start_sse()
        model = body.get("model", "claude-mock")
        self._an("message_start", {"message": {"id": "msg_mock", "type": "message", "role": "assistant", "model": model, "content": [], "usage": {"input_tokens": 50, "output_tokens": 1}}})
        if second:
            text = "Anthropic 完成：工具输出正常。"
            self._an("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}})
            for i in range(0, len(text), 3):
                self._an("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": text[i:i + 3]}})
                time.sleep(0.01)
            self._an("content_block_stop", {"index": 0})
            self._an("message_delta", {"delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 20}})
            self._an("message_stop", {})
            return

        if "SLOW" in user_text:
            self._an("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}})
            for i in range(40):
                if not self._an("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": f"慢{i} "}}):
                    return
                time.sleep(0.2)
            self._an("content_block_stop", {"index": 0})
            self._an("message_delta", {"delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 20}})
            self._an("message_stop", {})
            return

        command = "Write-Output 'ANTHROPIC_OK'"
        args_json = json.dumps({"command": command}, ensure_ascii=False)
        self._an("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}})
        self._an("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": "我先用终端验证一下。"}})
        self._an("content_block_stop", {"index": 0})
        self._an("content_block_start", {"index": 1, "content_block": {"type": "tool_use", "id": "toolu_mock_001", "name": "shell", "input": {}}})
        half = len(args_json) // 2
        self._an("content_block_delta", {"index": 1, "delta": {"type": "input_json_delta", "partial_json": args_json[:half]}})
        self._an("content_block_delta", {"index": 1, "delta": {"type": "input_json_delta", "partial_json": args_json[half:]}})
        self._an("content_block_stop", {"index": 1})
        self._an("message_delta", {"delta": {"stop_reason": "tool_use", "stop_sequence": None}, "usage": {"output_tokens": 30}})
        self._an("message_stop", {})


def start_mock_server(port: int = 0) -> tuple[ThreadingHTTPServer, int, MockState]:
    state = MockState()

    class H(MockHandler):
        pass

    H.state = state
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    return srv, srv.server_address[1], state


if __name__ == "__main__":
    srv, port, _ = start_mock_server(9876)
    print(f"Mock LLM server on http://127.0.0.1:{port}/v1  (OpenAI 兼容 + Anthropic 原生)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()