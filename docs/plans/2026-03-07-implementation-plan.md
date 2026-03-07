# OmniClone Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a complete CLI tool that extracts, clones, and reinstalls Android APKs via ADB.

**Architecture:** Vertical Slice approach — each task delivers a testable E2E increment. `CloneEngine` orchestrates existing wrappers (ADB, Apktool, Signer, ManifestEditor) into a pipeline. CLI exposes the engine via argparse commands.

**Tech Stack:** Python 3.10+, uv, pytest, Ruff, CustomTkinter (Fase 4), Pillow (Fase 5)

---

## Fase 1: Single Clone E2E

### Task 1: Dependency Checker Utility

**Files:**
- Create: `src/omniclone/utils/deps.py`
- Create: `tests/test_deps.py`

**Step 1: Write the failing test**

```python
# tests/test_deps.py
"""Tests for dependency checker."""

from __future__ import annotations

from unittest.mock import patch

from omniclone.utils.deps import check_tool, check_all_tools, MissingToolError


def test_check_tool_found() -> None:
    with patch("shutil.which", return_value="/usr/bin/adb"):
        result = check_tool("adb")
        assert result == "/usr/bin/adb"


def test_check_tool_not_found() -> None:
    with patch("shutil.which", return_value=None):
        try:
            check_tool("adb")
            assert False, "Should have raised"
        except MissingToolError as exc:
            assert "adb" in str(exc)


def test_check_all_tools_reports_missing() -> None:
    def fake_which(name: str) -> str | None:
        return "/usr/bin/adb" if name == "adb" else None

    with patch("shutil.which", side_effect=fake_which):
        report = check_all_tools()
        assert report["adb"].found is True
        assert report["apktool"].found is False
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_deps.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'omniclone.utils.deps'`

**Step 3: Write minimal implementation**

```python
# src/omniclone/utils/deps.py
"""Check that external tools (ADB, Apktool, Java) are available."""

from __future__ import annotations

import shutil
from dataclasses import dataclass


class MissingToolError(Exception):
    """Raised when a required external tool is not found."""


@dataclass
class ToolStatus:
    """Status of a single external tool."""

    name: str
    found: bool
    path: str | None = None
    hint: str = ""


REQUIRED_TOOLS = {
    "adb": "Install Android SDK Platform-Tools: https://developer.android.com/tools/releases/platform-tools",
    "apktool": "Download from https://apktool.org and place in PATH or bin/",
    "java": "Install JDK 11+: https://adoptium.net/",
}


def check_tool(name: str) -> str:
    """Check if a tool is available in PATH.

    Returns:
        Absolute path to the tool.

    Raises:
        MissingToolError: If the tool is not found.
    """
    path = shutil.which(name)
    if path:
        return path
    hint = REQUIRED_TOOLS.get(name, "")
    raise MissingToolError(f"'{name}' not found in PATH. {hint}")


def check_all_tools() -> dict[str, ToolStatus]:
    """Check all required tools and return a status report."""
    report: dict[str, ToolStatus] = {}
    for name, hint in REQUIRED_TOOLS.items():
        path = shutil.which(name)
        report[name] = ToolStatus(
            name=name,
            found=path is not None,
            path=path,
            hint=hint,
        )
    return report
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_deps.py -v`
Expected: 3 passed

**Step 5: Commit**

```bash
git add src/omniclone/utils/deps.py tests/test_deps.py
git commit -m "feat: add dependency checker utility for external tools"
```

---

### Task 2: CloneEngine — Core Pipeline

**Files:**
- Create: `src/omniclone/core/engine.py`
- Create: `tests/test_engine.py`

**Step 1: Write the failing test**

```python
# tests/test_engine.py
"""Tests for CloneEngine."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from unittest.mock import MagicMock, patch

from omniclone.core.engine import CloneEngine, CloneConfig


SAMPLE_MANIFEST = dedent("""\
    <?xml version="1.0" encoding="utf-8"?>
    <manifest xmlns:android="http://schemas.android.com/apk/res/android"
        package="com.example.app">
        <application android:label="MyApp">
            <provider
                android:name=".provider.DataProvider"
                android:authorities="com.example.app.provider" />
        </application>
    </manifest>
""")

SAMPLE_STRINGS = '<resources><string name="app_name">MyApp</string></resources>'


def _setup_decompiled_dir(tmp_path: Path) -> Path:
    """Create a fake decompiled APK directory structure."""
    decompiled = tmp_path / "com.example.app_decompiled"
    decompiled.mkdir()
    (decompiled / "AndroidManifest.xml").write_text(SAMPLE_MANIFEST)
    res_values = decompiled / "res" / "values"
    res_values.mkdir(parents=True)
    (res_values / "strings.xml").write_text(SAMPLE_STRINGS)
    return decompiled


def test_clone_config_defaults() -> None:
    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
    )
    assert cfg.new_package == "com.example.app.clone1"
    assert cfg.new_label == "MyApp Clone 1" or cfg.new_label is None


def test_clone_config_custom_label() -> None:
    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
        new_label="Custom Name",
    )
    assert cfg.new_label == "Custom Name"


def test_modify_decompiled_changes_manifest(tmp_path: Path) -> None:
    decompiled = _setup_decompiled_dir(tmp_path)
    engine = CloneEngine.__new__(CloneEngine)  # skip __init__

    cfg = CloneConfig(
        package="com.example.app",
        new_suffix="clone1",
        new_label="Cloned App",
    )

    engine._modify_decompiled(decompiled, cfg)

    # Verify manifest was updated
    from omniclone.core.manifest import ManifestEditor
    editor = ManifestEditor(decompiled / "AndroidManifest.xml")
    assert editor.package_name == "com.example.app.clone1"

    # Verify strings.xml was updated
    content = (decompiled / "res" / "values" / "strings.xml").read_text()
    assert "Cloned App" in content
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_engine.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'omniclone.core.engine'`

**Step 3: Write minimal implementation**

