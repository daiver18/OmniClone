"""CloneEngine — orchestrates the full APK cloning pipeline."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from omniclone.core.adb import ADBWrapper
from omniclone.core.apktool import ApktoolWrapper
from omniclone.core.binary_patch import patch_apk_binary
from omniclone.core.dex_injector import inject_hook_dex
from omniclone.core.hook_builder import get_hook_dex
from omniclone.core.manifest import ManifestEditor, update_strings_xml
from omniclone.core.signature import extract_signature_hex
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
    icon_hue_shift: int = 0

    @property
    def new_package(self) -> str:
        return f"{self.package}.{self.new_suffix}"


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
        no_res: bool = False,
    ) -> CloneResult:
        """Clone from a local APK file instead of pulling from device.

        Args:
            apk_path: Local APK file.
            config: Clone configuration.
            on_progress: Optional progress callback.
            no_res: If True, skip resource decoding (for complex/obfuscated apps).
                When True, only the manifest is modified (no label/strings changes).
        """
        progress = on_progress or (lambda *_: None)
        step = 0

        try:
            step += 1
            mode = " (no-res mode)" if no_res else ""
            progress(f"Decompiling APK{mode}", step, 5)
            decompiled_dir = self.apktool.decompile(apk_path, no_res=no_res)

            step += 1
            progress("Modifying package name and labels", step, 5)
            self._modify_decompiled(decompiled_dir, config, no_res=no_res)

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

    def clone_binary(
        self,
        apk_path: Path,
        config: CloneConfig,
        on_progress: ProgressCallback | None = None,
        clone_id: int = 1,
    ) -> CloneResult:
        """Clone using binary manifest patching (for complex/obfuscated apps).

        This bypasses apktool entirely by patching the binary AndroidManifest.xml
        in-place.  It works with apps that have obfuscated resources (Instagram,
        Facebook, etc.) where the standard decompile/recompile cycle fails.

        Limitations:
            - Cannot change the app label (resource strings are untouched).
            - Cannot modify icons.
            - Package name format is constrained to same-length replacement.
        """
        progress = on_progress or (lambda *_: None)
        step = 0

        try:
            step += 1
            progress("Patching binary manifest", step, 3)
            self.workspace.mkdir(parents=True, exist_ok=True)
            unsigned_apk = self.workspace / f"{config.package}_clone{clone_id}_unsigned.apk"

            patched_apk, new_package = patch_apk_binary(
                input_apk=apk_path,
                output_apk=unsigned_apk,
                original_package=config.package,
                clone_id=clone_id,
            )

            step += 1
            progress("Signing APK", step, 3)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                patched_apk,
                self.output_dir / f"{new_package}.apk",
            )

            step += 1
            installed = False
            if config.serial:
                progress("Installing on device", step, 3)
                self.adb.install_apk(config.serial, signed_apk)
                installed = True
            else:
                progress("Skipping install (no device serial)", step, 3)

            return CloneResult(
                success=True,
                original_package=config.package,
                new_package=new_package,
                signed_apk=signed_apk,
                installed=installed,
            )

        except Exception as exc:
            logger.error("Binary clone failed at step %d: %s", step, exc)
            return CloneResult(
                success=False,
                original_package=config.package,
                new_package=f"{config.package}.clone{clone_id}",
                error=str(exc),
            )

    def clone_whatsapp(
        self,
        apk_path: Path,
        config: CloneConfig,
        on_progress: ProgressCallback | None = None,
        clone_id: int = 1,
    ) -> CloneResult:
        """Clone WhatsApp with signature bypass for functional multi-instance.

        Pipeline:
            1. Extract original signature from APK
            2. Patch binary manifest (same-length package rename)
            3. Inject hook DEX + signature asset into patched APK
            4. Sign with debug key
            5. Install on device

        Args:
            apk_path: Path to the original WhatsApp APK.
            config: Clone configuration.
            on_progress: Optional progress callback.
            clone_id: Numeric identifier for this clone (1-99).
        """
        progress = on_progress or (lambda *_: None)
        total = 5
        step = 0

        try:
            # Phase 1: Extract original signature
            step += 1
            progress("Extracting original signature", step, total)
            sig_hex = extract_signature_hex(apk_path)

            # Phase 2: Binary manifest patch
            step += 1
            progress("Patching binary manifest", step, total)
            self.workspace.mkdir(parents=True, exist_ok=True)
            patched_apk = self.workspace / f"{config.package}_clone{clone_id}_patched.apk"

            patched_apk, new_package = patch_apk_binary(
                input_apk=apk_path,
                output_apk=patched_apk,
                original_package=config.package,
                clone_id=clone_id,
            )

            # Phase 3: Inject hook DEX + signature asset
            step += 1
            progress("Injecting signature bypass hook", step, total)
            hook_dex = get_hook_dex()
            injected_apk = self.workspace / f"{config.package}_clone{clone_id}_injected.apk"
            inject_hook_dex(
                patched_apk,
                hook_dex,
                injected_apk,
                signature_hex=sig_hex,
            )

            # Phase 4: Sign
            step += 1
            progress("Signing APK", step, total)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                injected_apk,
                self.output_dir / f"{new_package}.apk",
            )

            # Phase 5: Install
            step += 1
            installed = False
            if config.serial:
                progress("Installing on device", step, total)
                self.adb.install_apk(config.serial, signed_apk)
                installed = True
            else:
                progress("Skipping install (no device serial)", step, total)

            return CloneResult(
                success=True,
                original_package=config.package,
                new_package=new_package,
                signed_apk=signed_apk,
                installed=installed,
            )

        except Exception as exc:
            logger.error("WhatsApp clone failed at step %d: %s", step, exc)
            return CloneResult(
                success=False,
                original_package=config.package,
                new_package=f"{config.package}.clone{clone_id}",
                error=str(exc),
            )

    def batch_clone(
        self,
        batch_config: BatchConfig,
        apk_path: Path | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> list[CloneResult]:
        """Clone multiple copies of an APK."""
        progress = on_progress or (lambda *_: None)
        configs = batch_config.to_clone_configs()
        results: list[CloneResult] = []

        # Pull once if using device
        if apk_path is None:
            if not batch_config.serial:
                raise ValueError("Device serial required when no local APK provided")
            self.workspace.mkdir(parents=True, exist_ok=True)
            apk_path = self.adb.pull_apk(batch_config.serial, batch_config.package, self.workspace)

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

    def _pull(self, config: CloneConfig) -> Path:
        """Extract APK from connected device."""
        if not config.serial:
            raise ValueError("Device serial is required for pulling APKs")
        self.workspace.mkdir(parents=True, exist_ok=True)
        return self.adb.pull_apk(config.serial, config.package, self.workspace)

    def _modify_decompiled(
        self, decompiled_dir: Path, config: CloneConfig, no_res: bool = False
    ) -> None:
        """Modify the decompiled APK: package name, authorities, app label.

        When *no_res* is True, resources were not decoded so only the manifest
        is modified (strings.xml and icons are left untouched).
        """
        manifest_path = decompiled_dir / "AndroidManifest.xml"
        editor = ManifestEditor(manifest_path)

        editor.set_package_name(config.new_package)

        if config.new_label and not no_res:
            editor.set_app_label(config.new_label)

        editor.save()

        if config.new_label and not no_res:
            strings_path = decompiled_dir / "res" / "values" / "strings.xml"
            update_strings_xml(strings_path, config.new_label)

        # Modify icons if hue shift requested (only when resources are decoded)
        if config.icon_hue_shift != 0 and not no_res:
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

    def cleanup_workspace(self) -> None:
        """Remove all temporary files from workspace/."""
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
            self.workspace.mkdir()
            logger.info("Workspace cleaned: %s", self.workspace)
