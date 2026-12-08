"""Persistence for experiment records, GUI operation log, tables, CSV and PDF export."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages

from analysis import visualization as viz

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"
EXPORTS_DIR = ROOT / "exports"
EXPERIMENTS_CSV = RESULTS_DIR / "experiments.csv"
OPERATIONS_CSV = RESULTS_DIR / "operations.csv"
ENV_JSON = RESULTS_DIR / "environment.json"

OP_COLUMNS = ["timestamp", "operation", "algorithm", "image", "width", "height", "seconds", "ok", "note"]


# ---------------------------------------------------------------------------
# Experiment records
# ---------------------------------------------------------------------------
def save_experiment(df: pd.DataFrame, env: dict | None = None, path: Path | None = None) -> Path:
    """Append rows to the experiment CSV (creating it if needed)."""
    path = Path(path) if path else EXPERIMENTS_CSV
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        old = pd.read_csv(path)
        df = pd.concat([old, df], ignore_index=True)
    df.to_csv(path, index=False)
    if env:
        ENV_JSON.write_text(json.dumps(env, indent=2), encoding="utf-8")
    return path


def load_experiments(path: Path | None = None) -> pd.DataFrame:
    path = Path(path) if path else EXPERIMENTS_CSV
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def load_environment() -> dict:
    if ENV_JSON.exists():
        return json.loads(ENV_JSON.read_text(encoding="utf-8"))
    return {}


def clear_experiments(path: Path | None = None) -> None:
    path = Path(path) if path else EXPERIMENTS_CSV
    if path.exists():
        path.unlink()


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Statistical table: per (size, algorithm) mean of the measured metrics."""
    if df is None or df.empty:
        return pd.DataFrame()
    d = df.copy()
    d["size"] = d["width"].astype(str) + "x" + d["height"].astype(str)
    cols = ["enc_time_mean", "dec_time_mean", "throughput_enc_mb_s", "throughput_dec_mb_s", "cipher_bytes",
            "entropy_cipher", "corr_h", "corr_v", "corr_d", "npcr", "uaci", "ks_npcr", "peak_mem_mb"]
    cols = [c for c in cols if c in d.columns]
    out = d.groupby(["size", "algorithm"])[cols].mean().reset_index()
    out["images"] = d.groupby(["size", "algorithm"]).size().values
    return out


def comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """Algorithm-level averages used on the Algorithm Comparison page."""
    if df is None or df.empty:
        return pd.DataFrame()
    cols = ["enc_time_mean", "dec_time_mean", "throughput_enc_mb_s", "throughput_dec_mb_s", "overhead_bytes",
            "entropy_cipher", "corr_h", "corr_v", "corr_d", "npcr", "uaci", "ks_npcr", "ks_uaci", "recovered_exact"]
    cols = [c for c in cols if c in df.columns]
    return df.groupby("algorithm")[cols].mean().T.reset_index().rename(columns={"index": "metric"})


def export_csv(df: pd.DataFrame, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p, index=False)
    return p


def _table_page(pdf: PdfPages, title: str, table: pd.DataFrame) -> None:
    fig = viz.new_figure(11, 7.5)
    ax = fig.add_subplot(111)
    ax.axis("off")
    ax.set_title(title, color=viz.TEXT, fontsize=12)
    if table.empty:
        ax.text(0.5, 0.5, "No data", ha="center", color=viz.MUTED)
    else:
        t = table.copy()
        for c in t.columns:
            if t[c].dtype.kind == "f":
                t[c] = t[c].map(lambda v: f"{v:.4g}")
        tb = ax.table(cellText=t.values, colLabels=list(t.columns), loc="center", cellLoc="center")
        tb.auto_set_font_size(False)
        tb.set_fontsize(6)
        tb.scale(1, 1.4)
        for (r, _), cell in tb.get_celld().items():
            cell.set_edgecolor("#334155")
            cell.set_facecolor("#0B1120" if r == 0 else viz.CARD)
            cell.get_text().set_color(viz.TEXT)
    pdf.savefig(fig, facecolor=fig.get_facecolor())


def export_pdf(df: pd.DataFrame, path: str | Path, env: dict | None = None) -> Path:
    """Multi-page PDF: setup, summary table, comparison table and all 8 charts."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    env = env if env is not None else load_environment()
    with PdfPages(p) as pdf:
        fig = viz.new_figure(11, 7.5)
        ax = fig.add_subplot(111)
        ax.axis("off")
        lines = ["CHAOSCRYPT - Experiment Report", "",
                 f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
                 f"Records: {len(df)}   Images: {df['image'].nunique() if 'image' in df else 0}", "",
                 "Experimental conditions:"] + [f"  {k}: {v}" for k, v in env.items()] + [
                 "", "The chaos cipher is an experimental research prototype, not a vetted cryptosystem.",
                 "All values were measured from real runs; statistical metrics are indicators, not proofs."]
        ax.text(0.02, 0.98, "\n".join(lines), va="top", color=viz.TEXT, fontsize=10, family="monospace")
        pdf.savefig(fig, facecolor=fig.get_facecolor())
        _table_page(pdf, "Summary by image size and algorithm", summary_table(df))
        _table_page(pdf, "Algorithm comparison (means over all records)", comparison_table(df))
        for name, builder in viz.CHARTS.items():
            f = builder(df)
            pdf.savefig(f, facecolor=f.get_facecolor())
    return p


# ---------------------------------------------------------------------------
# Operation log (dashboard statistics come from here)
# ---------------------------------------------------------------------------
def log_operation(operation: str, algorithm: str, image: str, width: int, height: int,
                  seconds: float, ok: bool = True, note: str = "") -> None:
    row = pd.DataFrame([{"timestamp": datetime.now().isoformat(timespec="seconds"), "operation": operation,
                         "algorithm": algorithm, "image": image, "width": width, "height": height,
                         "seconds": seconds, "ok": ok, "note": note}], columns=OP_COLUMNS)
    OPERATIONS_CSV.parent.mkdir(parents=True, exist_ok=True)
    row.to_csv(OPERATIONS_CSV, mode="a", header=not OPERATIONS_CSV.exists(), index=False)


def load_operations() -> pd.DataFrame:
    if not OPERATIONS_CSV.exists():
        return pd.DataFrame(columns=OP_COLUMNS)
    return pd.read_csv(OPERATIONS_CSV)


def dashboard_stats() -> dict:
    """All dashboard numbers, computed from the logged operations only."""
    ops = load_operations()
    ok = ops[ops["ok"].astype(str) == "True"] if not ops.empty else ops
    enc, dec = ok[ok["operation"] == "encrypt"], ok[ok["operation"] == "decrypt"]
    return {"encrypted": len(enc), "decrypted": len(dec),
            "avg_enc": float(enc["seconds"].mean()) if len(enc) else None,
            "avg_dec": float(dec["seconds"].mean()) if len(dec) else None,
            "failed": int(len(ops) - len(ok)),
            "by_algorithm": ok.groupby("algorithm")["seconds"].agg(["count", "mean"]).reset_index() if len(ok) else pd.DataFrame(),
            "recent": ops.tail(8).iloc[::-1] if len(ops) else ops, "ops": ops}