```python
# src/omniclone/core/engine.py
"""CloneEngine — orchestrates the full APK cloning pipeline."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from omniclone.core.adb import ADBWrapper
from omniclone.core.apktool import ApktoolWrapper
from omniclone.core.manifest import ManifestEditor, update_strings_xml
from omniclone.core.signer import SignerWrapper
from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.engine")

# Type for progress callbacks: (step_name, step_number, total_steps)
ProgressCallback = Callable[[str, int, int], None]


@dataclass
class CloneConfig:
    """Configuration for a single clone operation."""

    package: str
    new_suffix: str
    new_label: str | None = None
    serial: str | None = None  # device serial for pull/install

    @property
    def new_package(self) -> str:
        return f"{self.package}.{self.new_suffix}"


@dataclass
class CloneResult:
    """Result of a clone operation."""

    success: bool
    original_package: str
    new_package: str
    signed_apk: Path | None = None
    installed: bool = False
    error: str | None = None


class CloneEngine:
    """Orchestrates: pull → decompile → modify → recompile → sign → install."""

    TOTAL_STEPS = 6

    def __init__(
        self,
        adb: ADBWrapper | None = None,
        apktool: ApktoolWrapper | None = None,
        signer: SignerWrapper | None = None,
        workspace: Path = Path("workspace"),
        output_dir: Path = Path("output"),
    ) -> None:
        self.adb = adb or ADBWrapper()
        self.apktool = apktool or ApktoolWrapper()
        self.signer = signer or SignerWrapper()
        self.workspace = workspace
        self.output_dir = output_dir

    def clone(
        self,
        config: CloneConfig,
        on_progress: ProgressCallback | None = None,
    ) -> CloneResult:
        """Run the full clone pipeline for a single clone.

        Args:
            config: Clone configuration (package, suffix, label, serial).
            on_progress: Optional callback for progress updates.

        Returns:
            CloneResult with success status and paths.
        """
        progress = on_progress or (lambda *_: None)
        step = 0

        try:
            # Step 1: Pull APK from device
            step += 1
            progress("Extracting APK from device", step, self.TOTAL_STEPS)
            apk_path = self._pull(config)

            # Step 2: Decompile
            step += 1
            progress("Decompiling APK", step, self.TOTAL_STEPS)
            decompiled_dir = self.apktool.decompile(apk_path)

            # Step 3: Modify manifest & strings
            step += 1
            progress("Modifying package name and labels", step, self.TOTAL_STEPS)
            self._modify_decompiled(decompiled_dir, config)

            # Step 4: Recompile
            step += 1
            progress("Recompiling APK", step, self.TOTAL_STEPS)
            unsigned_apk = self.apktool.recompile(decompiled_dir)

            # Step 5: Sign
            step += 1
            progress("Signing APK", step, self.TOTAL_STEPS)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                unsigned_apk,
                self.output_dir / f"{config.new_package}.apk",
            )

            # Step 6: Install
            step += 1
            installed = False
            if config.serial:
                progress("Installing on device", step, self.TOTAL_STEPS)
                self.adb.install_apk(config.serial, signed_apk)
                installed = True
            else:
                progress("Skipping install (no device serial)", step, self.TOTAL_STEPS)

            return CloneResult(
                success=True,
                original_package=config.package,
                new_package=config.new_package,
                signed_apk=signed_apk,
                installed=installed,
            )

        except Exception as exc:
            logger.error("Clone failed at step %d: %s", step, exc)
            return CloneResult(
                success=False,
                original_package=config.package,
                new_package=config.new_package,
                error=str(exc),
            )

    def clone_from_apk(
        self,
        apk_path: Path,
        config: CloneConfig,
        on_progress: ProgressCallback | None = None,
    ) -> CloneResult:
        """Clone from a local APK file instead of pulling from device.

        Same pipeline but skips the pull step.
        """
        progress = on_progress or (lambda *_: None)
        step = 0

        try:
            step += 1
            progress("Decompiling APK", step, 5)
            decompiled_dir = self.apktool.decompile(apk_path)

            step += 1
            progress("Modifying package name and labels", step, 5)
            self._modify_decompiled(decompiled_dir, config)

            step += 1
            progress("Recompiling APK", step, 5)
            unsigned_apk = self.apktool.recompile(decompiled_dir)

            step += 1
            progress("Signing APK", step, 5)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                unsigned_apk,
                self.output_dir / f"{config.new_package}.apk",
            )

            step += 1
            installed = False
            if config.serial:
                progress("Installing on device", step, 5)
                self.adb.install_apk(config.serial, signed_apk)
                installed = True
            else:
                progress("Skipping install (no device serial)", step, 5)

            return CloneResult(
                success=True,
                original_package=config.package,
                new_package=config.new_package,
                signed_apk=signed_apk,
                installed=installed,
            )

        except Exception as exc:
            logger.error("Clone failed at step %d: %s", step, exc)
            return CloneResult(
                success=False,
                original_package=config.package,
                new_package=config.new_package,
                error=str(exc),
            )

    def _pull(self, config: CloneConfig) -> Path:
        """Extract APK from connected device."""
        if not config.serial:
            raise ValueError("Device serial is required for pulling APKs")
        self.workspace.mkdir(parents=True, exist_ok=True)
        return self.adb.pull_apk(config.serial, config.package, self.workspace)

    def _modify_decompiled(self, decompiled_dir: Path, config: CloneConfig) -> None:
        """Modify the decompiled APK: package name, authorities, app label."""
        manifest_path = decompiled_dir / "AndroidManifest.xml"
        editor = ManifestEditor(manifest_path)

        # Change package name (also updates provider authorities)
        editor.set_package_name(config.new_package)

        # Change app label in manifest
        if config.new_label:
            editor.set_app_label(config.new_label)

        editor.save()

        # Update strings.xml if label provided
        if config.new_label:
            strings_path = decompiled_dir / "res" / "values" / "strings.xml"
            update_strings_xml(strings_path, config.new_label)

    def cleanup_workspace(self) -> None:
        """Remove all temporary files from workspace/."""
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
            self.workspace.mkdir()
            logger.info("Workspace cleaned: %s", self.workspace)
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_engine.py -v`
Expected: 3 passed

**Step 5: Commit**

