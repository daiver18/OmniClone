"""Basic APK validation to catch obvious build failures before install."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ValidationResult:
    valid: bool
    reason: str = ""


def validate_apk(apk_path: Path) -> ValidationResult:
    """Validate that an APK file is structurally sound.

    Checks:
    - File exists and is non-empty
    - File is a valid ZIP archive
    - Contains AndroidManifest.xml
    """
    if not apk_path.exists():
        return ValidationResult(False, f"File not found: {apk_path}")

    if apk_path.stat().st_size == 0:
        return ValidationResult(False, "APK file is empty")

    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = zf.namelist()
            if "AndroidManifest.xml" not in names:
                return ValidationResult(False, "Missing AndroidManifest.xml in APK")
    except zipfile.BadZipFile:
        return ValidationResult(False, "Not a valid ZIP/APK file")

    return ValidationResult(True)
