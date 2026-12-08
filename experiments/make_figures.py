"""Generate report figures from REAL encryptions (sample comparison + histograms).

Usage:  python -m experiments.make_figures
Writes PNG files to assets/.  These are algorithm output figures, not GUI screenshots.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from analysis import visualization as viz
from core import aes_encryption as aes
from core import chaos_decryption as cdec
from core import chaos_encryption as cenc
from core.image_processor import make_synthetic
from core.key_manager import AESKey, ChaosKey

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def main(size: int = 256) -> list[Path]:
    ASSETS.mkdir(exist_ok=True)
    img = make_synthetic("shapes", size, 3, seed=7)
    ck, ak = ChaosKey.generate(), AESKey.generate()
    blob_c = cenc.encrypt_to_bytes(img, ck)
    blob_a = aes.encrypt_array(img, ak)
    sets = {
        "chaos": (cenc.parse_container(blob_c)[0], cdec.decrypt_bytes(blob_c, ck)),
        "aes_gcm": (aes.ciphertext_as_image(blob_a, img.shape), aes.decrypt_bytes(blob_a, ak)),
    }
    out = []
    for name, (cipher, dec) in sets.items():
        assert np.array_equal(dec, img)
        fig = viz.histogram_figure({"Original": img, f"Encrypted ({name})": cipher, "Decrypted": dec})
        out.append(Path(viz.save_figure(fig, ASSETS / f"histograms_{name}.png")))
        # image strip: original | encrypted | decrypted
        import matplotlib
        from matplotlib.figure import Figure
        f = Figure(figsize=(9, 3.2), facecolor=viz.CARD)
        for i, (t, im) in enumerate((("Original", img), (f"Encrypted ({name})", cipher), ("Decrypted", dec))):
            ax = f.add_subplot(1, 3, i + 1)
            ax.imshow(im, cmap="gray" if im.ndim == 2 else None)
            ax.set_title(t, color=viz.TEXT, fontsize=10)
            ax.axis("off")
        out.append(Path(viz.save_figure(f, ASSETS / f"comparison_{name}.png")))
    return out


if __name__ == "__main__":
    for p in main():
        print(p)
