"""Wrapper for APK signing using uber-apk-signer or apksigner."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


# Project root bin/ directory for bundled tools
_BIN_DIR = Path(__file__).resolve().parent.parent.parent.parent / "bin"


class SignerWrapper:
    """Sign APKs after recompilation using uber-apk-signer (preferred) or apksigner."""

    def __init__(self, signer_path: str | Path | None = None) -> None:
        self.signer_path = str(signer_path) if signer_path else self._find_signer()
        self._is_uber = "uber" in Path(self.signer_path).name.lower()

    @staticmethod
    def _find_signer() -> str:
        """Locate a signing tool in PATH or bundled bin/ directory."""
        # Check PATH first
        for name in ("uber-apk-signer", "apksigner"):
            found = shutil.which(name)
            if found:
                return found

        # Check bundled bin/ directory for jar files
        if _BIN_DIR.exists():
            for jar in _BIN_DIR.glob("uber-apk-signer*.jar"):
                return str(jar)

        raise FileNotFoundError(
            "No APK signer found. Install uber-apk-signer or Android build-tools (apksigner)."
        )

    def sign(self, apk_path: Path, output_path: Path | None = None) -> Path:
        """Sign an APK with a debug key.

        For production releases users should provide their own keystore.

        Args:
            apk_path: Path to the unsigned APK.
            output_path: Where to save the signed APK. Defaults to ``<name>-signed.apk``.

        Returns:
            Path to the signed APK.
        """
        if output_path is None:
            output_path = apk_path.parent / f"{apk_path.stem}-signed.apk"

        # Remove stale output to avoid returning a previous result
        if output_path.exists():
            output_path.unlink()

        if self._is_uber:
            cmd = self._uber_cmd(apk_path, output_path)
        else:
            cmd = self._apksigner_cmd(apk_path, output_path)

        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"Signing error: {result.stderr.strip()}")

        if not output_path.exists():
            # uber-apk-signer creates files with a specific naming convention
            # e.g. input-aligned-debugSigned.apk in the output directory
            candidates = list(output_path.parent.glob("*-aligned-*Signed*.apk"))
            if not candidates:
                candidates = list(apk_path.parent.glob(f"{apk_path.stem}*signed*"))
            if candidates:
                # Rename to expected output path
                candidates[0].rename(output_path)
                return output_path
            raise FileNotFoundError("Signed APK not found after signing.")
        return output_path

    def _uber_cmd(self, apk_path: Path, output_path: Path) -> list[str]:
        return [
            "java",
            "-jar",
            self.signer_path,
            "-a",
            str(apk_path),
            "-o",
            str(output_path.parent),
        ]

    @staticmethod
    def _apksigner_cmd(apk_path: Path, output_path: Path) -> list[str]:
        return [
            "apksigner",
            "sign",
            "--ks",
            "debug.keystore",
            "--ks-pass",
            "pass:android",
            "--out",
            str(output_path),
            str(apk_path),
        ]
