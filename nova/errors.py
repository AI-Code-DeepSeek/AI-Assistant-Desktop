"""公共异常。"""
from __future__ import annotations


class NovaError(Exception):
    pass


class ProviderError(NovaError):
    """模型提供商调用失败（网络 / 鉴权 / 接口错误等）。"""


class CancelledError(NovaError):
    """用户点击了停止。"""