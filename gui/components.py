"""Reusable CustomTkinter widgets, theme constants and dialog helpers."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import numpy as np
from PIL import Image

BG, SIDEBAR, CARD = "#0B1120", "#111827", "#1E293B"
PRIMARY, PRIMARY_HOVER = "#06B6D4", "#0891B2"
SECONDARY, SUCCESS, DANGER, WARN = "#8B5CF6", "#10B981", "#EF4444", "#F59E0B"
TEXT, MUTED, BORDER = "#F8FAFC", "#94A3B8", "#334155"
IMAGE_TYPES = [("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"), ("All files", "*.*")]

_fonts: dict = {}


_LOGO = None


def logo(size: int = 64, name: str = "university_logo.png"):
    """University logo as a CTkImage, or None if the file is missing/unreadable (the app still works)."""
    try:
        from pathlib import Path
        from PIL import Image
        path = Path(__file__).resolve().parent.parent / "assets" / name
        img = Image.open(path).convert("RGBA")
        return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    except Exception:  # noqa: BLE001 - a missing logo must never stop the app
        return None


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    """Cached font (created lazily because CTkFont needs a running root window)."""
    k = (size, weight)
    if k not in _fonts:
        _fonts[k] = ctk.CTkFont(family="Segoe UI", size=size, weight=weight)
    return _fonts[k]


# ---------------------------------------------------------------------------
# dialogs
# ---------------------------------------------------------------------------
def info(title: str, msg: str) -> None:
    messagebox.showinfo(title, msg)


def warn(title: str, msg: str) -> None:
    messagebox.showwarning(title, msg)


def error(title: str, msg: str) -> None:
    messagebox.showerror(title, msg)


def confirm(title: str, msg: str) -> bool:
    return bool(messagebox.askyesno(title, msg, icon="warning"))


def ask_open(title: str = "Open", filetypes=None) -> str:
    return filedialog.askopenfilename(title=title, filetypes=filetypes or IMAGE_TYPES)


def ask_open_many(title: str = "Select images") -> tuple:
    return filedialog.askopenfilenames(title=title, filetypes=IMAGE_TYPES)


def ask_save(title: str = "Save", default_ext: str = ".png", filetypes=None, initial: str = "") -> str:
    return filedialog.asksaveasfilename(title=title, defaultextension=default_ext, initialfile=initial,
                                        filetypes=filetypes or [("All files", "*.*")])


def ask_folder(title: str = "Select folder") -> str:
    return filedialog.askdirectory(title=title)


class PasswordDialog(ctk.CTkToplevel):
    """Modal password prompt with masked entry (and optional confirmation field)."""

    def __init__(self, parent, title: str, prompt: str, confirm_field: bool = False):
        super().__init__(parent)
        self.title(title)
        self.configure(fg_color=CARD)
        self.resizable(False, False)
        self.result: str | None = None
        self._confirm = confirm_field
        ctk.CTkLabel(self, text=prompt, font=font(13), text_color=TEXT, wraplength=340,
                     justify="left").pack(padx=20, pady=(18, 8))
        self.e1 = ctk.CTkEntry(self, show="•", width=300, placeholder_text="Password")
        self.e1.pack(padx=20, pady=4)
        self.e2 = None
        if confirm_field:
            self.e2 = ctk.CTkEntry(self, show="•", width=300, placeholder_text="Repeat password")
            self.e2.pack(padx=20, pady=4)
        self.msg = ctk.CTkLabel(self, text="", text_color=DANGER, font=font(11))
        self.msg.pack()
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=(4, 16))
        ctk.CTkButton(row, text="OK", width=100, fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                      command=self._ok).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", width=100, fg_color=BORDER, command=self.destroy).pack(side="left", padx=6)
        self.bind("<Return>", lambda e: self._ok())
        self.after(100, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.e1.focus_set()
        except tk.TclError:
            pass

    def _ok(self):
        pw = self.e1.get()
        if self._confirm and pw != self.e2.get():
            self.msg.configure(text="Passwords do not match.")
            return
        if not pw:
            self.msg.configure(text="Password required.")
            return
        self.result = pw
        self.destroy()


def ask_password(parent, title: str, prompt: str, confirm_field: bool = False) -> str | None:
    dlg = PasswordDialog(parent, title, prompt, confirm_field)
    parent.wait_window(dlg)
    return dlg.result


# ---------------------------------------------------------------------------
# threading helper
# ---------------------------------------------------------------------------
def run_async(widget, fn, on_done=None, on_error=None, on_tick=None) -> None:
    """Run ``fn`` in a worker thread; deliver the result on the Tk main thread.

    Results travel through a queue polled with ``after`` (Tk is not thread-safe).
    ``on_tick`` is called on every poll so callers can refresh progress bars.
    """
    q: queue.Queue = queue.Queue()

    def worker():
        try:
            q.put(("ok", fn()))
        except Exception as exc:  # noqa: BLE001 - delivered to the UI thread
            q.put(("err", exc))

    threading.Thread(target=worker, daemon=True).start()

    def poll():
        if on_tick:
            on_tick()
        try:
            kind, val = q.get_nowait()
        except queue.Empty:
            widget.after(80, poll)
            return
        if kind == "ok" and on_done:
            on_done(val)
        elif kind == "err":
            (on_error or (lambda e: error("Error", str(e))))(val)

    widget.after(80, poll)


# ---------------------------------------------------------------------------
# layout widgets
# ---------------------------------------------------------------------------
def make_button(parent, text, command, kind: str = "primary", width: int = 140, **kw) -> ctk.CTkButton:
    palette = {"primary": (PRIMARY, PRIMARY_HOVER, "#06202A"), "secondary": (SECONDARY, "#7C3AED", TEXT),
               "ghost": (BORDER, "#475569", TEXT), "danger": (DANGER, "#DC2626", TEXT),
               "success": (SUCCESS, "#059669", "#052E22")}
    fg, hover, txt = palette[kind]
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=34, corner_radius=8, fg_color=fg,
                         hover_color=hover, text_color=txt, font=font(13, "bold"), **kw)


class PageHeader(ctk.CTkFrame):
    def __init__(self, master, title: str, subtitle: str = ""):
        super().__init__(master, fg_color="transparent")
        ctk.CTkLabel(self, text=title, font=font(26, "bold"), text_color=TEXT, anchor="w").pack(fill="x")
        if subtitle:
            ctk.CTkLabel(self, text=subtitle, font=font(13), text_color=MUTED, anchor="w",
                         wraplength=900, justify="left").pack(fill="x", pady=(2, 0))


class Card(ctk.CTkFrame):
    """Rounded card with an optional title; put content in ``card.body``."""

    def __init__(self, master, title: str | None = None, **kw):
        super().__init__(master, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER, **kw)
        if title:
            ctk.CTkLabel(self, text=title, font=font(14, "bold"), text_color=TEXT, anchor="w").pack(
                fill="x", padx=16, pady=(12, 0))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=14, pady=12)


class StatCard(ctk.CTkFrame):
    def __init__(self, master, title: str, value: str = "-", subtitle: str = "", accent: str = PRIMARY):
        super().__init__(master, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        ctk.CTkFrame(self, fg_color=accent, height=3, corner_radius=2).pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(self, text=title.upper(), font=font(11, "bold"), text_color=MUTED, anchor="w").pack(
            fill="x", padx=16, pady=(8, 0))
        self.value = ctk.CTkLabel(self, text=value, font=font(26, "bold"), text_color=TEXT, anchor="w")
        self.value.pack(fill="x", padx=16)
        self.sub = ctk.CTkLabel(self, text=subtitle, font=font(11), text_color=MUTED, anchor="w")
        self.sub.pack(fill="x", padx=16, pady=(0, 12))

    def set(self, value: str, subtitle: str = "") -> None:
        self.value.configure(text=value)
        self.sub.configure(text=subtitle)


class InfoGrid(ctk.CTkFrame):
    """Two-column key/value list that can be updated in place."""

    def __init__(self, master, keys: list[str]):
        super().__init__(master, fg_color="transparent")
        self.values: dict[str, ctk.CTkLabel] = {}
        self.columnconfigure(1, weight=1)
        for i, k in enumerate(keys):
            ctk.CTkLabel(self, text=k, font=font(12), text_color=MUTED, anchor="w").grid(
                row=i, column=0, sticky="w", padx=(0, 14), pady=2)
            lab = ctk.CTkLabel(self, text="-", font=font(12, "bold"), text_color=TEXT, anchor="w")
            lab.grid(row=i, column=1, sticky="w", pady=2)
            self.values[k] = lab

    def set(self, key: str, text: str, color: str = TEXT) -> None:
        self.values[key].configure(text=text, text_color=color)

    def clear(self) -> None:
        for lab in self.values.values():
            lab.configure(text="-", text_color=TEXT)


class Banner(ctk.CTkFrame):
    def __init__(self, master, text: str, color: str = WARN):
        super().__init__(master, fg_color="#1F2937", corner_radius=10, border_width=1, border_color=color)
        ctk.CTkLabel(self, text=text, font=font(12), text_color=color, wraplength=1000, justify="left",
                     anchor="w").pack(fill="x", padx=14, pady=8)


class LoadingBar(ctk.CTkFrame):
    """Indeterminate (animated) or determinate progress bar with status text."""

    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.label = ctk.CTkLabel(self, text="", font=font(11), text_color=MUTED, anchor="w")
        self.label.pack(fill="x")
        self.bar = ctk.CTkProgressBar(self, progress_color=PRIMARY, fg_color=BORDER, height=8)
        self.bar.pack(fill="x", pady=(2, 0))
        self.bar.set(0)
        self._running = False

    def start(self, text: str = "Working...") -> None:
        self.label.configure(text=text)
        self.bar.configure(mode="indeterminate")
        self.bar.start()
        self._running = True

    def progress(self, fraction: float, text: str = "") -> None:
        if self._running:
            self.bar.stop()
            self._running = False
        self.bar.configure(mode="determinate")
        self.bar.set(max(0.0, min(1.0, fraction)))
        self.label.configure(text=text)

    def stop(self, text: str = "") -> None:
        self.bar.stop()
        self._running = False
        self.bar.configure(mode="determinate")
        self.bar.set(0)
        self.label.configure(text=text)


class DataTable(ctk.CTkFrame):
    """Dark-styled ttk.Treeview fed from a pandas DataFrame."""

    _styled = False

    def __init__(self, master, height: int = 8):
        super().__init__(master, fg_color="transparent")
        if not DataTable._styled:
            st = ttk.Style()
            st.theme_use("clam")
            st.configure("Chaos.Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=26,
                         borderwidth=0, font=("Segoe UI", 10))
            st.configure("Chaos.Treeview.Heading", background=SIDEBAR, foreground=TEXT, relief="flat",
                         font=("Segoe UI", 10, "bold"))
            st.map("Chaos.Treeview", background=[("selected", "#155E75")])
            DataTable._styled = True
        self.tree = ttk.Treeview(self, style="Chaos.Treeview", show="headings", height=height)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    @staticmethod
    def _cell(v, fmt: str):
        """Format one cell: NaN/None -> blank, floats -> significant digits."""
        if v is None or (isinstance(v, float) and v != v):
            return ""
        return format(v, fmt) if isinstance(v, float) else v

    def set_dataframe(self, df, fmt: str = ".6g") -> None:
        self.tree.delete(*self.tree.get_children())
        cols = list(df.columns) if df is not None and len(df.columns) else ["(no data)"]
        self.tree.configure(columns=cols)
        rows = [] if df is None or df.empty else [[self._cell(v, fmt) for v in r] for r in df.itertuples(index=False)]
        for i, c in enumerate(cols):
            longest = max([len(str(c))] + [len(str(r[i])) for r in rows[:60]])   # size column to its content
            self.tree.heading(c, text=str(c))
            self.tree.column(c, width=max(90, min(300, 8 * longest + 24)), anchor="center", stretch=True)
        for r in rows:
            self.tree.insert("", "end", values=r)


class ImagePanel(ctk.CTkFrame):
    """Image preview with mouse-wheel zoom, drag-to-pan, +/-/Fit buttons and an info line."""

    def __init__(self, master, title: str, height: int = 300):
        super().__init__(master, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
        ctk.CTkLabel(self, text=title, font=font(13, "bold"), text_color=TEXT).pack(pady=(8, 2))
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, height=height, width=260)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=4)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(pady=(0, 2))
        for txt, cmd in (("-", lambda: self.zoom_by(1 / 1.25)), ("Fit", self.fit), ("+", lambda: self.zoom_by(1.25))):
            ctk.CTkButton(bar, text=txt, width=40, height=24, fg_color=BORDER, hover_color="#475569",
                          command=cmd).pack(side="left", padx=2)
        self.info = ctk.CTkLabel(self, text="No image", font=font(11), text_color=MUTED)
        self.info.pack(pady=(0, 8))
        self._pil: Image.Image | None = None
        self._zoom, self._ox, self._oy, self._drag = 1.0, 0, 0, None
        self._photo = None
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom_by(1.15 if e.delta > 0 else 1 / 1.15))
        self.canvas.bind("<Button-4>", lambda e: self.zoom_by(1.15))
        self.canvas.bind("<Button-5>", lambda e: self.zoom_by(1 / 1.15))
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<Configure>", lambda e: self._render())

    def set_image(self, arr: np.ndarray | None, caption: str = "") -> None:
        if arr is None:
            self._pil = None
            self.canvas.delete("all")
            self.info.configure(text="No image")
            return
        self._pil = Image.fromarray(arr)
        h, w = arr.shape[:2]
        ch = "gray" if arr.ndim == 2 else f"{arr.shape[2]} ch"
        self.info.configure(text=f"{w} x {h} px, {ch}" + (f" - {caption}" if caption else ""))
        self.fit()

    def fit(self) -> None:
        self._zoom, self._ox, self._oy = 1.0, 0, 0
        self._render()

    def zoom_by(self, factor: float) -> None:
        self._zoom = max(0.2, min(32.0, self._zoom * factor))
        self._render()

    def _press(self, e):
        self._drag = (e.x, e.y)

    def _move(self, e):
        if self._drag:
            self._ox += e.x - self._drag[0]
            self._oy += e.y - self._drag[1]
            self._drag = (e.x, e.y)
            self._render()

    def _render(self) -> None:
        if self._pil is None:
            return
        from PIL import ImageTk  # imported lazily (needs a display)
        cw, ch = max(self.canvas.winfo_width(), 50), max(self.canvas.winfo_height(), 50)
        fit = min(cw / self._pil.width, ch / self._pil.height)
        scale = fit * self._zoom
        size = (max(1, min(int(self._pil.width * scale), 6000)), max(1, min(int(self._pil.height * scale), 6000)))
        resample = Image.NEAREST if scale >= 2 else Image.BILINEAR
        self._photo = ImageTk.PhotoImage(self._pil.resize(size, resample))
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2 + self._ox, ch // 2 + self._oy, image=self._photo, anchor="center")


class FigureView(ctk.CTkFrame):
    """Embeds a matplotlib Figure (with the interactive zoom/pan/save toolbar)."""

    def __init__(self, master, toolbar: bool = True):
        super().__init__(master, fg_color=CARD, corner_radius=12)
        self._toolbar = toolbar
        self._mpl_canvas = None

    def set_figure(self, fig) -> None:
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
        for child in self.winfo_children():
            child.destroy()
        canvas = FigureCanvasTkAgg(fig, master=self)
        canvas.draw()
        if self._toolbar:
            class _Toolbar(NavigationToolbar2Tk):
                toolitems = [t for t in NavigationToolbar2Tk.toolitems
                             if t[0] in ("Home", "Pan", "Zoom", "Subplots", "Save")]
            tb = _Toolbar(canvas, self, pack_toolbar=False)
            tb.config(background=CARD)
            for w in tb.winfo_children():
                try:
                    w.config(background=CARD)
                except tk.TclError:
                    pass
            tb.update()
            tb.pack(side="bottom", fill="x")
        canvas.get_tk_widget().configure(bg=CARD, highlightthickness=0)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self._mpl_canvas = canvas
        self.figure = fig
