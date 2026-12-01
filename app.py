# -*- coding: utf-8 -*-
"""
HTB Academy Vault Builder
Exports HTB Academy modules to an Obsidian vault.

Usage:
    python app.py                  # Launch GUI
    python app.py -m <url> -c <cookies> [-o <output_dir>] [--local-images]
"""

from __future__ import annotations

import argparse
import os
import queue
import subprocess
import sys
import threading
from datetime import datetime
from typing import Callable

from fetcher import HTBClient
from processor import (
    add_title_if_missing,
    clean_markdown,
    download_images_locally,
    fix_image_urls,
    sanitize_filename,
)
from vault_builder import VaultBuilder

# ── GUI dependency check ───────────────────────────────────────────────────────

try:
    import customtkinter as ctk  # type: ignore

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    _HAS_CTK = True
except ImportError:
    _HAS_CTK = False
    import tkinter as tk
    from tkinter import ttk

import tkinter as tk
from tkinter import filedialog, messagebox

# ── Colours ────────────────────────────────────────────────────────────────────

_GREEN = "#9FEF00"
_RED = "#EF4444"
_BG_DARK = "#1A1A2E"
_BG_CARD = "#16213E"


# ══════════════════════════════════════════════════════════════════════════════
#  Core export logic (runs in a background thread)
# ══════════════════════════════════════════════════════════════════════════════


def export_vault(
    urls: list[str],
    cookies: str,
    vault_path: str,
    local_images: bool,
    log_fn: Callable[[str], None],
    progress_fn: Callable[[float, float, str], None],
    stop_event: threading.Event,
) -> None:
    client = HTBClient(cookies)

    log_fn("Authenticating with HackTheBox Academy…")
    if not client.authenticate():
        raise RuntimeError(
            "Authentication failed. Please refresh your cookies and try again."
        )
    log_fn("Authenticated successfully.")

    vault = VaultBuilder(vault_path)
    total = len(urls)

    for url_idx, url in enumerate(urls):
        if stop_event.is_set():
            log_fn("Export stopped by user.")
            return

        # ── Module ID + referer ────────────────────────────────────────────
        try:
            module_id = HTBClient.extract_module_id(url)
            referer = HTBClient.normalize_url(url)
        except ValueError as exc:
            log_fn(f"[ERROR] {exc}")
            continue

        log_fn(f"[{url_idx + 1}/{total}] Fetching module metadata (ID: {module_id})…")
        try:
            metadata = client.get_module_metadata(module_id, referer)
        except Exception as exc:
            log_fn(f"[ERROR] Could not fetch metadata: {exc}")
            continue

        raw_title = metadata.get("name", f"Module {module_id}")
        title = sanitize_filename(raw_title)
        log_fn(f"  Module: {title}")

        progress_fn(url_idx / total, 0.0, f"Module: {title}")

        # ── Sections ───────────────────────────────────────────────────────
        log_fn("  Fetching section list…")
        try:
            sections = client.get_module_sections(module_id, referer)
        except Exception as exc:
            log_fn(f"[ERROR] Could not fetch sections: {exc}")
            continue

        log_fn(f"  Found {len(sections)} sections.")
        images_abs = vault.images_dir(title)
        image_counter = 0

        for sec_idx, section in enumerate(sections):
            if stop_event.is_set():
                log_fn("Export stopped by user.")
                return

            sec_id: int = section.get("id", 0)
            sec_title: str = section.get("title", f"Section {sec_idx + 1}")
            sec_num = sec_idx + 1
            log_fn(f"    [{sec_num}/{len(sections)}] {sec_title}")

            section_progress = sec_num / len(sections)
            overall_progress = (url_idx + (sec_num / len(sections))) / total
            progress_fn(
                overall_progress,
                section_progress,
                f"{title} — {sec_title} ({sec_num}/{len(sections)})",
            )

            try:
                content = client.get_section_content(module_id, sec_id, referer)
            except Exception as exc:
                log_fn(f"      [WARNING] Failed to fetch section: {exc}")
                content = ""

            content = clean_markdown(content)
            content = add_title_if_missing(content, sec_title)

            if local_images:
                content, image_counter = download_images_locally(
                    content=content,
                    module_id=module_id,
                    images_abs_dir=images_abs,
                    images_ref_prefix="images",
                    fetch_fn=client.fetch_image,
                    counter=image_counter,
                )
            else:
                content = fix_image_urls(content)

            vault.save_section(title, sec_num, sec_title, content)

        vault.save_module_index(title, metadata, sections)
        log_fn(f"  ✓ Saved: {title}")
        progress_fn((url_idx + 1) / total, 1.0, f"Done: {title}")

    vault.save_home_index()
    log_fn("─" * 50)
    log_fn("Vault creation complete!")
    log_fn(f"Location: {vault_path}")


