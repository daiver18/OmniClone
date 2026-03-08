"""Patch smali entry point to invoke the signature bypass hook."""

from __future__ import annotations

import re
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.smali_patcher")

# The smali instruction to inject
_HOOK_INVOKE = (
    "    invoke-static {p1}, "
    "Lcom/omniclone/hook/SignatureBypass;->init(Landroid/content/Context;)V"
)


def find_application_class(manifest_path: Path) -> str:
    """Extract the Application class name from a decoded AndroidManifest.xml.

    Args:
        manifest_path: Path to the decoded (text) AndroidManifest.xml.

    Returns:
        Fully qualified class name (e.g. "com.whatsapp.App").

    Raises:
        ValueError: If no application class is found.
    """
    content = manifest_path.read_text()
    match = re.search(
        r'<application[^>]*\bandroid:name="([^"]+)"',
        content,
        re.DOTALL,
    )
    if not match:
        raise ValueError(
            f"No android:name attribute found on <application> in {manifest_path}"
        )
    return match.group(1)


def _class_to_smali_path(class_name: str) -> str:
    """Convert 'com.whatsapp.App' to 'com/whatsapp/App.smali'."""
    return class_name.replace(".", "/") + ".smali"


def patch_attach_base_context(smali_file: Path) -> None:
    """Inject hook init call into the Application class's attachBaseContext.

    Adds a call to ``SignatureBypass.init(context)`` as the first instruction
    inside ``attachBaseContext()``, before the app's own code runs.

    If ``attachBaseContext`` doesn't exist, creates it.

    Args:
        smali_file: Path to the Application class smali file.

    Raises:
        FileNotFoundError: If smali_file doesn't exist.
    """
    if not smali_file.exists():
        raise FileNotFoundError(f"Smali file not found: {smali_file}")

    content = smali_file.read_text()

    # Check if already patched
    if "SignatureBypass" in content:
        logger.info("Already patched: %s", smali_file.name)
        return

    # Find attachBaseContext method
    pattern = (
        r"(\.method\s+.*attachBaseContext\(Landroid/content/Context;\)V\s*\n)"
        r"(\s*\.locals\s+\d+\s*\n)"
    )
    match = re.search(pattern, content)

    if match:
        # Insert hook call after .locals declaration
        insert_point = match.end()
        patched = (
            content[:insert_point]
            + "\n"
            + _HOOK_INVOKE
            + "\n\n"
            + content[insert_point:]
        )
    else:
        # attachBaseContext doesn't exist — append it
        logger.warning("No attachBaseContext found, appending new method")
        new_method = (
            "\n\n.method protected attachBaseContext(Landroid/content/Context;)V\n"
            "    .locals 0\n"
            '    .param p1, "base"\n'
            "\n"
            f"{_HOOK_INVOKE}\n"
            "\n"
            "    invoke-super {p0, p1}, Landroid/app/Application;"
            "->attachBaseContext(Landroid/content/Context;)V\n"
            "\n"
            "    return-void\n"
            ".end method\n"
        )
        patched = content + new_method

    smali_file.write_text(patched)
    logger.info("Patched entry point: %s", smali_file.name)


def patch_application_smali(decompiled_dir: Path, manifest_path: Path) -> Path:
    """High-level: find the Application class and patch its entry point.

    Args:
        decompiled_dir: Root of the apktool-decompiled APK.
        manifest_path: Path to the decoded AndroidManifest.xml.

    Returns:
        Path to the patched smali file.
    """
    app_class = find_application_class(manifest_path)
    smali_rel = _class_to_smali_path(app_class)

    # Search in all smali directories (smali/, smali_classes2/, etc.)
    candidates = list(decompiled_dir.glob(f"smali*/{smali_rel}"))
    if not candidates:
        raise FileNotFoundError(
            f"Application smali not found: {smali_rel} in {decompiled_dir}/smali*/"
        )

    smali_file = candidates[0]
    logger.info("Found Application class: %s", smali_file)
    patch_attach_base_context(smali_file)
    return smali_file
