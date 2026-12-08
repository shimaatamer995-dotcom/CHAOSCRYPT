"""Histogram Analysis: RGB histograms of original, encrypted and decrypted images."""
from __future__ import annotations

import customtkinter as ctk
import pandas as pd

from analysis import entropy as ent
from analysis import visualization as viz
from gui import components as ui
from gui.components import (Banner, Card, DataTable, FigureView, LoadingBar, PageHeader, make_button, font, MUTED,
                            TEXT, PRIMARY)
from gui.page import Page

HELP = (
    "How to read the histograms: a natural image has a clumpy, uneven histogram that reveals its content. "
    "A good cipher image has a flat, near-uniform histogram in every channel, so the pixel distribution leaks "
    "nothing obvious. The chi-square statistic measures the distance from uniformity (values below ~293.25, the 5% "
    "critical value for 255 degrees of freedom, do not reject uniformity). The decrypted histogram must be "
    "identical to the original. A flat histogram is a necessary statistical property, not proof of security."
)


class HistogramPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        self.fig = None
        PageHeader(self, "Histogram Analysis",
                   "Compare the pixel-value distributions of the original, encrypted and decrypted images."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=24)
        self.btn = make_button(bar, "Encrypt loaded image and analyse", self.run, "primary", 280)
        self.btn.pack(side="left")
        self.loading = LoadingBar(bar)
        self.loading.pack(side="left", fill="x", expand=True, padx=12)
        self.status = ctk.CTkLabel(self, text="", font=font(12), text_color=MUTED, anchor="w")
        self.status.grid(row=2, column=0, sticky="ew", padx=26, pady=4)

        fc = Card(self, "Histograms")
        fc.grid(row=3, column=0, sticky="ew", padx=30, pady=6)
        self.view = FigureView(fc.body)
        self.view.pack(fill="both", expand=True)
        make_button(fc.body, "Save histogram figure...", self.save_fig, "ghost", 200).pack(anchor="e", pady=(6, 0))

        sc = Card(self, "Distribution statistics")
        sc.grid(row=4, column=0, sticky="ew", padx=30, pady=6)
        self.table = DataTable(sc.body, height=4)
        self.table.pack(fill="x")
        box = ctk.CTkTextbox(sc.body, height=130, fg_color="#0F172A", text_color=TEXT, font=font(12), wrap="word")
        box.pack(fill="x", pady=(10, 0))
        box.insert("1.0", HELP)
        box.configure(state="disabled")
        ctk.CTkFrame(self, height=20, fg_color="transparent").grid(row=5, column=0)

    def on_show(self) -> None:
        if self.session.last is not None:
            self.show(self.session.last)
        else:
            self.view.set_figure(viz.empty_figure("Encrypt an image to see histograms"))

    def run(self) -> None:
        if self._busy:
            return
        if self.session.original is None:
            ui.warn("No image", "Load an image on the Image Encryption page first.")
            return
        self._busy = True
        self.btn.configure(state="disabled")
        self.loading.start("Encrypting...")
        ui.run_async(self, self.session.encrypt_current, self._done, self._failed)

    def _failed(self, exc):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        ui.error("Failed", str(exc))

    def _done(self, res):
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Done")
        self.show(res)

    def show(self, res) -> None:
        imgs = {f"Original - {res.name}": res.original, f"Encrypted ({res.algorithm})": res.cipher_view,
                "Decrypted": res.decrypted}
        self.fig = viz.histogram_figure(imgs)
        self.view.set_figure(self.fig)
        rows = []
        for label, im in imgs.items():
            chans = [im] if im.ndim == 2 else [im[:, :, i] for i in range(min(im.shape[2], 3))]
            names = ["Gray"] if im.ndim == 2 else ["R", "G", "B"][:len(chans)]
            rows.append({"image": label.split(" - ")[0].split(" (")[0], "entropy (bits)": ent.shannon_entropy(im),
                         **{f"chi2 {n}": ent.chi_square_uniformity(c) for n, c in zip(names, chans)},
                         "uniform at 5%?": "yes" if all(ent.chi_square_uniformity(c) < ent.CHI2_CRIT_255_DOF_5PCT
                                                       for c in chans) else "no"})
        self.table.set_dataframe(pd.DataFrame(rows))
        self.status.configure(text=f"Showing {res.name} encrypted with {res.algorithm}.")

    def save_fig(self) -> None:
        if self.fig is None:
            ui.warn("Nothing to save", "Run an analysis first.")
            return
        path = ui.ask_save("Save histogram", ".png", [("PNG", "*.png")], "histograms.png")
        if path:
            viz.save_figure(self.fig, path)
