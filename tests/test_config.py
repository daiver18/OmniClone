"""Tests for config file loading."""

from __future__ import annotations

from pathlib import Path

from omniclone.utils.config import load_config, OmniCloneConfig


def test_default_config() -> None:
    cfg = OmniCloneConfig()
    assert cfg.workspace == Path("workspace")
    assert cfg.output_dir == Path("output")


def test_load_config_from_toml(tmp_path: Path) -> None:
    config_file = tmp_path / ".omniclone.toml"
    config_file.write_text("""
[paths]
workspace = "/tmp/my_workspace"
output = "/tmp/my_output"

[tools]
adb = "/custom/path/adb"
""")
    cfg = load_config(config_file)
    assert cfg.workspace == Path("/tmp/my_workspace")
    assert cfg.adb_path == "/custom/path/adb"


def test_load_config_missing_file() -> None:
    cfg = load_config(Path("/nonexistent/.omniclone.toml"))
    assert cfg.workspace == Path("workspace")  # defaults
