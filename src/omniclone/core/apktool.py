"""Wrapper around Apktool for decompiling and recompiling APKs."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

# Project root bin/ directory for bundled tools
_BIN_DIR = Path(__file__).resolve().parent.parent.parent.parent / "bin"


class ApktoolWrapper:
    """High-level interface for Apktool operations."""

    def __init__(self, apktool_path: str | Path | None = None) -> None:
        resolved = str(apktool_path) if apktool_path else self._find_apktool()
        self._is_jar = resolved.endswith(".jar")
        self.apktool_path = resolved

    @staticmethod
    def _find_apktool() -> str:
        """Locate apktool in PATH or bundled bin/ folder.

        Prefers the bundled jar in bin/ (typically newer) over the system apktool.
        """
        # Check bundled bin/ directory first (jar is usually newer)
        if _BIN_DIR.exists():
            for jar in sorted(_BIN_DIR.glob("apktool*.jar"), reverse=True):
                return str(jar)

        # Fall back to system PATH
        found = shutil.which("apktool")
        if found:
            return found

        raise FileNotFoundError(
            "Apktool not found. Download from https://apktool.org and place in bin/"
        )

    def _build_cmd(self, args: list[str]) -> list[str]:
        """Build the command list, prepending java -jar if needed."""
        if self._is_jar:
            return ["java", "-jar", self.apktool_path, *args]
        return [self.apktool_path, *args]

    def decompile(
        self,
        apk_path: Path,
        output_dir: Path | None = None,
        no_res: bool = False,
    ) -> Path:
        """Decompile an APK into its resource and smali files.

        Args:
            apk_path: Path to the .apk file.
            output_dir: Where to place decompiled output. Defaults to ``<apk_stem>_decompiled``.
            no_res: If True, don't decode resources (keeps them binary). Useful for
                complex apps with obfuscated resources that fail aapt2 compilation.

        Returns:
            Path to the decompiled directory.
        """
        if output_dir is None:
            output_dir = apk_path.parent / f"{apk_path.stem}_decompiled"

        args = ["d", str(apk_path), "-o", str(output_dir), "-f"]
        if no_res:
            args.append("-r")
        cmd = self._build_cmd(args)
        self._run(cmd)
        return output_dir

    def recompile(self, source_dir: Path, output_apk: Path | None = None) -> Path:
        """Recompile a decompiled APK directory back into an APK.

        Args:
            source_dir: Path to the decompiled directory.
            output_apk: Output APK path. Defaults to ``<dir>/dist/<name>.apk``.

        Returns:
            Path to the recompiled APK.
        """
        args = ["b", str(source_dir)]
        if output_apk:
            args.extend(["-o", str(output_apk)])

        cmd = self._build_cmd(args)
        self._run(cmd)

        if output_apk and output_apk.exists():
            return output_apk
        # Default apktool output location
        default = source_dir / "dist" / f"{source_dir.name}.apk"
        if default.exists():
            return default
        # Apktool may use the original package name from apktool.yml
        dist_dir = source_dir / "dist"
        if dist_dir.exists():
            candidates = list(dist_dir.glob("*.apk"))
            if candidates:
                return candidates[0]
        raise FileNotFoundError("Recompiled APK not found after build.")

    @staticmethod
    def _run(cmd: list[str]) -> str:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            # Combine stdout and stderr for the error message since apktool
            # writes useful error info to both streams
            error_msg = (result.stderr.strip() + "\n" + result.stdout.strip()).strip()
            raise RuntimeError(f"Apktool error: {error_msg}")
        return result.stdout
