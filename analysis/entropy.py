"""Shannon entropy of 8-bit images.

H = -sum_{i=0}^{255} p(i) log2 p(i)

An ideal 8-bit cipher image approaches 8 bits/symbol. This is a statistical
indicator only: high entropy does not imply cryptographic security.
"""
from __future__ import annotations

import numpy as np


def shannon_entropy(img: np.ndarray) -> float:
    """Entropy (bits/symbol) over all samples of the array."""
    counts = np.bincount(np.asarray(img, dtype=np.uint8).ravel(), minlength=256).astype(np.float64)
    p = counts[counts > 0] / counts.sum()
    return float(-(p * np.log2(p)).sum())


CHI2_CRIT_255_DOF_5PCT = 293.2478   # chi-square critical value, 255 d.o.f., alpha = 0.05


def chi_square_uniformity(plane: np.ndarray) -> float:
    """Chi-square statistic of a single-channel histogram against the uniform distribution.

    chi2 = sum_i (o_i - e)^2 / e,  e = N / 256.  Values below ~293.25 do not reject
    uniformity at the 5 % level.  A statistical indicator only.
    """
    counts = np.bincount(np.asarray(plane, dtype=np.uint8).ravel(), minlength=256).astype(np.float64)
    e = counts.sum() / 256.0
    return float(((counts - e) ** 2 / e).sum())


def channel_entropies(img: np.ndarray) -> dict[str, float]:
    """Per-channel entropy (R,G,B or Gray) plus the overall value."""
    out = {}
    if img.ndim == 2:
        out["Gray"] = shannon_entropy(img)
    else:
        for i, name in enumerate("RGBA"[: img.shape[2]]):
            out[name] = shannon_entropy(img[:, :, i])
    out["All"] = shannon_entropy(img)
    return out
