"""Image Encryption page: encrypt, preview original/encrypted/decrypted, verify recovery."""
from __future__ import annotations

import customtkinter as ctk

from core.errors import ChaosCryptError
from gui import components as ui
from gui.components import (Banner, Card, ImagePanel, InfoGrid, LoadingBar, PageHeader, make_button, font,
                            MUTED, TEXT, SUCCESS, DANGER, BORDER, PRIMARY)
from gui.controller import ALGO_AES, ALGO_CHAOS, ALGORITHMS, EXT
from gui.page import Page, fmt_bytes, fmt_time


class EncryptionPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._busy = False
        PageHeader(self, "Image Encryption",
                   "Encrypt an image, then compare original, encrypted and decrypted versions side by side."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        Banner(self, "The chaos cipher is an experimental research prototype with no security proof and no integrity "
                     "protection. Use AES-256-GCM for anything that matters.").grid(
            row=1, column=0, sticky="ew", padx=24, pady=(0, 8))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="ew", padx=24)
        body.columnconfigure(1, weight=1)

        ctl = Card(body, "Controls")
        ctl.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        c = ctl.body
        make_button(c, "Select image...", self.choose_image, "ghost", 260).pack(pady=4)
        self.file_label = ctk.CTkLabel(c, text="No image selected", font=font(11), text_color=MUTED, wraplength=250)
        self.file_label.pack()
        ctk.CTkLabel(c, text="Colour mode", font=font(11), text_color=MUTED).pack(anchor="w", pady=(10, 0))
        self.mode = ctk.CTkSegmentedButton(c, values=["Auto", "Gray", "RGB"], command=self._mode_changed,
                                           selected_color=PRIMARY, width=260)
        self.mode.set("Auto")
        self.mode.pack(pady=2)
        ctk.CTkLabel(c, text="Algorithm", font=font(11), text_color=MUTED).pack(anchor="w", pady=(10, 0))
        self.algo = ctk.CTkSegmentedButton(c, values=list(ALGORITHMS), command=self._algo_changed,
                                           selected_color=PRIMARY, width=260)
        self.algo.set(self.session.algorithm)
        self.algo.pack(pady=2)
        self.key_label = ctk.CTkLabel(c, text="", font=font(11), text_color=MUTED, wraplength=250, justify="left")
        self.key_label.pack(pady=(10, 4))
        self.btn = make_button(c, "Encrypt", self.encrypt, "primary", 260)
        self.btn.pack(pady=(6, 4))
        self.loading = LoadingBar(c)
        self.loading.pack(fill="x", pady=4)
        make_button(c, "Save encrypted file...", self.save_file, "success", 260).pack(pady=(10, 3))
        make_button(c, "Save encrypted image (PNG)...", self.save_png, "ghost", 260).pack(pady=3)
        make_button(c, "Save decrypted image...", self.save_decrypted, "ghost", 260).pack(pady=3)

        panels = ctk.CTkFrame(body, fg_color="transparent")
        panels.grid(row=0, column=1, sticky="nsew")
        panels.columnconfigure((0, 1, 2), weight=1, uniform="img")
        self.p_orig = ImagePanel(panels, "1. Original")
        self.p_enc = ImagePanel(panels, "2. Encrypted")
        self.p_dec = ImagePanel(panels, "3. Decrypted")
        for i, p in enumerate((self.p_orig, self.p_enc, self.p_dec)):
            p.grid(row=0, column=i, sticky="nsew", padx=4)

        m = Card(self, "Comparison and verification")
        m.grid(row=3, column=0, sticky="ew", padx=30, pady=(10, 24))
        self.info = InfoGrid(m.body, ["Image", "Algorithm", "Dimensions", "Original file size", "Encrypted size",
                                      "Encryption time", "Decryption time (verification)", "Pixel difference",
                                      "Recovery verification", "Key fingerprint"])
        self.info.pack(fill="x")

    # ---- events -----------------------------------------------------------
    def on_show(self) -> None:
        self.algo.set(self.session.algorithm)
        self._update_key_label()

    def _update_key_label(self) -> None:
        key = self.session.get_key(self.algo.get())
        if key is None:
            self.key_label.configure(text="No key loaded. A new random key will be created in memory when you "
                                          "encrypt (save it on the Key Management page!).", text_color=ui.WARN)
        else:
            self.key_label.configure(text=f"Active key fingerprint:\n{key.fingerprint()}", text_color=MUTED)

    def _algo_changed(self, value: str) -> None:
        self.session.algorithm = value
        self.session.notify()
        self._update_key_label()

    def _mode_changed(self, _value: str) -> None:
        if self.session.original_path:
            self._load(self.session.original_path)

    def choose_image(self) -> None:
        path = ui.ask_open("Select an image")
        if path:
            self._load(path)

    def _load(self, path) -> None:
        mode = {"Auto": "auto", "Gray": "gray", "RGB": "rgb"}[self.mode.get()]
        try:
            img = self.session.load_original(path, mode)
        except ChaosCryptError as exc:
            ui.error("Cannot open image", str(exc))
            return
        self.file_label.configure(text=str(self.session.original_path.name))
        self.p_orig.set_image(img)
        self.p_enc.set_image(None)
        self.p_dec.set_image(None)
        self.info.clear()

    def encrypt(self) -> None:
        if self._busy:
            return
        if self.session.original is None:
            ui.warn("No image", "Select an image first.")
            return
        algo = self.algo.get()
        self._busy = True
        self.btn.configure(state="disabled")
        self.loading.start(f"Encrypting with {algo}...")
        ui.run_async(self, lambda: self.session.encrypt_current(algo), self._done, self._failed)

    def _failed(self, exc: Exception) -> None:
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Failed")
        ui.error("Encryption failed", str(exc))

    def _done(self, res) -> None:
        self._busy = False
        self.btn.configure(state="normal")
        self.loading.stop("Done")
        self.p_orig.set_image(res.original)
        self.p_enc.set_image(res.cipher_view, "ciphertext")
        self.p_dec.set_image(res.decrypted)
        d = res.diff
        i = self.info
        i.set("Image", res.name)
        i.set("Algorithm", res.algorithm)
        i.set("Dimensions", res.dims + " px")
        i.set("Original file size", fmt_bytes(res.original_file_size))
        i.set("Encrypted size", f"{fmt_bytes(res.cipher_file_size)}  (container {EXT[res.algorithm]})")
        i.set("Encryption time", fmt_time(res.enc_time))
        i.set("Decryption time (verification)", fmt_time(res.dec_time))
        i.set("Pixel difference", f"mean |diff| = {d['mean_abs_diff']:.4f}, max = {d['max_abs_diff']}, "
                                  f"differing pixels = {d['differing_pixels']:,}")
        i.set("Recovery verification", "EXACT RECOVERY (bit-identical)" if res.recovered else "MISMATCH",
              SUCCESS if res.recovered else DANGER)
        key = self.session.get_key(res.algorithm)
        i.set("Key fingerprint", key.fingerprint())
        self._update_key_label()
        if res.key_created:
            ui.info("New key created", "No key was loaded, so a new random key was generated in memory.\n\n"
                                       "It has NOT been saved. Open Key Management and save it with a password, "
                                       "otherwise this encrypted file cannot be decrypted after you close the app.")

    # ---- saving ---------------------------------------------------------
    def _need_result(self):
        if self.session.last is None:
            ui.warn("Nothing to save", "Encrypt an image first.")
            return None
        return self.session.last

    def save_file(self) -> None:
        res = self._need_result()
        if res:
            ext = EXT[res.algorithm]
            path = ui.ask_save("Save encrypted file", ext, [("CHAOSCRYPT container", f"*{ext}")], f"{res.name}{ext}")
            if path:
                try:
                    ui.info("Saved", f"Saved to {self.session.save_encrypted(path, res)}")
                except OSError as exc:
                    ui.error("Save failed", str(exc))

    def save_png(self) -> None:
        res = self._need_result()
        if res:
            path = ui.ask_save("Save encrypted image preview", ".png", [("PNG", "*.png")], f"{res.name}_encrypted.png")
            if path:
                self.session.save_cipher_image(path, res)

    def save_decrypted(self) -> None:
        res = self._need_result()
        if res:
            from core.image_processor import save_image
            path = ui.ask_save("Save decrypted image", ".png", [("PNG", "*.png")], f"{res.name}_decrypted.png")
            if path:
                save_image(path, res.decrypted)
