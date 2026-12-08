"""Dashboard: every number comes from results/operations.csv (real operations only)."""
from __future__ import annotations

import customtkinter as ctk

from analysis import visualization as viz
from experiments import results_manager as rm
from gui.components import Card, DataTable, FigureView, PageHeader, StatCard
from gui.components import DANGER, PRIMARY, SECONDARY, SUCCESS
from gui.page import Page, fmt_time


class DashboardPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        PageHeader(self, "Dashboard", "Live statistics computed from the operations you performed in this application."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.grid(row=1, column=0, sticky="ew", padx=24)
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="stat")
        self.cards = {
            "enc": StatCard(grid, "Images encrypted", accent=PRIMARY),
            "dec": StatCard(grid, "Images decrypted", accent=SECONDARY),
            "alg": StatCard(grid, "Current algorithm", accent=SUCCESS),
            "aenc": StatCard(grid, "Avg encryption time", accent=PRIMARY),
            "adec": StatCard(grid, "Avg decryption time", accent=SECONDARY),
            "fail": StatCard(grid, "Failed operations", accent=DANGER),
        }
        for i, card in enumerate(self.cards.values()):
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=6, pady=6)

        charts = ctk.CTkFrame(self, fg_color="transparent")
        charts.grid(row=2, column=0, sticky="ew", padx=24, pady=(6, 0))
        charts.columnconfigure((0, 1), weight=1, uniform="ch")
        c1 = Card(charts, "Performance overview (mean time per algorithm)")
        c1.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.perf_view = FigureView(c1.body)
        self.perf_view.pack(fill="both", expand=True)
        c2 = Card(charts, "Encryption statistics (time of each operation)")
        c2.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)
        self.stat_view = FigureView(c2.body)
        self.stat_view.pack(fill="both", expand=True)

        rc = Card(self, "Recent operations")
        rc.grid(row=3, column=0, sticky="ew", padx=30, pady=(6, 24))
        self.table = DataTable(rc.body, height=8)
        self.table.pack(fill="both", expand=True)

    def on_show(self) -> None:
        s = rm.dashboard_stats()
        self.cards["enc"].set(str(s["encrypted"]), "successful encryptions")
        self.cards["dec"].set(str(s["decrypted"]), "successful decryptions")
        self.cards["alg"].set(self.session.algorithm, "selected in the sidebar")
        ok = self._ok(s["ops"])
        algo = self.session.algorithm

        def avg(op):
            d = ok[(ok["algorithm"] == algo) & (ok["operation"] == op)] if len(ok) else ok
            return float(d["seconds"].mean()) if len(d) else None

        self.cards["aenc"].set(fmt_time(avg("encrypt")), f"{algo} only (all algorithms: {fmt_time(s['avg_enc'])})")
        self.cards["adec"].set(fmt_time(avg("decrypt")), f"{algo} only (all algorithms: {fmt_time(s['avg_dec'])})")
        self.cards["fail"].set(str(s["failed"]), "wrong key, tampering, bad files")
        recent = s["recent"]
        self.table.set_dataframe(recent[["timestamp", "operation", "algorithm", "image", "width", "height",
                                         "seconds", "ok", "note"]] if len(recent) else recent)
        self.perf_view.set_figure(self._perf_figure(s["ops"]))
        self.stat_view.set_figure(self._stat_figure(s["ops"]))

    @staticmethod
    def _ok(ops):
        return ops[ops["ok"].astype(str) == "True"] if len(ops) else ops

    def _perf_figure(self, ops):
        ok = self._ok(ops)
        if not len(ok):
            return viz.empty_figure("No operations yet - encrypt an image to see statistics")
        fig = viz.new_figure(5, 3.2)
        ax = fig.add_subplot(111)
        g = ok.groupby(["algorithm", "operation"])["seconds"].mean().unstack().clip(lower=1e-6)
        x = range(len(g))
        w = 0.38
        for j, op in enumerate([o for o in ("encrypt", "decrypt") if o in g.columns]):
            ax.bar([i + j * w - w / 2 for i in x], g[op], w, label=op,
                   color=viz.CHAOS_C if op == "encrypt" else viz.AES_C)
        ax.set_xticks(list(x))
        ax.set_xticklabels(g.index)
        ax.set_yscale("log")        # algorithms differ by orders of magnitude; linear scale hides AES
        viz.style_axes(ax, "", "Algorithm", "Seconds (log scale)")
        ax.legend(facecolor=viz.CARD, edgecolor="#334155", labelcolor=viz.TEXT, fontsize=8)
        fig.tight_layout()
        return fig

    def _stat_figure(self, ops):
        ok = self._ok(ops)
        if not len(ok):
            return viz.empty_figure("No operations yet")
        fig = viz.new_figure(5, 3.2)
        ax = fig.add_subplot(111)
        ok = ok.reset_index(drop=True)
        for algo, col in viz.ALGO_COLORS.items():
            d = ok[ok["algorithm"] == algo]
            if len(d):
                ax.plot(d.index + 1, d["seconds"], "o-", color=col, label=algo, markersize=4)
        ax.set_yscale("log")
        viz.style_axes(ax, "", "Operation #", "Seconds (log scale)")
        ax.legend(facecolor=viz.CARD, edgecolor="#334155", labelcolor=viz.TEXT, fontsize=8)
        fig.tight_layout()
        return fig
