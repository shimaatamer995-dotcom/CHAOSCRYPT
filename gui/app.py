"""Main application window: sidebar navigation + stacked pages."""
from __future__ import annotations

import customtkinter as ctk

from gui import components as ui
from gui.about_page import AboutPage
from gui.analysis_page import AnalysisPage
from gui.comparison_page import ComparisonPage
from gui.components import BG, BORDER, MUTED, PRIMARY, PRIMARY_HOVER, SIDEBAR, TEXT, font
from gui.controller import ALGORITHMS, Session
from gui.dashboard import DashboardPage
from gui.decryption_page import DecryptionPage
from gui.encryption_page import EncryptionPage
from gui.histogram_page import HistogramPage
from gui.key_page import KeyPage
from gui.performance_page import PerformancePage
from gui.results_page import ResultsPage

NAV = [
    ("Dashboard", DashboardPage), ("Image Encryption", EncryptionPage), ("Image Decryption", DecryptionPage),
    ("Key Management", KeyPage), ("Algorithm Comparison", ComparisonPage), ("Histogram Analysis", HistogramPage),
    ("Security Analysis", AnalysisPage), ("Performance Evaluation", PerformancePage),
    ("Experimental Results", ResultsPage), ("About Project", AboutPage),
]


class ChaosCryptApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__(fg_color=BG)
        self.title("CHAOSCRYPT - Advanced Image Encryption and Security Analysis System")
        self.geometry("1360x860")
        self.minsize(1100, 700)
        self.session = Session()
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self, fg_color=SIDEBAR, corner_radius=0, width=250)
        side.grid(row=0, column=0, sticky="ns")
        side.grid_propagate(False)
        _logo = ui.logo(84)
        if _logo is not None:
            ctk.CTkLabel(side, text="", image=_logo).pack(anchor="w", padx=22, pady=(18, 0))
        ctk.CTkLabel(side, text="CHAOSCRYPT", font=font(24, "bold"), text_color=PRIMARY).pack(
            anchor="w", padx=22, pady=(10 if _logo is not None else 26, 0))
        ctk.CTkLabel(side, text="Image Encryption Research Lab", font=font(11), text_color=MUTED).pack(
            anchor="w", padx=22, pady=(0, 22))

        self.pages: dict = {}
        self.containers: dict = {}
        self.buttons: dict = {}
        holder = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        holder.grid(row=0, column=1, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        for name, cls in NAV:
            btn = ctk.CTkButton(side, text=f"  {name}", anchor="w", height=38, corner_radius=8, fg_color="transparent",
                                hover_color="#1F2937", text_color=MUTED, font=font(13),
                                command=lambda n=name: self.show_page(n))
            btn.pack(fill="x", padx=12, pady=2)
            self.buttons[name] = btn
            # each page lives in a plain frame so tkraise() is reliable (scrollable frames wrap a canvas)
            container = ctk.CTkFrame(holder, fg_color=BG, corner_radius=0)
            container.grid(row=0, column=0, sticky="nsew")
            container.rowconfigure(0, weight=1)
            container.columnconfigure(0, weight=1)
            page = cls(container, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page
            self.containers[name] = container

        ctk.CTkLabel(side, text="Active algorithm", font=font(11), text_color=MUTED).pack(
            anchor="w", padx=22, pady=(24, 2))
        self.algo = ctk.CTkSegmentedButton(side, values=list(ALGORITHMS), command=self._algo_changed,
                                           selected_color=PRIMARY, selected_hover_color=PRIMARY_HOVER,
                                           font=font(11), width=220)
        self.algo.set(self.session.algorithm)
        self.algo.pack(padx=14)
        ctk.CTkLabel(side, text="Experimental research software.\nNot a vetted cryptosystem.", font=font(10),
                     text_color=MUTED, justify="left").pack(side="bottom", anchor="w", padx=22, pady=16)

        self.current = ""
        self.show_page("Dashboard")

    def _algo_changed(self, value: str) -> None:
        self.session.algorithm = value
        self.session.notify()
        if self.current in self.pages:
            self.pages[self.current].on_show()

    def show_page(self, name: str) -> None:
        self.current = name
        for n, b in self.buttons.items():
            active = n == name
            b.configure(fg_color="#164E63" if active else "transparent", text_color=TEXT if active else MUTED)
        page = self.pages[name]
        self.containers[name].tkraise()
        self.algo.set(self.session.algorithm)
        try:
            page.on_show()
        except Exception as exc:  # noqa: BLE001 - a page refresh must never crash the app
            ui.error("Page error", f"Could not refresh '{name}': {exc}")
