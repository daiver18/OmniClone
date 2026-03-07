"""Tests for batch clone operations."""

from __future__ import annotations

from omniclone.core.engine import CloneConfig, BatchConfig


def test_batch_config_generates_configs() -> None:
    batch = BatchConfig(
        package="com.example.app",
        count=3,
        suffix_pattern="clone{n}",
        label_pattern="{name} Clone {n}",
        original_label="MyApp",
    )
    configs = batch.to_clone_configs()
    assert len(configs) == 3
    assert configs[0].new_suffix == "clone1"
    assert configs[0].new_label == "MyApp Clone 1"
    assert configs[2].new_suffix == "clone3"
    assert configs[2].new_label == "MyApp Clone 3"


def test_batch_config_custom_pattern() -> None:
    batch = BatchConfig(
        package="com.example.app",
        count=2,
        suffix_pattern="v{n}",
        label_pattern="App v{n}",
        original_label="MyApp",
    )
    configs = batch.to_clone_configs()
    assert configs[0].new_package == "com.example.app.v1"
    assert configs[1].new_label == "App v2"


def test_batch_config_with_serial() -> None:
    batch = BatchConfig(
        package="com.example.app",
        count=2,
        serial="DEVICE123",
    )
    configs = batch.to_clone_configs()
    assert all(c.serial == "DEVICE123" for c in configs)