```bash
git add src/omniclone/core/engine.py tests/test_engine.py
git commit -m "feat: add CloneEngine core pipeline with progress callbacks"
```

---

### Task 3: CLI `clone` Command

**Files:**
- Modify: `src/omniclone/cli/main.py`
- Create: `tests/test_cli.py`

**Step 1: Write the failing test**

```python
# tests/test_cli.py
"""Tests for CLI commands."""

from __future__ import annotations

from omniclone.cli.main import build_parser


def test_clone_parser_accepts_required_args() -> None:
    parser = build_parser()
    args = parser.parse_args([
        "clone",
        "-s", "DEVICE123",
        "-p", "com.example.app",
        "--suffix", "clone1",
    ])
    assert args.command == "clone"
    assert args.serial == "DEVICE123"
    assert args.package == "com.example.app"
    assert args.suffix == "clone1"


def test_clone_parser_with_label() -> None:
    parser = build_parser()
    args = parser.parse_args([
        "clone",
        "-s", "DEVICE123",
        "-p", "com.example.app",
        "--suffix", "clone1",
        "--label", "My Clone",
    ])
    assert args.label == "My Clone"


def test_clone_parser_from_apk() -> None:
    parser = build_parser()
    args = parser.parse_args([
        "clone",
        "-p", "com.example.app",
        "--suffix", "clone1",
        "--apk", "/path/to/app.apk",
    ])
    assert args.apk == "/path/to/app.apk"
    assert args.serial is None
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_cli.py -v`
Expected: FAIL — `clone` subcommand doesn't exist yet

**Step 3: Modify `src/omniclone/cli/main.py`**

Add the `clone` subcommand to `build_parser()` and its handler in `main()`:

```python
# Add to build_parser() after the "pull" subparser:

    # ── clone ─────────────────────────────────────────────────────────
    clone = sub.add_parser("clone", help="Clone an app with a new package name")
    clone.add_argument("-s", "--serial", default=None, help="Device serial (omit to use --apk)")
    clone.add_argument("-p", "--package", required=True, help="Original package name")
    clone.add_argument("--suffix", required=True, help="Suffix for the cloned package")
    clone.add_argument("--label", default=None, help="Display name for the clone")
    clone.add_argument("--apk", default=None, help="Path to local APK (skip device pull)")
    clone.add_argument("--no-install", action="store_true", help="Don't install after cloning")

# Add to main() after the "pull" handler:

    elif args.command == "clone":
        from pathlib import Path
        from omniclone.core.engine import CloneEngine, CloneConfig

        config = CloneConfig(
            package=args.package,
            new_suffix=args.suffix,
            new_label=args.label,
            serial=None if args.no_install else args.serial,
        )

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()

        if args.apk:
            result = engine.clone_from_apk(Path(args.apk), config, on_progress=_progress)
        else:
            if not args.serial:
                print("Error: --serial is required when not using --apk", file=sys.stderr)
                return 1
            result = engine.clone(config, on_progress=_progress)

        if result.success:
            print(f"\n  ✓ Cloned to {result.new_package}")
            if result.signed_apk:
                print(f"  ✓ APK: {result.signed_apk}")
            if result.installed:
                print(f"  ✓ Installed on device")
        else:
            print(f"\n  ✗ Clone failed: {result.error}", file=sys.stderr)
            return 1
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_cli.py tests/test_engine.py tests/test_manifest.py -v`
Expected: All passed

**Step 5: Commit**

```bash
git add src/omniclone/cli/main.py tests/test_cli.py
git commit -m "feat: add 'clone' CLI command with device and local APK support"
```

---

### Task 4: Real Device Integration Test

**Files:**
- Create: `tests/integration/test_e2e_clone.py`
- Create: `tests/integration/__init__.py`

**Note:** This test requires a real device connected via ADB. Mark it with `pytest.mark.integration` so it can be skipped in CI.

**Step 1: Write the integration test**

```python
# tests/integration/__init__.py
# (empty)

# tests/integration/test_e2e_clone.py
"""End-to-end clone test with a real device.

Run with: uv run pytest tests/integration/ -v -m integration
Requires: USB-connected Android device with USB debugging enabled.
"""

from __future__ import annotations

import pytest
from pathlib import Path

from omniclone.core.adb import ADBWrapper
from omniclone.core.engine import CloneEngine, CloneConfig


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
    # Use Android Settings app (always present, but we won't install the clone)
    config = CloneConfig(
        package="com.android.settings",
        new_suffix="testclone",
        new_label="Settings Clone",
        serial=None,  # don't install — just build
    )

    steps_seen: list[str] = []

    def track_progress(name: str, step: int, total: int) -> None:
        steps_seen.append(name)

    # Pull from device, then clone from local APK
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
```

**Step 2: Configure pytest marker**

Add to `pyproject.toml` inside `[tool.pytest.ini_options]`:

```toml
markers = [
    "integration: tests that require a real Android device (deselect with '-m not integration')",
]
```

**Step 3: Run unit tests (should still pass without device)**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/ -v -m "not integration"`
Expected: All unit tests pass, integration tests skipped

**Step 4: Run integration test with device connected**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/integration/ -v -m integration`
Expected: 1 passed (if device connected and tools installed)

**Step 5: Commit**

```bash
git add tests/integration/ pyproject.toml
git commit -m "test: add E2E integration test for clone pipeline with real device"
```

---

## Fase 2: Batch Clone

### Task 5: Batch Clone Engine Method

**Files:**
- Modify: `src/omniclone/core/engine.py`
- Create: `tests/test_batch.py`

**Step 1: Write the failing test**

```python
# tests/test_batch.py
"""Tests for batch clone operations."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from omniclone.core.engine import CloneEngine, CloneConfig, BatchConfig, CloneResult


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
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_batch.py -v`
Expected: FAIL — `BatchConfig` doesn't exist

**Step 3: Add `BatchConfig` and `batch_clone` to `src/omniclone/core/engine.py`**

Add after the `CloneConfig` dataclass:

