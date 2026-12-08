"""Matplotlib figure builders (GUI-embeddable ``Figure`` objects, no pyplot state).

Every chart is built from a pandas DataFrame of *measured* experiment records
or from actual image arrays - no values are generated here.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

BG, CARD, TEXT, MUTED = "#0B1120", "#1E293B", "#F8FAFC", "#94A3B8"
CHAOS_C, AES_C, GOOD_C = "#06B6D4", "#8B5CF6", "#10B981"
ALGO_COLORS = {"Chaos": CHAOS_C, "AES-256-GCM": AES_C}


def new_figure(w: float = 6.0, h: float = 3.6) -> Figure:
    fig = Figure(figsize=(w, h), dpi=100, facecolor=CARD)
    FigureCanvasAgg(fig)
    return fig


def style_axes(ax, title: str = "", xlabel: str = "", ylabel: str = "") -> None:
    ax.set_facecolor(CARD)
    ax.set_title(title, color=TEXT, fontsize=10, pad=8)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=8)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=8)
    ax.tick_params(colors=MUTED, labelsize=8)
    for s in ax.spines.values():
        s.set_color("#334155")
    ax.grid(True, color="#334155", alpha=0.35, linewidth=0.6)


def save_figure(fig: Figure, path) -> str:
    fig.savefig(str(path), dpi=150, facecolor=fig.get_facecolor(), bbox_inches="tight")
    return str(path)


def empty_figure(message: str = "No experiment data yet") -> Figure:
    fig = new_figure()
    ax = fig.add_subplot(111)
    ax.set_facecolor(CARD)
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", color=MUTED, fontsize=11)
    return fig


# ---------------------------------------------------------------------------
# Histograms
# ---------------------------------------------------------------------------
def histogram_figure(images: dict[str, np.ndarray], w: float = 9.0, h: float = 3.0) -> Figure:
    """One subplot per image: RGB (or gray) 256-bin histograms side by side."""
    fig = new_figure(w, h)
    n = max(len(images), 1)
    for i, (name, img) in enumerate(images.items()):
        ax = fig.add_subplot(1, n, i + 1)
        if img.ndim == 2:
            ax.hist(img.ravel(), bins=256, range=(0, 256), color="#CBD5E1", alpha=0.9)
        else:
            for c, col in enumerate(("#EF4444", "#10B981", "#3B82F6")):
                ax.hist(img[:, :, c].ravel(), bins=256, range=(0, 256), color=col, alpha=0.55, histtype="stepfilled")
        style_axes(ax, name, "Pixel value", "Count" if i == 0 else "")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Experiment charts
# ---------------------------------------------------------------------------
def _by_size(df: pd.DataFrame, col: str) -> pd.DataFrame:
    d = df.copy()
    d["size"] = d["width"].astype(str) + "x" + d["height"].astype(str)
    return d.groupby(["size", "algorithm"], as_index=False)[col].mean()


def _grouped_bar(df: pd.DataFrame, col: str, title: str, ylabel: str, log: bool = False) -> Figure:
    if df is None or df.empty or col not in df:
        return empty_figure()
    g = _by_size(df, col)
    sizes = sorted(g["size"].unique(), key=lambda s: int(s.split("x")[0]) * int(s.split("x")[1]))
    algos = [a for a in ("Chaos", "AES-256-GCM") if a in set(g["algorithm"])]
    fig = new_figure()
    ax = fig.add_subplot(111)
    width = 0.8 / max(len(algos), 1)
    x = np.arange(len(sizes))
    for i, a in enumerate(algos):
        vals = [g[(g["size"] == s) & (g["algorithm"] == a)][col].mean() for s in sizes]
        bars = ax.bar(x + i * width - 0.4 + width / 2, vals, width, label=a, color=ALGO_COLORS[a])
        for b, v in zip(bars, vals):
            if np.isfinite(v):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:.3g}", ha="center",
                        va="bottom", color=TEXT, fontsize=7)
    ax.set_xticks(x)
    ax.set_xticklabels(sizes)
    if log:
        ax.set_yscale("log")
    style_axes(ax, title, "Image size", ylabel)
    ax.legend(facecolor=CARD, edgecolor="#334155", labelcolor=TEXT, fontsize=8)
    fig.tight_layout()
    return fig


def chart_encryption_time(df): return _grouped_bar(df, "enc_time_mean", "Encryption time comparison", "Seconds (mean)", log=True)
def chart_decryption_time(df): return _grouped_bar(df, "dec_time_mean", "Decryption time comparison", "Seconds (mean)", log=True)
def chart_entropy(df): return _grouped_bar(df, "entropy_cipher", "Ciphertext entropy comparison", "Bits / symbol (ideal 8)")
def chart_throughput(df): return _grouped_bar(df, "throughput_enc_mb_s", "Encryption throughput comparison", "MB/s", log=True)


def chart_correlation(df: pd.DataFrame) -> Figure:
    """Mean |ciphertext correlation| per direction and algorithm."""
    cols = ["corr_h", "corr_v", "corr_d"]
    if df is None or df.empty or not set(cols) <= set(df.columns):
        return empty_figure()
    fig = new_figure()
    ax = fig.add_subplot(111)
    algos = [a for a in ("Chaos", "AES-256-GCM") if a in set(df["algorithm"])]
    width, x = 0.8 / max(len(algos), 1), np.arange(3)
    for i, a in enumerate(algos):
        vals = [df[df["algorithm"] == a][c].abs().mean() for c in cols]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width, label=a, color=ALGO_COLORS[a])
    ax.set_xticks(x)
    ax.set_xticklabels(["Horizontal", "Vertical", "Diagonal"])
    style_axes(ax, "Ciphertext adjacent-pixel correlation (|r|, ideal 0)", "Direction", "|r|")
    ax.legend(facecolor=CARD, edgecolor="#334155", labelcolor=TEXT, fontsize=8)
    fig.tight_layout()
    return fig


def _ideal_bar(df, col, title, ideal):
    fig = _grouped_bar(df, col, title, "%")
    if fig.axes and df is not None and not df.empty and col in df:
        fig.axes[0].axhline(ideal, color=GOOD_C, linestyle="--", linewidth=1, label=f"Ideal {ideal:.2f}%")
        fig.axes[0].legend(facecolor=CARD, edgecolor="#334155", labelcolor=TEXT, fontsize=8)
    return fig


def chart_npcr(df): return _ideal_bar(df, "npcr", "NPCR comparison (single-pixel change)", 99.6094)
def chart_uaci(df): return _ideal_bar(df, "uaci", "UACI comparison (single-pixel change)", 33.4635)


def chart_size_vs_time(df: pd.DataFrame) -> Figure:
    """Image size (pixels) vs mean encryption/decryption time, one line per algorithm."""
    if df is None or df.empty:
        return empty_figure()
    d = df.copy()
    d["pixels"] = d["width"] * d["height"]
    fig = new_figure()
    ax = fig.add_subplot(111)
    for a in [a for a in ("Chaos", "AES-256-GCM") if a in set(d["algorithm"])]:
        g = d[d["algorithm"] == a].groupby("pixels")[["enc_time_mean", "dec_time_mean"]].mean().sort_index()
        ax.plot(g.index, g["enc_time_mean"], "o-", color=ALGO_COLORS[a], label=f"{a} encrypt")
        ax.plot(g.index, g["dec_time_mean"], "s--", color=ALGO_COLORS[a], alpha=0.7, label=f"{a} decrypt")
    ax.set_xscale("log")
    ax.set_yscale("log")
    style_axes(ax, "Image size vs processing time", "Pixels (log)", "Seconds (log)")
    ax.legend(facecolor=CARD, edgecolor="#334155", labelcolor=TEXT, fontsize=7)
    fig.tight_layout()
    return fig


CHARTS = {
    "Encryption Time": chart_encryption_time,
    "Decryption Time": chart_decryption_time,
    "Entropy": chart_entropy,
    "Correlation": chart_correlation,
    "NPCR": chart_npcr,
    "UACI": chart_uaci,
    "Size vs Time": chart_size_vs_time,
    "Throughput": chart_throughput,
}
