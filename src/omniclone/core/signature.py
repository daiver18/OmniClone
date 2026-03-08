"""Extract the original APK signing certificate for signature bypass."""

from __future__ import annotations

import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.signature")


def extract_signature_hex(apk_path: Path) -> str:
    """Extract the signing certificate from an APK and return it as a hex string.

    Reads the first META-INF/*.RSA or *.DSA file from the APK and returns
    the raw DER-encoded certificate bytes as a lowercase hex string.

    Args:
        apk_path: Path to the APK file.

    Returns:
        Hex-encoded certificate bytes (lowercase).

    Raises:
        FileNotFoundError: If no certificate file is found in META-INF/.
    """
    with zipfile.ZipFile(str(apk_path), "r") as zf:
        cert_files = [
            name for name in zf.namelist()
            if name.startswith("META-INF/")
            and (name.upper().endswith(".RSA") or name.upper().endswith(".DSA"))
        ]

        if not cert_files:
            raise FileNotFoundError(
                f"No certificate (.RSA/.DSA) found in META-INF/ of {apk_path.name}"
            )

        cert_file = cert_files[0]
        logger.info("Extracting signature from: %s", cert_file)
        cert_bytes = zf.read(cert_file)

    hex_sig = cert_bytes.hex()
    logger.info("Extracted signature: %d bytes (%d hex chars)", len(cert_bytes), len(hex_sig))
    return hex_sig
