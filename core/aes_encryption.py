"""AES-256-GCM image encryption (standardised authenticated-encryption baseline).

Container layout:  MAGIC(4) | H(4) | W(4) | C(1) | NONCE(12) | CIPHERTEXT || TAG(16)
The first 13 bytes (magic + dimensions) are bound as Associated Data (AAD), so
tampering with the header is detected too.

Nonce policy: 96-bit random nonce from os.urandom for every message, plus a
process-wide registry that refuses to reuse a (key, nonce) pair.  With random
96-bit nonces NIST SP 800-38D limits a single key to 2^32 messages; this tool
processes far fewer.
"""
from __future__ import annotations

import os
import struct

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .chaos_encryption import MAX_PIXELS, validate_array
from .errors import AuthenticationError, ContainerError
from .key_manager import AESKey

MAGIC = b"CCA1"
_AAD_FMT = ">4sIIB"
_AAD_SIZE = struct.calcsize(_AAD_FMT)
NONCE_SIZE = 12
TAG_SIZE = 16
_used_nonces: set[tuple[bytes, bytes]] = set()


def _fresh_nonce(key: AESKey) -> bytes:
    kid = key.fingerprint().encode()
    while True:
        nonce = os.urandom(NONCE_SIZE)
        if (kid, nonce) not in _used_nonces:
            _used_nonces.add((kid, nonce))
            return nonce


def encrypt_array(img: np.ndarray, key: AESKey) -> bytes:
    """Encrypt raw pixels with AES-256-GCM; returns the authenticated container."""
    validate_array(img)
    key.validate()
    c_field = 0 if img.ndim == 2 else img.shape[2]
    aad = struct.pack(_AAD_FMT, MAGIC, img.shape[0], img.shape[1], c_field)
    nonce = _fresh_nonce(key)
    ct = AESGCM(key.to_bytes()).encrypt(nonce, np.ascontiguousarray(img).tobytes(), aad)
    return aad + nonce + ct


def decrypt_bytes(blob: bytes, key: AESKey) -> np.ndarray:
    """Authenticate and decrypt. Raises AuthenticationError on wrong key or modification."""
    key.validate()
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < _AAD_SIZE + NONCE_SIZE + TAG_SIZE:
        raise ContainerError("Encrypted data is empty or truncated.")
    blob = bytes(blob)
    aad = blob[:_AAD_SIZE]
    magic, h, w, c = struct.unpack(_AAD_FMT, aad)
    if magic != MAGIC:
        raise ContainerError("Not a CHAOSCRYPT AES-GCM container (bad magic).")
    if h == 0 or w == 0 or h * w * max(c, 1) > MAX_PIXELS:
        raise ContainerError("Invalid image dimensions in header.")
    nonce = blob[_AAD_SIZE:_AAD_SIZE + NONCE_SIZE]
    try:
        plain = AESGCM(key.to_bytes()).decrypt(nonce, blob[_AAD_SIZE + NONCE_SIZE:], aad)
    except InvalidTag as exc:
        raise AuthenticationError("Authentication failed: wrong key or data was modified.") from exc
    if len(plain) != h * w * max(c, 1):
        raise ContainerError("Decrypted size does not match header dimensions.")
    shape = (h, w) if c == 0 else (h, w, c)
    return np.frombuffer(plain, dtype=np.uint8).reshape(shape).copy()


def analysis_ciphertext(img: np.ndarray, key: AESKey) -> np.ndarray:
    """ANALYSIS ONLY: deterministic AES-GCM ciphertext body shaped like ``img``.

    Uses a fixed all-zero nonce so that two plaintexts (or two keys) can be
    compared for NPCR/UACI/key-sensitivity.  Because this reuses a nonce it is
    never used to produce user-facing encrypted files; ``encrypt_array`` is.
    The 16-byte tag is dropped so the result has exactly the image shape.
    """
    validate_array(img)
    ct = AESGCM(key.to_bytes()).encrypt(bytes(NONCE_SIZE), np.ascontiguousarray(img).tobytes(), None)
    return np.frombuffer(ct[:-TAG_SIZE], dtype=np.uint8).reshape(img.shape).copy()


def ciphertext_as_image(blob: bytes, shape: tuple) -> np.ndarray:
    """Interpret the ciphertext body of a container as an image of ``shape`` (for display/statistics)."""
    body = blob[_AAD_SIZE + NONCE_SIZE:-TAG_SIZE]
    return np.frombuffer(body, dtype=np.uint8).reshape(shape).copy()


def overhead_bytes() -> int:
    """Fixed container overhead added to the plaintext size."""
    return _AAD_SIZE + NONCE_SIZE + TAG_SIZE
