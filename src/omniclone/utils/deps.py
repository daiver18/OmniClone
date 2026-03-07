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