```python
@dataclass
class BatchConfig:
    """Configuration for batch clone operations."""

    package: str
    count: int
    suffix_pattern: str = "clone{n}"
    label_pattern: str = "{name} Clone {n}"
    original_label: str = "App"
    serial: str | None = None

    def to_clone_configs(self) -> list[CloneConfig]:
        """Generate individual CloneConfig for each clone."""
        configs: list[CloneConfig] = []
        for i in range(1, self.count + 1):
            suffix = self.suffix_pattern.replace("{n}", str(i))
            label = self.label_pattern.replace("{n}", str(i)).replace("{name}", self.original_label)
            configs.append(
                CloneConfig(
                    package=self.package,
                    new_suffix=suffix,
                    new_label=label,
                    serial=self.serial,
                )
            )
        return configs
```

Add to the `CloneEngine` class:

```python
    def batch_clone(
        self,
        batch_config: BatchConfig,
        apk_path: Path | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> list[CloneResult]:
        """Clone multiple copies of an APK.

        Args:
            batch_config: Batch configuration with count and patterns.
            apk_path: Local APK path. If None, pulls from device.
            on_progress: Progress callback.

        Returns:
            List of CloneResult, one per clone.
        """
        progress = on_progress or (lambda *_: None)
        configs = batch_config.to_clone_configs()
        results: list[CloneResult] = []

        # Pull once if using device
        if apk_path is None:
            if not batch_config.serial:
                raise ValueError("Device serial required when no local APK provided")
            self.workspace.mkdir(parents=True, exist_ok=True)
            apk_path = self.adb.pull_apk(
                batch_config.serial, batch_config.package, self.workspace
            )

        for i, config in enumerate(configs, 1):
            progress(
                f"Cloning {i}/{len(configs)}: {config.new_package}",
                i,
                len(configs),
            )
            result = self.clone_from_apk(apk_path, config, on_progress=None)
            results.append(result)

            if not result.success:
                logger.warning("Clone %d failed: %s", i, result.error)

        return results
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_batch.py -v`
Expected: 2 passed

**Step 5: Commit**

```bash
git add src/omniclone/core/engine.py tests/test_batch.py
git commit -m "feat: add BatchConfig and batch_clone for mass cloning"
```

---

### Task 6: CLI `batch-clone` Command

**Files:**
- Modify: `src/omniclone/cli/main.py`
- Modify: `tests/test_cli.py`

**Step 1: Write the failing test**

Add to `tests/test_cli.py`:

```python
def test_batch_clone_parser() -> None:
    parser = build_parser()
    args = parser.parse_args([
        "batch-clone",
        "-s", "DEVICE123",
        "-p", "com.example.app",
        "--count", "5",
    ])
    assert args.command == "batch-clone"
    assert args.count == 5


def test_batch_clone_parser_custom_patterns() -> None:
    parser = build_parser()
    args = parser.parse_args([
        "batch-clone",
        "-s", "DEVICE123",
        "-p", "com.example.app",
        "--count", "3",
        "--suffix-pattern", "v{n}",
        "--label-pattern", "App v{n}",
        "--original-label", "MyApp",
    ])
    assert args.suffix_pattern == "v{n}"
    assert args.label_pattern == "App v{n}"
    assert args.original_label == "MyApp"
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_cli.py -v`
Expected: FAIL on new tests

**Step 3: Add `batch-clone` subcommand to `build_parser()` and handler to `main()`**

Add to `build_parser()`:

```python
    # ── batch-clone ───────────────────────────────────────────────────
    batch = sub.add_parser("batch-clone", help="Create multiple clones of an app")
    batch.add_argument("-s", "--serial", default=None, help="Device serial")
    batch.add_argument("-p", "--package", required=True, help="Original package name")
    batch.add_argument("--count", type=int, required=True, help="Number of clones to create")
    batch.add_argument("--suffix-pattern", default="clone{n}", help="Suffix pattern (use {n} for number)")
    batch.add_argument("--label-pattern", default="{name} Clone {n}", help="Label pattern ({n}=number, {name}=original)")
    batch.add_argument("--original-label", default="App", help="Original app display name")
    batch.add_argument("--apk", default=None, help="Path to local APK")
    batch.add_argument("--no-install", action="store_true", help="Don't install after cloning")
```

Add to `main()`:

```python
    elif args.command == "batch-clone":
        from pathlib import Path
        from omniclone.core.engine import CloneEngine, BatchConfig

        batch_config = BatchConfig(
            package=args.package,
            count=args.count,
            suffix_pattern=args.suffix_pattern,
            label_pattern=args.label_pattern,
            original_label=args.original_label,
            serial=None if args.no_install else args.serial,
        )

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()
        apk_path = Path(args.apk) if args.apk else None

        if apk_path is None and not args.serial:
            print("Error: --serial is required when not using --apk", file=sys.stderr)
            return 1

        results = engine.batch_clone(batch_config, apk_path=apk_path, on_progress=_progress)

        successes = sum(1 for r in results if r.success)
        failures = len(results) - successes
        print(f"\n  Done: {successes} cloned, {failures} failed")
        for r in results:
            status = "✓" if r.success else "✗"
            print(f"  {status} {r.new_package}")
            if not r.success:
                print(f"      Error: {r.error}")

        if failures > 0:
            return 1
```

**Step 4: Run all tests**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/ -v -m "not integration"`
Expected: All passed

**Step 5: Commit**

```bash
git add src/omniclone/cli/main.py tests/test_cli.py
git commit -m "feat: add 'batch-clone' CLI command for mass cloning"
```

---

### Task 7: Workspace Cleanup Command

**Files:**
- Modify: `src/omniclone/cli/main.py`
- Modify: `tests/test_cli.py`

**Step 1: Write the test**

Add to `tests/test_cli.py`:

```python
def test_clean_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(["clean"])
    assert args.command == "clean"
```

**Step 2: Add `clean` subcommand**

Add to `build_parser()`:

```python
    # ── clean ─────────────────────────────────────────────────────────
    sub.add_parser("clean", help="Remove temporary files from workspace")
```

Add to `main()`:

```python
    elif args.command == "clean":
        from omniclone.core.engine import CloneEngine
        engine = CloneEngine()
        engine.cleanup_workspace()
        print("  Workspace cleaned.")
