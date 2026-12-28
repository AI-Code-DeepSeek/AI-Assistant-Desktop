"""线程安全的事件总线：每个会话一个带自增序号的环形事件日志，供 SSE 断点续传。"""
from __future__ import annotations

import threading
from collections import deque
from typing import Any


class EventBus:
    def __init__(self, per_chat_limit: int = 4000):
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._events: dict[str, deque[tuple[int, dict[str, Any]]]] = {}
        self._seq: dict[str, int] = {}
        self._limit = per_chat_limit

    def current_seq(self, chat_id: str) -> int:
        with self._lock:
            return self._seq.get(chat_id, 0)

    def publish(self, chat_id: str, payload: dict[str, Any]) -> int:
        with self._lock:
            seq = self._seq.get(chat_id, 0) + 1
            self._seq[chat_id] = seq
            dq = self._events.get(chat_id)
            if dq is None:
                dq = deque(maxlen=self._limit)
                self._events[chat_id] = dq
            dq.append((seq, payload))
            self._cond.notify_all()
            return seq

    def wait_events(self, chat_id: str, since: int, timeout: float = 15.0) -> tuple[list[tuple[int, dict[str, Any]]], int]:
        """等待 since 之后的事件；超时返回空列表（供 SSE 发心跳）。"""
        with self._cond:
            dq = self._events.get(chat_id)
            has_new = bool(dq) and dq[-1][0] > since
            if not has_new:
                self._cond.wait(timeout)
            dq = self._events.get(chat_id)
            if not dq:
                return [], since
            out = [(s, p) for (s, p) in dq if s > since]
            return out, (out[-1][0] if out else since)

    def drop_chat(self, chat_id: str) -> None:
        with self._lock:
            self._events.pop(chat_id, None)
            self._seq.pop(chat_id, None)