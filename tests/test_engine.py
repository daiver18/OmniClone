"""Tests for CloneEngine."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from omniclone.core.engine import CloneEngine, CloneConfig


SAMPLE_MANIFEST = dedent("""\
    <?xml version="1.0" encoding="utf-8"?>
    <manifest xmlns:android="http://schemas.android.com/apk/res/android"
        package="com.example.app">
        <application android:label="MyApp">
            <provider
                android:name=".provider.DataProvider"
                android:authorities="com.example.app.provider" />
        </application>
    </manifest>
""")

SAMPLE_STRINGS = '<resources><string name="app_name">MyApp</string></resources>'


def _setup_decompiled_dir(tmp_path: Path) -> Path:
    """Create a fake decompiled APK directory structure."""
    decompiled = tmp_path / "com.example.app_decompiled"
    decompiled.mkdir()
    (decompiled / "AndroidManifest.xml").write_text(SAMPLE_MANIFEST)
    res_values = decompiled / "res" / "values"
    res_values.mkdir(parents=True)
    (res_values / "strings.xml").write_text(SAMPLE_STRINGS)
    return decompiled


def test_clone_config_new_package() -> None:
    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
    )
    assert cfg.new_package == "com.example.app.clone1"


def test_clone_config_custom_label() -> None:
    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
        new_label="Custom Name",
    )
    assert cfg.new_label == "Custom Name"


def test_modify_decompiled_changes_manifest(tmp_path: Path) -> None:
    decompiled = _setup_decompiled_dir(tmp_path)
    engine = CloneEngine.__new__(CloneEngine)  # skip __init__

    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
        new_label="Cloned App",
    )

    engine._modify_decompiled(decompiled, cfg)

    # Verify manifest was updated
    from omniclone.core.manifest import ManifestEditor
    editor = ManifestEditor(decompiled / "AndroidManifest.xml")
    assert editor.package_name == "com.example.app.clone1"

    # Verify strings.xml was updated
    content = (decompiled / "res" / "values" / "strings.xml").read_text()
    assert "Cloned App" in content
