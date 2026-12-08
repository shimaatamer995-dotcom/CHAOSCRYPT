"""Differential metrics NPCR and UACI, plus key sensitivity and pixel-difference analysis.

NPCR = (1 / (W*H*C)) * sum D(i,j) * 100 %,  D = 1 if C1 != C2 else 0
UACI = (1 / (W*H*C*255)) * sum |C1 - C2| * 100 %

C1, C2 are ciphertexts of two plaintexts differing in a single pixel (NPCR/UACI)
or of the same plaintext under keys differing by a tiny perturbation (key
sensitivity).  Expected values for an ideal 8-bit cipher: NPCR ~ 99.61 %,
UACI ~ 33.46 %.  These are statistical indicators, not proofs of security.
"""
from __future__ import annotations

from typing import Callable

import numpy as np

IDEAL_NPCR = 99.6094
IDEAL_UACI = 33.4635


def npcr(c1: np.ndarray, c2: np.ndarray) -> float:
    if c1.shape != c2.shape:
        raise ValueError("Images must have the same shape.")
    return float((c1 != c2).mean() * 100.0)


def uaci(c1: np.ndarray, c2: np.ndarray) -> float:
    if c1.shape != c2.shape:
        raise ValueError("Images must have the same shape.")
    return float((np.abs(c1.astype(np.int16) - c2.astype(np.int16)).mean() / 255.0) * 100.0)


def flip_one_pixel(img: np.ndarray, position: tuple[int, int] | None = None) -> np.ndarray:
    """Copy of img with the least-significant bit of one sample changed (+/-1)."""
    out = img.copy()
    y, x = position if position else (img.shape[0] // 2, img.shape[1] // 2)
    idx = (y, x) if img.ndim == 2 else (y, x, 0)
    out[idx] = np.uint8(out[idx] ^ 1)
    return out


def differential_metrics(encrypt: Callable[[np.ndarray], np.ndarray], img: np.ndarray,
                         trials: int = 5, seed: int = 0) -> dict[str, float]:
    """Mean NPCR/UACI over several random single-pixel changes."""
    rng = np.random.default_rng(seed)
    c1 = encrypt(img)
    n_list, u_list = [], []
    for _ in range(trials):
        pos = (int(rng.integers(0, img.shape[0])), int(rng.integers(0, img.shape[1])))
        c2 = encrypt(flip_one_pixel(img, pos))
        n_list.append(npcr(c1, c2))
        u_list.append(uaci(c1, c2))
    return {"npcr": float(np.mean(n_list)), "uaci": float(np.mean(u_list)),
            "npcr_std": float(np.std(n_list)), "uaci_std": float(np.std(u_list))}


def key_sensitivity(encrypt_with_key: Callable[[object], np.ndarray], key, perturb: Callable[[object, str, float], object],
                    fields=("x0", "r", "x1", "r1"), delta: float = 1e-14) -> dict[str, dict[str, float]]:
    """Encrypt with key and with key perturbed by ``delta`` in each field; report NPCR/UACI."""
    base = encrypt_with_key(key)
    out = {}
    for f in fields:
        alt = encrypt_with_key(perturb(key, f, delta))
        out[f] = {"npcr": npcr(base, alt), "uaci": uaci(base, alt)}
    return out


def pixel_difference_stats(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """Absolute pixel difference statistics between two same-shape images."""
    if a.shape != b.shape:
        raise ValueError("Images must have the same shape.")
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return {"mean_abs_diff": float(d.mean()), "max_abs_diff": int(d.max()),
            "differing_pixels": int((d > 0).sum()), "identical": bool(not d.any()),
            "mse": float(((a.astype(np.float64) - b.astype(np.float64)) ** 2).mean())}
