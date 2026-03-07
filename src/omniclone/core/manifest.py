"""AndroidManifest.xml parser and modifier for cloning operations."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

# Android XML namespace
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)


def _ns(attr: str) -> str:
    """Prefix an attribute name with the android namespace."""
    return f"{{{ANDROID_NS}}}{attr}"


class ManifestEditor:
    """Read and modify an AndroidManifest.xml for cloning purposes."""

    def __init__(self, manifest_path: Path) -> None:
        self.path = manifest_path
        self.tree = ET.parse(manifest_path)
        self.root = self.tree.getroot()

    @property
    def package_name(self) -> str:
        return self.root.attrib.get("package", "")

    def set_package_name(self, new_package: str) -> None:
        """Change the package name throughout the manifest."""
        old_package = self.package_name
        self.root.attrib["package"] = new_package

        # Update authorities that reference the old package
        for provider in self.root.iter("provider"):
            authorities = provider.get(_ns("authorities"), "")
            if old_package in authorities:
                provider.set(_ns("authorities"), authorities.replace(old_package, new_package))

    def set_app_label(self, label: str) -> None:
        """Change the android:label on the <application> element."""
        app_elem = self.root.find("application")
        if app_elem is not None:
            app_elem.set(_ns("label"), label)

    def save(self, output_path: Path | None = None) -> Path:
        """Write the modified manifest back to disk."""
        target = output_path or self.path
        self.tree.write(str(target), encoding="utf-8", xml_declaration=True)
        return target


def update_strings_xml(strings_path: Path, new_app_name: str) -> None:
    """Update the app_name value in res/values/strings.xml."""
    if not strings_path.exists():
        return

    content = strings_path.read_text(encoding="utf-8")
    updated = re.sub(
        r'(<string name="app_name">)(.*?)(</string>)',
        rf"\g<1>{new_app_name}\3",
        content,
    )
    strings_path.write_text(updated, encoding="utf-8")
