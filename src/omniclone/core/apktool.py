"""Wrapper around Apktool for decompiling and recompiling APKs."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class ApktoolWrapper:
    """High-level interface for Apktool operations."""

    def __init__(self, apktool_path: str | Path | None = None) -> None:
        self.apktool_path = str(apktool_path) if apktool_path else self._find_apktool()

    @staticmethod
    def _find_apktool() -> str:
        """Locate apktool in PATH or bundled bin/ folder."""
        found = shutil.which("apktool")
        if found:
            return found
        raise FileNotFoundError(
            "Apktool not found. Download it from https://apktool.org and place it in bin/"
        )

    def decompile(self, apk_path: Path, output_dir: Path | None = None) -> Path:
        """Decompile an APK into its resource and smali files.

        Args:
            apk_path: Path to the .apk file.
            output_dir: Where to place decompiled output. Defaults to ``<apk_stem>_decompiled``.

        Returns:
            Path to the decompiled directory.
        """
        if output_dir is None:
            output_dir = apk_path.parent / f"{apk_path.stem}_decompiled"

        cmd = [self.apktool_path, "d", str(apk_path), "-o", str(output_dir), "-f"]
        self._run(cmd)
        return output_dir

    def recompile(self, source_dir: Path, output_apk: Path | None = None) -> Path:
        """Recompile a decompiled APK directory back into an APK.

        Args:
            source_dir: Path to the decompiled directory.
            output_apk: Output APK path. Defaults to ``<dir>/dist/<name>.apk``.

        Returns:
            Path to the recompiled APK.
        """
        cmd = [self.apktool_path, "b", str(source_dir)]
        if output_apk:
            cmd.extend(["-o", str(output_apk)])

        self._run(cmd)

        if output_apk and output_apk.exists():
            return output_apk
        # Default apktool output location
        default = source_dir / "dist" / f"{source_dir.name}.apk"
        if default.exists():
            return default
        raise FileNotFoundError("Recompiled APK not found after build.")

    @staticmethod
    def _run(cmd: list[str]) -> str:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"Apktool error: {result.stderr.strip()}")
        return result.stdout
