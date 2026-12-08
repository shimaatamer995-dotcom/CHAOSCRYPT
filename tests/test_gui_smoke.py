"""GUI smoke test using a STUB toolkit (no display / customtkinter needed).

This verifies that every page constructs, refreshes and that every button handler
runs end-to-end against the real controller/analysis code (no NameErrors, wrong
attribute names, bad arguments...).  It does NOT verify real rendering, layout or
colours - that needs a real display (see README, "Untested").
"""
import sys
import types

import numpy as np
import pytest


class W:
    """Universal stand-in widget: stateful get/set/insert, everything else is a no-op."""

    def __init__(self, *a, **k):
        self._text, self._val = "", None
        vals = k.get("values")
        if vals:
            self._val = vals[0]
        self.master = a[0] if a else None

    def get(self):
        return self._val if self._val is not None else self._text

    def set(self, v):
        self._val = v

    def insert(self, idx, text="", *a, **k):
        self._text = text

    def delete(self, *a):
        self._text = ""

    def configure(self, *a, **k):
        if "text" in k:
            self._text = k["text"]

    def winfo_children(self):
        return []

    def get_children(self):
        return []

    def winfo_width(self):
        return 400

    def winfo_height(self):
        return 300

    def get_tk_widget(self):
        return W()

    def after(self, *a, **k):
        return None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class BoolVar:
    def __init__(self, value=False, **k):
        self.v = value

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _install_stubs():
    names = ["CTk", "CTkToplevel", "CTkFrame", "CTkScrollableFrame", "CTkLabel", "CTkButton", "CTkEntry",
             "CTkSegmentedButton", "CTkOptionMenu", "CTkCheckBox", "CTkTextbox", "CTkProgressBar", "CTkFont", "CTkImage"]
    ctk = types.ModuleType("customtkinter")
    for n in names:
        setattr(ctk, n, type(n, (W,), {}))
    ctk.BooleanVar = BoolVar
    ctk.set_appearance_mode = ctk.set_default_color_theme = lambda *a, **k: None
    tk = types.ModuleType("tkinter")
    tk.Canvas, tk.BooleanVar, tk.TclError = type("Canvas", (W,), {}), BoolVar, type("TclError", (Exception,), {})
    ttk = types.ModuleType("tkinter.ttk")
    ttk.Style, ttk.Treeview, ttk.Scrollbar = (type(n, (W,), {}) for n in ("Style", "Treeview", "Scrollbar"))
    fd, mb = types.ModuleType("tkinter.filedialog"), types.ModuleType("tkinter.messagebox")
    tk.ttk, tk.filedialog, tk.messagebox = ttk, fd, mb
    tkagg = types.ModuleType("matplotlib.backends.backend_tkagg")
    tkagg.FigureCanvasTkAgg = type("FigureCanvasTkAgg", (W,), {})
    tkagg.NavigationToolbar2Tk = type("NavigationToolbar2Tk", (W,), {"toolitems": [("Home",), ("Back",), ("Pan",), ("Save",)]})
    imagetk = types.ModuleType("PIL.ImageTk")
    imagetk.PhotoImage = type("PhotoImage", (W,), {})
    sys.modules.update({"customtkinter": ctk, "tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd,
                        "tkinter.messagebox": mb, "matplotlib.backends.backend_tkagg": tkagg, "PIL.ImageTk": imagetk})


def _purge_gui_modules():
    """Forget every gui.* module except the controller (also the attributes on the package)."""
    import gui
    for k in [m for m in sys.modules if m.startswith("gui.") and m != "gui.controller"]:
        del sys.modules[k]
        if hasattr(gui, k.split(".", 1)[1]):
            delattr(gui, k.split(".", 1)[1])


@pytest.fixture
def app(tmp_path, monkeypatch):
    saved = {k: sys.modules.get(k) for k in ("customtkinter", "tkinter", "tkinter.ttk", "tkinter.filedialog",
                                              "tkinter.messagebox", "matplotlib.backends.backend_tkagg", "PIL.ImageTk")}
    _purge_gui_modules()
    _install_stubs()
    from experiments import dataset_manager as dsm
    from experiments import results_manager as rm
    monkeypatch.setattr(rm, "OPERATIONS_CSV", tmp_path / "ops.csv")
    monkeypatch.setattr(rm, "EXPERIMENTS_CSV", tmp_path / "exp.csv")
    monkeypatch.setattr(rm, "ENV_JSON", tmp_path / "env.json")
    from core.image_processor import generate_dataset
    ds = tmp_path / "ds"                      # isolated dataset folder with tiny synthetic images
    monkeypatch.setattr(dsm, "list_images", lambda folder=ds: sorted(folder.glob("*.png")) if folder.exists() else [])
    monkeypatch.setattr(dsm, "generate_synthetic", lambda: generate_dataset(ds, sizes=(32,), kinds=["gradient", "texture"]))
    from gui import components as ui
    answers = {"open": "", "save": "", "pw": "correct horse battery"}
    log = []
    # run background work synchronously so assertions can follow immediately
    monkeypatch.setattr(ui, "run_async", lambda w, fn, ok=None, err=None, on_tick=None: _sync(
        fn, ok, err or (lambda e: log.append(("error", "async", str(e))))))
    for n in ("info", "warn", "error"):
        monkeypatch.setattr(ui, n, lambda t, m, _n=n: log.append((_n, t, m)))
    monkeypatch.setattr(ui, "confirm", lambda t, m: True)
    monkeypatch.setattr(ui, "ask_open", lambda *a, **k: answers["open"])
    monkeypatch.setattr(ui, "ask_open_many", lambda *a, **k: ())
    monkeypatch.setattr(ui, "ask_save", lambda *a, **k: answers["save"])
    monkeypatch.setattr(ui, "ask_folder", lambda *a, **k: answers["save"])
    monkeypatch.setattr(ui, "ask_password", lambda *a, **k: answers["pw"])
    from gui.app import ChaosCryptApp
    a = ChaosCryptApp()
    a.answers, a.log, a.tmp = answers, log, tmp_path
    yield a
    for k, v in saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
    _purge_gui_modules()


