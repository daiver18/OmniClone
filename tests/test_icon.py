"""Tests for icon modification."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from omniclone.core.icon import apply_color_filter


def test_apply_color_filter_creates_tinted_image(tmp_path: Path) -> None:
    # Create a 10x10 red PNG
    img = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
    src = tmp_path / "icon.png"
    img.save(src)

    out = tmp_path / "icon_tinted.png"
    apply_color_filter(src, out, hue_shift=120)

    result = Image.open(out)
    assert result.size == (10, 10)
    # Red shifted by 120 degrees should become greenish
    pixel = result.getpixel((5, 5))
    assert pixel != (255, 0, 0, 255)


def test_apply_color_filter_preserves_transparency(tmp_path: Path) -> None:
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    src = tmp_path / "transparent.png"
    img.save(src)

    out = tmp_path / "transparent_out.png"
    apply_color_filter(src, out, hue_shift=90)

    result = Image.open(out)
    pixel = result.getpixel((5, 5))
    assert pixel[3] == 0  # alpha still 0


def test_apply_brightness(tmp_path: Path) -> None:
    img = Image.new("RGBA", (10, 10), (128, 128, 128, 255))
    src = tmp_path / "gray.png"
    img.save(src)

    out = tmp_path / "bright.png"
    apply_color_filter(src, out, brightness=1.5)

    result = Image.open(out)
    pixel = result.getpixel((5, 5))
    # Brightness increased, so values should be higher
    assert pixel[0] > 128
