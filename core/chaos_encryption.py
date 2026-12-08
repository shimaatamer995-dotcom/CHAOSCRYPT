"""Experimental chaos-based image cipher (encryption side).

Pipeline (all arithmetic modulo 256), for the flattened pixel vector p of length N:

  1. Permutation : s[i]  = p[perm[i]]               perm = argsort(logistic seq A)
  2. Forward diffusion : t[i] = t[i-1] + s[i] + k1[i]   (t[-1] = 0)
  3. Backward diffusion: u[i] = u[i+1] + t[i] + k2[i]   (u[N] = 0)

k1, k2 are byte keystreams from logistic map B.  Steps 2-3 make every output
byte depend on every earlier/later input byte (avalanche) and are exactly
invertible.

SECURITY WARNING: this is a research prototype.  Steps 2-3 are *affine over
Z_256* and the permutation is a fixed key-dependent shuffle, so the scheme is
vulnerable to known/chosen-plaintext attacks when a keystream/permutation is
reused (see research/methodology.md).  It provides no integrity protection.
Do NOT use it to protect real data.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import struct

import numpy as np

from .chaos_generator import ZERO_SALT, build_streams
from .errors import ContainerError, ImageError
from .key_manager import ChaosKey

MAGIC = b"CCH1"
VERSION = 1
HEADER_FMT = ">4sBIIB16s8s"           # magic, version, H, W, C(0=2D gray), salt, keycheck
HEADER_SIZE = struct.calcsize(HEADER_FMT)
MAX_PIXELS = 100_000_000


def validate_array(img: np.ndarray) -> np.ndarray:
    """Check that ``img`` is a non-empty uint8 gray (H,W) or multi-channel (H,W,C<=4) array."""
    if not isinstance(img, np.ndarray):
        raise ImageError("Image must be a NumPy array.")
    if img.dtype != np.uint8:
        raise ImageError("Image must have dtype uint8.")
    if img.ndim not in (2, 3) or img.size == 0:
        raise ImageError("Image must be a non-empty 2-D or 3-D array.")
    if img.ndim == 3 and img.shape[2] not in (1, 2, 3, 4):
        raise ImageError("Image must have 1-4 channels.")
    if img.size > MAX_PIXELS:
        raise ImageError("Image is too large.")
    return img


def key_check(key: ChaosKey, salt: bytes) -> bytes:
    """8-byte key-verification tag (lets us report a wrong key; NOT ciphertext integrity)."""
    return hmac.new(key.to_bytes(), b"chaoscrypt-keycheck" + bytes(salt), hashlib.sha256).digest()[:8]


def encrypt_array(img: np.ndarray, key: ChaosKey, salt: bytes = ZERO_SALT) -> np.ndarray:
    """Encrypt a pixel array; returns an array with identical shape and dtype."""
    validate_array(img)
    key.validate()
    flat = np.ascontiguousarray(img).reshape(-1)
    n = flat.size
    perm, k1, k2 = build_streams(key, salt, n)

    s = flat[perm]                                              # 1. permutation
    t = np.cumsum(s.astype(np.uint64) + k1, dtype=np.uint64)    # 2. forward diffusion
    t = (t & 0xFF).astype(np.uint8)
    v = (t.astype(np.uint64) + k2)[::-1]                        # 3. backward diffusion
    u = (np.cumsum(v, dtype=np.uint64) & 0xFF).astype(np.uint8)[::-1]
    return np.ascontiguousarray(u).reshape(img.shape)


def pack_container(cipher: np.ndarray, key: ChaosKey, salt: bytes) -> bytes:
    c_field = 0 if cipher.ndim == 2 else cipher.shape[2]
    header = struct.pack(HEADER_FMT, MAGIC, VERSION, cipher.shape[0], cipher.shape[1],
                         c_field, bytes(salt), key_check(key, salt))
    return header + cipher.tobytes()


def encrypt_to_bytes(img: np.ndarray, key: ChaosKey, salt: bytes | None = None) -> bytes:
    """Encrypt and serialise to a self-describing container (random public salt)."""
    salt = os.urandom(16) if salt is None else salt
    return pack_container(encrypt_array(img, key, salt), key, salt)


def parse_container(blob: bytes):
    """Return (cipher_array, salt, keycheck). Raises ContainerError if malformed."""
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < HEADER_SIZE:
        raise ContainerError("Encrypted data is empty or truncated.")
    magic, ver, h, w, c, salt, kc = struct.unpack(HEADER_FMT, bytes(blob[:HEADER_SIZE]))
    if magic != MAGIC or ver != VERSION:
        raise ContainerError("Not a CHAOSCRYPT chaos container (bad magic/version).")
    if h == 0 or w == 0 or h * w * max(c, 1) > MAX_PIXELS:
        raise ContainerError("Invalid image dimensions in header.")
    shape = (h, w) if c == 0 else (h, w, c)
    expected = h * w * max(c, 1)
    body = bytes(blob[HEADER_SIZE:])
    if len(body) != expected:
        raise ContainerError(f"Ciphertext length {len(body)} does not match header ({expected}).")
    return np.frombuffer(body, dtype=np.uint8).reshape(shape).copy(), salt, kc
