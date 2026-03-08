"""Inject hook DEX and signature asset into an APK."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.dex_injector")


def find_next_dex_name(existing_entries: list[str]) -> str:
    """Determine the next classesN.dex filename for the APK.

    Args:
        existing_entries: List of filenames in the APK.

    Returns:
        The next available classesN.dex name (e.g. "classes2.dex").
    """
    dex_numbers = [1]  # classes.dex = 1
    for entry in existing_entries:
        match = re.match(r"classes(\d+)\.dex", entry)
        if match:
            dex_numbers.append(int(match.group(1)))
    return f"classes{max(dex_numbers) + 1}.dex"


def inject_hook_dex(
    input_apk: Path,
    hook_dex: Path,
    output_apk: Path,
    signature_hex: str = "",
) -> Path:
    """Inject a hook DEX file and signature asset into an APK.

    Copies all entries from *input_apk* to *output_apk*, stripping
    META-INF/ signatures, and adds:

    1. The hook DEX as the next available ``classesN.dex``.
    2. An ``assets/omniclone_sig.hex`` file containing *signature_hex*
       (read by the hook at runtime).

    Args:
        input_apk: Path to the (already manifest-patched) APK.
        hook_dex: Path to the hook DEX file to inject.
        output_apk: Where to write the APK with injected hook.
        signature_hex: Hex-encoded original APK certificate. If empty,
            the asset file is not created (useful for unit tests).

    Returns:
        Path to the output APK.

    Raises:
        FileNotFoundError: If *input_apk* or *hook_dex* doesn't exist.
    """
    if not input_apk.exists():
        raise FileNotFoundError(f"Input APK not found: {input_apk}")
    if not hook_dex.exists():
        raise FileNotFoundError(f"Hook DEX not found: {hook_dex}")

    hook_data = hook_dex.read_bytes()

    output_apk.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(str(input_apk), "r") as zin:
        entries = zin.namelist()
        next_dex = find_next_dex_name(entries)
        logger.info("Injecting hook DEX as %s", next_dex)

        with zipfile.ZipFile(str(output_apk), "w") as zout:
            for item in zin.infolist():
                # Strip signatures (will re-sign later)
                if item.filename.startswith("META-INF/"):
                    continue
                zout.writestr(item, zin.read(item.filename))

            # Add the hook DEX
            zout.writestr(next_dex, hook_data)

            # Add the signature asset (read by hook at runtime)
            if signature_hex:
                zout.writestr(
                    "assets/omniclone_sig.hex",
                    signature_hex.encode("utf-8"),
                )
                logger.info(
                    "Injected signature asset: %d hex chars",
                    len(signature_hex),
                )

    logger.info(
        "Injected APK: %s (%.1f MB)",
        output_apk,
        output_apk.stat().st_size / 1024 / 1024,
    )
    return output_apk
