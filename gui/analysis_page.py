"""Security Analysis: entropy, correlation, NPCR, UACI, key sensitivity, pixel difference."""
from __future__ import annotations

import customtkinter as ctk
import pandas as pd

from analysis import correlation as cor
from analysis import npcr_uaci as dif
from analysis import visualization as viz
from gui import components as ui
from gui.components import (Banner, Card, DataTable, FigureView, LoadingBar, PageHeader, StatCard, make_button,
                            font, MUTED, TEXT, PRIMARY, SECONDARY, SUCCESS, DANGER)
from gui.controller import ALGORITHMS, security_report
from gui.page import Page

METRIC_HELP = """Metric explanations

Shannon entropy  H = -sum p(i) log2 p(i).  Measures how unpredictable pixel values are. 8 bits/symbol is the maximum for 8-bit data; a cipher image should be very close to 8.

Adjacent-pixel correlation  r = cov(x,y) / (sigma_x sigma_y).  Natural images have r near 1 between neighbouring pixels (horizontal, vertical, diagonal). A cipher image should show r near 0.

NPCR (Number of Pixels Change Rate) = percentage of ciphertext positions that differ when ONE plaintext pixel is changed. Ideal for 8-bit data: about 99.61 %.

UACI (Unified Average Changing Intensity) = mean absolute intensity difference of those two ciphertexts, as a percentage of 255. Ideal for 8-bit data: about 33.46 %.

Key sensitivity = the same plaintext encrypted with two keys that differ by a minimal amount (1e-14 in one chaos parameter, or one bit of the AES key). NPCR/UACI of the two ciphertexts should again be near the ideal values.

Pixel difference analysis = absolute difference between two images (plaintext vs ciphertext, or original vs decrypted). Original vs decrypted must be exactly zero.

IMPORTANT: these are statistical indicators. They cannot prove resistance to cryptographic attacks."""

ATTACKS = """Attack discussion (applies mainly to the chaos prototype)

Known-plaintext attack: with one (plaintext, ciphertext) pair under the same key and salt, the permutation and keystreams are largely recoverable because the diffusion layer is affine over Z_256 and the permutation is fixed for the key/salt. The per-message random salt prevents direct reuse across containers but does not remove the structural weakness.

Chosen-plaintext attack: encrypting an all-zero or a single-impulse image exposes the keystream and the permutation almost directly. The prototype offers no protection against this.

Key-space limitations: the nominal key (4 doubles) looks large, but 64-bit floating-point arithmetic makes the logistic map a finite-state system with periodic orbits, and only parameters in the chaotic window r in [3.9, 4.0) are usable. The effective key space is much smaller than the nominal one.

Key sensitivity: tiny key changes produce completely different ciphertexts (tested above). This is necessary but does not stop structural attacks.

Statistical weaknesses: good entropy/NPCR/UACI/correlation values were measured, but UACI can fall below the ideal because the diffusion is linear; histogram-flatness does not imply security.

Differential attacks: because the diffusion is additive mod 256, differences propagate in a predictable way, so differential cryptanalysis is expected to be effective. AES-GCM, in contrast, is built to resist these attacks, but note its single-pixel NPCR is ~0 by design (counter mode) - integrity comes from the authentication tag."""


class AnalysisPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        PageHeader(self, "Security Analysis", "Experimental statistical metrics computed on the loaded image."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        Banner(self, "These metrics are statistical indicators, not proof of resistance to cryptographic attacks.",
               ui.WARN).grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))

        bar = Card(self)
        bar.grid(row=2, column=0, sticky="ew", padx=30, pady=6)
        row = ctk.CTkFrame(bar.body, fg_color="transparent")
        row.pack(fill="x")
        make_button(row, "Select image...", self.choose, "ghost", 150).pack(side="left", padx=(0, 8))
        self.name = ctk.CTkLabel(row, text="No image selected", font=font(12), text_color=MUTED)
        self.name.pack(side="left", padx=6)
        self.algo = ctk.CTkSegmentedButton(row, values=list(ALGORITHMS), selected_color=PRIMARY)
        self.algo.set(self.session.algorithm)
        self.algo.pack(side="left", padx=12)
        ctk.CTkLabel(row, text="NPCR trials", font=font(11), text_color=MUTED).pack(side="left", padx=(8, 2))
        self.trials = ctk.CTkEntry(row, width=50)
        self.trials.insert(0, "3")
        self.trials.pack(side="left")
        self.btn = make_button(row, "Run analysis", self.run, "primary", 140)
        self.btn.pack(side="left", padx=12)
        self.loading = LoadingBar(bar.body)
        self.loading.pack(fill="x", pady=(8, 0))

        cards = ctk.CTkFrame(self, fg_color="transparent")
        cards.grid(row=3, column=0, sticky="ew", padx=24)
        cards.columnconfigure((0, 1, 2, 3), weight=1, uniform="s")
        self.stat = {
            "H": StatCard(cards, "Cipher entropy", accent=PRIMARY), "r": StatCard(cards, "Mean |correlation|", accent=SECONDARY),
            "N": StatCard(cards, "NPCR", accent=SUCCESS), "U": StatCard(cards, "UACI", accent=DANGER)}
        for i, c in enumerate(self.stat.values()):
            c.grid(row=0, column=i, sticky="nsew", padx=6, pady=6)

        t = Card(self, "Metric values")
        t.grid(row=4, column=0, sticky="ew", padx=30, pady=6)
        self.table = DataTable(t.body, height=9)
        self.table.pack(fill="x")
        ks = Card(self, "Key sensitivity (same image, minimally different key)")
        ks.grid(row=5, column=0, sticky="ew", padx=30, pady=6)
        self.ks_table = DataTable(ks.body, height=4)
        self.ks_table.pack(fill="x")
        sc = Card(self, "Adjacent-pixel scatter (horizontal neighbours, first channel)")
        sc.grid(row=6, column=0, sticky="ew", padx=30, pady=6)
        self.view = FigureView(sc.body)
        self.view.pack(fill="both", expand=True)
        self.view.set_figure(viz.empty_figure("Run the analysis to see the scatter plots"))

        for r, text in ((7, METRIC_HELP), (8, ATTACKS)):
            card = Card(self, "Metric explanations" if r == 7 else "Attacks and limitations")
            card.grid(row=r, column=0, sticky="ew", padx=30, pady=6)
            box = ctk.CTkTextbox(card.body, height=330, fg_color="#0F172A", text_color=TEXT, font=font(12), wrap="word")
            box.pack(fill="x")
            box.insert("1.0", text)
            box.configure(state="disabled")
        ctk.CTkFrame(self, height=20, fg_color="transparent").grid(row=9, column=0)

    def on_show(self) -> None:
        self.algo.set(self.session.algorithm)
        if self.session.original is not None:
            nm = self.session.original_path.name if self.session.original_path else "image"
            self.name.configure(text=nm)

    def choose(self) -> None:
        p = ui.ask_open("Select an image")
        if p:
            try:
                self.session.load_original(p)
            except Exception as exc:  # noqa: BLE001
                ui.error("Cannot open image", str(exc))
                return
            self.on_show()

    def run(self) -> None:
        if self._busy:
            return
        if self.session.original is None:
            ui.warn("No image", "Select an image first.")
            return
        try:
            n = max(1, min(20, int(self.trials.get())))
        except ValueError:
            ui.warn("Invalid input", "NPCR trials must be an integer between 1 and 20.")
            return
        algo, img = self.algo.get(), self.session.original
        key, _ = self.session.ensure_key(algo)
        self._busy = True
        self.btn.configure(state="disabled")
        self.loading.start(f"Analysing with {algo} (this encrypts the image several times)...")
        ui.run_async(self, lambda: security_report(img, algo, key, n), self._done, self._failed)

    def _failed(self, exc):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        ui.error("Analysis failed", str(exc))

    def _done(self, r):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Done")
        cp, cc = r["corr_plain"], r["corr_cipher"]
        mean_abs = sum(abs(v) for v in cc.values()) / 3
        self.stat["H"].set(f"{r['entropy_cipher']:.4f}", "ideal 8.0000")
        self.stat["r"].set(f"{mean_abs:.4f}", "ideal 0")
        aes_note = " - ~0 is expected for AES-GCM (counter mode)" if r["algorithm"] == "AES-256-GCM" else ""
        self.stat["N"].set(f"{r['npcr']:.3f} %", f"ideal {dif.IDEAL_NPCR:.2f} %{aes_note}")
        self.stat["U"].set(f"{r['uaci']:.3f} %", f"ideal {dif.IDEAL_UACI:.2f} %{aes_note}")
        pd_ = r["pixel_diff"]
        rows = [
            ("Shannon entropy (bits)", f"{r['entropy_plain']:.4f}", f"{r['entropy_cipher']:.4f}", "8.0"),
            ("Horizontal correlation", f"{cp['horizontal']:.4f}", f"{cc['horizontal']:.4f}", "0"),
            ("Vertical correlation", f"{cp['vertical']:.4f}", f"{cc['vertical']:.4f}", "0"),
            ("Diagonal correlation", f"{cp['diagonal']:.4f}", f"{cc['diagonal']:.4f}", "0"),
            ("NPCR (%)", "-", f"{r['npcr']:.4f}", f"{dif.IDEAL_NPCR}"),
            ("UACI (%)", "-", f"{r['uaci']:.4f}", f"{dif.IDEAL_UACI}"),
            ("Pixel diff plain vs cipher (mean |d|)", "-", f"{pd_['mean_abs_diff']:.3f}", "image-dependent (85.3 only if both are uniform random)"),
            ("Pixel diff plain vs cipher (differing px)", "-", f"{pd_['differing_pixels']:,}", "-"),
        ]
        self.table.set_dataframe(pd.DataFrame(rows, columns=["Metric", "Plaintext", "Ciphertext", "Ideal"]))
        self.ks_table.set_dataframe(pd.DataFrame(
            [(k, f"{v['npcr']:.4f}", f"{v['uaci']:.4f}") for k, v in r["key_sensitivity"].items()],
            columns=["Perturbed key field", "NPCR (%)", "UACI (%)"]))
        self.view.set_figure(self._scatter(self.session.original, r["cipher"]))

    @staticmethod
    def _scatter(plain, cipher):
        fig = viz.new_figure(9, 3.4)
        for i, (name, im) in enumerate((("Plaintext", plain), ("Ciphertext", cipher))):
            ax = fig.add_subplot(1, 2, i + 1)
            plane = im if im.ndim == 2 else im[:, :, 0]
            x, y = cor.adjacent_pairs(plane, "horizontal", 3000)
            ax.scatter(x, y, s=2, color=viz.CHAOS_C if i else viz.AES_C, alpha=0.6)
            ax.set_xlim(0, 255)
            ax.set_ylim(0, 255)
            viz.style_axes(ax, f"{name}: r = {cor.correlation_coefficient(x, y):.4f}", "pixel (x, y)", "neighbour (x+1, y)")
        fig.tight_layout()
        return fig
