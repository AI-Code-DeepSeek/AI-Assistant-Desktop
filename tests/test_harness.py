"""Harness 单元测试：上下文预算压缩、工具输出截断、usage 归一化、拒绝 Claude。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="ai-assistant-harness-test-"))
os.environ["NOVA_DATA_DIR"] = str(TMP)

from nova import harness, llm  # noqa: E402
from nova.errors import ProviderError  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print(f"[PASS] {name}")
    else:
        FAIL.append(name)
        print(f"[FAIL] {name} :: {str(detail)[:500]}")


def main() -> int:
    try:
        # 预算内原样返回，保持前缀稳定
        msgs = [
            {"role": "user", "content": "目标：修复配置读取"},
            {"role": "assistant", "content": "", "reasoning": "先看看文件", "tool_calls": [{"id": "c1", "name": "read_file", "args": {"path": "x"}, "raw_arguments": "{\"path\":\"x\"}"}]},
            {"role": "tool", "tool_call_id": "c1", "name": "read_file", "content": "A" * 1000, "images": []},
            {"role": "user", "content": "继续"},
        ]
        out, meta = harness.prepare_context(msgs, "sys", [], {"context_window": 128000}, "chat1")
        check("预算内不改写上下文", out == msgs and meta["tokens_after"] == meta["tokens_before"], meta)

        # 超阈值时先压缩旧工具输出并清掉旧推理，保留当前用户消息
        long_msgs = [
            {"role": "user", "content": "旧任务目标"},
            {"role": "assistant", "content": "", "reasoning": "旧推理", "tool_calls": [{"id": "c1", "name": "read_file", "args": {"path": "big"}, "raw_arguments": "{\"path\":\"big\"}"}]},
            {"role": "tool", "tool_call_id": "c1", "name": "read_file", "content": "B" * 30000, "images": []},
            {"role": "user", "content": "当前任务"},
            {"role": "assistant", "content": "", "reasoning": "当前推理", "tool_calls": [{"id": "c2", "name": "read_file", "args": {"path": "small"}, "raw_arguments": "{}"}]},
            {"role": "tool", "tool_call_id": "c2", "name": "read_file", "content": "当前工具输出" * 30, "images": []},
        ]
        out2, meta2 = harness.prepare_context(long_msgs, "sys", [], {"context_window": 8192, "compact_threshold": 0.5}, "chat2")
        check("超阈值时压缩旧工具输出", meta2["compacted_tool_outputs"] >= 1 and any("【工具输出已归档" in str(m.get("content")) for m in out2), meta2)
        check("压缩保留当前回合原样", out2[-1]["content"] == long_msgs[-1]["content"] and out2[-2]["reasoning"] == "当前推理", out2[-2:])
        check("旧推理在压缩时清理", out2[1].get("reasoning") == "", out2[1])

        # 工具输出截断保留头尾并落盘
        huge = "HEAD-" + ("中" * 15000) + "-TAIL-EXIT_CODE_7"
        cut = harness.truncate_tool_output(huge, "chat-x", "call-1", "shell", limit=2000)
        check("截断保留头尾并包含截断标记", cut.startswith("HEAD-") and cut.endswith("-TAIL-EXIT_CODE_7") and "输出已截断" in cut and "完整输出保存在" in cut, cut[-300:])
        saved = list((TMP / "logs" / "tool_outputs").glob("chat-x_call-1_shell.txt"))
        check("完整工具输出落盘可追查", bool(saved) and saved[0].read_text(encoding="utf-8") == huge)

        # usage 分项归一化（DeepSeek / OpenAI 两种字段）
        u1 = harness.normalize_usage({"prompt_tokens": 100, "completion_tokens": 20, "prompt_cache_hit_tokens": 60, "prompt_cache_miss_tokens": 40})
        check("usage 归一化 DeepSeek 缓存字段", u1["cache_read_tokens"] == 60 and u1["cache_write_or_miss_tokens"] == 40 and u1["total_tokens"] == 120, u1)
        u2 = harness.normalize_usage({"prompt_tokens": 50, "completion_tokens": 10, "prompt_tokens_details": {"cached_tokens": 30}, "completion_tokens_details": {"reasoning_tokens": 7}})
        check("usage 归一化 OpenAI 明细字段", u2["cache_read_tokens"] == 30 and u2["reasoning_tokens"] == 7 and u2["total_tokens"] == 60, u2)

        # 错误分类与退避
        check("区分瞬态错误", harness.is_transient_error("HTTP 429 · 请求过多或免费额度已用尽") and harness.is_transient_error("连接模型服务超时") and not harness.is_transient_error("HTTP 401 · API Key 无效"), "")

        # 拒绝 Claude / Anthropic
        rejected = 0
        for prov, model in [
            ({"type": "anthropic", "base_url": "http://x"}, "m"),
            ({"type": "openai", "base_url": "https://api.anthropic.com/v1"}, "m"),
            ({"type": "openai", "base_url": "http://x"}, "claude-sonnet-5"),
        ]:
            try:
                llm.ensure_supported_provider(prov, model)
            except ProviderError:
                rejected += 1
        check("所有 Claude 入口被硬拒绝", rejected == 3, rejected)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)

    print(f"\n==== Harness 测试结果：{len(PASS)} 通过，{len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项:", FAIL)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
