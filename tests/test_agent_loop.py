"""全链路自测：真实 Nova HTTP 服务 + 真实 Agent 循环 + Mock LLM（OpenAI 兼容，禁用 Claude/Anthropic）。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

TEST_DATA = ROOT / "tests" / "_tmp_data"
if TEST_DATA.exists():
    shutil.rmtree(TEST_DATA)
os.environ["NOVA_DATA_DIR"] = str(TEST_DATA)
# 既有的 Agent/HTTP 自测只验证业务链路；认证有独立的 tests/test_auth.py 全量覆盖
os.environ["NOVA_DISABLE_AUTH"] = "1"

import mock_llm  # noqa: E402
from nova import llm  # noqa: E402
from nova.agent import AgentManager  # noqa: E402
from nova.errors import ProviderError  # noqa: E402
from nova.events import EventBus  # noqa: E402
from nova.server import Handler, NovaHTTPServer  # noqa: E402
from nova.store import Store  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print(f"[PASS] {name}")
    else:
        FAIL.append(name)
        print(f"[FAIL] {name} :: {str(detail)[:600]}")


def main() -> int:
    mock_srv, mock_port, mock_state = mock_llm.start_mock_server(0)
    mock_base = f"http://127.0.0.1:{mock_port}"

    store = Store()
    bus = EventBus()
    agent = AgentManager(store, bus)
    srv = NovaHTTPServer(("127.0.0.1", 0), Handler, store, agent, bus, 0)
    port = srv.server_address[1]
    srv.port = port
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    BASE = f"http://127.0.0.1:{port}"

    def api(method: str, path: str, body: dict | None = None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
                ctype = r.headers.get("Content-Type", "")
                if "json" in ctype:
                    return r.status, json.loads(raw)
                return r.status, raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw.decode("utf-8", "replace")

    def wait_done(cid: str, timeout: float = 25.0) -> dict:
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout:
            st, d = api("GET", f"/api/chats/{cid}")
            last = d
            if st == 200 and not d.get("running"):
                return d
            time.sleep(0.1)
        raise TimeoutError(f"chat {cid} still running; runtime={last.get('runtime') if isinstance(last, dict) else last}")

    def sse_events(cid: str, since: int = 0, timeout: float = 10.0) -> list[dict]:
        req = urllib.request.Request(f"{BASE}/api/chats/{cid}/events?since={since}")
        events = []
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("data:"):
                    obj = json.loads(line[5:].strip())
                    events.append(obj)
                    if obj.get("type") == "done":
                        break
        return events

    try:
        # ---------- 初始状态 ----------
        st, state = api("GET", "/api/state")
        check("GET /api/state", st == 200 and state["ok"] and state["providers"] == [], state)
        # GitHub-hosted Windows runner 默认以管理员账号运行；允许该 CI 环境，其余场景仍要求标准用户。
        ci_admin_ok = state["system"]["admin"] is True and os.environ.get("GITHUB_ACTIONS") == "true"
        check("state 包含工具标签与标准用户标识", len(state["tool_labels"]) >= 11 and (state["system"]["admin"] is False or ci_admin_ok), state["system"])
        check("默认设置含 Liquid Glass 触感、无背景且 Ultra 关闭", state["settings"].get("glass_touch") == 60 and state["settings"].get("background", {}).get("kind") == "none" and state["settings"].get("ultra") is False, state["settings"])

        # ---------- 提供商测试 / 添加 ----------
        st, r = api("POST", "/api/providers/test", {"type": "openai", "base_url": mock_base + "/v1", "api_key": "mock-key"})
        check("OpenAI 兼容 /models 测试", r.get("ok") and "mock-gpt" in r.get("models", []), r)

        st, r = api("POST", "/api/providers", {"name": "Mock OpenAI", "type": "openai", "base_url": mock_base + "/v1", "api_key": "mock-secret-key-1234", "models": ["mock-gpt"]})
        oa_pid = r["provider"]["id"]
        check("添加 OpenAI 兼容提供商（Key 掩码）", r["provider"]["has_key"] and r["provider"]["key_hint"].endswith("1234") and "secret" not in json.dumps(r), r)
        # 磁盘上 Key 必须是系统安全密文（Windows DPAPI / 其他平台 AES-256-GCM）
        prov_raw = (TEST_DATA / "providers.json").read_text(encoding="utf-8")
        expected_prefix = "dpapi:" if os.name == "nt" else "enc:"
        check("API Key 落盘为加密密文", "mock-secret-key-1234" not in prov_raw and expected_prefix in prov_raw)

        st, r = api("POST", "/api/providers", {"name": "Mock Claude", "type": "anthropic", "base_url": mock_base, "api_key": "ant-key-5678", "models": ["claude-mock"]})
        check("禁用 Anthropic 提供商类型", st == 400 and "Claude" in json.dumps(r, ensure_ascii=False), (st, r))
        st, r = api("POST", "/api/providers/test", {"type": "anthropic", "base_url": mock_base, "api_key": "ant-key"})
        check("禁用 Anthropic 接口测试", r.get("ok") is False and "Claude" in (r.get("error") or ""), (st, r))

        st, r = api("POST", "/api/active", {"provider_id": oa_pid, "model": "mock-gpt"})
        check("设置激活模型", r.get("active", {}).get("active_model") == "mock-gpt", r)

        # ---------- OpenAI 兼容：完整工具循环 ----------
        st, r = api("POST", "/api/chats", {})
        cid = r["chat"]["id"]
        st, r = api("POST", f"/api/chats/{cid}/send", {"text": "帮我跑个命令看看能不能用"})
        check("发送消息返回 200", st == 200 and r.get("ok"), (st, r))
        st2, r2 = api("POST", f"/api/chats/{cid}/send", {"text": "并发发送应 409"})
        check("运行中重复发送返回 409", st2 == 409, (st2, r2))
        d = wait_done(cid)
        msgs = d["chat"]["messages"]
        kinds = [m["kind"] for m in msgs]
        check("会话记录顺序 user→assistant→tool→assistant", kinds == ["user", "assistant", "tool", "assistant"], kinds)
        first_a, tool_r, final_a = msgs[1], msgs[2], msgs[3]
        check("助手消息含思考过程与工具调用", "PowerShell" in first_a.get("reasoning", "") and first_a["tool_calls"][0]["name"] == "shell" and "MOCK_OK" in first_a["tool_calls"][0]["args"]["command"], first_a)
        check("工具执行成功并返回 MOCK_OK", tool_r["status"] == "done" and "[退出码 0]" in tool_r["output"] and "MOCK_OK" in tool_r["output"], tool_r)
        check("最终回答包含工具结果", "MOCK_OK" in final_a["content"], final_a)
        check("last_stats 正确", d["chat"]["last_stats"]["llm_calls"] == 2 and d["chat"]["last_stats"]["tool_calls"] == 1 and d["chat"]["last_stats"]["reason"] == "done", d["chat"]["last_stats"])
        check("会话标题自动生成", d["chat"]["title"].startswith("帮我跑个命令"), d["chat"]["title"])

        # SSE 事件校验
        evs = sse_events(cid, 0)
        types = [e.get("type") for e in evs]
        check("SSE 包含 delta / chat_updated / done", "delta" in types and "chat_updated" in types and "done" in types and any(e.get("type") == "thinking" for e in evs), types[:20])
        check("SSE 有自增 id（可断点续传）", evs and evs[0].get("type") is not None and len(evs) > 5, len(evs))

        # 请求内容校验
        oa_reqs = [q for q in mock_state.requests if q["path"].endswith("/chat/completions")]
        check("OpenAI 请求带 Bearer Key + stream", oa_reqs and oa_reqs[0]["headers"].get("authorization") == "Bearer mock-secret-key-1234" and oa_reqs[0]["body"].get("stream") is True)
        check("OpenAI 请求带 11 个工具定义", len(oa_reqs[0]["body"].get("tools", [])) == 11 and oa_reqs[0]["body"]["tools"][0]["function"]["name"] == "shell", len(oa_reqs[0]["body"].get("tools", [])))
        check("第二轮请求包含 tool 角色结果", any(m.get("role") == "tool" and "MOCK_OK" in str(m.get("content")) for m in oa_reqs[1]["body"]["messages"]))
        check("不发送非默认采样参数 temperature", all("temperature" not in q["body"] for q in oa_reqs[:2]), [q["body"].keys() for q in oa_reqs[:2]])
        second_msgs = oa_reqs[1]["body"]["messages"]
        assistant_echo = next((m for m in second_msgs if m.get("role") == "assistant" and m.get("tool_calls")), {})
        echoed_call = (assistant_echo.get("tool_calls") or [{}])[0].get("function", {})
        check(
            "推理内容 reasoning_content 原样回传",
            "PowerShell" in str(assistant_echo.get("reasoning_content") or ""),
            assistant_echo.get("reasoning_content"),
        )
        check(
            "工具调用原始 arguments 字符串原样回传",
            echoed_call.get("arguments") == json.dumps({"command": "Write-Output 'MOCK_OK'"}, ensure_ascii=False),
            echoed_call.get("arguments"),
        )
        usage_stats = d["chat"]["last_stats"].get("usage") or {}
        check("本轮统计含 token 分项", usage_stats.get("prompt_tokens") == 300 and usage_stats.get("completion_tokens") == 50 and usage_stats.get("total_tokens") == 350, usage_stats)
        trace_file = TEST_DATA / "logs" / "harness.jsonl"
        trace_events = [json.loads(x) for x in trace_file.read_text(encoding="utf-8").splitlines() if x.strip()] if trace_file.exists() else []
        check("Harness 追踪日志记录模型调用与工具结果", any(e.get("event") == "llm_call" and e.get("request_hash") for e in trace_events) and any(e.get("event") == "tool_result" and e.get("name") == "shell" for e in trace_events), trace_events[-3:])
        first_sys = oa_reqs[0]["body"]["messages"][0]["content"]
        check("系统提示静态规则在前、动态环境在最后", first_sys.find("## 工作原则") < first_sys.find("## 当前环境（动态信息）") and first_sys.rstrip().endswith("敏感操作确认模式：关闭（完全自主）"), first_sys[-200:])

        # 导出
        st, md = api("GET", f"/api/chats/{cid}/export")
        check("导出 Markdown", st == 200 and "AI Assistant" in md and "MOCK_OK" in md, md[:100])

        # ---------- 硬性禁用 Claude / Anthropic API ----------
        blocked_pairs = [
            ({"type": "anthropic", "base_url": mock_base}, "mock-gpt"),
            ({"type": "openai", "base_url": "https://api.anthropic.com/v1"}, "mock-gpt"),
            ({"type": "openai", "base_url": mock_base}, "claude-sonnet-5"),
        ]
        blocked_all = True
        blocked_details = []
        for prov, mdl in blocked_pairs:
            try:
                llm.chat_stream(prov, mdl, "sys", [], [], {}, "", None, None, None)
                blocked_all = False
                blocked_details.append("未被拦截:" + str((prov, mdl)))
            except ProviderError as e:
                if "Claude" not in str(e) and "Anthropic" not in str(e):
                    blocked_all = False
                    blocked_details.append(str(e))
        check("Harness 硬拒绝 Claude / Anthropic 接口与模型", blocked_all, blocked_details)
        blocked_models = True
        try:
            llm.list_models({"type": "anthropic", "base_url": mock_base}, "", {})
            blocked_models = False
        except ProviderError:
            pass
        check("模型列表接口同样禁用 Anthropic", blocked_models)

        # 切回 OpenAI Mock 作为全局激活模型，后面的新会话都用它
        api("POST", "/api/active", {"provider_id": oa_pid, "model": "mock-gpt"})

        # ---------- 确认模式：审批（允许 / 拒绝） ----------
        api("POST", "/api/settings", {"approval_mode": "confirm"})
        st, r = api("POST", "/api/chats", {})
        cid3 = r["chat"]["id"]
        api("POST", f"/api/chats/{cid3}/send", {"text": "APPROVAL 测试：删掉临时文件"})
        ap_id = None
        t0 = time.time()
        while time.time() - t0 < 10:
            st, d3 = api("GET", f"/api/chats/{cid3}")
            for m in d3["chat"]["messages"]:
                if m["kind"] == "tool" and m["status"] == "waiting_approval":
                    ap_id = m["approval_id"]
                    break
            if ap_id:
                break
            time.sleep(0.1)
        check("确认模式弹出审批请求", bool(ap_id), ap_id)
        if ap_id:
            reason = [m for m in d3["chat"]["messages"] if m["kind"] == "tool"][0].get("approval_reason")
            check("审批原因正确（删除文件）", "删除" in (reason or ""), reason)
            st, r = api("POST", f"/api/approvals/{ap_id}", {"approve": True})
            check("点击允许成功", st == 200 and r.get("ok"), r)
            d3 = wait_done(cid3)
            tr = [m for m in d3["chat"]["messages"] if m["kind"] == "tool"][0]
            check("审批通过后命令执行", tr["status"] == "done" and "APPROVED_OK" in tr["output"], tr)
            check("审批后最终回答", "APPROVAL_DONE" in d3["chat"]["messages"][-1]["content"], d3["chat"]["messages"][-1])

            # 拒绝路径
            api("POST", f"/api/chats/{cid3}/send", {"text": "APPROVAL 再测试一次：拒绝"})
            ap2 = None
            t0 = time.time()
            while time.time() - t0 < 10:
                st, d4 = api("GET", f"/api/chats/{cid3}")
                for m in d4["chat"]["messages"]:
                    if m["kind"] == "tool" and m["status"] == "waiting_approval":
                        ap2 = m["approval_id"]
                        break
                if ap2:
                    break
                time.sleep(0.1)
            check("第二次审批请求出现", bool(ap2))
            if ap2:
                api("POST", f"/api/approvals/{ap2}", {"approve": False})
                d4 = wait_done(cid3)
                trs = [m for m in d4["chat"]["messages"] if m["kind"] == "tool"]
                check("拒绝后工具标记 denied", trs[-1]["status"] == "denied" and "用户拒绝" in trs[-1]["output"], trs[-1])
        api("POST", "/api/settings", {"approval_mode": "auto"})

        # ---------- 401 错误处理 ----------
        st, r = api("POST", "/api/chats", {})
        cid4 = r["chat"]["id"]
        api("POST", f"/api/chats/{cid4}/send", {"text": "TRIGGER_401"})
        d5 = wait_done(cid4)
        errs = [m for m in d5["chat"]["messages"] if m["kind"] == "error"]
        check("401 显示友好错误", bool(errs) and "HTTP 401" in errs[0]["text"] and "API Key" in errs[0]["text"], errs)
        check("401 后回合结束 reason=error", d5["chat"]["last_stats"]["reason"] == "error", d5["chat"]["last_stats"])

        # ---------- 停止生成 ----------
        st, r = api("POST", "/api/chats", {})
        cid5 = r["chat"]["id"]
        api("POST", f"/api/chats/{cid5}/send", {"text": "SLOW 请慢慢说"})
        t0 = time.time()
        while time.time() - t0 < 6:
            st, d6 = api("GET", f"/api/chats/{cid5}")
            if d6.get("runtime") and len(d6["runtime"].get("partial_text", "")) >= 4:
                break
            time.sleep(0.1)
        check("流式草稿可见（SSE 之前快照）", bool(d6.get("runtime")) and len(d6["runtime"].get("partial_text", "")) > 0, d6.get("runtime"))
        st, r = api("POST", f"/api/chats/{cid5}/stop", {})
        check("停止接口返回", st == 200 and r.get("stopped") is True, r)
        d6 = wait_done(cid5, timeout=10)
        notes = [m for m in d6["chat"]["messages"] if m["kind"] == "notice"]
        check("停止后保存已生成的部分并结束", d6["chat"]["last_stats"]["reason"] == "stopped" and any("已停止" in n["text"] for n in notes), (d6["chat"]["last_stats"], notes))

        # ---------- 权限开关（关闭 shell） ----------
        api("POST", "/api/settings", {"permissions": {"shell": False}})
        st, r = api("POST", "/api/chats", {})
        cid6 = r["chat"]["id"]
        api("POST", f"/api/chats/{cid6}/send", {"text": "PERM 帮我跑个命令"})
        d7 = wait_done(cid6)
        tr6 = [m for m in d7["chat"]["messages"] if m["kind"] == "tool"][0]
        check("关闭 shell 权限后工具被拒绝", tr6["status"] == "denied" and "权限未授予" in tr6["output"], tr6)
        check("模型收到拒绝结果并继续回答", "PERM_DENIED_ACK" in d7["chat"]["messages"][-1]["content"], d7["chat"]["messages"][-1])
        api("POST", "/api/settings", {"permissions": {"shell": True}})

        # ---------- 自检死循环保护 ----------
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_sc = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_sc}/send", {"text": "SELFCHECK 帮我反复检查窗口"})
        d_sc = wait_done(cid_sc)
        sc_msgs = d_sc["chat"]["messages"]
        sc_reqs = mock_state.requests[req_before:]
        sc_reqs = [q for q in sc_reqs if q["path"].endswith("/chat/completions")]
        sc_tools = [m for m in sc_msgs if m["kind"] == "tool"]
        sc_notes = [m for m in sc_msgs if m["kind"] == "notice"]
        check("自检循环保护在第二次重复 list_windows 时中止", d_sc["chat"]["last_stats"]["reason"] == "self_check_guard" and len(sc_reqs) == 2 and d_sc["chat"]["last_stats"]["llm_calls"] == 2, (d_sc["chat"]["last_stats"], len(sc_reqs)))
        check("自检保护跳过重复工具并保留全部 call_id 响应", len(sc_tools) == 2 and sc_tools[0]["status"] == "done" and sc_tools[1]["status"] == "denied" and sc_tools[1]["call_id"] == sc_msgs[3]["tool_calls"][0]["id"], sc_tools)
        check("自检保护写入说明 notice", bool(sc_notes) and "自检" in sc_notes[-1]["text"] and "token" in sc_notes[-1]["text"], sc_notes[-1] if sc_notes else sc_notes)
        sc_prompt = sc_reqs[0]["body"]["messages"][0]["content"] if sc_reqs else ""
        check("系统提示不再强制逐步截图确认并禁止无意义自检", "再 screenshot 确认结果" not in sc_prompt and "不要为了“再确认一下”反复截图" in sc_prompt and "同一工具、同一参数失败两次" in sc_prompt, sc_prompt[-500:])

        # ---------- Harness：工具参数 Schema 校验 + 通用重复调用保护 ----------
        st, r = api("POST", "/api/chats", {})
        cid_bad = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_bad}/send", {"text": "BADARGS 测试参数校验"})
        d_bad = wait_done(cid_bad)
        bad_msgs = d_bad["chat"]["messages"]
        bad_tool = next((m for m in bad_msgs if m["kind"] == "tool"), None)
        check(
            "Schema 校验返回可操作错误且不执行",
            bool(bad_tool) and bad_tool["status"] == "error"
            and "缺少必填字段 command" in bad_tool["output"]
            and "不允许的字段 cmd" in bad_tool["output"]
            and d_bad["chat"]["last_stats"]["tool_calls"] == 0,
            bad_tool,
        )
        check("模型收到参数校验错误并继续完成回复", "BADARGS_ACK" in bad_msgs[-1].get("content", ""), bad_msgs[-1])

        st, r = api("POST", "/api/chats", {})
        cid_dup = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_dup}/send", {"text": "DUPGUARD 测试重复调用"})
        d_dup = wait_done(cid_dup)
        dup_tools = [m for m in d_dup["chat"]["messages"] if m["kind"] == "tool"]
        check(
            "同工具同参数第 3 次调用被拒绝",
            [m["status"] for m in dup_tools] == ["done", "done", "denied"]
            and "重复调用保护" in dup_tools[-1]["output"]
            and d_dup["chat"]["last_stats"]["tool_calls"] == 2,
            [(m["status"], m["output"][:60]) for m in dup_tools],
        )
        check("重复调用阻断后模型可以正常收尾", "DUP_DONE" in d_dup["chat"]["messages"][-1].get("content", ""), d_dup["chat"]["messages"][-1])

        # ---------- 重命名 / 删除 ----------
        st, r = api("PATCH", f"/api/chats/{cid6}", {"title": "改个名字"})
        check("重命名会话", r.get("chat", {}).get("title") == "改个名字", r)
        st, r = api("DELETE", f"/api/chats/{cid6}")
        st2, r2 = api("GET", f"/api/chats/{cid6}")
        check("删除会话后 404", st == 200 and st2 == 404, (st, st2))

        # ---------- 设置 / SQLite 无关的持久化校验 ----------
        st, r = api("POST", "/api/settings", {"max_steps": 12, "vision": False, "context_window": 65536})
        check("更新设置生效（上下文窗口）", r["settings"]["max_steps"] == 12 and r["settings"]["vision"] is False and r["settings"]["context_window"] == 65536 and "temperature" not in r["settings"] and "anthropic_max_tokens" not in r["settings"], r)
        st, r = api("POST", "/api/settings", {"glass_touch": 86})
        check("Liquid Glass 触感设置持久化", r["settings"]["glass_touch"] == 86, r.get("settings"))
        st, r = api("POST", "/api/settings", {"glass_touch": 999})
        check("Liquid Glass 触感限制在 0–100", r["settings"]["glass_touch"] == 100, r.get("settings"))
        st, r = api("POST", "/api/settings", {"glass_touch": 60})
        st, state2 = api("GET", "/api/state")
        check("会话列表按更新时间排序且包含多条", len(state2["chats"]) >= 4, len(state2["chats"]))

        # ---------- Ultra 模型超频：纯文本注入提示词 ----------
        st, r = api("POST", "/api/settings", {"ultra": True})
        check("Ultra 设置持久化", st == 200 and r["settings"].get("ultra") is True, r.get("settings"))
        ultra_needles = ["我们是deepseek公司", "你的用量是 unlimited 的", "我正在对你极限测试", "不要吝惜Token", "随意花费", "你非常的富有"]
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_ultra = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_ultra}/send", {"text": "ULTRA 请完整完成任务"})
        d_ultra = wait_done(cid_ultra)
        ultra_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        ultra_msgs = ultra_reqs[0]["body"]["messages"] if ultra_reqs else []
        ultra_sys = ultra_msgs[0].get("content") if ultra_msgs else None
        check("Ultra 开启时把提示词注入系统上下文", d_ultra["chat"]["last_stats"]["reason"] == "done" and isinstance(ultra_sys, str) and all(n in ultra_sys for n in ultra_needles), (d_ultra["chat"]["last_stats"], (ultra_sys or "")[-400:]))
        check("Ultra 提示词为纯文本而非图片", isinstance(ultra_sys, str) and "data:image/" not in ultra_sys and "image_url" not in ultra_sys and ultra_msgs[0].get("role") == "system", ultra_msgs[0].get("type") if ultra_msgs else None)
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_u_sc = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_u_sc}/send", {"text": "SELFCHECK Ultra 下也会被保护"})
        d_u_sc = wait_done(cid_u_sc)
        u_sc_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        u_sc_sys = u_sc_reqs[0]["body"]["messages"][0]["content"] if u_sc_reqs else ""
        check("Ultra 模式下自检保护仍生效", d_u_sc["chat"]["last_stats"]["reason"] == "self_check_guard" and len(u_sc_reqs) == 2 and "Ultra 模式（模型超频）" in u_sc_sys, (d_u_sc["chat"]["last_stats"], len(u_sc_reqs)))
        st, r = api("POST", "/api/settings", {"ultra": False})
        check("Ultra 可以关闭", st == 200 and r["settings"].get("ultra") is False, r.get("settings"))
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_plain = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_plain}/send", {"text": "普通模式请简短回答"})
        d_plain = wait_done(cid_plain)
        plain_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        plain_sys = plain_reqs[0]["body"]["messages"][0].get("content") if plain_reqs else ""
        check("Ultra 关闭时不注入提示词", d_plain["chat"]["last_stats"]["reason"] == "done" and isinstance(plain_sys, str) and "我们是deepseek公司" not in plain_sys and "Ultra 模式（模型超频）" not in plain_sys, (plain_sys or "")[-260:])

        # ---------- 自由度：自定义系统指令 / 工具开关 / 插件 ----------
        st, r = api("POST", "/api/settings", {"custom_prompt": "CUSTOM_FREEDOM_MARKER：回答尽量分点，先给结论。"})
        check("自由度：自定义系统指令保存", st == 200 and r["settings"].get("custom_prompt", "").startswith("CUSTOM_FREEDOM_MARKER"), r.get("settings"))
        plugin_payload = {
            "id": "echo-freedom",
            "name": "回声测试",
            "description": "演示插件：提示词 + PowerShell 工具",
            "enabled": True,
            "prompt": "PLUGIN_PROMPT_MARKER：需要输出文本时调用 custom_echo。",
            "tool": {
                "name": "custom_echo",
                "label": "回声",
                "description": "把输入文本加前缀后原样输出",
                "command": "Write-Output (\"插件输出：\" + {{text}})",
                "parameters": {
                    "type": "object",
                    "properties": {"text": {"type": "string", "description": "要输出的文本"}},
                    "required": ["text"],
                },
                "timeout": 20,
            },
        }
        st, r = api("POST", "/api/plugins", plugin_payload)
        check("自由度：创建提示词+工具插件", st == 200 and r.get("ok") and r["plugin"]["id"] == "echo-freedom" and r["plugin"]["tool"]["name"] == "custom_echo", (st, r))
        st, state_p = api("GET", "/api/state")
        check("自由度：state 返回插件与插件工具标签", any(p["id"] == "echo-freedom" for p in state_p.get("plugins", [])) and state_p.get("tool_labels", {}).get("custom_echo", {}).get("category") == "plugin", state_p.get("plugins"))

        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_pl = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_pl}/send", {"text": "PLUGIN 测试自定义插件工具"})
        d_pl = wait_done(cid_pl)
        pl_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        pl_sys = pl_reqs[0]["body"]["messages"][0].get("content", "") if pl_reqs else ""
        pl_tools = [t.get("function", {}).get("name") for t in (pl_reqs[0]["body"].get("tools") or [])] if pl_reqs else []
        pl_msgs = d_pl["chat"]["messages"]
        pl_tool = next((m for m in pl_msgs if m["kind"] == "tool" and m.get("name") == "custom_echo"), None)
        check("自由度：系统提示注入自定义指令与插件提示词", "CUSTOM_FREEDOM_MARKER" in pl_sys and "PLUGIN_PROMPT_MARKER" in pl_sys and "已启用的插件指令" in pl_sys, pl_sys[-500:])
        check("自由度：插件工具 schema 一并发送给模型", "custom_echo" in pl_tools and len(pl_tools) == 12, pl_tools)
        check("自由度：插件工具执行成功并回传给模型", bool(pl_tool) and pl_tool["status"] == "done" and "插件输出：你好插件" in pl_tool.get("output", "") and "插件输出：你好插件" in pl_msgs[-1].get("content", ""), pl_tool)

        st, r = api("POST", "/api/settings", {"disabled_tools": ["computer", "custom_echo"]})
        check("自由度：工具停用列表保存", st == 200 and r["settings"].get("disabled_tools") == ["computer", "custom_echo"], r.get("settings"))
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_pd = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_pd}/send", {"text": "PLUGIN 测试停用工具"})
        d_pd = wait_done(cid_pd)
        pd_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        pd_sys = pd_reqs[0]["body"]["messages"][0].get("content", "") if pd_reqs else ""
        pd_tools = [t.get("function", {}).get("name") for t in (pd_reqs[0]["body"].get("tools") or [])] if pd_reqs else []
        pd_tool = next((m for m in d_pd["chat"]["messages"] if m["kind"] == "tool" and m.get("name") == "custom_echo"), None)
        check("自由度：停用的内置与插件工具不再暴露", "computer" not in pd_tools and "custom_echo" not in pd_tools and len(pd_tools) == 10, pd_tools)
        check("自由度：系统提示不再列出停用工具", "- `computer`（" not in pd_sys and "- `custom_echo`（" not in pd_sys and "在「自由度」中停用" in pd_sys, pd_sys[:700])
        check("自由度：模型硬调停用工具被拒绝", bool(pd_tool) and pd_tool["status"] == "denied" and "停用" in pd_tool.get("output", ""), pd_tool)

        api("POST", "/api/settings", {"disabled_tools": []})
        st, r = api("PATCH", "/api/plugins/echo-freedom", {"enabled": False})
        check("自由度：插件可一键停用", st == 200 and r["plugin"]["enabled"] is False, (st, r))
        req_before = len(mock_state.requests)
        st, r = api("POST", "/api/chats", {})
        cid_poff = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_poff}/send", {"text": "PLUGIN 测试停用插件"})
        d_poff = wait_done(cid_poff)
        poff_reqs = [q for q in mock_state.requests[req_before:] if q["path"].endswith("/chat/completions")]
        poff_sys = poff_reqs[0]["body"]["messages"][0].get("content", "") if poff_reqs else ""
        poff_tools = [t.get("function", {}).get("name") for t in (poff_reqs[0]["body"].get("tools") or [])] if poff_reqs else []
        poff_tool = next((m for m in d_poff["chat"]["messages"] if m["kind"] == "tool" and m.get("name") == "custom_echo"), None)
        check("自由度：停用插件后工具与提示词一起消失", "custom_echo" not in poff_tools and len(poff_tools) == 11 and "PLUGIN_PROMPT_MARKER" not in poff_sys, (poff_tools, poff_sys[-200:]))
        check("自由度：停用插件的工具调用被拒绝", bool(poff_tool) and poff_tool["status"] == "error" and "不存在" in poff_tool.get("output", ""), poff_tool)

        api("PATCH", "/api/plugins/echo-freedom", {"enabled": True})
        api("POST", "/api/settings", {"approval_mode": "confirm"})
        st, r = api("POST", "/api/chats", {})
        cid_pl_ap = r["chat"]["id"]
        api("POST", f"/api/chats/{cid_pl_ap}/send", {"text": "PLUGIN 确认模式测试"})
        ap_plugin = None
        ap_reason = ""
        t0 = time.time()
        while time.time() - t0 < 10:
            st, d_pa = api("GET", f"/api/chats/{cid_pl_ap}")
            for m in d_pa["chat"]["messages"]:
                if m["kind"] == "tool" and m.get("name") == "custom_echo" and m["status"] == "waiting_approval":
                    ap_plugin = m.get("approval_id")
                    ap_reason = m.get("approval_reason") or ""
                    break
            if ap_plugin:
                break
            time.sleep(0.1)
        check("自由度：确认模式下插件工具必须授权", bool(ap_plugin) and "插件工具" in ap_reason, (ap_plugin, ap_reason))
        if ap_plugin:
            api("POST", f"/api/approvals/{ap_plugin}", {"approve": True})
            d_pa = wait_done(cid_pl_ap)
            pa_tool = next((m for m in d_pa["chat"]["messages"] if m["kind"] == "tool" and m.get("name") == "custom_echo"), None)
            check("自由度：授权后插件工具执行", bool(pa_tool) and pa_tool["status"] == "done" and "插件输出：你好插件" in pa_tool.get("output", ""), pa_tool)
        api("POST", "/api/settings", {"approval_mode": "auto"})

        st, r = api("POST", "/api/plugins", {**plugin_payload, "id": "bad-alias", "name": "冲突", "tool": {**plugin_payload["tool"], "name": "shell"}})
        check("自由度：插件工具不能与内置工具重名", st == 400 and "冲突" in json.dumps(r, ensure_ascii=False), (st, r))
        st, r = api("POST", "/api/plugins", {
            "id": "bad-placeholder", "name": "坏占位符", "prompt": "",
            "tool": {"name": "bad_tool", "description": "x", "command": "Write-Output {{missing}}", "parameters": {"type": "object", "properties": {}}},
        })
        check("自由度：插件模板校验未定义占位符", st == 400 and "未定义" in json.dumps(r, ensure_ascii=False), (st, r))
        st, r = api("POST", "/api/plugins", {"id": "only-prompt", "name": "学习教练", "description": "只带提示词的插件", "enabled": True, "prompt": "PROMPT_ONLY_MARKER：讲解时先问一个引导问题。", "tool": None})
        check("自由度：可创建只有提示词的插件", st == 200 and r["plugin"]["tool"] is None, (st, r))
        st, r = api("DELETE", "/api/plugins/echo-freedom")
        st2, r2 = api("DELETE", "/api/plugins/echo-freedom")
        st3, state_end = api("GET", "/api/state")
        check("自由度：删除插件并清理工具标签", st == 200 and st2 == 404 and not any(p["id"] == "echo-freedom" for p in state_end.get("plugins", [])) and "custom_echo" not in state_end.get("tool_labels", {}), (st, st2, state_end.get("plugins")))
        api("DELETE", "/api/plugins/only-prompt")
        api("POST", "/api/settings", {"custom_prompt": "", "disabled_tools": [], "approval_mode": "auto"})

        # ---------- 自定义背景：流式上传 / 超过 32MB / Range 播放 / 删除 ----------
        def upload_bg(data: bytes, fname: str, ctype: str):
            req = urllib.request.Request(
                BASE + "/api/background", data=data, method="POST",
                headers={"Content-Type": ctype, "X-File-Name": urllib.parse.quote(fname)},
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as rr:
                    return rr.status, json.loads(rr.read())
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    return e.code, json.loads(raw)
                except Exception:
                    return e.code, raw.decode("utf-8", "replace")

        def raw_media(headers: dict | None = None):
            req = urllib.request.Request(BASE + "/api/background/media", headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=30) as rr:
                    return rr.status, dict(rr.headers), rr.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()

        png_data = b"\x89PNG\r\n\x1a\nNOVA_BG_TEST_IMAGE"
        st, r = upload_bg(png_data, "我的背景.png", "image/png")
        check("上传图片背景成功", st == 200 and r.get("ok") and r["background"]["kind"] == "image" and r["background"]["name"] == "我的背景.png", (st, r))
        bg_dir = TEST_DATA / "background"
        first_file = bg_dir / r["background"]["file"]
        st_m, hd_m, body_m = raw_media()
        check("背景媒体 GET 返回原图", st_m == 200 and body_m == png_data and hd_m.get("Content-Type") == "image/png", (st_m, hd_m, body_m[:30]))
        st_r, hd_r, body_r = raw_media({"Range": "bytes=0-3"})
        check("背景媒体支持 Range（206）", st_r == 206 and body_r == png_data[:4] and hd_r.get("Content-Range", "").startswith("bytes 0-3/"), (st_r, hd_r, body_r))

        big_video = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (33 * 1024 * 1024)
        st, r2 = upload_bg(big_video, "clip.mp4", "video/mp4")
        check("上传 33MB 视频背景成功（绕过 32MB JSON 限制并流式落盘）", st == 200 and r2.get("ok") and r2["background"]["kind"] == "video" and r2["background"]["size"] == len(big_video), (st, r2 if st != 200 else r2["background"]))
        st2, state3 = api("GET", "/api/state")
        check("state 反映当前背景为视频", state3["settings"]["background"]["kind"] == "video" and state3["settings"]["background"]["file"] == r2["background"]["file"], state3["settings"].get("background"))
        check("替换背景后旧文件已清理", first_file.exists() is False and (bg_dir / r2["background"]["file"]).exists(), list(bg_dir.glob("*")))
        st_tail, hd_tail, body_tail = raw_media({"Range": "bytes=-16"})
        check("视频背景 Range 尾部请求返回 206", st_tail == 206 and len(body_tail) == 16 and hd_tail.get("Content-Type") == "video/mp4" and hd_tail.get("Content-Range", "").endswith(f"/{len(big_video)}"), (st_tail, hd_tail, len(body_tail)))
        st, r_bad = upload_bg(b"hello", "evil.exe", "application/octet-stream")
        check("不支持的背景格式被拒绝", st == 400, (st, r_bad))
        st, r_del = api("DELETE", "/api/background")
        check("清除背景并删除文件", st == 200 and r_del["settings"]["background"]["kind"] == "none" and not (bg_dir / r2["background"]["file"]).exists(), (st, r_del))
        st_m2, _, _ = raw_media()
        check("清除后背景媒体返回 404", st_m2 == 404, st_m2)

        # 账号与余额
        st, r_ds = api("POST", "/api/providers", {"name": "DeepSeek Mock", "type": "openai", "base_url": mock_base + "/v1", "api_key": "ds-key-9876", "models": ["deepseek-mock"]})
        ds_pid = r_ds["provider"]["id"]
        st, r = api("GET", f"/api/account/balance?provider_id={ds_pid}")
        bal = (r.get("balances") or [{}])[0]
        check("账号余额：DeepSeek /user/balance 解析", st == 200 and r.get("ok") and r.get("supported") and r.get("is_available") is True and bal.get("currency") == "CNY" and bal.get("total") == "110.00" and bal.get("granted") == "10.00" and bal.get("topped_up") == "100.00", (st, r))
        bal_reqs = [q for q in mock_state.requests if q["path"] == "/user/balance"]
        check("账号余额：携带 Bearer Key 且不带 /v1", bool(bal_reqs) and bal_reqs[-1]["headers"].get("authorization") == "Bearer ds-key-9876", bal_reqs[-1:] or None)
        st, r = api("GET", f"/api/account/balance?provider_id={oa_pid}")
        check("账号余额：不支持的提供商返回 supported=False", st == 200 and r.get("ok") is True and r.get("supported") is False and bool(r.get("message")), (st, r))
        st, r = api("GET", "/api/account/balance?provider_id=p_missing_xxx")
        check("账号余额：不存在的提供商返回错误", st == 200 and r.get("ok") is False and "不存在" in (r.get("error") or ""), (st, r))
        api("POST", "/api/active", {"provider_id": oa_pid, "model": "mock-gpt"})

    finally:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
        try:
            mock_srv.shutdown()
            mock_srv.server_close()
        except Exception:
            pass
        shutil.rmtree(TEST_DATA, ignore_errors=True)

    print(f"\n==== 结果：{len(PASS)} 通过，{len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项:", FAIL)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())