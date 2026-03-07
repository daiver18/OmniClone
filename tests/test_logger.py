"""Tests for logger setup."""

from __future__ import annotations

import logging
from pathlib import Path

from omniclone.utils.logger import setup_logger


def test_logger_creates_file_handler(tmp_path: Path) -> None:
    log_file = tmp_path / "omniclone.log"
    # Use unique name to avoid handler reuse
    logger = setup_logger("test_file_logger", log_file=log_file)
    logger.info("test message")

    assert log_file.exists()
    content = log_file.read_text()
    assert "test message" in content


def test_logger_console_only() -> None:
    logger = setup_logger("test_console_only")
    assert len(logger.handlers) >= 1
    assert any(isinstance(h, logging.StreamHandler) for h in logger.handlers)
