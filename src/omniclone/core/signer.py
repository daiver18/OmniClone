"""Wrapper for APK signing using uber-apk-signer or apksigner."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class SignerWrapper:
    """Sign APKs after recompilation using uber-apk-signer (preferred) or apksigner."""

    def __init__(self, signer_path: str | Path | None = None) -> None:
        self.signer_path = str(signer_path) if signer_path else self._find_signer()
        self._is_uber = "uber" in Path(self.signer_path).name.lower()

    @staticmethod
    def _find_signer() -> str:
        """Locate a signing tool in PATH or bin/."""
        for name in ("uber-apk-signer", "uber-apk-signer.jar", "apksigner"):
            found = shutil.which(name)
            if found:
                return found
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

        if self._is_uber:
            cmd = self._uber_cmd(apk_path, output_path)
        else:
            cmd = self._apksigner_cmd(apk_path, output_path)

        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"Signing error: {result.stderr.strip()}")

        if not output_path.exists():
            # uber-apk-signer may create files with slightly different names
            candidates = list(apk_path.parent.glob(f"{apk_path.stem}*signed*"))
            if candidates:
                return candidates[0]
            raise FileNotFoundError("Signed APK not found after signing.")
        return output_path

    @staticmethod
    def _uber_cmd(apk_path: Path, output_path: Path) -> list[str]:
        return [
            "java",
            "-jar",
            "uber-apk-signer.jar",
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