```

**Step 3: Run tests, commit**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/ -v -m "not integration"`

```bash
git add src/omniclone/cli/main.py tests/test_cli.py
git commit -m "feat: add 'clean' command to remove temp workspace files"
```

---

## Fase 3: CLI Robusto

### Task 8: `check-deps` Command

**Files:**
- Modify: `src/omniclone/cli/main.py`
- Modify: `tests/test_cli.py`

**Step 1: Write the test**

Add to `tests/test_cli.py`:

```python
def test_check_deps_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(["check-deps"])
    assert args.command == "check-deps"
```

**Step 2: Add `check-deps` subcommand**

Add to `build_parser()`:

```python
    # ── check-deps ────────────────────────────────────────────────────
    sub.add_parser("check-deps", help="Verify all required external tools are installed")
```

Add to `main()` (this command doesn't need ADB, so place it before the ADB init):

```python
    if args.command == "check-deps":
        from omniclone.utils.deps import check_all_tools
        report = check_all_tools()
        all_ok = True
        for name, status in report.items():
            icon = "✓" if status.found else "✗"
            path_info = status.path or "NOT FOUND"
            print(f"  {icon} {name}: {path_info}")
            if not status.found:
                print(f"      → {status.hint}")
                all_ok = False
        return 0 if all_ok else 1
```

**Important:** Move the `check-deps` handler BEFORE the `try: adb = ADBWrapper()` block, since check-deps should work even when ADB is missing.

**Step 3: Run tests, commit**

```bash
git add src/omniclone/cli/main.py tests/test_cli.py
git commit -m "feat: add 'check-deps' command to verify external tools"
```

---

### Task 9: Add `rich` Progress Bars

**Files:**
- Modify: `pyproject.toml` (add `rich` dependency)
- Create: `src/omniclone/utils/progress.py`
- Modify: `src/omniclone/cli/main.py`

**Step 1: Add rich to dependencies**

In `pyproject.toml`, add to `dependencies`:

```toml
dependencies = [
    "customtkinter>=5.2.0",
    "Pillow>=10.0.0",
    "rich>=13.0.0",
]
```

**Step 2: Create progress helper**

```python
# src/omniclone/utils/progress.py
"""Rich-based progress display for CLI operations."""

from __future__ import annotations

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

console = Console()


def create_progress() -> Progress:
    """Create a configured Rich progress bar."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    )


def print_success(message: str) -> None:
    console.print(f"  [bold green]✓[/] {message}")


def print_error(message: str) -> None:
    console.print(f"  [bold red]✗[/] {message}")


def print_info(message: str) -> None:
    console.print(f"  [dim]→[/] {message}")
```

**Step 3: Update CLI to use rich progress**

Replace the `_progress` callback in the `clone` and `batch-clone` handlers with rich-based progress. Example for `clone`:

```python
    elif args.command == "clone":
        from pathlib import Path
        from omniclone.core.engine import CloneEngine, CloneConfig
        from omniclone.utils.progress import create_progress, print_success, print_error

        config = CloneConfig(
            package=args.package,
            new_suffix=args.suffix,
            new_label=args.label,
            serial=None if args.no_install else args.serial,
        )

        engine = CloneEngine()

        with create_progress() as progress:
            task = progress.add_task("Cloning...", total=6)

            def _on_progress(step_name: str, step: int, total: int) -> None:
                progress.update(task, completed=step, description=step_name)

            if args.apk:
                result = engine.clone_from_apk(Path(args.apk), config, on_progress=_on_progress)
            else:
                if not args.serial:
                    print_error("--serial is required when not using --apk")
                    return 1
                result = engine.clone(config, on_progress=_on_progress)

        if result.success:
            print_success(f"Cloned to {result.new_package}")
            if result.signed_apk:
                print_success(f"APK: {result.signed_apk}")
            if result.installed:
                print_success("Installed on device")
        else:
            print_error(f"Clone failed: {result.error}")
            return 1
```

**Step 4: Install deps and run tests**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv sync && uv run pytest tests/ -v -m "not integration"`

**Step 5: Commit**

```bash
git add pyproject.toml src/omniclone/utils/progress.py src/omniclone/cli/main.py
git commit -m "feat: add rich progress bars and colored CLI output"
```

---

### Task 10: Config File Support

**Files:**
- Create: `src/omniclone/utils/config.py`
- Create: `tests/test_config.py`

**Step 1: Write the failing test**

```python
# tests/test_config.py
"""Tests for config file loading."""

from __future__ import annotations

from pathlib import Path

from omniclone.utils.config import load_config, OmniCloneConfig, DEFAULT_CONFIG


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
    assert cfg == OmniCloneConfig()  # returns defaults
```

**Step 2: Write implementation**

```python
# src/omniclone/utils/config.py
"""Configuration file support (.omniclone.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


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
    Search order: explicit path → ./.omniclone.toml → ~/.omniclone.toml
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
```

**Step 3: Run tests, commit**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_config.py -v`

```bash
git add src/omniclone/utils/config.py tests/test_config.py
git commit -m "feat: add .omniclone.toml config file support"
```

---

### Task 11: File-Based Logging

**Files:**
- Modify: `src/omniclone/utils/logger.py`
- Create: `tests/test_logger.py`

**Step 1: Write the test**

```python
# tests/test_logger.py
"""Tests for logger setup."""

from __future__ import annotations

import logging
from pathlib import Path

from omniclone.utils.logger import setup_logger


def test_logger_creates_file_handler(tmp_path: Path) -> None:
    log_file = tmp_path / "omniclone.log"
    logger = setup_logger("test_file", log_file=log_file)
    logger.info("test message")

    assert log_file.exists()
    content = log_file.read_text()
    assert "test message" in content
```

**Step 2: Add file handler support to `setup_logger`**

Modify `src/omniclone/utils/logger.py` to accept an optional `log_file` parameter:

```python
def setup_logger(
    name: str = "omniclone",
    level: int = logging.INFO,
    log_file: Path | None = None,
) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(level)

    fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)-8s %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(fmt)
    logger.addHandler(console)

    # File handler (optional)
    if log_file:
        from logging.handlers import RotatingFileHandler
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file, maxBytes=5_000_000, backupCount=3
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)

    return logger
```

**Step 3: Run tests, commit**

```bash
git add src/omniclone/utils/logger.py tests/test_logger.py
git commit -m "feat: add file-based logging with rotation"
```

---

## Fase 4: GUI con CustomTkinter

### Task 12: GUI App Shell

**Files:**
- Create: `src/omniclone/gui/app.py`
- Modify: `pyproject.toml` (add gui entry point)

**Step 1: Create the main GUI application shell**

```python
# src/omniclone/gui/app.py
"""OmniClone GUI — CustomTkinter desktop application."""

from __future__ import annotations

import customtkinter as ctk

from omniclone import __version__


class OmniCloneApp(ctk.CTk):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()

        self.title(f"OmniClone v{__version__}")
        self.geometry("900x600")
        self.minsize(700, 500)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._create_layout()

    def _create_layout(self) -> None:
        """Create the three-panel layout."""
        # Left panel: Device & Apps
        self.left_frame = ctk.CTkFrame(self, width=280)
        self.left_frame.pack(side="left", fill="y", padx=(10, 5), pady=10)
        self.left_frame.pack_propagate(False)

        # Right panel: Clone controls & output
        self.right_frame = ctk.CTkFrame(self)
        self.right_frame.pack(side="right", fill="both", expand=True, padx=(5, 10), pady=10)

        self._build_device_panel()
        self._build_clone_panel()

    def _build_device_panel(self) -> None:
        """Left panel: device connection and app list."""
        ctk.CTkLabel(self.left_frame, text="Device", font=("", 16, "bold")).pack(
            pady=(10, 5), padx=10, anchor="w"
        )

        self.device_label = ctk.CTkLabel(self.left_frame, text="No device connected")
        self.device_label.pack(pady=5, padx=10, anchor="w")

        self.refresh_btn = ctk.CTkButton(
            self.left_frame, text="Refresh Devices", command=self._on_refresh_devices
        )
        self.refresh_btn.pack(pady=5, padx=10, fill="x")

        ctk.CTkLabel(self.left_frame, text="Installed Apps", font=("", 14, "bold")).pack(
            pady=(20, 5), padx=10, anchor="w"
        )

        self.app_list = ctk.CTkTextbox(self.left_frame, state="disabled")
        self.app_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_clone_panel(self) -> None:
        """Right panel: clone configuration and progress."""
        ctk.CTkLabel(self.right_frame, text="Clone Settings", font=("", 16, "bold")).pack(
            pady=(10, 5), padx=10, anchor="w"
        )

        settings = ctk.CTkFrame(self.right_frame)
        settings.pack(fill="x", padx=10, pady=5)

        # Package name
        ctk.CTkLabel(settings, text="Package:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.package_entry = ctk.CTkEntry(settings, placeholder_text="com.example.app", width=300)
        self.package_entry.grid(row=0, column=1, padx=5, pady=5)

        # Clone count
        ctk.CTkLabel(settings, text="Copies:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.count_entry = ctk.CTkEntry(settings, placeholder_text="1", width=100)
        self.count_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        # Label
        ctk.CTkLabel(settings, text="Label:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.label_entry = ctk.CTkEntry(settings, placeholder_text="MyApp Clone", width=300)
        self.label_entry.grid(row=2, column=1, padx=5, pady=5)

        # Clone button
        self.clone_btn = ctk.CTkButton(
            self.right_frame, text="Start Clone", command=self._on_start_clone,
            height=40, font=("", 14, "bold"),
        )
        self.clone_btn.pack(pady=15, padx=10, fill="x")

        # Progress bar
        self.progress_bar = ctk.CTkProgressBar(self.right_frame)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)

        # Log output
        ctk.CTkLabel(self.right_frame, text="Output", font=("", 14, "bold")).pack(
            pady=(15, 5), padx=10, anchor="w"
        )
        self.log_output = ctk.CTkTextbox(self.right_frame, state="disabled")
        self.log_output.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ── Event handlers (placeholders for Task 13) ─────────────────────

    def _on_refresh_devices(self) -> None:
        pass  # Task 13

    def _on_start_clone(self) -> None:
        pass  # Task 13

    def _log(self, message: str) -> None:
        """Append a message to the output log."""
        self.log_output.configure(state="normal")
        self.log_output.insert("end", message + "\n")
        self.log_output.see("end")
        self.log_output.configure(state="disabled")


def run_gui() -> None:
    """Launch the GUI application."""
    app = OmniCloneApp()
    app.mainloop()
```

**Step 2: Add GUI entry point to pyproject.toml**

```toml
[project.scripts]
omniclone = "omniclone.cli.main:main"
omniclone-gui = "omniclone.gui.app:run_gui"
```

**Step 3: Verify it launches**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run omniclone-gui`
Expected: Window opens with dark theme, three panels visible

**Step 4: Commit**

```bash
git add src/omniclone/gui/app.py pyproject.toml
git commit -m "feat: add GUI shell with dark mode layout (CustomTkinter)"
```

---

### Task 13: GUI Event Handlers with Threading

**Files:**
- Modify: `src/omniclone/gui/app.py`

**Step 1: Implement `_on_refresh_devices` and `_on_start_clone` with threading**

Replace the placeholder methods in `app.py`:

```python
    def _on_refresh_devices(self) -> None:
        """Fetch connected devices in a background thread."""
        import threading
        self.refresh_btn.configure(state="disabled", text="Scanning...")

        def _worker() -> None:
            try:
                from omniclone.core.adb import ADBWrapper
                adb = ADBWrapper()
                devices = adb.devices()
                self.after(0, lambda: self._update_device_list(devices))
            except Exception as exc:
                self.after(0, lambda: self._log(f"Error: {exc}"))
            finally:
                self.after(0, lambda: self.refresh_btn.configure(state="normal", text="Refresh Devices"))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_device_list(self, devices: list) -> None:
        if not devices:
            self.device_label.configure(text="No device connected")
            return
        dev = devices[0]
        self.device_label.configure(text=f"{dev.serial} ({dev.model or 'unknown'})")
        self._current_serial = dev.serial

        # Fetch apps for first device
        self._fetch_apps(dev.serial)

    def _fetch_apps(self, serial: str) -> None:
        import threading

        def _worker() -> None:
            try:
                from omniclone.core.adb import ADBWrapper
                adb = ADBWrapper()
                packages = adb.list_packages(serial)
                self.after(0, lambda: self._update_app_list(packages))
            except Exception as exc:
                self.after(0, lambda: self._log(f"Error fetching apps: {exc}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_app_list(self, packages: list[str]) -> None:
        self.app_list.configure(state="normal")
        self.app_list.delete("1.0", "end")
        for pkg in sorted(packages):
            self.app_list.insert("end", pkg + "\n")
        self.app_list.configure(state="disabled")

    def _on_start_clone(self) -> None:
        """Run clone operation in a background thread."""
        import threading

        package = self.package_entry.get().strip()
        if not package:
            self._log("Error: Enter a package name")
            return

        count_str = self.count_entry.get().strip() or "1"
        try:
            count = int(count_str)
        except ValueError:
            self._log("Error: Copies must be a number")
            return

        label = self.label_entry.get().strip() or None
        serial = getattr(self, "_current_serial", None)

        self.clone_btn.configure(state="disabled", text="Cloning...")
        self.progress_bar.set(0)

        def _worker() -> None:
            try:
                from omniclone.core.engine import CloneEngine, CloneConfig, BatchConfig

                engine = CloneEngine()

                def _on_progress(name: str, step: int, total: int) -> None:
                    pct = step / total if total else 0
                    self.after(0, lambda: self.progress_bar.set(pct))
                    self.after(0, lambda: self._log(f"[{step}/{total}] {name}"))

                if count == 1:
                    config = CloneConfig(
                        package=package,
                        new_suffix="clone1",
                        new_label=label,
                        serial=serial,
                    )
                    result = engine.clone(config, on_progress=_on_progress)
                    success = result.success
                    msg = f"Done: {result.new_package}" if success else f"Failed: {result.error}"
                else:
                    batch = BatchConfig(
                        package=package,
                        count=count,
                        original_label=label or "App",
                        serial=serial,
                    )
                    results = engine.batch_clone(batch, on_progress=_on_progress)
                    ok = sum(1 for r in results if r.success)
                    success = ok == len(results)
                    msg = f"Done: {ok}/{len(results)} clones"

                self.after(0, lambda: self._log(msg))
                self.after(0, lambda: self.progress_bar.set(1.0 if success else 0))

            except Exception as exc:
                self.after(0, lambda: self._log(f"Error: {exc}"))
            finally:
                self.after(0, lambda: self.clone_btn.configure(state="normal", text="Start Clone"))

        threading.Thread(target=_worker, daemon=True).start()
```

**Step 2: Test manually**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run omniclone-gui`
Verify: Refresh Devices works, Start Clone dispatches to background thread, progress bar updates

**Step 3: Commit**

```bash
git add src/omniclone/gui/app.py
git commit -m "feat: wire GUI event handlers with threading for non-blocking ops"
```

---

## Fase 5: Features Avanzados

### Task 14: Icon Modification with Pillow

**Files:**
- Create: `src/omniclone/core/icon.py`
- Create: `tests/test_icon.py`

**Step 1: Write the failing test**

```python
# tests/test_icon.py
"""Tests for icon modification."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from omniclone.core.icon import apply_color_filter


def test_apply_color_filter_creates_tinted_image(tmp_path: Path) -> None:
    # Create a 10x10 white PNG
    img = Image.new("RGBA", (10, 10), (255, 255, 255, 255))
    src = tmp_path / "icon.png"
    img.save(src)

    out = tmp_path / "icon_tinted.png"
    apply_color_filter(src, out, hue_shift=120)

    result = Image.open(out)
    assert result.size == (10, 10)
    # Pixel should no longer be pure white after hue shift
    pixel = result.getpixel((5, 5))
    assert pixel != (255, 255, 255, 255)
```

**Step 2: Write implementation**

```python
# src/omniclone/core/icon.py
"""Icon modification utilities using Pillow."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageEnhance
import colorsys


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
```

**Step 3: Run tests, commit**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/test_icon.py -v`

```bash
git add src/omniclone/core/icon.py tests/test_icon.py
git commit -m "feat: add icon color filter modification with Pillow"
```

---

### Task 15: Integrate Icon Modification into CloneEngine

**Files:**
- Modify: `src/omniclone/core/engine.py`
- Modify: `src/omniclone/core/engine.py` — `CloneConfig` dataclass

**Step 1: Add `icon_hue_shift` to CloneConfig**

```python
@dataclass
class CloneConfig:
    package: str
    new_suffix: str
    new_label: str | None = None
    serial: str | None = None
    icon_hue_shift: int = 0  # NEW: degrees to shift icon hue (0 = no change)
```

**Step 2: Add icon modification to `_modify_decompiled`**

At the end of `_modify_decompiled`, add:

```python
        # Modify icons if hue shift requested
        if config.icon_hue_shift != 0:
            self._modify_icons(decompiled_dir, config.icon_hue_shift)

    def _modify_icons(self, decompiled_dir: Path, hue_shift: int) -> None:
        """Apply hue shift to all launcher icons in the decompiled APK."""
        from omniclone.core.icon import apply_color_filter

        icon_dirs = list(decompiled_dir.glob("res/mipmap-*"))
        icon_dirs += list(decompiled_dir.glob("res/drawable-*"))

        for icon_dir in icon_dirs:
            for png in icon_dir.glob("ic_launcher*.png"):
                apply_color_filter(png, png, hue_shift=hue_shift)
                logger.debug("Tinted icon: %s", png)
```

**Step 3: Run all tests, commit**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/ -v -m "not integration"`

```bash
git add src/omniclone/core/engine.py
git commit -m "feat: integrate icon hue shifting into clone pipeline"
```

---

### Task 16: APK Validation (Anti-Crash)

**Files:**
- Create: `src/omniclone/core/validator.py`
- Create: `tests/test_validator.py`

**Step 1: Write the test**

```python
# tests/test_validator.py
"""Tests for APK validation."""

from __future__ import annotations

from pathlib import Path

from omniclone.core.validator import validate_apk


def test_validate_apk_rejects_empty_file(tmp_path: Path) -> None:
    fake_apk = tmp_path / "fake.apk"
    fake_apk.write_bytes(b"")
    result = validate_apk(fake_apk)
    assert result.valid is False
    assert "empty" in result.reason.lower() or "zip" in result.reason.lower()


def test_validate_apk_rejects_nonexistent(tmp_path: Path) -> None:
    result = validate_apk(tmp_path / "nonexistent.apk")
    assert result.valid is False


def test_validate_apk_accepts_valid_zip(tmp_path: Path) -> None:
    import zipfile
    apk = tmp_path / "valid.apk"
    with zipfile.ZipFile(apk, "w") as zf:
        zf.writestr("AndroidManifest.xml", "<manifest/>")
        zf.writestr("classes.dex", b"dex\n035\x00")
    result = validate_apk(apk)
    assert result.valid is True
```

**Step 2: Write implementation**

```python
# src/omniclone/core/validator.py
"""Basic APK validation to catch obvious build failures before install."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ValidationResult:
    valid: bool
    reason: str = ""


def validate_apk(apk_path: Path) -> ValidationResult:
    """Validate that an APK file is structurally sound.

    Checks:
    - File exists and is non-empty
    - File is a valid ZIP archive
    - Contains AndroidManifest.xml
    """
    if not apk_path.exists():
        return ValidationResult(False, f"File not found: {apk_path}")

    if apk_path.stat().st_size == 0:
        return ValidationResult(False, "APK file is empty")

    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = zf.namelist()
            if "AndroidManifest.xml" not in names:
                return ValidationResult(False, "Missing AndroidManifest.xml in APK")
    except zipfile.BadZipFile:
        return ValidationResult(False, "Not a valid ZIP/APK file")

    return ValidationResult(True)
```

**Step 3: Integrate into CloneEngine**

In `engine.py`, after signing and before install, add:

```python
            # Step 5.5: Validate APK
            from omniclone.core.validator import validate_apk
            validation = validate_apk(signed_apk)
            if not validation.valid:
                raise RuntimeError(f"APK validation failed: {validation.reason}")
```

**Step 4: Run tests, commit**

```bash
git add src/omniclone/core/validator.py tests/test_validator.py src/omniclone/core/engine.py
git commit -m "feat: add APK validation before install (anti-crash)"
```

---

### Task 17: Packaging with PyInstaller

**Files:**
- Create: `omniclone.spec` (PyInstaller spec)
- Create: `scripts/build.py`
- Modify: `pyproject.toml` (add build dependency)

**Step 1: Add PyInstaller to dev deps**

In `pyproject.toml`:

```toml
[project.optional-dependencies]
dev = [
    "ruff>=0.8.0",
    "pre-commit>=4.0.0",
    "pytest>=8.0.0",
    "pytest-cov>=5.0.0",
    "pyinstaller>=6.0.0",
]
```

**Step 2: Create build script**

```python
# scripts/build.py
"""Build OmniClone into a standalone executable."""

from __future__ import annotations

import platform
import subprocess
import sys


def build() -> None:
    system = platform.system().lower()
    name = "OmniClone"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", name,
        "--onefile",
        "--windowed",
        "--add-data", "README.md:.",
        "src/omniclone/gui/app.py",
    ]

    if system == "linux":
        # For AppImage compatibility
        cmd.append("--strip")

    print(f"Building for {system}...")
    subprocess.run(cmd, check=True)
    print(f"Build complete! Check dist/{name}")


