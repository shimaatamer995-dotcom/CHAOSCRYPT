"""Experimental chaos-based image cipher (decryption side).

Exact inverse of ``chaos_encryption.encrypt_array``:

  u  --(difference)-->  t[i] + k2[i] = u[i] - u[i+1]   =>  t[i]
  t  --(difference)-->  s[i] = t[i] - t[i-1] - k1[i]
  s  --(inverse perm)-> p[perm[i]] = s[i]

All operations are modulo 256, so recovery is bit-exact.
"""
from __future__ import annotations

import hmac

import numpy as np

from .chaos_encryption import key_check, parse_container, validate_array
from .chaos_generator import ZERO_SALT, build_streams
from .errors import WrongKeyError
from .key_manager import ChaosKey


def decrypt_array(cipher: np.ndarray, key: ChaosKey, salt: bytes = ZERO_SALT) -> np.ndarray:
    """Decrypt an array produced by ``encrypt_array`` with the same key and salt.

    A wrong key does not raise here (the cipher has no authentication); it
    simply yields noise. Use ``decrypt_bytes`` for key verification.
    """
    validate_array(cipher)
    key.validate()
    u = np.ascontiguousarray(cipher).reshape(-1).astype(np.int64)
    n = u.size
    perm, k1, k2 = build_streams(key, salt, n)

    u_next = np.concatenate([u[1:], [0]])
    t = ((u - u_next) - k2.astype(np.int64)) & 0xFF            # undo backward diffusion
    t_prev = np.concatenate([[0], t[:-1]])
    s = ((t - t_prev) - k1.astype(np.int64)) & 0xFF            # undo forward diffusion
    p = np.empty(n, dtype=np.uint8)
    p[perm] = s.astype(np.uint8)                               # undo permutation
    return p.reshape(cipher.shape)


def decrypt_bytes(blob: bytes, key: ChaosKey) -> np.ndarray:
    """Decrypt a container; raises WrongKeyError if the key check tag does not match."""
    cipher, salt, kc = parse_container(blob)
    key.validate()
    if not hmac.compare_digest(kc, key_check(key, salt)):
        raise WrongKeyError("Incorrect key for this encrypted image.")
    return decrypt_array(cipher, key, salt)
