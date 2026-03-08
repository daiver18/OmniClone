"""Tests for APK signature extraction."""
import zipfile
from pathlib import Path

import pytest

from omniclone.core.signature import extract_signature_hex


@pytest.fixture
def fake_apk_with_rsa(tmp_path: Path) -> Path:
    """Create a minimal APK with a fake META-INF/CERT.RSA file."""
    apk_path = tmp_path / "test.apk"
    fake_der = (
        b"\x30\x82\x01\x22"
        b"\x30\x82\x00\xd2"
        b"\x02\x01\x01"
        + b"\x00" * 200
    )
    with zipfile.ZipFile(str(apk_path), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"fake")
        zf.writestr("META-INF/CERT.RSA", fake_der)
    return apk_path


@pytest.fixture
def fake_apk_no_cert(tmp_path: Path) -> Path:
    """Create a minimal APK without META-INF certs."""
    apk_path = tmp_path / "nocert.apk"
    with zipfile.ZipFile(str(apk_path), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"fake")
    return apk_path


def test_extract_signature_finds_rsa(fake_apk_with_rsa: Path) -> None:
    """Should extract hex-encoded signature from META-INF/*.RSA."""
    hex_sig = extract_signature_hex(fake_apk_with_rsa)
    assert isinstance(hex_sig, str)
    assert len(hex_sig) > 0
    assert len(hex_sig) % 2 == 0
    assert all(c in "0123456789abcdef" for c in hex_sig)


def test_extract_signature_no_cert_raises(fake_apk_no_cert: Path) -> None:
    """Should raise FileNotFoundError when no cert in META-INF."""
    with pytest.raises(FileNotFoundError, match="No certificate"):
        extract_signature_hex(fake_apk_no_cert)
