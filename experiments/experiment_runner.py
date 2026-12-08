"""Batch experiment runner: chaos prototype vs AES-256-GCM on identical images.

Every number is measured. Nothing is random or hard-coded except the *inputs*
(synthetic images are seeded and deterministic).

CLI:
    python -m experiments.experiment_runner --sizes 256 512 1024 --trials 5
"""
from __future__ import annotations

import argparse
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import pandas as pd

from analysis import entropy as ent
from analysis import correlation as cor
from analysis import npcr_uaci as dif
from analysis import performance as perf
from core import aes_encryption as aes
from core import chaos_decryption as cdec
from core import chaos_encryption as cenc
from core.chaos_generator import ZERO_SALT
from core.image_processor import make_synthetic, SYNTHETIC_KINDS
from core.key_manager import AESKey, ChaosKey
from experiments import results_manager as rm

ALGORITHMS = ("Chaos", "AES-256-GCM")


def _keygen_time(cls, repeats: int = 200) -> float:
    t0 = time.perf_counter()
    for _ in range(repeats):
        cls.generate()
    return (time.perf_counter() - t0) / repeats


def _aes_flip_bit(key: AESKey) -> AESKey:
    b = bytearray(key.key)
    b[0] ^= 1
    return AESKey(bytes(b))


def run_one(name: str, img: np.ndarray, algorithm: str, trials: int = 5, diff_trials: int = 3) -> dict:
    """Measure one (image, algorithm) pair and return a flat record."""
    h, w = img.shape[:2]
    ch = 1 if img.ndim == 2 else img.shape[2]
    row = {"image": name, "width": w, "height": h, "channels": ch, "algorithm": algorithm, "trials": trials,
           "plain_bytes": int(img.nbytes)}

    if algorithm == "Chaos":
        key = ChaosKey.generate()
        row["keygen_time_ms"] = _keygen_time(ChaosKey) * 1000
        enc_fn = lambda: cenc.encrypt_to_bytes(img, key)
        enc_times, blob = perf.time_call(enc_fn, trials)
        dec_times, rec = perf.time_call(lambda: cdec.decrypt_bytes(blob, key), trials)
        row["peak_mem_mb"] = perf.peak_memory_mb(enc_fn)
        cipher_img = cenc.encrypt_array(img, key, ZERO_SALT)
        analysis_enc = lambda im: cenc.encrypt_array(im, key, ZERO_SALT)
        ks = dif.key_sensitivity(lambda k: cenc.encrypt_array(img, k, ZERO_SALT), key,
                                 lambda k, f, d: k.perturbed(f, d))
        row["overhead_bytes"] = len(blob) - img.nbytes
    else:
        key = AESKey.generate()
        row["keygen_time_ms"] = _keygen_time(AESKey) * 1000
        enc_fn = lambda: aes.encrypt_array(img, key)
        enc_times, blob = perf.time_call(enc_fn, trials)
        dec_times, rec = perf.time_call(lambda: aes.decrypt_bytes(blob, key), trials)
        row["peak_mem_mb"] = perf.peak_memory_mb(enc_fn)
        cipher_img = aes.ciphertext_as_image(blob, img.shape)
        analysis_enc = lambda im: aes.analysis_ciphertext(im, key)
        ks = dif.key_sensitivity(lambda k: aes.analysis_ciphertext(img, k), key,
                                 lambda k, f, d: _aes_flip_bit(k), fields=("keybit0",))
        row["overhead_bytes"] = len(blob) - img.nbytes

    e, d = perf.summarize(enc_times), perf.summarize(dec_times)
    for tag, s in (("enc", e), ("dec", d)):
        for stat in ("mean", "min", "max", "std"):
            row[f"{tag}_time_{stat}"] = s[stat]
    row["throughput_enc_mb_s"] = perf.throughput_mb_s(img.nbytes, e["mean"])
    row["throughput_dec_mb_s"] = perf.throughput_mb_s(img.nbytes, d["mean"])
    row["cipher_bytes"] = len(blob)
    row["recovered_exact"] = int(np.array_equal(rec, img))

    row["entropy_plain"] = ent.shannon_entropy(img)
    row["entropy_cipher"] = ent.shannon_entropy(cipher_img)
    for tag, im in (("plain", img), ("cipher", cipher_img)):
        cs = cor.correlations(im)
        row[f"corr_h{'' if tag == 'cipher' else '_plain'}"] = cs["horizontal"]
        row[f"corr_v{'' if tag == 'cipher' else '_plain'}"] = cs["vertical"]
        row[f"corr_d{'' if tag == 'cipher' else '_plain'}"] = cs["diagonal"]
    dm = dif.differential_metrics(analysis_enc, img, trials=diff_trials)
    row["npcr"], row["uaci"] = dm["npcr"], dm["uaci"]
    row["ks_npcr"] = float(np.mean([v["npcr"] for v in ks.values()]))
    row["ks_uaci"] = float(np.mean([v["uaci"] for v in ks.values()]))
    return row