def _sync(fn, ok, err):
    try:
        res = fn()
    except Exception as exc:  # noqa: BLE001
        return err(exc)
    return ok(res) if ok else None


def test_every_page_builds_and_refreshes(app):
    assert len(app.pages) == 10
    for name in app.pages:
        app.show_page(name)
    assert not [m for m in app.log if m[0] == "error"], app.log


def test_encrypt_decrypt_flow_through_pages(app, rgb):
    from core.image_processor import save_image
    src = save_image(app.tmp / "src.png", rgb)
    enc = app.pages["Image Encryption"]
    for algo in ("Chaos", "AES-256-GCM"):
        app.session.algorithm = algo
        enc.algo.set(algo)
        app.answers["open"] = str(src)
        enc.choose_image()
        enc.encrypt()
        assert app.session.last.recovered
        out = app.tmp / f"{algo[:3]}"
        app.answers["save"] = str(out)
        enc.save_file()
        enc.save_png()
        enc.save_decrypted()
        dec = app.pages["Image Decryption"]
        app.answers["open"] = str(next(app.tmp.glob(f"{algo[:3]}.cc*")))
        dec.choose_file()
        dec.decrypt()
        assert np.array_equal(dec._decrypted, rgb)
        app.answers["save"] = str(app.tmp / f"dec_{algo[:3]}.png")
        dec.save()
        assert (app.tmp / f"dec_{algo[:3]}.png").exists()
    app.show_page("Dashboard")
    app.show_page("Histogram Analysis")
    app.pages["Histogram Analysis"].run()
    assert app.pages["Histogram Analysis"].fig is not None
    assert not [m for m in app.log if m[0] == "error"], app.log


def test_decrypt_failures_reported(app, rgb):
    dec = app.pages["Image Decryption"]
    bad = app.tmp / "x.ccenc"
    bad.write_bytes(b"garbage garbage")
    app.answers["open"] = str(bad)
    dec.choose_file()
    dec.decrypt()
    assert dec._decrypted is None


def test_key_page_actions(app):
    kp = app.pages["Key Management"]
    for algo in ("Chaos", "AES-256-GCM"):
        kp.kind.set(algo)
        kp.generate()
        kp.toggle_reveal()
        kp.toggle_reveal()
        kp.copy()
        app.answers["save"] = str(app.tmp / f"k_{algo[:3]}.json")
        kp.save_protected()
        assert (app.tmp / f"k_{algo[:3]}.json").exists()
        fp = app.session.get_key(algo).fingerprint()
        kp.generate()
        app.answers["open"] = app.answers["save"]
        kp.load_file()
        assert app.session.get_key(algo).fingerprint() == fp
        app.answers["save"] = str(app.tmp / f"p_{algo[:3]}.json")
        kp.export_plain()
        kp.import_entry.insert(0, app.session.get_key(algo).to_string())
        kp.import_string()
    kp.import_entry.insert(0, "nonsense")
    kp.import_string()
    assert "Invalid key" in kp.msg._text


def test_analysis_comparison_performance_results(app, rgb):
    from core.image_processor import save_image
    app.session.load_original(save_image(app.tmp / "s.png", rgb))
    an = app.pages["Security Analysis"]
    for algo in ("Chaos", "AES-256-GCM"):
        an.algo.set(algo)
        an.run()
    cmp_ = app.pages["Algorithm Comparison"]
    cmp_.run_live()
    perf_ = app.pages["Performance Evaluation"]
    perf_.size_vars[512].set(False)
    perf_.size_vars[1024].set(False)
    perf_.trials.insert(0, "2")
    perf_.run()
    res = app.pages["Experimental Results"]
    app.show_page("Experimental Results")
    res.gen_synth()
    res.refresh_list()
    assert len(res._checks) == 2
    res.run()
    res.refresh_results()
    app.answers["save"] = str(app.tmp / "r.csv")
    res.export_csv()
    app.answers["save"] = str(app.tmp / "r.pdf")
    res.export_pdf()
    app.answers["save"] = str(app.tmp / "charts")
    (app.tmp / "charts").mkdir()
    res.save_charts()
    assert (app.tmp / "r.csv").exists() and (app.tmp / "r.pdf").exists()
    assert len(list((app.tmp / "charts").glob("*.png"))) == 8
    res.clear()
    assert not [m for m in app.log if m[0] == "error"], app.log


def test_widgets_do_not_shadow_customtkinter_internals():
    """CTkFrame uses self._canvas internally; assigning it in a subclass breaks drawing (winfo_exists errors)."""
    import pathlib, re
    for f in pathlib.Path("gui").glob("*.py"):
        assert not re.search(r"self\._canvas\s*=", f.read_text(encoding="utf-8")), f
