"""End-to-end clone test with a real device.

Run with: PYTHONPATH=src python3 -m pytest tests/integration/ -v -m integration
Requires: USB-connected Android device with USB debugging enabled.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from omniclone.core.adb import ADBWrapper
from omniclone.core.engine import CloneConfig, CloneEngine


@pytest.fixture
def device_serial() -> str:
    """Get the first connected device serial."""
    adb = ADBWrapper()
    devices = adb.devices()
    if not devices:
        pytest.skip("No Android device connected")
    return devices[0].serial


@pytest.fixture
def engine(tmp_path: Path) -> CloneEngine:
    return CloneEngine(
        workspace=tmp_path / "workspace",
        output_dir=tmp_path / "output",
    )


@pytest.mark.integration
def test_full_clone_pipeline(device_serial: str, engine: CloneEngine) -> None:
    """Pull a small system app, clone it, verify the signed APK exists."""
    config = CloneConfig(
        package="com.android.settings",
        new_suffix="testclone",
        new_label="Settings Clone",
        serial=None,  # don't install
    )

    steps_seen: list[str] = []

    def track_progress(name: str, step: int, total: int) -> None:
        steps_seen.append(name)

    adb = ADBWrapper()
    workspace = engine.workspace
    workspace.mkdir(parents=True, exist_ok=True)
    apk_path = adb.pull_apk(device_serial, config.package, workspace)

    result = engine.clone_from_apk(apk_path, config, on_progress=track_progress)

    assert result.success, f"Clone failed: {result.error}"
    assert result.signed_apk is not None
    assert result.signed_apk.exists()
    assert result.new_package == "com.android.settings.testclone"
    assert len(steps_seen) > 0