def run_experiment(images: Iterable[tuple[str, np.ndarray]], algorithms=ALGORITHMS, trials: int = 5,
                   progress: Callable[[float, str], None] | None = None,
                   cancelled: Callable[[], bool] | None = None) -> pd.DataFrame:
    """Run all algorithms on identical images. ``progress(fraction, message)`` is optional."""
    images = list(images)
    if not images:
        raise ValueError("No images selected.")
    run_id = uuid.uuid4().hex[:8]
    stamp = datetime.now().isoformat(timespec="seconds")
    total, done, rows = len(images) * len(algorithms), 0, []
    for name, img in images:
        for algo in algorithms:
            if cancelled and cancelled():
                break
            if progress:
                progress(done / total, f"{algo} on {name}")
            # fewer differential repeats for big images keeps total run time practical
            row = run_one(name, img, algo, trials, diff_trials=3 if img.size < 1_000_000 else 2)
            row.update(run_id=run_id, timestamp=stamp)
            rows.append(row)
            done += 1
    if progress:
        progress(1.0, "Finished")
    return pd.DataFrame(rows)


def benchmark_images(sizes=(256, 512, 1024), kinds=("texture",)) -> list[tuple[str, np.ndarray]]:
    """Deterministic synthetic benchmark set (same arrays for every algorithm)."""
    return [(f"synthetic_{k}_{s}", make_synthetic(k, s, 3, seed=s)) for k in kinds for s in sizes]


def main() -> None:
    ap = argparse.ArgumentParser(description="CHAOSCRYPT experiment runner")
    ap.add_argument("--sizes", type=int, nargs="+", default=[256, 512, 1024])
    ap.add_argument("--kinds", nargs="+", default=["texture", "shapes"], choices=SYNTHETIC_KINDS)
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--fresh", action="store_true", help="delete previous results first")
    args = ap.parse_args()
    if args.fresh:
        rm.clear_experiments()
    imgs = benchmark_images(args.sizes, args.kinds)
    df = run_experiment(imgs, trials=args.trials, progress=lambda f, m: print(f"[{f:5.0%}] {m}", flush=True))
    env = perf.environment_info() | {"trials_per_image": args.trials, "timing": "time.perf_counter, 1 warm-up run",
                                      "memory": "tracemalloc peak (Python/NumPy allocations)",
                                      "images": "deterministic synthetic set (seeded)"}
    rm.save_experiment(df, env)
    from analysis import visualization as viz
    out = rm.RESULTS_DIR / "charts"
    out.mkdir(parents=True, exist_ok=True)
    full = rm.load_experiments()
    for name, builder in viz.CHARTS.items():
        viz.save_figure(builder(full), out / f"{name.lower().replace(' ', '_')}.png")
    rm.export_csv(full, rm.EXPORTS_DIR / "experiment_results.csv")
    rm.export_pdf(full, rm.EXPORTS_DIR / "experiment_report.pdf", env)
    print(rm.summary_table(full).to_string())


if __name__ == "__main__":
    main()
