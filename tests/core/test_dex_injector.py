"""Tests for DEX injection into APK."""
import zipfile
from pathlib import Path

import pytest

from omniclone.core.dex_injector import find_next_dex_name, inject_hook_dex


def test_find_next_dex_name_no_existing() -> None:
    """When APK only has classes.dex, next should be classes2.dex."""
    existing = ["classes.dex"]
    assert find_next_dex_name(existing) == "classes2.dex"


def test_find_next_dex_name_with_multidex() -> None:
    """When APK has classes.dex through classes4.dex, next should be classes5.dex."""
    existing = ["classes.dex", "classes2.dex", "classes3.dex", "classes4.dex"]
    assert find_next_dex_name(existing) == "classes5.dex"


@pytest.fixture
def simple_apk(tmp_path: Path) -> Path:
    """Create a simple APK with one DEX file."""
    apk = tmp_path / "test.apk"
    with zipfile.ZipFile(str(apk), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"manifest")
        zf.writestr("classes.dex", b"original_dex_content")
        zf.writestr("res/layout/main.xml", b"layout")
    return apk


@pytest.fixture
def hook_dex(tmp_path: Path) -> Path:
    """Create a fake hook DEX file."""
    dex = tmp_path / "hook.dex"
    dex.write_bytes(b"hook_dex_content_here")
    return dex


def test_inject_hook_dex(simple_apk: Path, hook_dex: Path, tmp_path: Path) -> None:
    """Should add hook DEX as classes2.dex in the APK."""
    output = tmp_path / "injected.apk"
    result = inject_hook_dex(simple_apk, hook_dex, output)

    assert result.exists()
    with zipfile.ZipFile(str(result), "r") as zf:
        names = zf.namelist()
        assert "classes.dex" in names
        assert "classes2.dex" in names
        assert zf.read("classes2.dex") == b"hook_dex_content_here"
        # Original content preserved
        assert zf.read("classes.dex") == b"original_dex_content"
        assert zf.read("AndroidManifest.xml") == b"manifest"


def test_inject_hook_dex_with_signature_asset(
    simple_apk: Path, hook_dex: Path, tmp_path: Path
) -> None:
    """Should inject both hook DEX and signature asset file."""
    output = tmp_path / "injected.apk"
    fake_sig = "aabbccdd" * 100

    result = inject_hook_dex(simple_apk, hook_dex, output, signature_hex=fake_sig)

    assert result.exists()
    with zipfile.ZipFile(str(result), "r") as zf:
        names = zf.namelist()
        assert "classes2.dex" in names
        assert "assets/omniclone_sig.hex" in names
        sig_content = zf.read("assets/omniclone_sig.hex").decode("utf-8")
        assert sig_content == fake_sig


def test_inject_strips_meta_inf(simple_apk: Path, hook_dex: Path, tmp_path: Path) -> None:
    """Should strip META-INF/ signature files."""
    # Add META-INF to source APK
    with zipfile.ZipFile(str(simple_apk), "a") as zf:
        zf.writestr("META-INF/CERT.RSA", b"old_cert")
        zf.writestr("META-INF/CERT.SF", b"old_sf")

    output = tmp_path / "injected.apk"
    inject_hook_dex(simple_apk, hook_dex, output)

    with zipfile.ZipFile(str(output), "r") as zf:
        names = zf.namelist()
        assert not any(n.startswith("META-INF/") for n in names)
