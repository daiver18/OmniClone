"""Binary APK manifest patcher for complex/obfuscated apps.

When apps like Instagram have obfuscated resources that break apktool's
decompile/recompile cycle, this module provides an alternative approach:
directly patch the binary AndroidManifest.xml inside the APK ZIP without
touching the resource table or DEX files.

The key insight is using **same-length string replacement** in the binary
manifest's UTF-16LE string pool.  By choosing a replacement token with
exactly the same character count as the original (e.g. "instagram" →
"igclone01"), all string pool offsets stay valid and the manifest remains
structurally intact.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.binary_patch")


def _generate_replacement(original: str, clone_id: int) -> str:
    """Generate a same-length replacement for the app identifier.

    Replaces the *second segment* of the package name (e.g. "instagram"
    in ``com.instagram.android``) with a clone identifier that has the
    exact same character count.

    Args:
        original: The second segment to replace (e.g. ``"instagram"``).
        clone_id: Numeric identifier for this clone (1-99).

    Returns:
        A replacement string with the same length.

    Raises:
        ValueError: If a same-length replacement cannot be generated.
    """
    target_len = len(original)
    # Build the replacement: prefix + zero-padded id
    prefix = "clone"
    id_str = str(clone_id)
    padding_needed = target_len - len(prefix) - len(id_str)

    if padding_needed < 0:
        # Segment too short — just use "c" prefix + id + zero-fill
        prefix = "c"
        padding_needed = target_len - len(prefix) - len(id_str)
        if padding_needed < 0:
            raise ValueError(
                f"Cannot generate same-length replacement for '{original}' "
                f"(len={target_len}) with clone_id={clone_id}"
            )

    replacement = prefix + "0" * padding_needed + id_str
    assert len(replacement) == target_len, (
        f"Length mismatch: '{replacement}' ({len(replacement)}) "
        f"vs '{original}' ({target_len})"
    )
    return replacement


def _extract_app_segment(package: str) -> str:
    """Extract the app-specific segment from a package name.

    For ``com.instagram.android`` returns ``"instagram"``.
    For ``com.whatsapp`` returns ``"whatsapp"``.
    """
    parts = package.split(".")
    if len(parts) >= 2:
        return parts[1]
    return parts[0]


def patch_apk_binary(
    input_apk: Path,
    output_apk: Path,
    original_package: str,
    clone_id: int = 1,
) -> tuple[Path, str]:
    """Patch an APK's binary manifest using same-length string replacement.

    This approach replaces the app identifier segment in ALL strings within
    the binary AndroidManifest.xml, changing the package name and all
    provider authorities simultaneously.

    Args:
        input_apk: Path to the original APK file.
        output_apk: Path where the patched (unsigned) APK will be saved.
        original_package: The original package name (e.g. ``com.instagram.android``).
        clone_id: Numeric identifier for this clone (1-99).

    Returns:
        Tuple of (output_path, new_package_name).

    Raises:
        ValueError: If same-length replacement cannot be generated.
        FileNotFoundError: If the input APK or AndroidManifest.xml is missing.
    """
    if not input_apk.exists():
        raise FileNotFoundError(f"Input APK not found: {input_apk}")

    # Determine the segment to replace (e.g. "instagram")
    app_segment = _extract_app_segment(original_package)
    replacement = _generate_replacement(app_segment, clone_id)

    new_package = original_package.replace(app_segment, replacement)
    logger.info(
        "Binary patch: '%s' -> '%s' (segment: '%s' -> '%s')",
        original_package,
        new_package,
        app_segment,
        replacement,
    )

    # Read the binary manifest from the APK
    with zipfile.ZipFile(str(input_apk), "r") as zin:
        if "AndroidManifest.xml" not in zin.namelist():
            raise FileNotFoundError("AndroidManifest.xml not found in APK")
        manifest = bytearray(zin.read("AndroidManifest.xml"))

    # In-place replacement using UTF-16LE (standard Android binary XML encoding)
    old_bytes = app_segment.encode("utf-16-le")
    new_bytes = replacement.encode("utf-16-le")
    assert len(old_bytes) == len(new_bytes), "UTF-16 byte lengths must match"

    count = 0
    pos = 0
    while True:
        idx = manifest.find(old_bytes, pos)
        if idx < 0:
            break
        manifest[idx : idx + len(old_bytes)] = new_bytes
        count += 1
        pos = idx + len(new_bytes)

    logger.info("Replaced %d occurrences in binary manifest", count)

    if count == 0:
        raise ValueError(
            f"No occurrences of '{app_segment}' found in binary manifest. "
            f"The APK may use a non-standard manifest format."
        )

    # Rebuild APK: copy all entries, replacing the manifest and stripping signatures
    output_apk.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(str(input_apk), "r") as zin:
        with zipfile.ZipFile(str(output_apk), "w") as zout:
            for item in zin.infolist():
                # Skip signature files (we'll re-sign later)
                if item.filename.startswith("META-INF/"):
                    continue
                data = zin.read(item.filename)
                if item.filename == "AndroidManifest.xml":
                    data = bytes(manifest)
                zout.writestr(item, data)

    logger.info("Patched APK saved: %s (%.1f MB)", output_apk, output_apk.stat().st_size / 1024 / 1024)
    return output_apk, new_package
