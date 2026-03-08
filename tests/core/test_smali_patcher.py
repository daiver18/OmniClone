"""Tests for smali entry point patching."""
from pathlib import Path

import pytest

from omniclone.core.smali_patcher import (
    find_application_class,
    patch_attach_base_context,
)


@pytest.fixture
def fake_manifest(tmp_path: Path) -> Path:
    """Create a fake decoded AndroidManifest.xml with application class."""
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    package="com.whatsapp">\n'
        '    <application android:name="com.whatsapp.App"\n'
        '        android:label="WhatsApp">\n'
        "    </application>\n"
        "</manifest>\n"
    )
    return manifest


def test_find_application_class(fake_manifest: Path) -> None:
    """Should extract com.whatsapp.App from manifest."""
    result = find_application_class(fake_manifest)
    assert result == "com.whatsapp.App"


@pytest.fixture
def fake_smali_dir(tmp_path: Path) -> Path:
    """Create a fake smali directory with the Application class."""
    smali_dir = tmp_path / "smali" / "com" / "whatsapp"
    smali_dir.mkdir(parents=True)
    app_smali = smali_dir / "App.smali"
    app_smali.write_text(
        ".class public Lcom/whatsapp/App;\n"
        ".super Landroid/app/Application;\n"
        "\n"
        ".method protected attachBaseContext(Landroid/content/Context;)V\n"
        "    .locals 1\n"
        '    .param p1, "base"\n'
        "\n"
        "    invoke-super {p0, p1}, Landroid/app/Application;->attachBaseContext(Landroid/content/Context;)V\n"
        "\n"
        "    return-void\n"
        ".end method\n"
    )
    return tmp_path


def test_patch_attach_base_context(fake_smali_dir: Path) -> None:
    """Should inject SignatureBypass.init() call into attachBaseContext."""
    smali_file = fake_smali_dir / "smali" / "com" / "whatsapp" / "App.smali"
    patch_attach_base_context(smali_file)

    content = smali_file.read_text()
    assert "Lcom/omniclone/hook/SignatureBypass;->init(Landroid/content/Context;)V" in content
    # Should be called before the original code
    lines = content.split("\n")
    init_line = next(i for i, line in enumerate(lines) if "SignatureBypass" in line)
    super_line = next(i for i, line in enumerate(lines) if "invoke-super" in line)
    assert init_line < super_line, "Hook init must be called before super.attachBaseContext"


def test_patch_already_patched_is_idempotent(fake_smali_dir: Path) -> None:
    """Patching twice should not duplicate the hook call."""
    smali_file = fake_smali_dir / "smali" / "com" / "whatsapp" / "App.smali"
    patch_attach_base_context(smali_file)
    patch_attach_base_context(smali_file)  # second call

    content = smali_file.read_text()
    assert content.count("SignatureBypass") == 1


def test_patch_no_attach_base_context(tmp_path: Path) -> None:
    """Should append attachBaseContext if it doesn't exist."""
    smali_file = tmp_path / "App.smali"
    smali_file.write_text(
        ".class public Lcom/whatsapp/App;\n"
        ".super Landroid/app/Application;\n"
    )
    patch_attach_base_context(smali_file)

    content = smali_file.read_text()
    assert "attachBaseContext" in content
    assert "SignatureBypass" in content
