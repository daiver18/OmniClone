"""Wrapper around Android Debug Bridge (ADB) commands."""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Device:
    """Represents a connected Android device."""

    serial: str
    model: str | None = None
    status: str = "device"


class ADBWrapper:
    """High-level wrapper for common ADB operations."""

    def __init__(self, adb_path: str | Path | None = None) -> None:
        self.adb_path = str(adb_path) if adb_path else self._find_adb()

    # ── Discovery ─────────────────────────────────────────────────────

    @staticmethod
    def _find_adb() -> str:
        """Locate ADB binary in PATH or bundled bin/ folder."""
        found = shutil.which("adb")
        if found:
            return found
        raise FileNotFoundError(
            "ADB not found. Install Android SDK Platform-Tools or place adb in bin/"
        )

    # ── Device management ─────────────────────────────────────────────

    def devices(self) -> list[Device]:
        """List connected devices."""
        output = self._run(["devices", "-l"])
        devices: list[Device] = []
        for line in output.splitlines()[1:]:
            if not line.strip():
                continue
            parts = line.split()
            serial = parts[0]
            status = parts[1] if len(parts) > 1 else "unknown"
            model = None
            for part in parts[2:]:
                if part.startswith("model:"):
                    model = part.split(":", 1)[1]
            devices.append(Device(serial=serial, model=model, status=status))
        return devices

    # ── App management ────────────────────────────────────────────────

    def list_packages(self, serial: str, third_party_only: bool = True) -> list[str]:
        """List installed packages on a device."""
        cmd = ["shell", "pm", "list", "packages"]
        if third_party_only:
            cmd.append("-3")
        output = self._run(cmd, serial=serial)
        return [
            line.replace("package:", "").strip() for line in output.splitlines() if line.strip()
        ]

    def pull_apk(self, serial: str, package: str, output_dir: Path) -> Path:
        """Extract the base APK from a device to local filesystem.

        If the app uses split APKs, only the base.apk is extracted.
        """
        raw_output = self._run(["shell", "pm", "path", package], serial=serial)
        apk_paths = [
            line.replace("package:", "").strip()
            for line in raw_output.splitlines()
            if line.strip().startswith("package:")
        ]

        if not apk_paths:
            raise RuntimeError(f"No APK found for package: {package}")

        # Prefer base.apk for split APK apps, otherwise take the first one
        base_apk = next((p for p in apk_paths if p.endswith("base.apk")), apk_paths[0])

        output_dir.mkdir(parents=True, exist_ok=True)
        local_path = output_dir / f"{package}.apk"
        self._run(["pull", base_apk, str(local_path)], serial=serial)
        return local_path

    def pull_apk_merged(self, serial: str, package: str, output_dir: Path) -> Path:
        """Pull all split APKs from device and merge into a single APK.

        For apps with split APKs (base + config splits), this method:
        1. Pulls all APK files (base + splits) to a temp directory.
        2. Merges the contents into a single APK, with the base taking
           priority for duplicate entries.

        This ensures native libraries (.so files) from config splits are
        included in the output APK, which is required for binary patching
        of JNI strings.

        Returns:
            Path to the merged APK file.
        """
        raw_output = self._run(["shell", "pm", "path", package], serial=serial)
        apk_paths = [
            line.replace("package:", "").strip()
            for line in raw_output.splitlines()
            if line.strip().startswith("package:")
        ]

        if not apk_paths:
            raise RuntimeError(f"No APK found for package: {package}")

        output_dir.mkdir(parents=True, exist_ok=True)

        if len(apk_paths) == 1:
            # Single APK — just pull it
            local_path = output_dir / f"{package}.apk"
            self._run(["pull", apk_paths[0], str(local_path)], serial=serial)
            return local_path

        # Multiple APKs — pull all, then merge
        tmp_dir = output_dir / "_splits"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        local_apks: list[Path] = []
        base_apk: Path | None = None
        for remote_path in apk_paths:
            name = Path(remote_path).name
            local = tmp_dir / name
            self._run(["pull", remote_path, str(local)], serial=serial)
            local_apks.append(local)
            if name == "base.apk":
                base_apk = local

        if base_apk is None:
            base_apk = local_apks[0]

        # Merge: start with base, then add entries from splits
        merged_path = output_dir / f"{package}.apk"
        seen_entries: set[str] = set()

        with zipfile.ZipFile(str(merged_path), "w") as zout:
            # Base APK first (takes priority)
            with zipfile.ZipFile(str(base_apk), "r") as zbase:
                for item in zbase.infolist():
                    zout.writestr(item, zbase.read(item.filename))
                    seen_entries.add(item.filename)

            # Then splits (only add new entries)
            for apk in local_apks:
                if apk == base_apk:
                    continue
                with zipfile.ZipFile(str(apk), "r") as zsplit:
                    for item in zsplit.infolist():
                        if item.filename not in seen_entries:
                            zout.writestr(item, zsplit.read(item.filename))
                            seen_entries.add(item.filename)

        # Clean up temp directory
        shutil.rmtree(tmp_dir, ignore_errors=True)

        return merged_path

    def install_apk(self, serial: str, apk_path: Path) -> str:
        """Install an APK on a device."""
        return self._run(["install", "-r", str(apk_path)], serial=serial)

    # ── Internals ─────────────────────────────────────────────────────

    def _run(self, args: list[str], serial: str | None = None) -> str:
        """Execute an ADB command and return stdout."""
        cmd = [self.adb_path]
        if serial:
            cmd.extend(["-s", serial])
        cmd.extend(args)

        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"ADB error: {result.stderr.strip()}")
        return result.stdout
