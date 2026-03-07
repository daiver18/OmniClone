"""Tests for APK validation."""

from __future__ import annotations

import zipfile
from pathlib import Path

from omniclone.core.validator import validate_apk


def test_validate_apk_rejects_empty_file(tmp_path: Path) -> None:
    fake_apk = tmp_path / "fake.apk"
    fake_apk.write_bytes(b"")
    result = validate_apk(fake_apk)
    assert result.valid is False


def test_validate_apk_rejects_nonexistent(tmp_path: Path) -> None:
    result = validate_apk(tmp_path / "nonexistent.apk")
    assert result.valid is False


def test_validate_apk_accepts_valid_zip(tmp_path: Path) -> None:
    apk = tmp_path / "valid.apk"
    with zipfile.ZipFile(apk, "w") as zf:
        zf.writestr("AndroidManifest.xml", "<manifest/>")
        zf.writestr("classes.dex", b"dex")
    result = validate_apk(apk)
    assert result.valid is True


def test_validate_apk_rejects_zip_without_manifest(tmp_path: Path) -> None:
    apk = tmp_path / "no_manifest.apk"
    with zipfile.ZipFile(apk, "w") as zf:
        zf.writestr("classes.dex", b"dex")
    result = validate_apk(apk)
    assert result.valid is False
    assert "AndroidManifest.xml" in result.reason
