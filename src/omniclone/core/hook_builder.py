"""Prepare the signature bypass hook assets for injection into an APK.

The hook DEX (pre-compiled from smali) reads the original APK signature
at runtime from ``assets/omniclone_sig.hex``.  This module prepares
both the hook DEX path and the signature asset file that get injected
by :mod:`omniclone.core.dex_injector`.
"""

from __future__ import annotations

from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.hook_builder")

# Default location of the pre-compiled hook DEX (built from smali via apktool)
_HOOK_DIR = Path(__file__).resolve().parent.parent.parent.parent / "hook" / "out"

# Asset filename the hook reads at runtime
SIGNATURE_ASSET_NAME = "assets/omniclone_sig.hex"


def get_hook_dex(hook_dex: Path | None = None) -> Path:
    """Locate the pre-compiled hook DEX file.

    Args:
        hook_dex: Explicit path to the hook DEX. If *None*, uses the
            default location at ``hook/out/classes.dex``.

    Returns:
        Path to the hook DEX file.

    Raises:
        FileNotFoundError: If the hook DEX is not found.
    """
    if hook_dex is None:
        hook_dex = _HOOK_DIR / "classes.dex"

    if not hook_dex.exists():
        raise FileNotFoundError(
            f"Hook DEX not found: {hook_dex}. "
            "Run 'apktool b hook/project' to build it from smali sources."
        )

    logger.info("Using hook DEX: %s (%d bytes)", hook_dex, hook_dex.stat().st_size)
    return hook_dex


def build_signature_asset(signature_hex: str, output_dir: Path) -> Path:
    """Write the original APK signature to a file for asset injection.

    The hook DEX reads this file at runtime via
    ``context.getAssets().open("omniclone_sig.hex")``.

    Args:
        signature_hex: Hex-encoded original APK certificate.
        output_dir: Directory where the asset file will be created.

    Returns:
        Path to the created signature asset file.

    Raises:
        ValueError: If *signature_hex* is empty.
    """
    if not signature_hex:
        raise ValueError("signature_hex cannot be empty")

    asset_path = output_dir / "omniclone_sig.hex"
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    asset_path.write_text(signature_hex, encoding="utf-8")

    logger.info(
        "Signature asset written: %s (%d hex chars, %d cert bytes)",
        asset_path,
        len(signature_hex),
        len(signature_hex) // 2,
    )
    return asset_path


# Keep backward-compatible name for tests that import build_hook_dex
def build_hook_dex(
    template_dex: Path | None = None,
    output_dex: Path | None = None,
    signature_hex: str = "",
) -> Path:
    """Backward-compatible wrapper: returns the hook DEX path.

    In the new architecture the hook DEX is pre-compiled and doesn't
    need per-signature patching.  The signature is delivered as an
    asset file instead.  This function validates inputs and returns
    the hook DEX path.

    Args:
        template_dex: Path to the hook DEX (ignored in new architecture,
            kept for API compatibility).
        output_dex: Ignored — hook DEX is used as-is.
        signature_hex: The signature hex (validated but not embedded).

    Returns:
        Path to the hook DEX file.
    """
    if not signature_hex:
        raise ValueError("signature_hex cannot be empty")

    dex = get_hook_dex(template_dex)
    logger.info("Hook DEX ready for injection (sig will be in assets)")
    return dex
