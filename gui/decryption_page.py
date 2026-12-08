"""Image Decryption page: open a .ccenc/.ccaes container, supply the key, recover the image."""
from __future__ import annotations

import customtkinter as ctk

from core.errors import ChaosCryptError
from core.image_processor import save_image
from core.key_manager import load_key
from gui import components as ui
from gui.components import (Banner, Card, ImagePanel, InfoGrid, LoadingBar, PageHeader, make_button, font,
                            MUTED, SUCCESS, DANGER)
from gui.controller import detect_algorithm, preview_cipher
from gui.page import Page, fmt_bytes, fmt_time


class DecryptionPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        self._path = None
        self._decrypted = None
        PageHeader(self, "Image Decryption",
                   "Open an encrypted container (.ccenc chaos / .ccaes AES-GCM). The algorithm is detected automatically."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="ew", padx=24)
        body.columnconfigure(1, weight=1)

        ctl = Card(body, "Controls")
        ctl.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        c = ctl.body
        make_button(c, "Open encrypted file...", self.choose_file, "ghost", 260).pack(pady=4)
        self.file_label = ctk.CTkLabel(c, text="No file selected", font=font(11), text_color=MUTED, wraplength=250)
        self.file_label.pack()
        self.algo_label = ctk.CTkLabel(c, text="Detected algorithm: -", font=font(12, "bold"))
        self.algo_label.pack(pady=(8, 2))
        self.key_label = ctk.CTkLabel(c, text="", font=font(11), text_color=MUTED, wraplength=250, justify="left")
        self.key_label.pack(pady=4)
        make_button(c, "Load key file...", self.load_key_file, "secondary", 260).pack(pady=4)
        self.btn = make_button(c, "Decrypt", self.decrypt, "primary", 260)
        self.btn.pack(pady=(10, 4))
        self.loading = LoadingBar(c)
        self.loading.pack(fill="x", pady=4)
        self.status = ctk.CTkLabel(c, text="", font=font(12), wraplength=250, justify="left")
        self.status.pack(pady=4)
        make_button(c, "Save decrypted image...", self.save, "success", 260).pack(pady=(8, 3))

        panels = ctk.CTkFrame(body, fg_color="transparent")
        panels.grid(row=0, column=1, sticky="nsew")
        panels.columnconfigure((0, 1), weight=1, uniform="d")
        self.p_enc = ImagePanel(panels, "Encrypted (ciphertext view)")
        self.p_dec = ImagePanel(panels, "Decrypted")
        self.p_enc.grid(row=0, column=0, sticky="nsew", padx=4)
        self.p_dec.grid(row=0, column=1, sticky="nsew", padx=4)

        m = Card(self, "Result")
        m.grid(row=2, column=0, sticky="ew", padx=30, pady=(10, 24))
        self.info = InfoGrid(m.body, ["File", "Algorithm", "File size", "Dimensions", "Decryption time", "Outcome"])
        self.info.pack(fill="x")
        Banner(m.body, "A wrong key gives an error for AES-GCM (authentication) and for chaos containers (key-check "
                       "tag). The chaos cipher does NOT detect modified ciphertext: it silently yields a damaged image.",
               ui.PRIMARY).pack(fill="x", pady=(8, 0))

    def on_show(self) -> None:
        self._refresh_key_label()

    def _refresh_key_label(self) -> None:
        algo = self._algo()
        key = self.session.get_key(algo) if algo else None
        if algo is None:
            self.key_label.configure(text="Open a file to see which key is needed.")
        elif key is None:
            self.key_label.configure(text=f"No {algo} key loaded. Load a key file or paste a key on the Key "
                                          "Management page.", text_color=ui.WARN)
        else:
            self.key_label.configure(text=f"Using {algo} key:\n{key.fingerprint()}", text_color=MUTED)

    def _algo(self):
        if not self._path:
            return None
        try:
            with open(self._path, "rb") as fh:
                return detect_algorithm(fh.read(4))
        except (OSError, ChaosCryptError):
            return None

    def choose_file(self) -> None:
        from pathlib import Path
        path = ui.ask_open("Open encrypted file", [("CHAOSCRYPT containers", "*.ccenc *.ccaes"), ("All files", "*.*")])
        if not path:
            return
        self._path = Path(path)
        self.file_label.configure(text=self._path.name)
        self.status.configure(text="")
        self.p_dec.set_image(None)
        self._decrypted = None
        self.loading.stop("")
        self.info.clear()
        try:
            blob = self._path.read_bytes()
            algo = detect_algorithm(blob)
            self.algo_label.configure(text=f"Detected algorithm: {algo}", text_color=ui.PRIMARY)
            self.p_enc.set_image(preview_cipher(blob), "ciphertext")
            self.info.set("File", self._path.name)
            self.info.set("Algorithm", algo)
            self.info.set("File size", fmt_bytes(len(blob)))
        except (OSError, ChaosCryptError) as exc:
            self.algo_label.configure(text="Detected algorithm: unknown", text_color=DANGER)
            self.p_enc.set_image(None)
            self.status.configure(text=str(exc), text_color=DANGER)
        self._refresh_key_label()

    def load_key_file(self) -> None:
        path = ui.ask_open("Open key file", [("CHAOSCRYPT key", "*.json"), ("All files", "*.*")])
        if not path:
            return
        pw = None
        try:
            try:
                key = load_key(path)
            except ChaosCryptError as exc:
                if "password" not in str(exc).lower():
                    raise
                pw = ui.ask_password(self, "Key password", "This key file is protected. Enter its password:")
                if not pw:
                    return
                key = load_key(path, pw)
        except ChaosCryptError as exc:
            ui.error("Cannot load key", str(exc))
            return
        self.session.set_key(key)
        self._refresh_key_label()

    def decrypt(self) -> None:
        if self._busy:
            return
        if not self._path:
            ui.warn("No file", "Open an encrypted file first.")
            return
        self._busy = True
        self.btn.configure(state="disabled")
        self.loading.start("Decrypting...")
        self.status.configure(text="")
        ui.run_async(self, lambda: self.session.decrypt_file(self._path), self._done, self._failed)

    def _failed(self, exc: Exception) -> None:
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        self.status.configure(text=f"Decryption failed: {exc}", text_color=DANGER)
        self.info.set("Dimensions", "-")
        self.info.set("Decryption time", "-")
        self.info.set("Outcome", "FAILED", DANGER)
        self.p_dec.set_image(None)

    def _done(self, result) -> None:
        img, algo, secs = result
        self._busy = False
        self._decrypted = img
        self.btn.configure(state="normal")
        self.loading.stop("Done")
        self.p_dec.set_image(img)
        self.status.configure(text="Decryption succeeded.", text_color=SUCCESS)
        self.info.set("Dimensions", f"{img.shape[1]} x {img.shape[0]} px")
        self.info.set("Decryption time", fmt_time(secs))
        self.info.set("Outcome", "Decrypted successfully", SUCCESS)

    def save(self) -> None:
        if self._decrypted is None:
            ui.warn("Nothing to save", "Decrypt a file first.")
            return
        path = ui.ask_save("Save decrypted image", ".png", [("PNG", "*.png"), ("BMP", "*.bmp")], "decrypted.png")
        if path:
            try:
                save_image(path, self._decrypted)
            except ChaosCryptError as exc:
                ui.error("Save failed", str(exc))
