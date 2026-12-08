"""Image I/O, validation, synthetic test-image generation and preview helpers."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .errors import ImageError

SUPPORTED_EXT = {".png", ".bmp", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}
MAX_PIXELS = 100_000_000


def _normalise(arr: np.ndarray | None, mode: str) -> np.ndarray:
    """Convert a decoded OpenCV array to uint8 gray (H,W) or RGB (H,W,3)."""
    if arr is None or arr.size == 0:
        raise ImageError("File could not be decoded as an image.")
    if arr.dtype != np.uint8:                       # 16-bit etc. -> 8-bit
        arr = cv2.normalize(arr, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    if arr.ndim == 3 and arr.shape[2] == 4:         # drop alpha (documented)
        arr = arr[:, :, :3]
    if arr.ndim == 3 and arr.shape[2] == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
    if mode == "gray" and arr.ndim == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    elif mode == "rgb" and arr.ndim == 2:
        arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
    if arr.shape[0] * arr.shape[1] > MAX_PIXELS:
        raise ImageError("Image is too large.")
    return np.ascontiguousarray(arr)


def load_image_bytes(data: bytes, mode: str = "auto") -> np.ndarray:
    """Decode image bytes. mode: 'auto' (keep gray/RGB), 'gray' or 'rgb'."""
    if not data:
        raise ImageError("Image data is empty.")
    arr = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    return _normalise(arr, mode)


def load_image(path: str | Path, mode: str = "auto") -> np.ndarray:
    """Load an image file as uint8 gray (H,W) or RGB (H,W,3)."""
    p = Path(path)
    if not p.is_file():
        raise ImageError(f"File not found: {p}")
    if p.stat().st_size == 0:
        raise ImageError("File is empty.")
    if p.suffix.lower() not in SUPPORTED_EXT:
        raise ImageError(f"Unsupported file format '{p.suffix}'. Supported: {sorted(SUPPORTED_EXT)}")
    return load_image_bytes(p.read_bytes(), mode)


def save_image(path: str | Path, arr: np.ndarray) -> Path:
    """Save gray/RGB uint8 array losslessly (PNG/BMP/TIFF by extension, default PNG)."""
    p = Path(path)
    if p.suffix.lower() not in {".png", ".bmp", ".tif", ".tiff"}:
        p = p.with_suffix(".png")
    out = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if arr.ndim == 3 and arr.shape[2] == 3 else arr
    ok, buf = cv2.imencode(p.suffix, out)
    if not ok:
        raise ImageError("Could not encode image.")
    p.parent.mkdir(parents=True, exist_ok=True)
    buf.tofile(str(p))
    return p


def encoded_png_size(arr: np.ndarray) -> int:
    """Size in bytes of the lossless PNG encoding (used as 'file size')."""
    out = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if arr.ndim == 3 and arr.shape[2] == 3 else arr
    ok, buf = cv2.imencode(".png", out)
    return int(buf.size) if ok else 0


def to_pil(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(arr)


def fit_preview(arr: np.ndarray, max_w: int, max_h: int, zoom: float = 1.0) -> Image.Image:
    """PIL preview scaled to fit the box, then multiplied by ``zoom``."""
    img = to_pil(arr)
    scale = min(max_w / img.width, max_h / img.height) * zoom
    size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
    return img.resize(size, Image.NEAREST if scale > 1 else Image.LANCZOS)


# ---------------------------------------------------------------------------
# Synthetic dataset (deterministic, no external licensing)
# ---------------------------------------------------------------------------
def _smooth_noise(rng: np.random.Generator, h: int, w: int, c: int) -> np.ndarray:
    """Multi-scale smooth noise -> strongly correlated, photo-like content."""
    acc = np.zeros((h, w, c), dtype=np.float32)
    for k, amp in ((4, 1.0), (8, 0.5), (16, 0.25), (32, 0.12)):
        small = rng.random((k, k, c), dtype=np.float32)
        acc += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC).reshape(h, w, c)
    acc -= acc.min()
    return acc / max(float(acc.max()), 1e-6)


def make_synthetic(kind: str, size: int, channels: int = 3, seed: int = 0) -> np.ndarray:
    """Generate a deterministic synthetic test image (size x size)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / max(size - 1, 1)
    if kind == "gradient":
        base = np.stack([xx, yy, (xx + yy) / 2], axis=-1)
    elif kind == "checker":
        n = max(size // 16, 2)
        chk = (((xx * n).astype(int) + (yy * n).astype(int)) % 2).astype(np.float32)
        base = np.stack([chk, 1 - chk, chk * 0.5 + 0.25], axis=-1)
    elif kind == "shapes":
        canvas = np.full((size, size, 3), 30, dtype=np.uint8)
        cv2.circle(canvas, (size // 3, size // 3), size // 5, (220, 60, 60), -1)
        cv2.rectangle(canvas, (size // 2, size // 2), (size - size // 8, size - size // 6), (60, 200, 90), -1)
        cv2.line(canvas, (0, size - 1), (size - 1, 0), (240, 240, 80), max(size // 64, 1))
        base = canvas.astype(np.float32) / 255.0
    elif kind == "texture":
        base = _smooth_noise(rng, size, size, 3)
    elif kind == "uniform":
        base = np.full((size, size, 3), 0.5, dtype=np.float32)
    elif kind == "noise":
        base = rng.random((size, size, 3), dtype=np.float32)
    else:
        raise ValueError(f"Unknown synthetic kind: {kind}")
    img = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    if channels == 1:
        img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    return np.ascontiguousarray(img)


SYNTHETIC_KINDS = ["gradient", "checker", "shapes", "texture", "uniform", "noise"]


def generate_dataset(folder: str | Path, sizes=(256, 512, 1024), kinds=SYNTHETIC_KINDS[:4]) -> list[Path]:
    """Write the synthetic benchmark set to ``folder``; returns created paths."""
    out = []
    for kind in kinds:
        for s in sizes:
            out.append(save_image(Path(folder) / f"synthetic_{kind}_{s}.png",
                                  make_synthetic(kind, s, 3, seed=s)))
    return out
