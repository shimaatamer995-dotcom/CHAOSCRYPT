"""Algorithm Comparison: measured tables/charts plus an honest qualitative comparison."""
from __future__ import annotations

import customtkinter as ctk
import pandas as pd

from analysis import visualization as viz
from analysis.performance import environment_info
from core.aes_encryption import overhead_bytes as aes_overhead
from core.chaos_encryption import HEADER_SIZE
from experiments import experiment_runner as er
from experiments import results_manager as rm
from gui import components as ui
from gui.components import (Banner, Card, DataTable, FigureView, LoadingBar, PageHeader, make_button, font, MUTED,
                            TEXT, PRIMARY)
from gui.page import Page

QUALITATIVE = pd.DataFrame([
    ("Standardisation", "None - experimental research design", "FIPS 197 (AES) + NIST SP 800-38D (GCM)"),
    ("Integrity protection", "None. Only a key-check tag; modified ciphertext decrypts to damaged pixels",
     "Yes - 128-bit GCM authentication tag (also covers header)"),
    ("Key", "4 float64 parameters (nominal space large, effective space limited by float precision)",
     "256 random bits from the OS CSPRNG"),
    ("Per-message randomness", "16-byte public salt perturbs initial values", "96-bit random nonce, never reused"),
    ("Ciphertext overhead", f"+{HEADER_SIZE} bytes header",
     f"+{aes_overhead()} bytes (header + nonce + tag)"),
    ("Known weaknesses", "Affine diffusion mod 256 and fixed permutation per key/salt: known-/chosen-plaintext "
                         "attacks; floating-point periodicity; no security proof",
     "None known for correct use; limited to 2^32 random-nonce messages per key"),
    ("Single-pixel avalanche (NPCR/UACI)", "High by design (two-pass diffusion)",
     "Near zero by design: GCM is counter-mode, a plaintext bit flips one ciphertext bit (the tag changes)"),
], columns=["Attribute", "Chaos prototype", "AES-256-GCM"])

EXPLANATION = (
    "Custom research algorithm vs standardised authenticated encryption\n\n"
    "AES-256-GCM is a public standard that has been analysed by the global cryptographic community for decades; "
    "its security reduces to well-studied assumptions and it provides confidentiality AND integrity.\n\n"
    "The chaos prototype is a new design with no security proof and no comparable public cryptanalysis. Good "
    "statistics (entropy, NPCR, UACI, low correlation) are NECESSARY indicators but not SUFFICIENT evidence of "
    "security: a cipher can have excellent statistics and still be broken by a known-plaintext attack. Any "
    "comparison of speed or statistics below is a measurement on this machine, not a claim that either "
    "algorithm is 'better' overall."
)


class ComparisonPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        PageHeader(self, "Algorithm Comparison",
                   "Chaos prototype vs AES-256-GCM on identical images. All numeric values are measured."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        Banner(self, "No superiority claim is made. Speed and statistics are only part of the picture; security "
                     "assurance and integrity protection are not captured by these numbers.", ui.PRIMARY
               ).grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))

        run = Card(self, "Live comparison")
        run.grid(row=2, column=0, sticky="ew", padx=30, pady=6)
        row = ctk.CTkFrame(run.body, fg_color="transparent")
        row.pack(fill="x")
        self.btn = make_button(row, "Run on loaded image (or 256x256 synthetic)", self.run_live, "primary", 340)
        self.btn.pack(side="left")
        self.loading = LoadingBar(row)
        self.loading.pack(side="left", fill="x", expand=True, padx=12)
        self.live_table = DataTable(run.body, height=4)
        self.live_table.pack(fill="x", pady=(8, 0))

        meas = Card(self, "Measured results (averages over all saved experiment records)")
        meas.grid(row=3, column=0, sticky="ew", padx=30, pady=6)
        self.table = DataTable(meas.body, height=13)
        self.table.pack(fill="x")

        ch = Card(self, "Chart")
        ch.grid(row=4, column=0, sticky="ew", padx=30, pady=6)
        self.chart_choice = ctk.CTkOptionMenu(ch.body, values=list(viz.CHARTS), command=lambda v: self.draw(),
                                              fg_color=ui.BORDER, button_color=PRIMARY)
        self.chart_choice.pack(anchor="w")
        self.view = FigureView(ch.body)
        self.view.pack(fill="both", expand=True, pady=6)

        q = Card(self, "Qualitative comparison (design facts, not measurements)")
        q.grid(row=5, column=0, sticky="ew", padx=30, pady=6)
        t = DataTable(q.body, height=7)
        t.pack(fill="x")
        t.set_dataframe(QUALITATIVE)
        t.tree.column("Attribute", width=190)
        for c in ("Chaos prototype", "AES-256-GCM"):
            t.tree.column(c, width=420, anchor="w")
        box = ctk.CTkTextbox(q.body, height=210, fg_color="#0F172A", text_color=TEXT, font=font(12), wrap="word")
        box.pack(fill="x", pady=(10, 0))
        box.insert("1.0", EXPLANATION)
        box.configure(state="disabled")
        ctk.CTkFrame(self, height=20, fg_color="transparent").grid(row=6, column=0)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        df = rm.load_experiments()
        table = rm.comparison_table(df)
        self.table.set_dataframe(table)
        self.draw()

    def draw(self) -> None:
        self.view.set_figure(viz.CHARTS[self.chart_choice.get()](rm.load_experiments()))

    def run_live(self) -> None:
        if self._busy:
            return
        s = self.session
        if s.original is not None:
            name, img = (s.original_path.name if s.original_path else "loaded image"), s.original
        else:
            name, img = er.benchmark_images((256,), ("texture",))[0]
        self._busy = True
        self.btn.configure(state="disabled")
        self.loading.start(f"Measuring both algorithms on {name}...")
        ui.run_async(self, lambda: er.run_experiment([(name, img)], trials=3), self._done, self._failed)

    def _failed(self, exc):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        ui.error("Comparison failed", str(exc))

    def _done(self, df):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Done - result saved to experiment records")
        rm.save_experiment(df, environment_info())
        show = df[["algorithm", "enc_time_mean", "dec_time_mean", "throughput_enc_mb_s", "cipher_bytes",
                   "entropy_cipher", "npcr", "uaci", "recovered_exact"]]
        self.live_table.set_dataframe(show)
        self.refresh()
