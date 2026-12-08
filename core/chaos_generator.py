"""Logistic-map chaotic sequence generation.

Mathematical model
------------------
    x_{n+1} = r * x_n * (1 - x_n),   x_n in (0, 1),  r in [3.9, 4.0)

For r close to 4 the map is chaotic: trajectories starting from nearly equal
x0 diverge exponentially (Lyapunov exponent ~ ln 2 at r = 4).  We discard the
first ``BURN_IN`` iterates (transient) and use the rest.

Two products are derived from a sequence:
* a permutation  = argsort of the real-valued sequence (rank order),
* a byte keystream = 8 mid-order bits of floor(x * 2^48).

NOTE: IEEE-754 double arithmetic makes the map a finite-state, eventually
periodic system; this is one of the documented weaknesses of the prototype.
"""
from __future__ import annotations

import hashlib

import numpy as np

from .key_manager import ChaosKey

BURN_IN = 1000
ZERO_SALT = bytes(16)


def _rescue(x: float) -> float:
    """Deterministic escape if the orbit collapses onto the fixed points 0 or 1."""
    y = (x + 0.6180339887498949) % 1.0
    return y if 1e-9 < y < 1 - 1e-9 else 0.5


def logistic_sequence(x0: float, r: float, n: int, burn_in: int = BURN_IN) -> np.ndarray:
    """Return n iterates of the logistic map after discarding ``burn_in`` iterates."""
    if n < 0:
        raise ValueError("n must be non-negative")
    x = float(x0)
    r = float(r)
    for _ in range(burn_in):
        x = r * x * (1.0 - x)                      # logistic map
        if x <= 1e-12 or x >= 1.0 - 1e-12:
            x = _rescue(x)
    buf = [0.0] * n
    for i in range(n):
        x = r * x * (1.0 - x)                      # logistic map
        if x <= 1e-12 or x >= 1.0 - 1e-12:
            x = _rescue(x)
        buf[i] = x
    return np.asarray(buf, dtype=np.float64)


def quantize_bytes(seq: np.ndarray) -> np.ndarray:
    """Map reals in (0,1) to bytes using bits 16..23 of floor(x * 2^48)."""
    u = np.floor(seq * float(2 ** 48)).astype(np.uint64)
    return ((u >> np.uint64(16)) & np.uint64(0xFF)).astype(np.uint8)


def permutation_from_sequence(seq: np.ndarray) -> np.ndarray:
    """Permutation of range(n) given by the rank order of ``seq``."""
    return np.argsort(seq, kind="stable")


def effective_initial_values(key: ChaosKey, salt: bytes) -> tuple[float, float]:
    """Mix a per-message public salt into the initial values.

    The salt hash is independent of the key so that key sensitivity measured
    on x0/x1 reflects the chaotic map, not the hash function.
    """
    h = hashlib.sha256(b"chaoscrypt-salt" + bytes(salt)).digest()
    d0 = int.from_bytes(h[0:8], "big") / 2.0 ** 64
    d1 = int.from_bytes(h[8:16], "big") / 2.0 ** 64
    xa = 0.001 + 0.998 * ((key.x0 + d0) % 1.0)
    xb = 0.001 + 0.998 * ((key.x1 + d1) % 1.0)
    return xa, xb


def build_streams(key: ChaosKey, salt: bytes, n: int):
    """Return (permutation, keystream1, keystream2) of length n each."""
    xa, xb = effective_initial_values(key, salt)
    perm = permutation_from_sequence(logistic_sequence(xa, key.r, n))
    seq_b = logistic_sequence(xb, key.r1, 2 * n)
    return perm, quantize_bytes(seq_b[:n]), quantize_bytes(seq_b[n:])
