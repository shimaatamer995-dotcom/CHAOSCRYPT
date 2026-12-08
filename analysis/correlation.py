"""Adjacent-pixel correlation coefficients (horizontal, vertical, diagonal).

For N randomly chosen pairs (x_i, y_i) of adjacent pixels:

    r = cov(x, y) / (sigma_x * sigma_y)

Natural images give r close to 1; good ciphertext gives r close to 0.
Pair sampling uses a fixed seed so results are reproducible.
"""
from __future__ import annotations

import numpy as np


def _plane(img: np.ndarray, channel: int | None) -> np.ndarray:
    if img.ndim == 2:
        return img
    return img[:, :, 0 if channel is None else channel]


def adjacent_pairs(plane: np.ndarray, direction: str, n: int = 5000, seed: int = 0):
    """Return arrays (x, y) of n adjacent-pixel pairs for the given direction."""
    h, w = plane.shape
    dy, dx = {"horizontal": (0, 1), "vertical": (1, 0), "diagonal": (1, 1)}[direction]
    if h <= dy or w <= dx:
        raise ValueError("Image too small for correlation analysis.")
    rng = np.random.default_rng(seed)
    ys = rng.integers(0, h - dy, n)
    xs = rng.integers(0, w - dx, n)
    return plane[ys, xs].astype(np.float64), plane[ys + dy, xs + dx].astype(np.float64)


def correlation_coefficient(x: np.ndarray, y: np.ndarray) -> float:
    """Pearson correlation; returns 0.0 for constant data (undefined)."""
    sx, sy = x.std(), y.std()
    if sx == 0 or sy == 0:
        return 0.0
    return float(((x - x.mean()) * (y - y.mean())).mean() / (sx * sy))


def correlations(img: np.ndarray, channel: int | None = None, n: int = 5000, seed: int = 0) -> dict[str, float]:
    """Horizontal / vertical / diagonal correlation of one channel (default: first)."""
    plane = _plane(img, channel)
    return {d: correlation_coefficient(*adjacent_pairs(plane, d, n, seed))
            for d in ("horizontal", "vertical", "diagonal")}


def mean_abs_correlation(img: np.ndarray, n: int = 5000, seed: int = 0) -> float:
    """Average |r| over all three directions and all channels."""
    chans = [None] if img.ndim == 2 else list(range(img.shape[2]))
    vals = [abs(v) for c in chans for v in correlations(img, c, n, seed).values()]
    return float(np.mean(vals))
