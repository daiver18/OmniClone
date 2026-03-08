"""Binary APK patcher for complex/obfuscated apps.

When apps like Instagram or WhatsApp have obfuscated resources that break
apktool's decompile/recompile cycle, this module patches both the binary
AndroidManifest.xml **and** DEX files inside the APK ZIP.

Key design choice: **sort-order-preserving replacement**.

DEX files require their string table to be sorted in MUTF-8 order.  A naive
rename like ``"whatsapp"`` → ``"clone001"`` breaks this ordering ('c' < 'w').
Instead, we change only the **last character** of the app segment:

    ``"whatsapp"`` → ``"whatsapq"``  (clone 1)
    ``"whatsapp"`` → ``"whatsapr"``  (clone 2)

Since ``'q'`` is the ASCII successor of ``'p'``, no string can exist between
``"whatsapp"`` and ``"whatsapq"`` in any sorted table — the relative order of
every string in the DEX is preserved.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.binary_patch")


# ---------------------------------------------------------------------------
# Replacement helpers
# ---------------------------------------------------------------------------

def _generate_replacement(original: str, clone_id: int) -> str:
    """Generate a same-length, sort-order-preserving replacement.

    Changes only the last character of the segment by adding *clone_id*
    to its ASCII value.  This guarantees:

    - Same byte length (both UTF-8 and UTF-16).
    - The replacement sorts immediately after the original in any
      string table, preserving DEX string_ids ordering.

    Supports up to 10 clones for typical segments (a–z range).

    Args:
        original: The segment to replace (e.g. ``"whatsapp"``).
        clone_id: Numeric identifier (1–10).

    Returns:
        Replacement string with the same length.

    Raises:
        ValueError: If clone_id would produce a non-alphanumeric character.
    """
    last_char = original[-1]
    new_ord = ord(last_char) + clone_id

    # Ensure we stay in lowercase alpha range
    if new_ord > ord("z"):
        raise ValueError(
            f"clone_id={clone_id} exceeds safe range for segment "
            f"'{original}' (last char '{last_char}' + {clone_id} > 'z')"
        )

    return original[:-1] + chr(new_ord)


def _extract_app_segment(package: str) -> str:
    """Extract the app-specific segment from a package name.

    ``com.whatsapp`` → ``"whatsapp"``
    ``com.instagram.android`` → ``"instagram"``
    """
    parts = package.split(".")
    return parts[1] if len(parts) >= 2 else parts[0]


# ---------------------------------------------------------------------------
# DEX checksum repair
# ---------------------------------------------------------------------------

def _fix_dex_header(dex_data: bytearray) -> None:
    """Recalculate DEX file checksum and SHA-1 signature after patching.

    DEX header:
      0x08..0x0B  Adler32 checksum  (of bytes 0x0C → EOF)
      0x0C..0x1F  SHA-1 signature   (of bytes 0x20 → EOF)
    """
    sha1 = hashlib.sha1(bytes(dex_data[0x20:])).digest()
    dex_data[0x0C:0x20] = sha1

    checksum = zlib.adler32(bytes(dex_data[0x0C:])) & 0xFFFFFFFF
    struct.pack_into("<I", dex_data, 0x08, checksum)


def _is_dex_file(filename: str) -> bool:
    """Check if a ZIP entry is a DEX file (classes.dex, classes2.dex, …)."""
    import re

    return bool(re.match(r"classes\d*\.dex$", filename))


def _is_native_lib(filename: str) -> bool:
    """Check if a ZIP entry is a native library (.so file)."""
    return filename.startswith("lib/") and filename.endswith(".so")


# ---------------------------------------------------------------------------
# Main patching logic
# ---------------------------------------------------------------------------

def patch_apk_binary(
    input_apk: Path,
    output_apk: Path,
    original_package: str,
    clone_id: int = 1,
) -> tuple[Path, str]:
    """Patch an APK's manifest and DEX files using sort-preserving replacement.

    Replaces the app-identifier segment in **all** strings across the
    binary manifest (UTF-16LE) and DEX files (MUTF-8).  Because the
    replacement changes only the last character of the segment, DEX
    string table sort order is preserved and checksums are recalculated.

    Args:
        input_apk: Path to the original APK file.
        output_apk: Where to write the patched (unsigned) APK.
        original_package: Original package name (e.g. ``com.whatsapp``).
        clone_id: Clone identifier (1–10).

    Returns:
        Tuple of (output_path, new_package_name).
    """
    if not input_apk.exists():
        raise FileNotFoundError(f"Input APK not found: {input_apk}")

    app_segment = _extract_app_segment(original_package)
    replacement = _generate_replacement(app_segment, clone_id)
    new_package = original_package.replace(app_segment, replacement)

    logger.info(
        "Binary patch: '%s' -> '%s' (segment: '%s' -> '%s')",
        original_package, new_package, app_segment, replacement,
    )

    # --- Prepare replacement bytes for both encodings ---
    old_utf16 = app_segment.encode("utf-16-le")
    new_utf16 = replacement.encode("utf-16-le")
    old_utf8 = app_segment.encode("utf-8")
    new_utf8 = replacement.encode("utf-8")
    assert len(old_utf16) == len(new_utf16), "UTF-16 length mismatch"
    assert len(old_utf8) == len(new_utf8), "UTF-8 length mismatch"

    # --- Read and patch the binary manifest ---
    with zipfile.ZipFile(str(input_apk), "r") as zin:
        if "AndroidManifest.xml" not in zin.namelist():
            raise FileNotFoundError("AndroidManifest.xml not found in APK")
        manifest = bytearray(zin.read("AndroidManifest.xml"))

    manifest_count = _replace_all(manifest, old_utf16, new_utf16)
    logger.info("Replaced %d occurrences in binary manifest", manifest_count)

    if manifest_count == 0:
        raise ValueError(
            f"No occurrences of '{app_segment}' found in binary manifest."
        )

    # --- Rebuild APK: patch manifest + DEX + .so, strip META-INF ---
    output_apk.parent.mkdir(parents=True, exist_ok=True)
    total_dex_count = 0
    total_so_count = 0

    with zipfile.ZipFile(str(input_apk), "r") as zin:
        with zipfile.ZipFile(str(output_apk), "w") as zout:
            for item in zin.infolist():
                if item.filename.startswith("META-INF/"):
                    continue

                data = zin.read(item.filename)

                if item.filename == "AndroidManifest.xml":
                    data = bytes(manifest)

                elif _is_dex_file(item.filename):
                    dex = bytearray(data)
                    n = _replace_all(dex, old_utf8, new_utf8)
                    if n > 0:
                        _fix_dex_header(dex)
                        logger.info(
                            "Patched %d occurrences in %s (checksum fixed)",
                            n, item.filename,
                        )
                        total_dex_count += n
                        data = bytes(dex)

                elif _is_native_lib(item.filename):
                    # Patch native libraries: JNI uses UTF-8 strings for
                    # class names ("com/whatsapp/Foo") and RegisterNatives
                    # class descriptors.  Same-length replacement keeps ELF
                    # section offsets valid.
                    so = bytearray(data)
                    n = _replace_all(so, old_utf8, new_utf8)
                    if n > 0:
                        logger.info(
                            "Patched %d occurrences in %s",
                            n, item.filename,
                        )
                        total_so_count += n
                        data = bytes(so)

                zout.writestr(item, data)

    logger.info(
        "Patched APK saved: %s (%.1f MB) — manifest: %d, dex: %d, so: %d replacements",
        output_apk, output_apk.stat().st_size / 1024 / 1024,
        manifest_count, total_dex_count, total_so_count,
    )
    return output_apk, new_package


def _replace_all(buf: bytearray, old: bytes, new: bytes) -> int:
    """In-place same-length replacement of all occurrences. Returns count."""
    count = 0
    pos = 0
    while True:
        idx = buf.find(old, pos)
        if idx < 0:
            break
        buf[idx : idx + len(old)] = new
        count += 1
        pos = idx + len(new)
    return count
