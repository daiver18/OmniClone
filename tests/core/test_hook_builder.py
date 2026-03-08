"""Tests for hook DEX builder and signature asset preparation."""
from pathlib import Path

import pytest

from omniclone.core.hook_builder import build_hook_dex, build_signature_asset, get_hook_dex


@pytest.fixture
def fake_hook_dex(tmp_path: Path) -> Path:
    """Create a fake hook DEX file."""
    dex = tmp_path / "classes.dex"
    dex.write_bytes(b"DEX_FAKE_CONTENT")
    return dex


def test_get_hook_dex_with_explicit_path(fake_hook_dex: Path) -> None:
    """Should return the explicit path when provided."""
    result = get_hook_dex(fake_hook_dex)
    assert result == fake_hook_dex


def test_get_hook_dex_missing_raises(tmp_path: Path) -> None:
    """Should raise FileNotFoundError for missing DEX."""
    with pytest.raises(FileNotFoundError):
        get_hook_dex(tmp_path / "nonexistent.dex")


def test_build_signature_asset(tmp_path: Path) -> None:
    """Should write hex signature to a file."""
    fake_sig = "aabbccdd" * 50  # 400 char hex string
    result = build_signature_asset(fake_sig, tmp_path)

    assert result.exists()
    content = result.read_text(encoding="utf-8")
    assert content == fake_sig


def test_build_signature_asset_empty_raises(tmp_path: Path) -> None:
    """Should raise ValueError for empty signature."""
    with pytest.raises(ValueError, match="cannot be empty"):
        build_signature_asset("", tmp_path)


def test_build_hook_dex_backward_compat(fake_hook_dex: Path) -> None:
    """Backward-compatible build_hook_dex should return DEX path."""
    result = build_hook_dex(
        template_dex=fake_hook_dex,
        signature_hex="aabbccdd",
    )
    assert result.exists()
    assert result == fake_hook_dex


def test_build_hook_dex_missing_template(tmp_path: Path) -> None:
    """Should raise FileNotFoundError for missing template."""
    with pytest.raises(FileNotFoundError):
        build_hook_dex(
            template_dex=tmp_path / "nonexistent.dex",
            output_dex=tmp_path / "out.dex",
            signature_hex="aabb",
        )
