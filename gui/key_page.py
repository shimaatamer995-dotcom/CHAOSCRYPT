"""Key Management: generate, fingerprint, protected save/load, import/export, security guidance."""
from __future__ import annotations

import time

import customtkinter as ctk

from core.errors import ChaosCryptError
from core.key_manager import (AESKey, ChaosKey, KEY_SECURITY_NOTES, key_from_string, load_key, save_key,
                              save_key_plaintext)
from gui import components as ui
from gui.components import (Banner, Card, InfoGrid, PageHeader, make_button, font, MUTED, TEXT, PRIMARY, SUCCESS,
                            DANGER, BORDER)
from gui.controller import ALGO_AES, ALGO_CHAOS, ALGORITHMS
from gui.page import Page


class KeyPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        self._saved: set[str] = set()      # fingerprints the user has saved this session
        self._revealed = False
        PageHeader(self, "Key Management",
                   "Keys exist only in memory until you explicitly save them. Saved key files are password-encrypted."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=24)
        top.columnconfigure((0, 1), weight=1, uniform="k")

        cur = Card(top, "Current key")
        cur.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=4)
        self.kind = ctk.CTkSegmentedButton(cur.body, values=list(ALGORITHMS), command=lambda v: self.refresh(),
                                           selected_color=PRIMARY)
        self.kind.set(self.session.algorithm)
        self.kind.pack(fill="x", pady=(0, 10))
        self.info = InfoGrid(cur.body, ["Key type", "Fingerprint (SHA-256)", "Status", "Last generation time"])
        self.info.pack(fill="x")
        ctk.CTkLabel(cur.body, text="Key string (secret)", font=font(11), text_color=MUTED).pack(anchor="w", pady=(10, 0))
        self.entry = ctk.CTkEntry(cur.body, show="•", font=font(11))
        self.entry.pack(fill="x", pady=3)
        row = ctk.CTkFrame(cur.body, fg_color="transparent")
        row.pack(fill="x", pady=4)
        make_button(row, "Reveal / hide", self.toggle_reveal, "ghost", 120).pack(side="left", padx=(0, 6))
        make_button(row, "Copy", self.copy, "ghost", 80).pack(side="left")
        self.params = ctk.CTkLabel(cur.body, text="", font=font(11), text_color=MUTED, justify="left", anchor="w")
        self.params.pack(fill="x", pady=(8, 0))

        act = Card(top, "Actions")
        act.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=4)
        a = act.body
        make_button(a, "Generate new key", self.generate, "primary", 300).pack(pady=4)
        ctk.CTkLabel(a, text="Import a key string (CCK1-... / CAK1-...)", font=font(11), text_color=MUTED).pack(
            anchor="w", pady=(10, 0))
        self.import_entry = ctk.CTkEntry(a, placeholder_text="Paste key string here", show="•")
        self.import_entry.pack(fill="x", pady=3)
        make_button(a, "Validate and import", self.import_string, "secondary", 300).pack(pady=3)
        make_button(a, "Save key file (password-protected)...", self.save_protected, "success", 300).pack(pady=(12, 3))
        make_button(a, "Load key file...", self.load_file, "ghost", 300).pack(pady=3)
        make_button(a, "Export UNPROTECTED plaintext key...", self.export_plain, "danger", 300).pack(pady=3)
        self.msg = ctk.CTkLabel(a, text="", font=font(11), wraplength=300, justify="left")
        self.msg.pack(pady=6)

        n = Card(self, "Key security")
        n.grid(row=2, column=0, sticky="ew", padx=30, pady=(8, 8))
        box = ctk.CTkTextbox(n.body, height=190, fg_color="#0F172A", text_color=TEXT, font=font(12), wrap="word")
        box.pack(fill="x")
        box.insert("1.0", KEY_SECURITY_NOTES)
        box.configure(state="disabled")
        Banner(self, "Losing a key means losing the data. There is no recovery mechanism and no backdoor.", ui.WARN
               ).grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 24))

    # ---- helpers ----------------------------------------------------------
    def _algo(self) -> str:
        return self.kind.get()

    def on_show(self) -> None:
        self.kind.set(self.session.algorithm)
        self.refresh()

    def _say(self, text: str, color: str = MUTED) -> None:
        self.msg.configure(text=text, text_color=color)

    def refresh(self) -> None:
        key = self.session.get_key(self._algo())
        self.entry.configure(show="" if self._revealed else "•")
        self.entry.delete(0, "end")
        self.info.set("Key type", "Logistic-map chaos key (4 x float64)" if self._algo() == ALGO_CHAOS
                      else "AES-256-GCM key (256 bit)")
        if key is None:
            self.info.set("Fingerprint (SHA-256)", "-")
            self.info.set("Status", "No key loaded", ui.WARN)
            self.params.configure(text="")
            return
        fp = key.fingerprint()
        self.entry.insert(0, key.to_string())
        self.info.set("Fingerprint (SHA-256)", fp)
        saved = fp in self._saved
        self.info.set("Status", "Saved to file this session" if saved else "In memory only - NOT saved",
                      SUCCESS if saved else ui.WARN)
        if isinstance(key, ChaosKey) and self._revealed:
            self.params.configure(text=f"x0 = {key.x0!r}\nr  = {key.r!r}\nx1 = {key.x1!r}\nr1 = {key.r1!r}")
        else:
            self.params.configure(text="Parameters hidden." if isinstance(key, ChaosKey) else "")

    def toggle_reveal(self) -> None:
        self._revealed = not self._revealed
        self.refresh()

    def copy(self) -> None:
        key = self.session.get_key(self._algo())
        if key is None:
            self._say("No key to copy.", DANGER)
            return
        self.clipboard_clear()
        self.clipboard_append(key.to_string())
        self._say("Key string copied. Clear your clipboard after use.", SUCCESS)

    # ---- actions ------------------------------------------------------------
    def generate(self) -> None:
        old = self.session.get_key(self._algo())
        if old is not None and old.fingerprint() not in self._saved:
            if not ui.confirm("Replace unsaved key?", "The current key has not been saved. Data encrypted with it "
                                                      "cannot be decrypted once it is replaced.\n\nGenerate a new key anyway?"):
                return
        t0 = time.perf_counter()
        key = ChaosKey.generate() if self._algo() == ALGO_CHAOS else AESKey.generate()
        dt = time.perf_counter() - t0
        self.session.set_key(key)
        self.refresh()
        self.info.set("Last generation time", f"{dt * 1e6:.1f} us (CSPRNG: secrets / os.urandom)")
        self._say("New key generated in memory. Save it if you need to decrypt later.", SUCCESS)

    def import_string(self) -> None:
        try:
            key = key_from_string(self.import_entry.get())
        except ChaosCryptError as exc:
            self._say(f"Invalid key: {exc}", DANGER)
            return
        self.session.set_key(key)
        self.import_entry.delete(0, "end")
        self.kind.set(ALGO_CHAOS if isinstance(key, ChaosKey) else ALGO_AES)
        self.refresh()
        self._say("Key validated and imported.", SUCCESS)

    def save_protected(self) -> None:
        key = self.session.get_key(self._algo())
        if key is None:
            self._say("Generate or load a key first.", DANGER)
            return
        path = ui.ask_save("Save key file", ".json", [("Key file", "*.json")], "chaoscrypt_key.json")
        if not path:
            return
        pw = ui.ask_password(self, "Protect key file", "Choose a password (min. 8 characters). It is required to "
                                                       "load this key again.", confirm_field=True)
        if not pw:
            return
        try:
            save_key(key, path, pw)
        except (ChaosCryptError, OSError) as exc:
            self._say(f"Save failed: {exc}", DANGER)
            return
        self._saved.add(key.fingerprint())
        self.refresh()
        self._say("Key saved, encrypted with your password.", SUCCESS)

    def export_plain(self) -> None:
        key = self.session.get_key(self._algo())
        if key is None:
            self._say("Generate or load a key first.", DANGER)
            return
        if not ui.confirm("Export unprotected key?", "The file will contain the secret key in READABLE form. "
                                                     "Anyone who obtains the file can decrypt your data.\n\nContinue?"):
            return
        path = ui.ask_save("Export plaintext key", ".json", [("Key file", "*.json")], "chaoscrypt_key_PLAINTEXT.json")
        if path:
            try:
                save_key_plaintext(key, path, confirm_plaintext=True)
            except (ChaosCryptError, OSError) as exc:
                self._say(f"Export failed: {exc}", DANGER)
                return
            self._saved.add(key.fingerprint())
            self.refresh()
            self._say("Plaintext key exported. Protect this file.", ui.WARN)

    def load_file(self) -> None:
        path = ui.ask_open("Open key file", [("Key file", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            try:
                key = load_key(path)
            except ChaosCryptError as exc:
                if "password" not in str(exc).lower():
                    raise
                pw = ui.ask_password(self, "Key password", "Enter the password for this key file:")
                if not pw:
                    return
                key = load_key(path, pw)
        except ChaosCryptError as exc:
            self._say(f"Cannot load key: {exc}", DANGER)
            return
        self.session.set_key(key)
        self._saved.add(key.fingerprint())
        self.kind.set(ALGO_CHAOS if isinstance(key, ChaosKey) else ALGO_AES)
        self.refresh()
        self._say("Key loaded and validated.", SUCCESS)
