"""Base class for pages and small formatting helpers."""
from __future__ import annotations

import customtkinter as ctk

from gui.components import BG


class Page(ctk.CTkScrollableFrame):
    """A scrollable content page. ``on_show`` is called whenever the page becomes visible."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.session = app.session
        self.columnconfigure(0, weight=1)

    def on_show(self) -> None:  # overridden by subclasses
        pass


def fmt_time(seconds) -> str:
    if seconds is None or seconds != seconds:
        return "-"
    if seconds < 1e-3:
        return f"{seconds * 1e6:.1f} us"
    if seconds < 1:
        return f"{seconds * 1e3:.2f} ms"
    return f"{seconds:.3f} s"


def fmt_bytes(n) -> str:
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.2f} {unit}"
        n /= 1024
    return f"{n:.2f} GB"
