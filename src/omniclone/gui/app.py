# src/omniclone/gui/app.py
"""OmniClone GUI — CustomTkinter desktop application."""

from __future__ import annotations

import threading
from pathlib import Path

import customtkinter as ctk

from omniclone import __version__


class OmniCloneApp(ctk.CTk):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()

        self.title(f"OmniClone v{__version__}")
        self.geometry("900x600")
        self.minsize(700, 500)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._current_serial: str | None = None
        self._create_layout()

    def _create_layout(self) -> None:
        """Create the three-panel layout."""
        self.left_frame = ctk.CTkFrame(self, width=280)
        self.left_frame.pack(side="left", fill="y", padx=(10, 5), pady=10)
        self.left_frame.pack_propagate(False)

        self.right_frame = ctk.CTkFrame(self)
        self.right_frame.pack(side="right", fill="both", expand=True, padx=(5, 10), pady=10)

        self._build_device_panel()
        self._build_clone_panel()

    def _build_device_panel(self) -> None:
        """Left panel: device connection and app list."""
        ctk.CTkLabel(self.left_frame, text="Device", font=("", 16, "bold")).pack(
            pady=(10, 5), padx=10, anchor="w"
        )

        self.device_label = ctk.CTkLabel(self.left_frame, text="No device connected")
        self.device_label.pack(pady=5, padx=10, anchor="w")

        self.refresh_btn = ctk.CTkButton(
            self.left_frame, text="Refresh Devices", command=self._on_refresh_devices
        )
        self.refresh_btn.pack(pady=5, padx=10, fill="x")

        ctk.CTkLabel(self.left_frame, text="Installed Apps", font=("", 14, "bold")).pack(
            pady=(20, 5), padx=10, anchor="w"
        )

        self.app_list = ctk.CTkTextbox(self.left_frame, state="disabled")
        self.app_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_clone_panel(self) -> None:
        """Right panel: clone configuration and progress."""
        ctk.CTkLabel(self.right_frame, text="Clone Settings", font=("", 16, "bold")).pack(
            pady=(10, 5), padx=10, anchor="w"
        )

        settings = ctk.CTkFrame(self.right_frame)
        settings.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(settings, text="Package:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.package_entry = ctk.CTkEntry(settings, placeholder_text="com.example.app", width=300)
        self.package_entry.grid(row=0, column=1, padx=5, pady=5)

        ctk.CTkLabel(settings, text="Copies:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.count_entry = ctk.CTkEntry(settings, placeholder_text="1", width=100)
        self.count_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ctk.CTkLabel(settings, text="Label:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.label_entry = ctk.CTkEntry(settings, placeholder_text="MyApp Clone", width=300)
        self.label_entry.grid(row=2, column=1, padx=5, pady=5)

        self.clone_btn = ctk.CTkButton(
            self.right_frame,
            text="Start Clone",
            command=self._on_start_clone,
            height=40,
            font=("", 14, "bold"),
        )
        self.clone_btn.pack(pady=15, padx=10, fill="x")

        self.progress_bar = ctk.CTkProgressBar(self.right_frame)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)

        ctk.CTkLabel(self.right_frame, text="Output", font=("", 14, "bold")).pack(
            pady=(15, 5), padx=10, anchor="w"
        )
        self.log_output = ctk.CTkTextbox(self.right_frame, state="disabled")
        self.log_output.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ── Event Handlers ────────────────────────────────────────────────

    def _on_refresh_devices(self) -> None:
        """Fetch connected devices in a background thread."""
        self.refresh_btn.configure(state="disabled", text="Scanning...")

        def _worker() -> None:
            try:
                from omniclone.core.adb import ADBWrapper

                adb = ADBWrapper()
                devices = adb.devices()
                self.after(0, lambda: self._update_device_list(devices))
            except Exception as exc:
                self.after(0, lambda: self._log(f"Error: {exc}"))
            finally:
                self.after(
                    0,
                    lambda: self.refresh_btn.configure(
                        state="normal", text="Refresh Devices"
                    ),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _update_device_list(self, devices: list) -> None:
        if not devices:
            self.device_label.configure(text="No device connected")
            return
        dev = devices[0]
        self.device_label.configure(text=f"{dev.serial} ({dev.model or 'unknown'})")
        self._current_serial = dev.serial
        self._fetch_apps(dev.serial)

    def _fetch_apps(self, serial: str) -> None:
        def _worker() -> None:
            try:
                from omniclone.core.adb import ADBWrapper

                adb = ADBWrapper()
                packages = adb.list_packages(serial)
                self.after(0, lambda: self._update_app_list(packages))
            except Exception as exc:
                self.after(0, lambda: self._log(f"Error fetching apps: {exc}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_app_list(self, packages: list[str]) -> None:
        self.app_list.configure(state="normal")
        self.app_list.delete("1.0", "end")
        for pkg in sorted(packages):
            self.app_list.insert("end", pkg + "\n")
        self.app_list.configure(state="disabled")

    def _on_start_clone(self) -> None:
        """Run clone operation in a background thread."""
        package = self.package_entry.get().strip()
        if not package:
            self._log("Error: Enter a package name")
            return

        count_str = self.count_entry.get().strip() or "1"
        try:
            count = int(count_str)
        except ValueError:
            self._log("Error: Copies must be a number")
            return

        label = self.label_entry.get().strip() or None
        serial = self._current_serial

        self.clone_btn.configure(state="disabled", text="Cloning...")
        self.progress_bar.set(0)

        def _worker() -> None:
            try:
                from omniclone.core.engine import BatchConfig, CloneConfig, CloneEngine

                engine = CloneEngine()

                def _on_progress(name: str, step: int, total: int) -> None:
                    pct = step / total if total else 0
                    self.after(0, lambda: self.progress_bar.set(pct))
                    self.after(0, lambda n=name: self._log(f"[{step}/{total}] {n}"))

                if count == 1:
                    config = CloneConfig(
                        package=package,
                        new_suffix="clone1",
                        new_label=label,
                        serial=serial,
                    )
                    result = engine.clone(config, on_progress=_on_progress)
                    msg = (
                        f"Done: {result.new_package}"
                        if result.success
                        else f"Failed: {result.error}"
                    )
                else:
                    batch = BatchConfig(
                        package=package,
                        count=count,
                        original_label=label or "App",
                        serial=serial,
                    )
                    results = engine.batch_clone(batch, on_progress=_on_progress)
                    ok = sum(1 for r in results if r.success)
                    msg = f"Done: {ok}/{len(results)} clones"

                self.after(0, lambda: self._log(msg))
                self.after(0, lambda: self.progress_bar.set(1.0))

            except Exception as exc:
                self.after(0, lambda: self._log(f"Error: {exc}"))
            finally:
                self.after(
                    0,
                    lambda: self.clone_btn.configure(
                        state="normal", text="Start Clone"
                    ),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _log(self, message: str) -> None:
        """Append a message to the output log."""
        self.log_output.configure(state="normal")
        self.log_output.insert("end", message + "\n")
        self.log_output.see("end")
        self.log_output.configure(state="disabled")


def run_gui() -> None:
    """Launch the GUI application."""
    app = OmniCloneApp()
    app.mainloop()
