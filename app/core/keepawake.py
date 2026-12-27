"""Giữ Windows không ngủ trong lúc chạy phiên. Màn hình vẫn được tắt."""
from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Iterator

_CONTINUOUS = 0x80000000
_SYSTEM_REQUIRED = 0x00000001


def _set(flags: int) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flags))


@contextmanager
def keep_awake() -> Iterator[None]:
    _set(_CONTINUOUS | _SYSTEM_REQUIRED)
    try:
        yield
    finally:
        _set(_CONTINUOUS)
