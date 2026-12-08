"""GUI-independent application logic (fully unit-tested, no Tk imports).

The widgets in gui/*.py call into ``Session``; every encrypt/decrypt that the
user performs is timed and appended to results/operations.csv, which is the
only source for dashboard statistics.
"""
from __future__ import annotations

import os
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from analysis import correlation as cor
from analysis import entropy as ent
from analysis import npcr_uaci as dif
from core import aes_encryption as aes
from core import chaos_decryption as cdec
from core import chaos_encryption as cenc
from core.chaos_generator import ZERO_SALT
from core.errors import ChaosCryptError, ContainerError
from core.image_processor import encoded_png_size, load_image, save_image
from core.key_manager import AESKey, ChaosKey, Key
from experiments import results_manager as rm

ALGO_CHAOS, ALGO_AES = "Chaos", "AES-256-GCM"
ALGORITHMS = (ALGO_CHAOS, ALGO_AES)
EXT = {ALGO_CHAOS: ".ccenc", ALGO_AES: ".ccaes"}


def detect_algorithm(blob: bytes) -> str:
    """Identify the container type from its magic bytes."""
    if blob[:4] == cenc.MAGIC:
        return ALGO_CHAOS
    if blob[:4] == aes.MAGIC:
        return ALGO_AES
    raise ContainerError("Unrecognised encrypted file (not a CHAOSCRYPT container).")


