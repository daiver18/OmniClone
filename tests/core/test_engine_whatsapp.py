"""Tests for the WhatsApp clone pipeline integration."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from omniclone.core.engine import CloneConfig, CloneEngine


@pytest.fixture
def engine(tmp_path: Path) -> CloneEngine:
    """Create a CloneEngine with mock dependencies."""
    return CloneEngine(
        adb=MagicMock(),
        apktool=MagicMock(),
        signer=MagicMock(),
        workspace=tmp_path / "workspace",
        output_dir=tmp_path / "output",
    )


@patch("omniclone.core.engine.extract_signature_hex")
@patch("omniclone.core.engine.get_hook_dex")
@patch("omniclone.core.engine.inject_hook_dex")
@patch("omniclone.core.engine.patch_apk_binary")
def test_clone_whatsapp_pipeline_calls_all_phases(
    mock_patch_binary: MagicMock,
    mock_inject: MagicMock,
    mock_get_hook: MagicMock,
    mock_extract_sig: MagicMock,
    engine: CloneEngine,
    tmp_path: Path,
) -> None:
    """Should call extract_sig -> binary_patch -> inject -> sign -> install."""
    # Setup mocks
    apk_path = tmp_path / "whatsapp.apk"
    apk_path.write_bytes(b"fake_apk")

    patched_apk = tmp_path / "patched.apk"
    patched_apk.write_bytes(b"patched")
    mock_patch_binary.return_value = (patched_apk, "com.clone001")

    mock_extract_sig.return_value = "aabbccdd"

    hook_dex = tmp_path / "hook.dex"
    hook_dex.write_bytes(b"hook")
    mock_get_hook.return_value = hook_dex

    injected_apk = tmp_path / "workspace" / "com.whatsapp_clone1_injected.apk"
    injected_apk.parent.mkdir(parents=True, exist_ok=True)
    injected_apk.write_bytes(b"injected")
    mock_inject.return_value = injected_apk

    signed_apk = tmp_path / "signed.apk"
    signed_apk.write_bytes(b"signed")
    engine.signer.sign.return_value = signed_apk

    config = CloneConfig(package="com.whatsapp", new_suffix="clone1")

    result = engine.clone_whatsapp(apk_path, config, clone_id=1)

    assert result.success
    assert mock_extract_sig.called
    assert mock_patch_binary.called
    assert mock_get_hook.called
    assert mock_inject.called
    assert engine.signer.sign.called


@patch("omniclone.core.engine.extract_signature_hex")
@patch("omniclone.core.engine.get_hook_dex")
@patch("omniclone.core.engine.inject_hook_dex")
@patch("omniclone.core.engine.patch_apk_binary")
def test_clone_whatsapp_injects_signature_asset(
    mock_patch_binary: MagicMock,
    mock_inject: MagicMock,
    mock_get_hook: MagicMock,
    mock_extract_sig: MagicMock,
    engine: CloneEngine,
    tmp_path: Path,
) -> None:
    """Should pass signature_hex to inject_hook_dex for asset creation."""
    apk_path = tmp_path / "whatsapp.apk"
    apk_path.write_bytes(b"fake_apk")

    patched_apk = tmp_path / "patched.apk"
    patched_apk.write_bytes(b"patched")
    mock_patch_binary.return_value = (patched_apk, "com.clone001")

    fake_sig = "aabbccdd" * 100
    mock_extract_sig.return_value = fake_sig

    hook_dex = tmp_path / "hook.dex"
    hook_dex.write_bytes(b"hook")
    mock_get_hook.return_value = hook_dex

    injected_apk = tmp_path / "workspace" / "com.whatsapp_clone1_injected.apk"
    injected_apk.parent.mkdir(parents=True, exist_ok=True)
    injected_apk.write_bytes(b"injected")
    mock_inject.return_value = injected_apk

    signed_apk = tmp_path / "signed.apk"
    signed_apk.write_bytes(b"signed")
    engine.signer.sign.return_value = signed_apk

    config = CloneConfig(package="com.whatsapp", new_suffix="clone1")
    engine.clone_whatsapp(apk_path, config, clone_id=1)

    # Verify inject_hook_dex was called with signature_hex
    call_kwargs = mock_inject.call_args
    assert call_kwargs is not None
    # Check keyword arg or positional arg for signature_hex
    if call_kwargs.kwargs.get("signature_hex"):
        assert call_kwargs.kwargs["signature_hex"] == fake_sig
    else:
        # 4th positional arg
        assert call_kwargs.args[3] == fake_sig


@patch("omniclone.core.engine.extract_signature_hex")
def test_clone_whatsapp_failure_returns_error(
    mock_extract_sig: MagicMock,
    engine: CloneEngine,
    tmp_path: Path,
) -> None:
    """Should return CloneResult with error on failure."""
    apk_path = tmp_path / "whatsapp.apk"
    apk_path.write_bytes(b"fake_apk")

    mock_extract_sig.side_effect = FileNotFoundError("No cert found")

    config = CloneConfig(package="com.whatsapp", new_suffix="clone1")
    result = engine.clone_whatsapp(apk_path, config, clone_id=1)

    assert not result.success
    assert "No cert found" in result.error
