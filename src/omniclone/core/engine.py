"""CloneEngine — orchestrates the full APK cloning pipeline."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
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
    serial: str | None = None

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
        """Run the full clone pipeline for a single clone."""
        progress = on_progress or (lambda *_: None)
        step = 0

        try:
            step += 1
            progress("Extracting APK from device", step, self.TOTAL_STEPS)
            apk_path = self._pull(config)

            step += 1
            progress("Decompiling APK", step, self.TOTAL_STEPS)
            decompiled_dir = self.apktool.decompile(apk_path)

            step += 1
            progress("Modifying package name and labels", step, self.TOTAL_STEPS)
            self._modify_decompiled(decompiled_dir, config)

            step += 1
            progress("Recompiling APK", step, self.TOTAL_STEPS)
            unsigned_apk = self.apktool.recompile(decompiled_dir)

            step += 1
            progress("Signing APK", step, self.TOTAL_STEPS)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                unsigned_apk,
                self.output_dir / f"{config.new_package}.apk",
            )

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
        """Clone from a local APK file instead of pulling from device."""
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

        editor.set_package_name(config.new_package)

        if config.new_label:
            editor.set_app_label(config.new_label)

        editor.save()

        if config.new_label:
            strings_path = decompiled_dir / "res" / "values" / "strings.xml"
            update_strings_xml(strings_path, config.new_label)

    def cleanup_workspace(self) -> None:
        """Remove all temporary files from workspace/."""
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
            self.workspace.mkdir()
            logger.info("Workspace cleaned: %s", self.workspace)