def write_atomic(path: str | Path, data: bytes) -> Path:
    """Write via temp file + os.replace so a crash never leaves a half-written file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    return p


def preview_cipher(blob: bytes) -> np.ndarray:
    """Ciphertext body of a container shaped as an image, for preview only."""
    algo = detect_algorithm(blob)
    try:
        if algo == ALGO_CHAOS:
            return cenc.parse_container(blob)[0]
        _, h, w, c = struct.unpack(aes._AAD_FMT, blob[:aes._AAD_SIZE])
        return aes.ciphertext_as_image(blob, (h, w) if c == 0 else (h, w, c))
    except (ValueError, struct.error) as exc:
        raise ContainerError(f"Cannot preview this file: {exc}") from exc


@dataclass
class EncryptionResult:
    name: str
    algorithm: str
    original: np.ndarray
    cipher_view: np.ndarray
    decrypted: np.ndarray
    blob: bytes
    enc_time: float
    dec_time: float
    original_file_size: int
    cipher_file_size: int
    recovered: bool
    diff: dict
    key_created: bool = False

    @property
    def dims(self) -> str:
        return f"{self.original.shape[1]} x {self.original.shape[0]}"


@dataclass
class Session:
    algorithm: str = ALGO_CHAOS
    chaos_key: ChaosKey | None = None
    aes_key: AESKey | None = None
    original: np.ndarray | None = None
    original_path: Path | None = None
    original_file_size: int = 0
    last: EncryptionResult | None = None
    listeners: list = field(default_factory=list)

    # ---- state ---------------------------------------------------------
    def notify(self) -> None:
        for fn in list(self.listeners):
            fn()

    def get_key(self, algo: str) -> Key | None:
        return self.chaos_key if algo == ALGO_CHAOS else self.aes_key

    def set_key(self, key: Key) -> None:
        if isinstance(key, ChaosKey):
            self.chaos_key = key
        else:
            self.aes_key = key
        self.notify()

    def ensure_key(self, algo: str) -> tuple[Key, bool]:
        """Return the active key, creating an in-memory one if none exists (never saved)."""
        key = self.get_key(algo)
        if key is not None:
            return key, False
        key = ChaosKey.generate() if algo == ALGO_CHAOS else AESKey.generate()
        self.set_key(key)
        return key, True

    def load_original(self, path: str | Path, mode: str = "auto") -> np.ndarray:
        p = Path(path)
        img = load_image(p, mode)
        self.original, self.original_path = img, p
        self.original_file_size = p.stat().st_size
        self.notify()
        return img

    # ---- operations ----------------------------------------------------
    def encrypt_current(self, algo: str | None = None) -> EncryptionResult:
        if self.original is None:
            raise ChaosCryptError("Load an image first.")
        algo = algo or self.algorithm
        img = self.original
        name = self.original_path.name if self.original_path else "image"
        key, created = self.ensure_key(algo)
        try:
            t0 = time.perf_counter()
            blob = cenc.encrypt_to_bytes(img, key) if algo == ALGO_CHAOS else aes.encrypt_array(img, key)
            enc_t = time.perf_counter() - t0
            if algo == ALGO_CHAOS:
                cipher_view = cenc.parse_container(blob)[0]
            else:
                cipher_view = aes.ciphertext_as_image(blob, img.shape)
            # verification decrypt (timed for the comparison panel, not counted as a user decryption)
            t0 = time.perf_counter()
            dec = cdec.decrypt_bytes(blob, key) if algo == ALGO_CHAOS else aes.decrypt_bytes(blob, key)
            dec_t = time.perf_counter() - t0
        except ChaosCryptError as exc:
            rm.log_operation("encrypt", algo, name, img.shape[1], img.shape[0], 0.0, False, str(exc))
            raise
        rm.log_operation("encrypt", algo, name, img.shape[1], img.shape[0], enc_t)
        res = EncryptionResult(
            name=name, algorithm=algo, original=img, cipher_view=cipher_view, decrypted=dec, blob=blob,
            enc_time=enc_t, dec_time=dec_t,
            original_file_size=self.original_file_size or encoded_png_size(img), cipher_file_size=len(blob),
            recovered=bool(np.array_equal(dec, img)), diff=dif.pixel_difference_stats(img, dec), key_created=created)
        self.last = res
        self.notify()
        return res

    def save_encrypted(self, path: str | Path, res: EncryptionResult | None = None) -> Path:
        res = res or self.last
        if res is None:
            raise ChaosCryptError("Nothing to save: encrypt an image first.")
        p = Path(path)
        if p.suffix.lower() != EXT[res.algorithm]:
            p = p.with_suffix(EXT[res.algorithm])
        return write_atomic(p, res.blob)

    def save_cipher_image(self, path: str | Path, res: EncryptionResult | None = None) -> Path:
        res = res or self.last
        if res is None:
            raise ChaosCryptError("Nothing to save: encrypt an image first.")
        return save_image(path, res.cipher_view)

    def decrypt_file(self, path: str | Path, key: Key | None = None) -> tuple[np.ndarray, str, float]:
        """Decrypt a .ccenc/.ccaes file. Returns (image, algorithm, seconds). Errors are logged."""
        p = Path(path)
        if not p.is_file():
            raise ContainerError(f"File not found: {p}")
        blob = p.read_bytes()
        if not blob:
            raise ContainerError("File is empty.")
        algo = detect_algorithm(blob)
        key = key or self.get_key(algo)
        if key is None:
            raise ChaosCryptError(f"No {algo} key loaded. Generate or load the key on the Key Management page.")
        if (algo == ALGO_CHAOS) != isinstance(key, ChaosKey):
            raise ChaosCryptError(f"The loaded key type does not match this {algo} file.")
        t0 = time.perf_counter()
        try:
            img = cdec.decrypt_bytes(blob, key) if algo == ALGO_CHAOS else aes.decrypt_bytes(blob, key)
        except ChaosCryptError as exc:
            rm.log_operation("decrypt", algo, p.name, 0, 0, time.perf_counter() - t0, False, str(exc))
            raise
        secs = time.perf_counter() - t0
        rm.log_operation("decrypt", algo, p.name, img.shape[1], img.shape[0], secs)
        self.notify()
        return img, algo, secs


def security_report(img: np.ndarray, algo: str, key: Key, diff_trials: int = 3) -> dict:
    """Compute every Security Analysis metric for ``img`` under ``algo`` (real computation)."""
    if algo == ALGO_CHAOS:
        cipher = cenc.encrypt_array(img, key, ZERO_SALT)
        enc = lambda im: cenc.encrypt_array(im, key, ZERO_SALT)
        ks = dif.key_sensitivity(lambda k: cenc.encrypt_array(img, k, ZERO_SALT), key,
                                 lambda k, f, d: k.perturbed(f, d))
    else:
        cipher = aes.analysis_ciphertext(img, key)
        enc = lambda im: aes.analysis_ciphertext(im, key)

        def flip(k, f, d):
            b = bytearray(k.key)
            b[0] ^= 1
            return AESKey(bytes(b))
        ks = dif.key_sensitivity(lambda k: aes.analysis_ciphertext(img, k), key, flip, fields=("key bit 0",))
    dm = dif.differential_metrics(enc, img, trials=diff_trials)
    return {
        "algorithm": algo,
        "entropy_plain": ent.shannon_entropy(img), "entropy_cipher": ent.shannon_entropy(cipher),
        "corr_plain": cor.correlations(img), "corr_cipher": cor.correlations(cipher),
        "npcr": dm["npcr"], "uaci": dm["uaci"], "key_sensitivity": ks,
        "pixel_diff": dif.pixel_difference_stats(img, cipher), "cipher": cipher,
    }
