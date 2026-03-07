"""Configuration file support (.omniclone.toml)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import tomllib


@dataclass
class OmniCloneConfig:
    """Application configuration with sensible defaults."""

    workspace: Path = field(default_factory=lambda: Path("workspace"))
    output_dir: Path = field(default_factory=lambda: Path("output"))
    adb_path: str | None = None
    apktool_path: str | None = None
    signer_path: str | None = None


DEFAULT_CONFIG = OmniCloneConfig()


def load_config(config_path: Path | None = None) -> OmniCloneConfig:
    """Load configuration from a TOML file.

    Falls back to defaults if file doesn't exist.
    Search order: explicit path -> ./.omniclone.toml -> ~/.omniclone.toml
    """
    if config_path is None:
        candidates = [
            Path(".omniclone.toml"),
            Path.home() / ".omniclone.toml",
        ]
        for candidate in candidates:
            if candidate.exists():
                config_path = candidate
                break

    if config_path is None or not config_path.exists():
        return OmniCloneConfig()

    with open(config_path, "rb") as f:
        data = tomllib.load(f)

    paths = data.get("paths", {})
    tools = data.get("tools", {})

    return OmniCloneConfig(
        workspace=Path(paths.get("workspace", "workspace")),
        output_dir=Path(paths.get("output", "output")),
        adb_path=tools.get("adb"),
        apktool_path=tools.get("apktool"),
        signer_path=tools.get("signer"),
    )
