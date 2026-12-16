import os
import posixpath
import queue
import shlex
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_TITLE = "ADB Folder Sync"
ADB_DEFAULT = "adb"


class AdbSyncApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("880x790")
        self.root.minsize(740, 660)
        self.events = queue.Queue()
        self.busy = False
        self.cancel_event = threading.Event()
        self.adb_path = tk.StringVar(value=ADB_DEFAULT)
        self.source = tk.StringVar()
        self.destination = tk.StringVar(value="/sdcard/Download")
        self.status = tk.StringVar(value="Connect your Android phone with USB debugging enabled.")
        self.device = None
        self.mode = tk.StringVar(value="copy_skip")
        # Completed manual preview: (source, destination, device) -> {relative_path: exists}
        self.scan_cache = None
        self.scan_cache_key = None
        self._build()
        self.root.after(100, self._poll_events)

    def _build(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(14, weight=1)
        ttk.Label(main, text="ADB Folder Sync", font=("Segoe UI", 17, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))

        ttk.Label(main, text="ADB executable").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(main, textvariable=self.adb_path).grid(row=1, column=1, sticky="ew", padx=8)
        ttk.Button(main, text="Browse…", command=self._browse_adb).grid(row=1, column=2)
        ttk.Label(main, text="PC source folder").grid(row=2, column=0, sticky="w", pady=5)
        ttk.Entry(main, textvariable=self.source).grid(row=2, column=1, sticky="ew", padx=8)
        ttk.Button(main, text="Browse…", command=self._browse_source).grid(row=2, column=2)
        ttk.Label(main, text="Phone destination").grid(row=3, column=0, sticky="w", pady=5)
        ttk.Entry(main, textvariable=self.destination).grid(row=3, column=1, sticky="ew", padx=8)
        ttk.Button(main, text="Browse phone…", command=self._browse_phone).grid(row=3, column=2)

        mode_frame = ttk.LabelFrame(main, text="Transfer mode (select one)", padding=9)
        mode_frame.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(10, 8))
        modes = [
            ("copy_all", "Copy all without scanning (overwrite existing files)"),
            ("copy_skip", "Copy files, skipping anything that already exists"),
            ("move_all", "Move all without scanning (overwrite, then remove PC originals)"),
            ("move_skip", "Move files, skipping anything that already exists"),
        ]
        for i, (value, label) in enumerate(modes):
            ttk.Checkbutton(mode_frame, text=label, variable=self.mode, onvalue=value,
                            offvalue="", command=lambda v=value: self._select_mode(v)).grid(
                row=i, column=0, sticky="w", pady=2)

        actions = ttk.Frame(main)
        actions.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(4, 8))
        self.connect_btn = ttk.Button(actions, text="Connect / Detect phone", command=self._connect)
        self.connect_btn.pack(side="left")
        self.scan_btn = ttk.Button(actions, text="Preview scan", command=self._scan)
        self.scan_btn.pack(side="left", padx=8)
        self.copy_btn = ttk.Button(actions, text="Start", command=self._start_transfer)
        self.copy_btn.pack(side="left")
        self.stop_btn = ttk.Button(actions, text="Stop", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)

        ttk.Label(main, textvariable=self.status, wraplength=830).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 8))
        self.scan_progress_label = tk.StringVar(value="Scan / comparison: not started")
        ttk.Label(main, textvariable=self.scan_progress_label).grid(row=7, column=0, columnspan=3, sticky="w")
        self.scan_progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.scan_progress.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        self.copy_progress_label = tk.StringVar(value="Transfer: not started")
        ttk.Label(main, textvariable=self.copy_progress_label).grid(row=9, column=0, columnspan=3, sticky="w")
        self.copy_progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.copy_progress.grid(row=10, column=0, columnspan=3, sticky="ew", pady=(2, 10))

        log_frame = ttk.LabelFrame(main, text="Activity log", padding=8)
        log_frame.grid(row=14, column=0, columnspan=3, sticky="nsew", pady=(6, 0))
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log = tk.Text(log_frame, height=13, wrap="none", state="disabled", font=("Consolas", 9))
        self.log.grid(row=0, column=0, sticky="nsew")
        yscroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=yscroll.set)
        ttk.Label(main, text=("Skip modes check destination filename existence (not file contents). "
                              "Move modes delete a PC original only after ADB confirms that file copied successfully. "
                              "Nothing on the phone is deleted."),
                  foreground="#555", wraplength=830).grid(row=15, column=0, columnspan=3, sticky="w", pady=(9, 0))

    def _select_mode(self, value):
        # Checkbuttons act like a radio group while retaining the requested checkbox appearance.
        self.mode.set(value)

    def _log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _browse_adb(self):
        p = filedialog.askopenfilename(title="Select adb.exe", filetypes=[("ADB executable", "adb.exe"), ("All files", "*.*")])
        if p:
            self.adb_path.set(p)

    def _browse_source(self):
        p = filedialog.askdirectory(title="Select PC source folder")
        if p:
            self.source.set(p)
            self._invalidate_cache()

    def _invalidate_cache(self):
        self.scan_cache = None
        self.scan_cache_key = None

    def _adb(self, *args, timeout=60):
        exe = self.adb_path.get().strip() or "adb"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.run([exe, *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              creationflags=flags)

    def _shell(self, command, timeout=60):
        return self._adb("shell", command, timeout=timeout)

    def _start_worker(self, task, stoppable=True):
        if self.busy:
            return False
        self.cancel_event.clear()
        self.busy = True
        self._set_buttons(False, stoppable)
        threading.Thread(target=task, daemon=True).start()
        return True

    def _set_buttons(self, enabled, stoppable=False):
        state = "normal" if enabled else "disabled"
        for b in (self.connect_btn, self.scan_btn, self.copy_btn):
            b.configure(state=state)
        self.stop_btn.configure(state="normal" if (not enabled and stoppable) else "disabled")

    def _stop(self):
        self.cancel_event.set()
        self.status.set("Stopping… waiting for the current ADB operation to finish.")
        self.stop_btn.configure(state="disabled")

    def _finish(self, message):
        self.events.put(("finish", message))

    def _connect(self):
        self._start_worker(self._connect_worker, False)

    def _connect_worker(self):
        try:
            r = self._adb("devices", timeout=20)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or "Could not run ADB.")
            devices = []
            for line in r.stdout.splitlines()[1:]:
                bits = line.strip().split()
                if len(bits) >= 2 and bits[1] == "device":
                    devices.append(bits[0])
            if not devices:
                raise RuntimeError("No authorized device found. Enable USB debugging and accept the phone's authorization prompt.")
            self.device = devices[0]
            self._invalidate_cache()
            self.events.put(("log", f"Connected: {self.device}"))
            self._finish(f"Connected to {self.device}")
        except Exception as e:
            self._finish(f"Connection failed: {e}")

    def _validate(self):
        src = self.source.get().strip()
        dest = self.destination.get().strip().rstrip("/") or "/"
        if not src or not os.path.isdir(src):
            raise ValueError("Choose an existing PC source folder.")
        if not dest.startswith("/"):
            raise ValueError("Phone destination must be an absolute Android path, e.g. /sdcard/Download.")
        if not self.device:
            raise ValueError("Connect / detect your phone first.")
        return os.path.abspath(src), dest

    def _cache_key(self, src, dest):
        return (os.path.normcase(os.path.abspath(src)), dest.rstrip("/") or "/", self.device)

    def _walk_files(self, src):
        for root, dirs, files in os.walk(src):
            if self.cancel_event.is_set():
                return
            dirs.sort()
            files.sort()
            for name in files:
                if self.cancel_event.is_set():
                    return
                yield os.path.join(root, name)

    def _remote_exists(self, remote_path):
        r = self._shell(f"test -e {shlex.quote(remote_path)} && echo EXISTS || echo MISSING", timeout=30)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or f"Could not check {remote_path}")
        return "EXISTS" in r.stdout

    def _ensure_remote_dir(self, remote_dir):
        r = self._shell(f"mkdir -p {shlex.quote(remote_dir)}", timeout=30)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or f"Could not create {remote_dir}")

    def _push_one(self, local, remote):
        self._ensure_remote_dir(posixpath.dirname(remote))
        result = self._adb("push", local, remote, timeout=900)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout).strip() or "ADB push failed")

    def _scan(self):
        try:
            src, dest = self._validate()
        except Exception as e:
            messagebox.showerror("Cannot scan", str(e))
            return
        self._start_worker(lambda: self._preview_worker(src, dest), True)

    def _preview_worker(self, src, dest):
        try:
            files = list(self._walk_files(src))
            if self.cancel_event.is_set():
                raise InterruptedError
            total = len(files)
            exists_map = {}
            exists_count = 0
            self.events.put(("scan_progress", (0, max(total, 1), f"Preview scan: 0/{total} files (0%)")))
            for i, local in enumerate(files, 1):
                if self.cancel_event.is_set():
                    raise InterruptedError
                rel = os.path.relpath(local, src).replace("\\", "/")
                exists = self._remote_exists(posixpath.join(dest, rel))
                exists_map[rel] = exists
                if exists:
                    exists_count += 1
                if i % 2 == 0 or i == total:
                    pct = i * 100 // max(total, 1)
                    self.events.put(("scan_progress", (i, max(total, 1), f"Preview scan: {i}/{total} files ({pct}%)")))
            if self.cancel_event.is_set():
                raise InterruptedError
            self.scan_cache = exists_map
            self.scan_cache_key = self._cache_key(src, dest)
            self.events.put(("log", f"Manual scan cached: {total} files; {exists_count} already exist; {total-exists_count} missing."))
            self._finish(f"Preview complete: {exists_count} exist; {total-exists_count} missing. Start will reuse this scan without scanning again (unless source, destination, or device changes).")
        except InterruptedError:
            self._invalidate_cache()
            self._finish("Preview scan stopped; no reusable scan result was saved.")
        except Exception as e:
            self._invalidate_cache()
            self._finish(f"Preview scan failed: {e}")

    def _start_transfer(self):
        try:
            src, dest = self._validate()
        except Exception as e:
            messagebox.showerror("Cannot start", str(e))
            return
        mode = self.mode.get() or "copy_skip"
        descriptions = {
            "copy_all": "Copy every source file. Existing phone files with the same path will be overwritten. No existence scan.",
            "copy_skip": "Copy source files only when the destination path does not already exist. If a completed Preview scan matches these folders/device, it will be reused; otherwise checking and copying run together.",
            "move_all": "Copy every source file, overwriting same-path phone files, then delete each PC original only after successful copy. No existence scan.",
            "move_skip": "Copy only files whose destination path is missing, then delete only successfully copied PC originals. If a completed Preview scan matches these folders/device, it will be reused.",
        }
        if not messagebox.askyesno("Confirm operation", descriptions[mode] + "\n\nContinue?"):
            return
        cache = None
        if mode in ("copy_skip", "move_skip") and self.scan_cache_key == self._cache_key(src, dest):
            cache = dict(self.scan_cache or {})
        self._start_worker(lambda: self._transfer_worker(src, dest, mode, cache), True)

    def _transfer_worker(self, src, dest, mode, cached_scan):
        try:
            self.events.put(("status", "Preparing destination…"))
            self._ensure_remote_dir(dest)
            files = list(self._walk_files(src))
            if self.cancel_event.is_set():
                raise InterruptedError
            total = len(files)
            is_move = mode.startswith("move")
            skip_existing = mode.endswith("skip")
            cached = cached_scan is not None and skip_existing
            total_source_bytes = sum(os.path.getsize(p) for p in files)
            copied = skipped = failed = checked = 0
            bytes_copied = bytes_processed = 0
            self.events.put(("scan_progress", (0, max(total, 1),
                f"Scan: {'reusing completed preview' if cached else ('not needed' if not skip_existing else 'checking while copying')}")))
            self.events.put(("copy_progress", (0, max(total, 1), 0, total_source_bytes,
                f"Transfer: 0/{total} files · 0 B / {total_source_bytes:,} B")))

            # No existence check is needed for overwrite modes. For skip modes without
            # a manual preview, a producer checks each path and a consumer copies as
            # soon as a result arrives. The bounded queue keeps memory use modest.
            if not skip_existing:
                work_q = queue.Queue()
                for local in files:
                    if self.cancel_event.is_set():
                        break
                    rel = os.path.relpath(local, src).replace("\\", "/")
                    work_q.put((local, rel, False))
                work_q.put(None)
                self.events.put(("scan_progress", (total, max(total, 1), f"Scan: not needed ({total} files queued)")))
            elif cached:
                work_q = queue.Queue()
                for local in files:
                    if self.cancel_event.is_set():
                        break
                    rel = os.path.relpath(local, src).replace("\\", "/")
                    exists = cached_scan.get(rel, False)
                    work_q.put((local, rel, exists))
                work_q.put(None)
                self.events.put(("scan_progress", (total, max(total, 1), f"Scan: reused manual preview ({total}/{total}, 100%)")))
            else:
                work_q = queue.Queue()
                scan_errors = []
                def scanner():
                    try:
                        for i, local in enumerate(files, 1):
                            if self.cancel_event.is_set():
                                break
                            rel = os.path.relpath(local, src).replace("\\", "/")
                            exists = self._remote_exists(posixpath.join(dest, rel))
                            work_q.put((local, rel, exists))
                            pct = i * 100 // max(total, 1)
                            self.events.put(("scan_progress", (i, max(total, 1), f"Checking destination: {i}/{total} files ({pct}%)")))
                    except Exception as e:
                        scan_errors.append(e)
                    finally:
                        work_q.put(None)
                scan_thread = threading.Thread(target=scanner, daemon=True)
                scan_thread.start()

            self.events.put(("log", f"Started {mode}: {total} files, {total_source_bytes:,} source bytes. " +
                ("Reusing manual scan; no second scan." if cached else
                 ("Checking and copying concurrently." if skip_existing else "Overwrite mode: no existence scan."))))

            while True:
                if self.cancel_event.is_set():
                    break
                try:
                    item = work_q.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is None:
                    break
                local, rel, exists = item
                checked += 1
                size = os.path.getsize(local)
                bytes_processed += size
                remote = posixpath.join(dest, rel)
                if skip_existing and exists:
                    skipped += 1
                    self.events.put(("log", f"SKIPPED (already exists): {rel}"))
                else:
                    if self.cancel_event.is_set():
                        break
                    self.events.put(("status", f"Copying {checked}/{total}: {rel}"))
                    try:
                        self._push_one(local, remote)
                        copied += 1
                        bytes_copied += size
                        self.events.put(("log", f"COPIED: {rel}"))
                        if is_move:
                            try:
                                os.remove(local)
                                self.events.put(("log", f"REMOVED PC ORIGINAL: {rel}"))
                            except OSError as e:
                                failed += 1
                                self.events.put(("log", f"COPIED BUT COULD NOT REMOVE SOURCE: {rel} — {e}"))
                    except Exception as e:
                        failed += 1
                        self.events.put(("log", f"FAILED: {rel} — {e}"))
                pct = checked * 100 // max(total, 1)
                self.events.put(("copy_progress", (copied + skipped + failed, max(total, 1), bytes_copied,
                    total_source_bytes, f"Processed: {copied+skipped+failed}/{total} ({pct}%) · Copied: {copied} ({bytes_copied:,} B) · Skipped: {skipped} · Failed: {failed}")))

            if skip_existing and not cached:
                scan_thread.join()
                if scan_errors:
                    raise RuntimeError(f"Destination scan failed: {scan_errors[0]}")
            if self.cancel_event.is_set():
                raise InterruptedError
            self._finish(f"Finished. Copied: {copied} ({bytes_copied:,} bytes); skipped: {skipped}; failed: {failed}.")
        except InterruptedError:
            self._finish(f"Stopped. Completed copies are kept; remaining files were not processed. Copied: {copied if 'copied' in locals() else 0}; skipped: {skipped if 'skipped' in locals() else 0}; failed: {failed if 'failed' in locals() else 0}.")
        except Exception as e:
            self._finish(f"Operation failed: {e}")

    def _browse_phone(self):
        if not self.device:
            messagebox.showinfo("Connect first", "Click Connect / Detect phone first.")
            return
        self._phone_picker(self.destination.get().strip() or "/sdcard")

    def _phone_picker(self, initial):
        win = tk.Toplevel(self.root)
        win.title("Choose phone destination")
        win.geometry("520x440")
        win.transient(self.root)
        current = tk.StringVar(value=initial)
        ttk.Label(win, text="Current phone folder:").pack(anchor="w", padx=12, pady=(12, 2))
        ttk.Entry(win, textvariable=current).pack(fill="x", padx=12)
        listing = tk.Listbox(win)
        listing.pack(fill="both", expand=True, padx=12, pady=10)

        def load(path=None):
            p = (path or current.get()).strip().rstrip("/") or "/"
            r = self._shell(f"ls -1p {shlex.quote(p)} 2>/dev/null", timeout=30)
            if r.returncode != 0:
                messagebox.showerror("Browse failed", "Cannot read this folder. Check the path and phone permissions.", parent=win)
                return
            current.set(p)
            listing.delete(0, "end")
            listing.insert("end", "..")
            for name in r.stdout.splitlines():
                name = name.strip()
                if name.endswith("/"):
                    listing.insert("end", name[:-1])

        def open_selected(_event=None):
            sel = listing.curselection()
            if not sel:
                return
            name = listing.get(sel[0])
            if name == "..":
                new = posixpath.dirname(current.get().rstrip("/")) or "/"
            else:
                new = posixpath.join(current.get().rstrip("/"), name)
            load(new)

        listing.bind("<Double-Button-1>", open_selected)
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(bar, text="Go to path", command=lambda: load()).pack(side="left")
        def use_folder():
            self.destination.set(current.get())
            self._invalidate_cache()
            win.destroy()
        ttk.Button(bar, text="Use this folder", command=use_folder).pack(side="right")
        load(initial)

    def _poll_events(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self._log(value)
                elif kind == "status":
                    self.status.set(value)
                elif kind == "scan_progress":
                    current, total, label = value
                    self.scan_progress["maximum"] = total
                    self.scan_progress["value"] = current
                    self.scan_progress_label.set(label)
                elif kind == "copy_progress":
                    current, total, done_bytes, total_bytes, label = value
                    self.copy_progress["maximum"] = total
                    self.copy_progress["value"] = current
                    self.copy_progress_label.set(label)
                elif kind == "finish":
                    self.status.set(value)
                    self._log(value)
                    self.busy = False
                    self._set_buttons(True)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)


if __name__ == "__main__":
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    AdbSyncApp(root)
    root.mainloop()
