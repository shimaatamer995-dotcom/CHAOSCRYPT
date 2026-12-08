"""Timing, throughput and memory measurement helpers.

All numbers come from real runs: time.perf_counter for wall-clock time and
tracemalloc for peak Python/NumPy allocations (a practical, portable estimate;
it does not include allocations made outside Python's allocator).
"""
from __future__ import annotations

import platform
import statistics
import time
import tracemalloc
from typing import Callable

import numpy as np


def time_call(fn: Callable[[], object], trials: int = 5, warmup: int = 1) -> tuple[list[float], object]:
    """Run ``fn`` ``warmup + trials`` times; return (list of seconds per trial, last result)."""
    result = None
    for _ in range(warmup):
        result = fn()
    times = []
    for _ in range(trials):
        t0 = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - t0)
    return times, result


def peak_memory_mb(fn: Callable[[], object]) -> float:
    """Peak traced memory (MB) during a single call to ``fn``."""
    tracemalloc.start()
    try:
        fn()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak / (1024 * 1024)


def summarize(values: list[float]) -> dict[str, float]:
    """Average / min / max / sample standard deviation."""
    return {"mean": float(statistics.fmean(values)), "min": float(min(values)), "max": float(max(values)),
            "std": float(statistics.stdev(values)) if len(values) > 1 else 0.0}


def throughput_mb_s(num_bytes: int, seconds: float) -> float:
    return (num_bytes / (1024 * 1024)) / seconds if seconds > 0 else float("inf")


def environment_info() -> dict[str, str]:
    """Experimental conditions to record next to every result set."""
    import cryptography
    import cv2
    import pandas
    return {"python": platform.python_version(), "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(), "numpy": np.__version__,
            "opencv": cv2.__version__, "cryptography": cryptography.__version__, "pandas": pandas.__version__}
