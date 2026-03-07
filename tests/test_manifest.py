"""Tests for ManifestEditor."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from omniclone.core.manifest import ManifestEditor, update_strings_xml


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


def test_read_package_name(tmp_path: Path) -> None:
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(SAMPLE_MANIFEST)

    editor = ManifestEditor(manifest)
    assert editor.package_name == "com.example.app"


def test_change_package_name(tmp_path: Path) -> None:
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(SAMPLE_MANIFEST)

    editor = ManifestEditor(manifest)
    editor.set_package_name("com.clone.app1")
    editor.save()

    # Re-read to verify
    editor2 = ManifestEditor(manifest)
    assert editor2.package_name == "com.clone.app1"


def test_update_strings_xml(tmp_path: Path) -> None:
    strings = tmp_path / "strings.xml"
    strings.write_text('<resources><string name="app_name">OldName</string></resources>')

    update_strings_xml(strings, "NewClone")
    content = strings.read_text()
    assert "NewClone" in content
    assert "OldName" not in content
