"""Tests for dependency checker."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from omniclone.utils.deps import MissingToolError, check_all_tools, check_tool


def test_check_tool_found() -> None:
    with patch("shutil.which", return_value="/usr/bin/adb"):
        result = check_tool("adb")
        assert result == "/usr/bin/adb"


def test_check_tool_not_found() -> None:
    with patch("shutil.which", return_value=None):
        with pytest.raises(MissingToolError) as exc_info:
            check_tool("adb")
        assert "adb" in str(exc_info.value)


def test_check_all_tools_reports_missing() -> None:
    def fake_which(name: str) -> str | None:
        return "/usr/bin/adb" if name == "adb" else None

    with patch("shutil.which", side_effect=fake_which):
        report = check_all_tools()
        assert report["adb"].found is True
        assert report["apktool"].found is False
