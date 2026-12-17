import os
import posixpath
import queue
import shutil
import shlex
import subprocess
import sys
import threading
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_TITLE = "ADB Folder Sync"
def bundled_adb_path():
    """Return bundled Platform Tools ADB when present, otherwise use PATH."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(getattr(sys, "_MEIPASS", ""), "platform-tools", "adb.exe"))
        candidates.append(os.path.join(os.path.dirname(sys.executable), "platform-tools", "adb.exe"))
    else:
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "platform-tools", "adb.exe"))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return "adb"


ADB_DEFAULT = bundled_adb_path()
MAX_WORKERS = 8
BATCHES_PER_STAGE = 3
MIN_GAIN = 0.12  # Require at least 12% throughput improvement to add workers.


class AdbSyncApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("900x810")
        self.root.minsize(740, 660)
        self.events = queue.Queue()
        self.busy = False
        self.cancel_event = threading.Event()
        self.adb_path = tk.StringVar(value=ADB_DEFAULT)
        self.source = tk.StringVar()
        self.destination = tk.StringVar(value="/sdcard/Download")
        self.status = tk.StringVar(value="Connect your Android phone with USB debugging enabled.")
        self.device = None
        self.device_choice = tk.StringVar(value="")
        self.device_options = []
        self.mode = tk.StringVar(value="copy_skip")
        self.selected_workers = tk.IntVar(value=3)
        self.worker_display = tk.IntVar(value=3)
        self.move_delete_policy = tk.StringVar(value="as_copied")
        self.worker_override = tk.BooleanVar(value=False)
        self.worker_config_lock = threading.Lock()
        self.runtime_selected_workers = 3
        self.runtime_worker_override = False
        self.scan_cache = None
        self.scan_cache_key = None
        self._build()
        self.root.after(100, self._poll_events)
        self.root.after(250, self._connect)  # Detect attached phones on startup.

    def _build(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(14, weight=1)
        ttk.Label(main, text="ADB Folder Sync", font=("Segoe UI", 17, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        ttk.Label(main, text="ADB executable").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(main, textvariable=self.adb_path).grid(row=1, column=1, sticky="ew", padx=8)
        ttk.Button(main, text="Browse…", command=self._browse_adb).grid(row=1, column=2)
        ttk.Label(main, text="PC source folder").grid(row=2, column=0, sticky="w", pady=5)
        ttk.Entry(main, textvariable=self.source).grid(row=2, column=1, sticky="ew", padx=8)
        ttk.Button(main, text="Browse…", command=self._browse_source).grid(row=2, column=2)
        ttk.Label(main, text="Phone connection").grid(row=3, column=0, sticky="w", pady=5)
        self.connect_btn = ttk.Button(main, text="Connect / Detect phone", command=self._connect)
        self.connect_btn.grid(row=3, column=1, sticky="w", padx=8)
        self.device_combo = ttk.Combobox(main, textvariable=self.device_choice, state="disabled", width=34)
        self.device_combo.grid(row=3, column=2, sticky="ew")
        self.device_combo.bind("<<ComboboxSelected>>", self._device_selected)

        ttk.Label(main, text="Phone destination").grid(row=4, column=0, sticky="w", pady=5)
        self.destination_entry = ttk.Entry(main, textvariable=self.destination, state="disabled")
        self.destination_entry.grid(row=4, column=1, sticky="ew", padx=8)
        self.phone_browse_btn = ttk.Button(main, text="Browse phone…", command=self._browse_phone, state="disabled")
        self.phone_browse_btn.grid(row=4, column=2)

        mode_frame = ttk.LabelFrame(main, text="Transfer mode (select one)", padding=9)
        mode_frame.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 8))
        modes = [
            ("copy_all", "Copy all without scanning (overwrite existing files)"),
            ("copy_skip", "Copy files, skipping anything that already exists"),
            ("move_all", "Move all without scanning (overwrite, then remove PC originals)"),
            ("move_skip", "Move files, skipping anything that already exists"),
        ]
        for i, (value, label) in enumerate(modes):
            ttk.Checkbutton(mode_frame, text=label, variable=self.mode, onvalue=value, offvalue="", command=lambda v=value: self._select_mode(v)).grid(row=i, column=0, sticky="w", pady=2)
            if value == "move_all":
                policy_frame = ttk.Frame(mode_frame)
                policy_frame.grid(row=i, column=1, sticky="w", padx=(10, 0))
                ttk.Radiobutton(policy_frame, text="Delete each file as it is copied", variable=self.move_delete_policy, value="as_copied").pack(side="left", padx=(0, 10))
                ttk.Radiobutton(policy_frame, text="Wait until the whole move finishes, then delete source folder", variable=self.move_delete_policy, value="after_all").pack(side="left")

        actions = ttk.Frame(main)
        actions.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(4, 8))
        self.scan_btn = ttk.Button(actions, text="Preview scan", command=self._scan)
        self.scan_btn.pack(side="left", padx=8)
        self.copy_btn = ttk.Button(actions, text="Start", command=self._start_transfer)
        self.copy_btn.pack(side="left")
        self.stop_btn = ttk.Button(actions, text="Stop", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)

        ttk.Label(main, textvariable=self.status, wraplength=830).grid(row=7, column=0, columnspan=3, sticky="w", pady=(4, 8))
        self.scan_progress_label = tk.StringVar(value="Scan / comparison: not started")
        ttk.Label(main, textvariable=self.scan_progress_label).grid(row=8, column=0, columnspan=3, sticky="w")
        self.scan_progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.scan_progress.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        self.copy_progress_label = tk.StringVar(value="Transfer: not started")
        ttk.Label(main, textvariable=self.copy_progress_label).grid(row=10, column=0, columnspan=3, sticky="w")
        self.copy_progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.copy_progress.grid(row=11, column=0, columnspan=3, sticky="ew", pady=(2, 10))

        worker_frame = ttk.LabelFrame(main, text="Transfer workers", padding=8)
        worker_frame.grid(row=13, column=0, columnspan=3, sticky="ew", pady=(4, 2))
        ttk.Label(worker_frame, text="Manual worker selection:").pack(side="left", padx=(0, 8))
        self.worker_buttons = []
        for count in range(1, MAX_WORKERS + 1):
            button = ttk.Radiobutton(worker_frame, text=str(count), value=count,
                                     variable=self.worker_display, style="Toolbutton",
                                     command=lambda n=count: self._worker_button_clicked(n))
            button.pack(side="left", padx=1)
            self.worker_buttons.append(button)
        self.override_check = ttk.Checkbutton(worker_frame, text="Override auto worker calculation",
                                              variable=self.worker_override,
                                              command=self._worker_selection_changed)
        self.override_check.pack(side="left", padx=(12, 6))
        ttk.Label(worker_frame, text="Highlighted number = current worker count").pack(side="right", padx=6)

        log_frame = ttk.LabelFrame(main, text="Activity log", padding=8)
        log_frame.grid(row=14, column=0, columnspan=3, sticky="nsew", pady=(6, 0))
        log_frame.rowconfigure(1, weight=1)
        log_frame.columnconfigure(0, weight=1)
        ttk.Button(log_frame, text="Save diagnostic log…", command=self._save_log).grid(
            row=0, column=0, sticky="e", pady=(0, 5)
        )
        self.log = tk.Text(log_frame, height=13, wrap="none", state="disabled", font=("Consolas", 9))
        self.log.grid(row=1, column=0, sticky="nsew")
        yscroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        yscroll.grid(row=1, column=1, sticky="ns")
        self.log.configure(yscrollcommand=yscroll.set)
        ttk.Label(main, text=("Adaptive mode starts at 3 workers, calibrates with larger samples, and retests occasionally. ETA uses observed transfer speed. "
                              "Skip modes check destination filename existence (not file contents). Move modes remove a PC original only after its copy succeeds. "
                              "Nothing on the phone is deleted."), foreground="#555", wraplength=830).grid(row=12, column=0, columnspan=3, sticky="w", pady=(9, 0))

    def _select_mode(self, value):
        self.mode.set(value)

    def _worker_button_clicked(self, count):
        self.selected_workers.set(count)
        self._worker_selection_changed()

    def _worker_selection_changed(self):
        # Settings are read between batches, so controls remain live during transfer.
        with self.worker_config_lock:
            self.runtime_selected_workers = max(1, min(MAX_WORKERS, int(self.selected_workers.get())))
            self.runtime_worker_override = bool(self.worker_override.get())
        if self.busy:
            mode = "manual override" if self.runtime_worker_override else "adaptive mode"
            self._debug(
                f"Live worker controls changed: mode={mode}, "
                f"selected={self.runtime_selected_workers}; applies at next batch."
            )
            self.status.set(f"Worker settings updated — {mode}; changes apply at the next batch.")

    def _save_log(self):
        path = filedialog.asksaveasfilename(
            title="Save ADB Folder Sync diagnostic log",
            defaultextension=".txt",
            initialfile="ADB_Folder_Sync_diagnostic.log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            content = self.log.get("1.0", "end-1c")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            messagebox.showinfo("Log saved", f"Diagnostic log saved to:\\n{path}")
        except Exception as exc:
            messagebox.showerror("Could not save log", str(exc))

    def _log(self, text):
        self.log.configure(state="normal")
        # Follow new output only when the reader was already at the bottom.
        _, last = self.log.yview()
        follow_tail = last >= 0.999
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log.insert("end", f"[{stamp}] {text}\n")
        if follow_tail:
            self.log.see("end")
        self.log.configure(state="disabled")

    def _debug(self, text):
        """Thread-safe diagnostic log helper."""
        self.events.put(("log", f"DEBUG: {text}"))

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
        command = [exe]
        if args and args[0] != "devices" and self.device:
            command.extend(["-s", self.device])
        command.extend(args)
        started = time.monotonic()
        self._debug(f"ADB command started (timeout={timeout}s): {subprocess.list2cmdline(command)}")
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout, creationflags=flags
            )
        except subprocess.TimeoutExpired:
            elapsed = time.monotonic() - started
            self._debug(f"ADB command TIMED OUT after {elapsed:.1f}s: {subprocess.list2cmdline(command)}")
            raise
        except Exception as exc:
            self._debug(f"ADB command could not start: {type(exc).__name__}: {exc}")
            raise
        elapsed = time.monotonic() - started
        stdout = (result.stdout or "").strip()
        stderr = (result.stderr or "").strip()
        self._debug(
            f"ADB command finished rc={result.returncode} in {elapsed:.2f}s; "
            f"stdout={stdout[:1500]!r}; stderr={stderr[:1500]!r}"
        )
        return result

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
        # Worker controls intentionally remain enabled during an active transfer.
        for b in (*self.worker_buttons, self.override_check):
            b.configure(state="normal")
        self.stop_btn.configure(state="normal" if (not enabled and stoppable) else "disabled")

    def _stop(self):
        self.cancel_event.set()
        self.status.set("Stopping… waiting for active ADB operation(s) to finish.")
        self.stop_btn.configure(state="disabled")

    def _finish(self, message):
        self.events.put(("finish", message))

    def _connect(self):
        self._start_worker(self._connect_worker, False)

    def _connect_worker(self):
        try:
            self._debug("Starting phone detection.")
            r = self._adb("devices", "-l", timeout=20)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or r.stdout.strip() or "Could not run ADB.")
            devices = []
            states = []
            for line in r.stdout.splitlines()[1:]:
                bits = line.strip().split()
                if len(bits) >= 2:
                    states.append((bits[0], bits[1], " ".join(bits[2:])))
                    if bits[1] == "device":
                        devices.append(bits[0])
            self._debug(f"ADB device table: {states!r}")
            self.events.put(("devices", devices))
            if not devices:
                if any(state == "unauthorized" for _, state, _ in states):
                    self._finish("Phone detected but UNAUTHORIZED. Unlock it and accept the USB debugging prompt.")
                elif any(state == "offline" for _, state, _ in states):
                    self._finish("Phone is listed as OFFLINE. Reconnect the cable and restart ADB, then detect again.")
                else:
                    self._finish("No authorized phone found. Check USB debugging, cable, USB driver, and authorization prompt.")
            elif len(devices) == 1:
                self._debug(f"Exactly one authorized device: {devices[0]}")
                self._finish(f"Connected to {devices[0]}")
            else:
                self._debug(f"Multiple authorized devices found: {devices!r}")
                self._finish(f"Found {len(devices)} phones. Select one from the dropdown.")
        except Exception as e:
            self.events.put(("devices", []))
            self._finish(f"Connection failed: {e}")

    def _apply_devices(self, devices):
        previous = self.device
        self.device_options = list(devices)
        self.device_combo["values"] = self.device_options
        if len(devices) == 1:
            self.device = devices[0]
            self.device_choice.set(devices[0])
        elif len(devices) > 1:
            self.device = previous if previous in devices else None
            self.device_choice.set(self.device or "")
            self.device_combo.configure(state="readonly")
        else:
            self.device = None
            self.device_choice.set("")
        self.device_combo.configure(state="readonly" if len(devices) > 1 else "disabled")
        enabled = self.device is not None
        self.destination_entry.configure(state="normal" if enabled else "disabled")
        self.phone_browse_btn.configure(state="normal" if enabled else "disabled")
        if self.device != previous:
            self._invalidate_cache()

    def _device_selected(self, _event=None):
        selected = self.device_choice.get().strip()
        self.device = selected if selected in self.device_options else None
        enabled = self.device is not None
        self.destination_entry.configure(state="normal" if enabled else "disabled")
        self.phone_browse_btn.configure(state="normal" if enabled else "disabled")
        self._invalidate_cache()
        if self.device:
            self.status.set(f"Selected phone: {self.device}")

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
        try:
            size = os.path.getsize(local)
        except OSError:
            size = -1
        self._debug(f"PUSH begin: local={local!r}, remote={remote!r}, size={self._format_size(size) if size >= 0 else 'unknown'}")
        self._ensure_remote_dir(posixpath.dirname(remote))
        result = self._adb("push", local, remote, timeout=900)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or "ADB push failed without an error message"
            self._debug(f"PUSH failed: local={local!r}, remote={remote!r}, rc={result.returncode}, detail={detail!r}")
            raise RuntimeError(detail)
        output = (result.stdout or "").strip()
        if output:
            self._debug(f"PUSH succeeded: {output[:1000]}")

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
            total, exists_map, exists_count = len(files), {}, 0
            self.events.put(("scan_progress", (0, max(total, 1), f"Preview scan: 0/{total} files (0%)")))
            for i, local in enumerate(files, 1):
                if self.cancel_event.is_set():
                    raise InterruptedError
                rel = os.path.relpath(local, src).replace("\\", "/")
                exists = self._remote_exists(posixpath.join(dest, rel))
                exists_map[rel] = exists
                exists_count += int(exists)
                if i % 2 == 0 or i == total:
                    self.events.put(("scan_progress", (i, max(total, 1), f"Preview scan: {i}/{total} files ({i*100//max(total,1)}%)")))
            if self.cancel_event.is_set():
                raise InterruptedError
            self.scan_cache, self.scan_cache_key = exists_map, self._cache_key(src, dest)
            self.events.put(("log", f"Manual scan cached: {total} files; {exists_count} already exist; {total-exists_count} missing."))
            self._finish(f"Preview complete: {exists_count} exist; {total-exists_count} missing. Start will reuse this scan unless the folders/device change.")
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
            "copy_skip": "Copy source files only when the destination path does not already exist. A matching completed Preview scan will be reused.",
            "move_all": ("Copy every source file without scanning. Delete each PC file after its copy succeeds." if self.move_delete_policy.get() == "as_copied" else
                         "Copy every source file without scanning. Keep the entire PC source folder until every file has copied successfully, then delete the folder."),
            "move_skip": "Copy only files whose destination path is missing, then delete only successfully copied PC originals.",
        }
        override = self.worker_override.get()
        selected_workers = self.selected_workers.get()
        with self.worker_config_lock:
            self.runtime_worker_override = bool(override)
            self.runtime_selected_workers = max(1, min(MAX_WORKERS, int(selected_workers)))
        worker_note = (f"Manual override: use exactly {selected_workers} worker(s); automatic tuning is disabled."
                       if override else "Adaptive mode will choose the worker count automatically. The number buttons are used only when override is checked.")
        if not messagebox.askyesno("Confirm operation", descriptions[mode] + "\n\n" + worker_note + "\n\nContinue?"):
            return
        cache = None
        if mode in ("copy_skip", "move_skip") and self.scan_cache_key == self._cache_key(src, dest):
            cache = dict(self.scan_cache or {})
        delete_policy = self.move_delete_policy.get()
        self._start_worker(lambda: self._transfer_worker(src, dest, mode, cache, override, selected_workers, delete_policy), True)

    @staticmethod
    def _format_size(num_bytes):
        value = float(max(0, num_bytes))
        units = ("bytes", "KB", "MB", "GB", "TB", "PB")
        for unit in units:
            if value < 1024 or unit == units[-1]:
                if unit == "bytes":
                    return f"{int(value):,} bytes"
                return f"{value:.1f} {unit}"
            value /= 1024

    @staticmethod
    def _format_duration(seconds):
        seconds = max(0, int(seconds))
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        parts = []
        if days:
            parts.append(f"{days}d")
        if hours or days:
            parts.append(f"{hours}h")
        if minutes or hours or days:
            parts.append(f"{minutes}m")
        parts.append(f"{seconds}s")
        return " ".join(parts)

    def _transfer_worker(self, src, dest, mode, cached_scan, worker_override=False, selected_workers=3, delete_policy="as_copied"):
        copied = skipped = failed = 0
        bytes_copied = attempted_bytes = 0
        try:
            self.events.put(("status", "Preparing destination…"))
            self._debug(
                f"Transfer starting: device={self.device!r}, source={src!r}, "
                f"destination={dest!r}, mode={mode!r}, delete_policy={delete_policy!r}, "
                f"override_at_start={worker_override}, selected_workers_at_start={selected_workers}"
            )
            self._debug(f"ADB executable configured as: {self.adb_path.get().strip() or 'adb'!r}")
            self._ensure_remote_dir(dest)
            self._debug(f"Destination directory is ready: {dest}")
            files = list(self._walk_files(src))
            if self.cancel_event.is_set():
                raise InterruptedError

            total = len(files)
            is_move, skip_existing = mode.startswith("move"), mode.endswith("skip")
            defer_source_delete = (mode == "move_all" and delete_policy == "after_all")
            total_source_bytes = sum(os.path.getsize(p) for p in files)
            self.events.put(("copy_progress", (0, max(total, 1), 0, total_source_bytes,
                f"Transfer: 0/{total} files · ETA: calculating…")))

            # Resolve skip decisions once. A completed manual preview is reused.
            jobs = []
            exists_count = 0
            if skip_existing:
                cached = cached_scan is not None
                self.events.put(("scan_progress", (0, max(total, 1),
                    "Scan: reusing completed preview" if cached else "Checking destination files…")))
                for i, local in enumerate(files, 1):
                    if self.cancel_event.is_set():
                        raise InterruptedError
                    rel = os.path.relpath(local, src).replace("\\", "/")
                    exists = cached_scan.get(rel, False) if cached else self._remote_exists(posixpath.join(dest, rel))
                    exists_count += int(exists)
                    if not exists:
                        jobs.append((local, rel))
                    if i % 25 == 0 or i == total:
                        self.events.put(("scan_progress", (i, max(total, 1),
                            f"Checking destination: {i}/{total} files ({i*100//max(total,1)}%)")))
                skipped = exists_count
                self.events.put(("log", f"Destination check complete: {exists_count} already exist; {len(jobs)} need copying."))
            else:
                jobs = [(p, os.path.relpath(p, src).replace("\\", "/")) for p in files]
                self.events.put(("scan_progress", (total, max(total, 1), f"Scan: not needed ({total} files)")))

            if self.cancel_event.is_set():
                raise InterruptedError

            jobs_total_bytes = sum(os.path.getsize(p) for p, _ in jobs)
            processed = 0
            transfer_started = time.monotonic()
            workers = min(3, MAX_WORKERS)  # Good starting point from the first device test.
            best_rate = None
            consecutive_probe_wins = 0
            next_retest_at = 1000
            next_probe_time = 0.0
            if worker_override:
                workers = max(1, min(MAX_WORKERS, int(selected_workers)))
                self.events.put(("log", f"Manual worker override enabled: using exactly {workers} worker(s); automatic tuning is off."))
            else:
                self.events.put(("log", f"Starting adaptive transfer: {len(jobs)} file(s), {workers} workers. "
                    "Calibration uses larger samples; worker count will not be reduced because of one noisy result."))

            def make_batch(start, worker_count):
                # Aim for at least 64 MiB and 8 files per worker, capped at 96 files.
                # Keep batches modest so live worker-setting changes are applied soon.
                min_files = min(24, max(8, worker_count * 3))
                target_bytes = 16 * 1024 * 1024
                end = start
                batch_bytes = 0
                while end < len(jobs) and end - start < 24:
                    size = os.path.getsize(jobs[end][0])
                    batch_bytes += size
                    end += 1
                    if end - start >= min_files and batch_bytes >= target_bytes:
                        break
                return jobs[start:end]

            def process_batch(batch, worker_count, label):
                nonlocal copied, failed, processed, bytes_copied, attempted_bytes
                stage_start = time.monotonic()
                stage_success_bytes = 0
                stage_attempted_bytes = 0
                active_lock = threading.Lock()
                active_workers = 0
                self.events.put(("workers_status", (0, worker_count)))

                def do_one(job):
                    nonlocal active_workers
                    with active_lock:
                        active_workers += 1
                        self.events.put(("workers_status", (active_workers, worker_count)))
                    try:
                        local, rel = job
                        if self.cancel_event.is_set():
                            return job, 0, "cancelled", None
                        size = os.path.getsize(local)
                        try:
                            self._push_one(local, posixpath.join(dest, rel))
                            if is_move and not defer_source_delete:
                                try:
                                    os.remove(local)
                                except OSError as exc:
                                    return job, size, "copied_remove_failed", str(exc)
                            return job, size, "copied", None
                        except Exception as exc:
                            return job, size, "failed", str(exc)
                    finally:
                        with active_lock:
                            active_workers -= 1
                            self.events.put(("workers_status", (active_workers, worker_count)))

                with ThreadPoolExecutor(max_workers=worker_count) as pool:
                    futures = [pool.submit(do_one, job) for job in batch]
                    for future in as_completed(futures):
                        job, size, result, error = future.result()
                        local, rel = job
                        if result == "cancelled":
                            self.events.put(("log", f"NOT STARTED (stopped): {rel}"))
                            continue
                        processed += 1
                        attempted_bytes += size
                        stage_attempted_bytes += size
                        if result == "copied":
                            copied += 1
                            bytes_copied += size
                            stage_success_bytes += size
                            self.events.put(("log", f"COPIED: {rel}"))
                            if is_move and not defer_source_delete:
                                self.events.put(("log", f"REMOVED PC ORIGINAL: {rel}"))
                        elif result == "copied_remove_failed":
                            copied += 1
                            failed += 1
                            bytes_copied += size
                            stage_success_bytes += size
                            self.events.put(("log", f"COPIED BUT COULD NOT REMOVE SOURCE: {rel} — {error}"))
                        else:
                            failed += 1
                            self.events.put(("log", f"FAILED: {rel} — {error}"))

                        elapsed_total = max(time.monotonic() - transfer_started, 0.1)
                        rate_total = bytes_copied / elapsed_total
                        remaining_bytes = max(0, jobs_total_bytes - attempted_bytes)
                        eta = self._format_duration(remaining_bytes / rate_total) if rate_total > 0 else "calculating…"
                        pct = (processed + skipped) * 100 // max(total, 1)
                        label_text = (f"Processed: {processed + skipped}/{total} ({pct}%) · Copied: {copied} "
                            f"({self._format_size(bytes_copied)}) · Skipped: {skipped} · Failed: {failed} · ETA: {eta}")
                        self.events.put(("copy_progress", (processed + skipped, max(total, 1),
                            bytes_copied, total_source_bytes, label_text)))

                elapsed = max(time.monotonic() - stage_start, 0.001)
                rate = stage_success_bytes / elapsed if stage_success_bytes else 0.0
                self.events.put(("log", f"{label}: {worker_count} worker(s), {len(batch)} file(s), "
                    f"{self._format_size(stage_success_bytes)} copied in {elapsed:.1f}s — {self._format_size(rate)}/sec."))
                return rate

            index = 0
            auto_calibrated = False
            was_manual = False
            last_reported_workers = None
            while index < len(jobs):
                if self.cancel_event.is_set():
                    raise InterruptedError

                with self.worker_config_lock:
                    manual_now = self.runtime_worker_override
                    selected_now = self.runtime_selected_workers

                if manual_now:
                    desired_workers = max(1, min(MAX_WORKERS, selected_now))
                    if not was_manual or desired_workers != workers:
                        self.events.put(("log", f"Manual worker setting active: {desired_workers} worker(s)."))
                    workers = desired_workers
                    was_manual = True
                    batch = make_batch(index, workers)
                    process_batch(batch, workers, "Manual worker transfer")
                    index += len(batch)
                    last_reported_workers = workers
                    continue

                # Returning from manual mode resumes adaptive tuning using the
                # selected count as the new starting point, without restarting files.
                if was_manual:
                    was_manual = False
                    workers = max(1, min(MAX_WORKERS, selected_now))
                    best_rate = None
                    auto_calibrated = False
                    consecutive_probe_wins = 0
                    next_retest_at = processed + 1000
                    next_probe_time = 0.0  # Run a fresh calibration immediately after override is turned off.
                    self.events.put(("log", f"Adaptive mode resumed, starting from {workers} worker(s). Re-running worker tests."))

                if not auto_calibrated:
                    test_workers = workers
                    batch = make_batch(index, test_workers)
                    rate = process_batch(batch, test_workers, "Adaptive calibration")
                    index += len(batch)
                    self.events.put(("log", f"Adaptive measurement: tested={workers} worker(s), throughput={self._format_size(rate)}/sec."))
                    if best_rate is None:
                        best_rate = rate
                        if workers < MAX_WORKERS and index < len(jobs):
                            workers += 1
                        else:
                            auto_calibrated = True
                    else:
                        gain = (rate - best_rate) / max(best_rate, 1)
                        self.events.put(("log", f"Adaptive comparison: {workers} workers vs prior best; gain={gain*100:.1f}%, required={MIN_GAIN*100:.0f}%."))
                        if gain >= MIN_GAIN:
                            best_rate = rate
                            self.events.put(("log", f"Calibration accepted: {workers} workers are {gain*100:.1f}% faster."))
                            if workers < MAX_WORKERS and index < len(jobs):
                                workers += 1
                            else:
                                auto_calibrated = True
                        else:
                            self.events.put(("log", f"Calibration plateau: {gain*100:.1f}% improvement. Keeping {workers-1} workers."))
                            workers = max(1, workers - 1)
                            auto_calibrated = True
                            next_retest_at = processed + 1000
                            next_probe_time = time.monotonic() + 120
                            self.events.put(("log", "Worker speed checks paused for 2 minutes after diminishing returns."))
                    last_reported_workers = test_workers
                    continue

                probe = (processed >= next_retest_at and time.monotonic() >= next_probe_time and workers < MAX_WORKERS)
                test_workers = workers + 1 if probe else workers
                batch = make_batch(index, test_workers)
                rate = process_batch(batch, test_workers, "Periodic tuning test" if probe else "Transfer")
                index += len(batch)

                if probe:
                    gain = (rate - best_rate) / max(best_rate or 0, 1)
                    self.events.put(("log", f"Periodic comparison: {test_workers} workers vs current best; gain={gain*100:.1f}%, required={MIN_GAIN*100:.0f}%."))
                    if gain >= MIN_GAIN:
                        consecutive_probe_wins += 1
                        self.events.put(("log", f"Extra worker test: {gain*100:.1f}% faster ({consecutive_probe_wins}/2 confirmations)."))
                        if consecutive_probe_wins >= 2:
                            workers = test_workers
                            best_rate = rate
                            consecutive_probe_wins = 0
                            self.events.put(("log", f"Promoted to {workers} workers; keeping this count."))
                    else:
                        consecutive_probe_wins = 0
                        self.events.put(("log", f"No reliable gain ({gain*100:.1f}%). Keeping {workers} workers."))
                    next_retest_at = processed + 1000
                    next_probe_time = time.monotonic() + 120
                    self.events.put(("log", "Next worker speed check will be no sooner than 2 minutes from now."))
                elif rate > 0:
                    best_rate = rate if best_rate is None else (0.75 * best_rate + 0.25 * rate)
                last_reported_workers = workers

            if self.cancel_event.is_set():
                raise InterruptedError
            if defer_source_delete:
                if failed == 0 and copied == len(jobs):
                    try:
                        shutil.rmtree(src)
                        self.events.put(("log", "All files copied successfully; deleted the PC source folder."))
                    except OSError as exc:
                        failed += 1
                        self.events.put(("log", f"All files copied, but the PC source folder could not be deleted: {exc}"))
                else:
                    self.events.put(("log", "Source folder retained because not every file copied successfully."))
            self._finish(f"Finished. Copied: {copied} ({self._format_size(bytes_copied)}); skipped: {skipped}; failed: {failed}.")
        except InterruptedError:
            self._finish(f"Stopped. Completed copies are kept; remaining files were not processed. Copied: {copied}; skipped: {skipped}; failed: {failed}.")
        except Exception as e:
            self._debug(f"TRANSFER ABORTED: {type(e).__name__}: {e}")
            self._finish(f"Operation failed: {type(e).__name__}: {e}")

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
            new = posixpath.dirname(current.get().rstrip("/")) or "/" if name == ".." else posixpath.join(current.get().rstrip("/"), name)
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
                elif kind == "devices":
                    self._apply_devices(value)
                elif kind == "status":
                    self.status.set(value)
                elif kind == "scan_progress":
                    current, total, label = value
                    self.scan_progress["maximum"] = total
                    self.scan_progress["value"] = current
                    self.scan_progress_label.set(label)
                elif kind == "workers_status":
                    active, configured = value
                    # Highlight the configured pool size; it is also the live setting
                    # the user can change with the numbered buttons.
                    self.worker_display.set(max(1, min(MAX_WORKERS, configured)))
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
                    # Keep the last selected/current worker count highlighted after completion.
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
