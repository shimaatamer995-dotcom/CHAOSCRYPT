"""About page: purpose, scope, honest limitations, project map."""
from __future__ import annotations

import customtkinter as ctk

from gui import components as ui
from gui.components import Banner, Card, PageHeader, font, TEXT
from gui.page import Page

SECTIONS = [
    ("Project team", "Under the supervision of: Dr. Ali Taqi al-Din\n"
                     "Shimaa Tamer Abdullah Mohamed Hussin Abobadr  -  ID 8241450\n"
                     "Sara Ahmed Mohamed Zalat  -  ID 8241270\n"
                     "Faculty of Artificial Intelligence, Horus University in Egypt"),
    ("CHAOSCRYPT - Advanced Image Encryption and Security Analysis System",
     "A university-level cryptography research project. It implements an EXPERIMENTAL chaos-based image cipher "
     "(logistic map, key-dependent pixel permutation, two-pass modular diffusion) and benchmarks it against "
     "AES-256-GCM using standard statistical metrics and real timing measurements."),
    ("What is implemented",
     "- Chaos cipher: logistic map x(n+1) = r x(n) (1 - x(n)), permutation by rank order, forward/backward "
     "diffusion mod 256, exact reversibility, per-message salt.\n"
     "- AES-256-GCM baseline with random 96-bit nonces (never reused), authenticated header and ciphertext.\n"
     "- Password-protected key files (scrypt + AES-GCM), fingerprints, explicit-only export.\n"
     "- Metrics: Shannon entropy, 3-direction correlation, NPCR, UACI, key sensitivity, pixel differences, "
     "chi-square histogram uniformity.\n"
     "- Experiment runner with timing (mean/min/max/std), throughput, memory, sizes; CSV/PDF export; 8 charts."),
    ("Limitations (please read)",
     "- The chaos cipher is NOT a secure cipher. Its diffusion is affine over Z_256 and its permutation is fixed per "
     "key/salt, which makes known- and chosen-plaintext attacks realistic. It has no integrity protection.\n"
     "- Good entropy/NPCR/UACI/correlation numbers do not prove security.\n"
     "- Floating-point logistic maps are finite-state and eventually periodic; the effective key space is much "
     "smaller than the nominal one.\n"
     "- Timings come from a pure-Python/NumPy implementation and are specific to the machine they were measured on.\n"
     "- Use AES-256-GCM (or another vetted AEAD) for any real data."),
    ("Where to find things",
     "research/research_paper.md - paper draft (numbers measured by the included experiment runner)\n"
     "research/methodology.md - algorithm, threat model and experimental protocol\n"
     "research/references.bib - references (verify each entry before submission)\n"
     "research/diagrams.md - Mermaid architecture and flow diagrams\n"
     "results/ and exports/ - recorded experiments, charts, CSV and PDF reports\n"
     "tests/ - automated test suite (run: python -m pytest)"),
]


class AboutPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        PageHeader(self, "About Project", "Version 1.0 - research prototype for educational use."
                   ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        Banner(self, "Experimental software. Not audited. Do not protect real secrets with the chaos cipher.",
               ui.DANGER).grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=2, column=0, sticky="w", padx=30, pady=6)
        for name, caption in (("university_logo.png", "Horus University in Egypt (HUE)"),
                              ("faculty_logo.png", "Faculty of Artificial Intelligence")):
            img = ui.logo(110, name)
            if img is not None:
                ctk.CTkLabel(row, text="  " + caption + "      ", image=img, compound="left",
                             font=font(14, "bold"), text_color=TEXT).pack(side="left", padx=(0, 18))
        for i, (title, text) in enumerate(SECTIONS, start=3):
            card = Card(self, title)
            card.grid(row=i, column=0, sticky="ew", padx=30, pady=6)
            ctk.CTkLabel(card.body, text=text, font=font(12), text_color=TEXT, justify="left", anchor="w",
                         wraplength=980).pack(fill="x")
        ctk.CTkFrame(self, height=20, fg_color="transparent").grid(row=len(SECTIONS) + 3, column=0)