if __name__ == "__main__":
    build()
```

**Step 3: Test the build**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && uv run python scripts/build.py`
Expected: Executable created in `dist/`

**Step 4: Commit**

```bash
git add scripts/build.py pyproject.toml
git commit -m "feat: add PyInstaller build script for standalone packaging"
```

---

### Task 18: Final — Run All Tests and Tag Release

**Step 1: Run the full test suite**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone && uv run pytest tests/ -v --cov=omniclone -m "not integration"
```

Expected: All tests pass with coverage report

**Step 2: Run lint**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone && uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/
```

Expected: No issues

**Step 3: Tag v0.1.0**

```bash
git tag -a v0.1.0 -m "v0.1.0: First release — CLI + GUI + batch cloning"
```

**Step 4: Commit any final cleanups**

```bash
git add -A && git status
# If changes exist:
git commit -m "chore: final cleanup for v0.1.0 release"
```

---

## Summary

| Task | Phase | Component | Estimated Effort |
|------|-------|-----------|-----------------|
| 1 | Fase 1 | Dependency Checker | 15 min |
| 2 | Fase 1 | CloneEngine Core | 30 min |
| 3 | Fase 1 | CLI `clone` Command | 20 min |
| 4 | Fase 1 | Integration Test E2E | 20 min |
| 5 | Fase 2 | Batch Clone Engine | 20 min |
| 6 | Fase 2 | CLI `batch-clone` | 20 min |
| 7 | Fase 2 | Workspace Cleanup | 10 min |
| 8 | Fase 3 | `check-deps` Command | 10 min |
| 9 | Fase 3 | Rich Progress Bars | 20 min |
| 10 | Fase 3 | Config File (.toml) | 20 min |
| 11 | Fase 3 | File-Based Logging | 15 min |
| 12 | Fase 4 | GUI App Shell | 30 min |
| 13 | Fase 4 | GUI Event Handlers | 30 min |
| 14 | Fase 5 | Icon Modification | 20 min |
| 15 | Fase 5 | Icon in Pipeline | 10 min |
| 16 | Fase 5 | APK Validation | 15 min |
| 17 | Fase 5 | PyInstaller Build | 15 min |
| 18 | Fase 5 | Final Tests & Release | 15 min |

**Total estimated: ~5-6 hours of implementation time**
