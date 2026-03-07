"""Icon modification utilities using Pillow."""

from __future__ import annotations

import colorsys
from pathlib import Path

from PIL import Image, ImageEnhance


def apply_color_filter(
    src: Path,
    dst: Path,
    hue_shift: int = 0,
    saturation: float = 1.0,
    brightness: float = 1.0,
) -> Path:
    """Apply a color filter to an icon image.

    Args:
        src: Source image path.
        dst: Destination image path.
        hue_shift: Hue rotation in degrees (0-360).
        saturation: Saturation multiplier (1.0 = unchanged).
        brightness: Brightness multiplier (1.0 = unchanged).

    Returns:
        Path to the modified image.
    """
    img = Image.open(src).convert("RGBA")

    if hue_shift != 0:
        img = _shift_hue(img, hue_shift)

    if saturation != 1.0:
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(saturation)

    if brightness != 1.0:
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(brightness)

    dst.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst)
    return dst


def _shift_hue(img: Image.Image, degrees: int) -> Image.Image:
    """Shift the hue of all pixels by the given degrees."""
    pixels = img.load()
    width, height = img.size
    shift = degrees / 360.0

    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            h = (h + shift) % 1.0
            r2, g2, b2 = colorsys.hsv_to_rgb(h, s, v)
            pixels[x, y] = (int(r2 * 255), int(g2 * 255), int(b2 * 255), a)

    return img
