"""Build OmniClone into a standalone executable."""

from __future__ import annotations

import platform
import subprocess
import sys


def build() -> None:
    system = platform.system().lower()
    name = "OmniClone"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        name,
        "--onefile",
        "--windowed",
        "--add-data",
        "README.md:.",
        "src/omniclone/gui/app.py",
    ]

    if system == "linux":
        cmd.append("--strip")

    print(f"Building for {system}...")
    subprocess.run(cmd, check=True)
    print(f"Build complete! Check dist/{name}")


if __name__ == "__main__":
    build()
