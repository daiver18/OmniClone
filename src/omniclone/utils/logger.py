"""Centralized logging configuration for OmniClone."""

from __future__ import annotations

import logging
import sys


def setup_logger(name: str = "omniclone", level: int = logging.INFO) -> logging.Logger:
    """Create and configure a logger for the application.

    Args:
        name: Logger name (usually module path).
        level: Logging level.

    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger  # already configured

    logger.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)

    fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)-8s %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )
    handler.setFormatter(fmt)
    logger.addHandler(handler)

    return logger