# ══════════════════════════════════════════════════════════════════════════════
#  GUI
# ══════════════════════════════════════════════════════════════════════════════


class App:
    def __init__(self) -> None:
        if _HAS_CTK:
            self.root = ctk.CTk()
        else:
            self.root = tk.Tk()

        self.root.title("HTB Academy Vault Builder")
        self.root.geometry("920x720")
        self.root.minsize(700, 560)

        self._stop_event = threading.Event()
        self._log_q: queue.Queue[str | None] = queue.Queue()
        self._prog_q: queue.Queue[tuple[float, float, str]] = queue.Queue()

        self._vault_path: str = ""

        if _HAS_CTK:
            self._build_ctk()
        else:
            self._build_tk()

        self.root.after(100, self._poll)

    # ── CTK layout ────────────────────────────────────────────────────────────

    def _build_ctk(self) -> None:
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        outer = ctk.CTkFrame(self.root, fg_color=_BG_DARK)
        outer.grid(sticky="nsew")
        outer.grid_rowconfigure(3, weight=1)
        outer.grid_columnconfigure(0, weight=1)

        # ── Header ────────────────────────────────────────────────────────
        hdr = ctk.CTkFrame(outer, fg_color=_BG_CARD, corner_radius=0)
        hdr.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            hdr,
            text="  HTB Academy  Vault Builder",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=_GREEN,
            anchor="w",
        ).pack(side="left", padx=20, pady=14)
        ctk.CTkLabel(
            hdr,
            text="Export modules → Obsidian vault",
            font=ctk.CTkFont(size=12),
            text_color="#888",
            anchor="e",
        ).pack(side="right", padx=20)

        # ── Config card ───────────────────────────────────────────────────
        cfg = ctk.CTkFrame(outer, fg_color=_BG_CARD)
        cfg.grid(row=1, column=0, sticky="ew", padx=14, pady=(12, 6))
        cfg.grid_columnconfigure(1, weight=1)

        self._ctk_row(cfg, 0, "Module URLs\n(one per line):", self._mk_url_box)
        self._ctk_row(cfg, 1, "Session Cookies:", self._mk_cookies_entry)
        self._ctk_row(cfg, 2, "Output Directory:", self._mk_output_row)
        self._ctk_row(cfg, 3, "Vault Name:", self._mk_vault_name_entry)

        self._local_img_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            cfg,
            text="Download images locally (recommended for offline use)",
            variable=self._local_img_var,
            checkbox_height=18,
            checkbox_width=18,
        ).grid(row=4, column=1, sticky="w", padx=10, pady=(4, 12))

        # ── Progress card ─────────────────────────────────────────────────
        prg = ctk.CTkFrame(outer, fg_color=_BG_CARD)
        prg.grid(row=2, column=0, sticky="ew", padx=14, pady=6)
        prg.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(prg, text="Overall:", width=70, anchor="e").grid(
            row=0, column=0, padx=(12, 6), pady=6
        )
        self._overall_bar = ctk.CTkProgressBar(prg, progress_color=_GREEN)
        self._overall_bar.set(0)
        self._overall_bar.grid(row=0, column=1, sticky="ew", padx=(0, 6), pady=6)
        self._overall_lbl = ctk.CTkLabel(prg, text="0%", width=38, anchor="w")
        self._overall_lbl.grid(row=0, column=2, padx=(0, 12))

        ctk.CTkLabel(prg, text="Section:", width=70, anchor="e").grid(
            row=1, column=0, padx=(12, 6), pady=6
        )
        self._section_bar = ctk.CTkProgressBar(prg, progress_color="#3B82F6")
        self._section_bar.set(0)
        self._section_bar.grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=6)
        self._section_lbl = ctk.CTkLabel(prg, text="0%", width=38, anchor="w")
        self._section_lbl.grid(row=1, column=2, padx=(0, 12))

        self._status_lbl = ctk.CTkLabel(
            prg, text="Idle", text_color="#888", anchor="w", font=ctk.CTkFont(size=11)
        )
        self._status_lbl.grid(
            row=2, column=0, columnspan=3, sticky="w", padx=12, pady=(0, 8)
        )

        # ── Log ───────────────────────────────────────────────────────────
        log_card = ctk.CTkFrame(outer, fg_color=_BG_CARD)
        log_card.grid(row=3, column=0, sticky="nsew", padx=14, pady=6)
        log_card.grid_rowconfigure(1, weight=1)
        log_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(log_card, text="Log", anchor="w", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(8, 0)
        )
        self._log_box = ctk.CTkTextbox(
            log_card,
            state="disabled",
            font=ctk.CTkFont(family="Courier New", size=11),
            fg_color="#0D0D1A",
            text_color="#C8C8D0",
        )
        self._log_box.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

        # ── Buttons ───────────────────────────────────────────────────────
        btn_row = ctk.CTkFrame(outer, fg_color="transparent")
        btn_row.grid(row=4, column=0, pady=(4, 14))

        self._start_btn = ctk.CTkButton(
            btn_row,
            text="  Start Export",
            width=160,
            height=38,
            fg_color=_GREEN,
            hover_color="#7BC600",
            text_color="black",
            font=ctk.CTkFont(weight="bold"),
            command=self._start,
        )
        self._start_btn.grid(row=0, column=0, padx=10)

        self._stop_btn = ctk.CTkButton(
            btn_row,
            text="  Stop",
            width=110,
            height=38,
            fg_color=_RED,
            hover_color="#B91C1C",
            state="disabled",
            command=self._stop,
        )
        self._stop_btn.grid(row=0, column=1, padx=10)

        self._open_btn = ctk.CTkButton(
            btn_row,
            text="  Open Vault",
            width=140,
            height=38,
            command=self._open_vault,
        )
        self._open_btn.grid(row=0, column=2, padx=10)

    # helpers for ctk row building
    def _ctk_row(self, parent, row, label, builder_fn) -> None:
        lbl = ctk.CTkLabel(parent, text=label, anchor="e", justify="right", width=130)
        lbl.grid(row=row, column=0, sticky="ne", padx=(12, 6), pady=6)
        builder_fn(parent, row)

    def _mk_url_box(self, parent, row) -> None:
        self._url_box = ctk.CTkTextbox(parent, height=80)
        self._url_box.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=6)

    def _mk_cookies_entry(self, parent, row) -> None:
        self._cookies_entry = ctk.CTkEntry(
            parent, show="•", placeholder_text="Paste cookies here…"
        )
        self._cookies_entry.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=6)

    def _mk_output_row(self, parent, row) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=6)
        frame.grid_columnconfigure(0, weight=1)

        self._out_var = tk.StringVar(
            value=os.path.join(os.path.expanduser("~"), "HTB-Vault")
        )
        ctk.CTkEntry(frame, textvariable=self._out_var).grid(
            row=0, column=0, sticky="ew", padx=(0, 6)
        )
        ctk.CTkButton(
            frame, text="Browse", width=70, command=self._browse
        ).grid(row=0, column=1)

    def _mk_vault_name_entry(self, parent, row) -> None:
        self._vault_name_var = tk.StringVar(value="HTB Academy")
        ctk.CTkEntry(parent, textvariable=self._vault_name_var).grid(
            row=row, column=1, sticky="ew", padx=(0, 12), pady=6
        )

    # ── Plain Tk fallback layout ───────────────────────────────────────────────

    def _build_tk(self) -> None:
        from tkinter import ttk

        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)

        ttk.Label(main, text="Module URLs (one per line):").pack(anchor="w")
        self._url_box = tk.Text(main, height=5)
        self._url_box.pack(fill="x", pady=2)

        ttk.Label(main, text="Session Cookies:").pack(anchor="w")
        self._cookies_entry = ttk.Entry(main, show="*")
        self._cookies_entry.pack(fill="x", pady=2)

        dir_f = ttk.Frame(main)
        dir_f.pack(fill="x", pady=2)
        ttk.Label(dir_f, text="Output:").pack(side="left")
        self._out_var = tk.StringVar(
            value=os.path.join(os.path.expanduser("~"), "HTB-Vault")
        )
        ttk.Entry(dir_f, textvariable=self._out_var).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(dir_f, text="Browse", command=self._browse).pack(side="left")

        name_f = ttk.Frame(main)
        name_f.pack(fill="x", pady=2)
        ttk.Label(name_f, text="Vault Name:").pack(side="left")
        self._vault_name_var = tk.StringVar(value="HTB Academy")
        ttk.Entry(name_f, textvariable=self._vault_name_var).pack(
            side="left", fill="x", expand=True
        )

        self._local_img_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            main, text="Download images locally", variable=self._local_img_var
        ).pack(anchor="w", pady=2)

        self._overall_bar = ttk.Progressbar(main, maximum=100)
        self._overall_bar.pack(fill="x", pady=1)
        self._section_bar = ttk.Progressbar(main, maximum=100)
        self._section_bar.pack(fill="x", pady=1)
        self._status_lbl = ttk.Label(main, text="Idle")
        self._status_lbl.pack(anchor="w")
        self._overall_lbl = ttk.Label(main, text="0%")
        self._overall_lbl.pack(anchor="w")
        self._section_lbl = ttk.Label(main, text="0%")
        self._section_lbl.pack(anchor="w")

        self._log_box = tk.Text(main, height=12, state="disabled")
        self._log_box.pack(fill="both", expand=True, pady=4)

        btn_f = ttk.Frame(main)
        btn_f.pack(pady=4)
        self._start_btn = ttk.Button(btn_f, text="Start", command=self._start)
        self._start_btn.pack(side="left", padx=4)
        self._stop_btn = ttk.Button(
            btn_f, text="Stop", command=self._stop, state="disabled"
        )
        self._stop_btn.pack(side="left", padx=4)
        self._open_btn = ttk.Button(
            btn_f, text="Open Vault", command=self._open_vault
        )
        self._open_btn.pack(side="left", padx=4)

    # ── Actions ───────────────────────────────────────────────────────────────

    def _browse(self) -> None:
        path = filedialog.askdirectory(title="Select output directory")
        if path:
            self._out_var.set(path)

    def _start(self) -> None:
        if _HAS_CTK:
            urls_raw = self._url_box.get("1.0", "end").strip()
            cookies = self._cookies_entry.get().strip()
        else:
            urls_raw = self._url_box.get("1.0", "end").strip()
            cookies = self._cookies_entry.get().strip()

        urls = [u.strip() for u in urls_raw.splitlines() if u.strip()]
        if not urls:
            messagebox.showerror("Missing input", "Enter at least one module URL.")
            return
        if not cookies:
            messagebox.showerror("Missing input", "Paste your session cookies.")
            return

        output_dir = self._out_var.get().strip()
        vault_name = (self._vault_name_var.get().strip() or "HTB Academy")
        self._vault_path = os.path.join(output_dir, vault_name)

        self._stop_event.clear()
        self._set_running(True)
        self._clear_log()
        self._set_progress(0.0, 0.0, "Starting…")

        def _worker() -> None:
            try:
                export_vault(
                    urls=urls,
                    cookies=cookies,
                    vault_path=self._vault_path,
                    local_images=self._local_img_var.get(),
                    log_fn=lambda m: self._log_q.put(m),
                    progress_fn=lambda o, s, t: self._prog_q.put((o, s, t)),
                    stop_event=self._stop_event,
                )
            except Exception as exc:
                self._log_q.put(f"[ERROR] {exc}")
            finally:
                self._log_q.put(None)  # sentinel → export done

        threading.Thread(target=_worker, daemon=True).start()

    def _stop(self) -> None:
        self._stop_event.set()

    def _open_vault(self) -> None:
        if self._vault_path and os.path.isdir(self._vault_path):
            if sys.platform == "win32":
                os.startfile(self._vault_path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self._vault_path])
            else:
                subprocess.Popen(["xdg-open", self._vault_path])
        else:
            out = self._out_var.get().strip()
            name = self._vault_name_var.get().strip() or "HTB Academy"
            path = os.path.join(out, name)
            messagebox.showinfo("Vault not found", f"No vault found at:\n{path}")

    # ── Log helpers ───────────────────────────────────────────────────────────

    def _append_log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_box.configure(state="normal")
        self._log_box.insert("end", f"[{ts}] {msg}\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _clear_log(self) -> None:
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")

    # ── Progress helpers ──────────────────────────────────────────────────────

    def _set_progress(self, overall: float, section: float, status: str = "") -> None:
        if _HAS_CTK:
            self._overall_bar.set(overall)
            self._section_bar.set(section)
            self._overall_lbl.configure(text=f"{int(overall * 100)}%")
            self._section_lbl.configure(text=f"{int(section * 100)}%")
            self._status_lbl.configure(text=status or "Idle")
        else:
            self._overall_bar["value"] = overall * 100
            self._section_bar["value"] = section * 100
            self._overall_lbl.configure(text=f"{int(overall * 100)}%")
            self._section_lbl.configure(text=f"{int(section * 100)}%")
            self._status_lbl.configure(text=status or "Idle")

    def _set_running(self, running: bool) -> None:
        if _HAS_CTK:
            state_on, state_off = "disabled", "normal"
        else:
            state_on, state_off = "disabled", "normal"

        if running:
            self._start_btn.configure(state=state_on)
            self._stop_btn.configure(state=state_off)
        else:
            self._start_btn.configure(state=state_off)
            self._stop_btn.configure(state=state_on)

    # ── Event loop polling ────────────────────────────────────────────────────

    def _poll(self) -> None:
        while not self._log_q.empty():
            msg = self._log_q.get_nowait()
            if msg is None:
                self._set_running(False)
                self._set_progress(
                    *([self._get_progress_val(self._overall_bar)] +
                      [self._get_progress_val(self._section_bar)]),
                    "Done",
                )
            else:
                self._append_log(msg)

        while not self._prog_q.empty():
            overall, section, status = self._prog_q.get_nowait()
            self._set_progress(overall, section, status)

        self.root.after(80, self._poll)

    def _get_progress_val(self, bar) -> float:
        if _HAS_CTK:
            return bar.get()
        return bar["value"] / 100.0

    def run(self) -> None:
        self.root.mainloop()


# ══════════════════════════════════════════════════════════════════════════════
#  CLI mode
# ══════════════════════════════════════════════════════════════════════════════


def _cli() -> None:
    parser = argparse.ArgumentParser(
        description="HTB Academy Vault Builder — export modules to Obsidian vault"
    )
    parser.add_argument("-m", "--module", required=True, help="Module URL (repeat for multiple)", action="append", dest="urls")
    parser.add_argument("-c", "--cookies", required=True, help="HTB Academy session cookies")
    parser.add_argument("-o", "--output", default=os.path.join(os.path.expanduser("~"), "HTB-Vault"), help="Output directory (default: ~/HTB-Vault)")
    parser.add_argument("--vault-name", default="HTB Academy", help="Vault folder name")
    parser.add_argument("--local-images", action="store_true", help="Download images locally")
    args = parser.parse_args()

    vault_path = os.path.join(args.output, args.vault_name)
    stop = threading.Event()

    def log(msg: str) -> None:
        print(msg)

    def prog(overall: float, section: float, status: str) -> None:
        pct = int(overall * 100)
        bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
        print(f"\r  [{bar}] {pct:3d}%  {status[:50]:<50}", end="", flush=True)

    try:
        export_vault(
            urls=args.urls,
            cookies=args.cookies,
            vault_path=vault_path,
            local_images=args.local_images,
            log_fn=log,
            progress_fn=prog,
            stop_event=stop,
        )
        print()
    except KeyboardInterrupt:
        stop.set()
        print("\nInterrupted.")
    except Exception as exc:
        print(f"\n[ERROR] {exc}")
        sys.exit(1)


# ══════════════════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if len(sys.argv) > 1:
        _cli()
    else:
        if not _HAS_CTK:
            print(
                "customtkinter not found — install it for the best experience:\n"
                "    pip install customtkinter\n"
                "Falling back to standard tkinter.\n"
            )
        App().run()
