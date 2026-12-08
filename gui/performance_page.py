"""Performance Evaluation: timing, throughput, memory and sizes for 256/512/1024 images."""
from __future__ import annotations

import customtkinter as ctk
import pandas as pd

from analysis import performance as perf
from analysis import visualization as viz
from experiments import experiment_runner as er
from experiments import results_manager as rm
from gui import components as ui
from gui.components import (Banner, Card, DataTable, FigureView, InfoGrid, LoadingBar, PageHeader, make_button,
                            font, MUTED, TEXT, PRIMARY)
from gui.page import Page


class PerformancePage(Page):
    SIZES = (256, 512, 1024)

    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        self._progress = {"f": 0.0, "m": ""}
        PageHeader(self, "Performance Evaluation",
                   "Measured encryption/decryption time, throughput, memory and size for identical images."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        Banner(self, "The 1024x1024 chaos run takes about a minute or more because the logistic map is iterated "
                     "in pure Python. Nothing is estimated or hard-coded: wait for the measurement to finish.",
               ui.WARN).grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))

        c = Card(self, "Benchmark setup")
        c.grid(row=2, column=0, sticky="ew", padx=30, pady=6)
        row = ctk.CTkFrame(c.body, fg_color="transparent")
        row.pack(fill="x")
        self.size_vars = {}
        for s in self.SIZES:
            v = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(row, text=f"{s}x{s}", variable=v, fg_color=PRIMARY).pack(side="left", padx=8)
            self.size_vars[s] = v
        ctk.CTkLabel(row, text="Trials", font=font(11), text_color=MUTED).pack(side="left", padx=(16, 2))
        self.trials = ctk.CTkEntry(row, width=50)
        self.trials.insert(0, "5")
        self.trials.pack(side="left")
        self.btn = make_button(row, "Run benchmark", self.run, "primary", 150)
        self.btn.pack(side="left", padx=16)
        self.loading = LoadingBar(c.body)
        self.loading.pack(fill="x", pady=(8, 0))

        t = Card(self, "Results (mean / min / max / std over trials)")
        t.grid(row=3, column=0, sticky="ew", padx=30, pady=6)
        self.table = DataTable(t.body, height=7)
        self.table.pack(fill="x")

        for r, (title, attr) in enumerate((("Encryption / decryption time vs image size", "view_time"),
                                           ("Throughput", "view_tp")), start=4):
            card = Card(self, title)
            card.grid(row=r, column=0, sticky="ew", padx=30, pady=6)
            setattr(self, attr, FigureView(card.body))
            getattr(self, attr).pack(fill="both", expand=True)

        e = Card(self, "Experimental conditions")
        e.grid(row=6, column=0, sticky="ew", padx=30, pady=(6, 24))
        self.env = InfoGrid(e.body, ["python", "platform", "processor", "numpy", "opencv", "cryptography", "pandas",
                                     "timing", "memory", "images"])
        self.env.pack(fill="x")
        self._set_env({**perf.environment_info(), "timing": "time.perf_counter, 1 warm-up run discarded",
                       "memory": "tracemalloc peak of one encryption (Python/NumPy allocations only)",
                       "images": "deterministic synthetic 'texture' images, same arrays for both algorithms"})

    def _set_env(self, env: dict) -> None:
        for k in self.env.values:
            self.env.set(k, str(env.get(k, "-")))

    def on_show(self) -> None:
        self.show(rm.load_experiments())

    def run(self) -> None:
        if self._busy:
            return
        sizes = [s for s, v in self.size_vars.items() if v.get()]
        if not sizes:
            ui.warn("No size selected", "Select at least one image size.")
            return
        try:
            trials = max(2, min(30, int(self.trials.get())))
        except ValueError:
            ui.warn("Invalid input", "Trials must be an integer between 2 and 30.")
            return
        self._busy = True
        self._progress = {"f": 0.0, "m": "Starting..."}
        self.btn.configure(state="disabled")
        self.loading.progress(0.0, "Starting...")

        def work():
            imgs = er.benchmark_images(sizes, ("texture",))
            return er.run_experiment(imgs, trials=trials, progress=lambda f, m: self._progress.update(f=f, m=m))

        ui.run_async(self, work, lambda df: self._done(df, trials), self._failed,
                     on_tick=lambda: self.loading.progress(self._progress["f"], self._progress["m"]))

    def _failed(self, exc):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        ui.error("Benchmark failed", str(exc))

    def _done(self, df, trials):
        self._busy = False
        self.btn.configure(state="normal")
        env = perf.environment_info() | {"timing": "time.perf_counter, 1 warm-up run discarded",
                                         "memory": "tracemalloc peak of one encryption (Python/NumPy allocations only)",
                                         "images": "deterministic synthetic 'texture' images", "trials_per_image": trials}
        rm.save_experiment(df, env)
        self._set_env(env)
        self.loading.stop("Done - saved to experiment records")
        self.show(df)

    def show(self, df: pd.DataFrame) -> None:
        if df is None or df.empty:
            self.table.set_dataframe(pd.DataFrame())
        else:
            d = df.copy()
            d["size"] = d["width"].astype(str) + "x" + d["height"].astype(str)
            cols = ["size", "algorithm", "enc_time_mean", "enc_time_min", "enc_time_max", "enc_time_std",
                    "dec_time_mean", "dec_time_min", "dec_time_max", "dec_time_std", "keygen_time_ms",
                    "throughput_enc_mb_s", "throughput_dec_mb_s", "peak_mem_mb", "plain_bytes", "cipher_bytes"]
            self.table.set_dataframe(d.groupby(["size", "algorithm"], as_index=False)[cols[2:]].mean()
                                     .sort_values(["size", "algorithm"]))
        self.view_time.set_figure(viz.chart_size_vs_time(df))
        self.view_tp.set_figure(viz.chart_throughput(df))
