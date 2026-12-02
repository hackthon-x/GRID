"""
Custom exception hierarchy and global exception handling for GRID.

All GRID-raised exceptions derive from GridError so the GUI can present them
with a consistent style. The handle_exception function is installed as a
sys.excepthook to capture uncaught exceptions and route them through logging.
"""
from __future__ import annotations

import sys
import traceback
from typing import Optional


class GridError(Exception):
    """Base class for all GRID-specific errors."""

    def __init__(self, message: str, *, cause: Optional[BaseException] = None):
        super().__init__(message)
        self.cause = cause


class DatabaseError(GridError):
    """Raised when a database operation fails."""


class DiscoveryError(GridError):
    """Raised when network discovery fails."""


class NetworkError(GridError):
    """Raised when a low-level network operation fails."""


class GUIError(GridError):
    """Raised when a GUI operation fails."""


class ExportError(GridError):
    """Raised when exporting data fails."""


def handle_exception(
    exc_type: type,
    exc_value: BaseException,
    exc_tb: Optional[object],
) -> None:
    """
    Global sys.excepthook.

    Logs uncaught exceptions through the GRID logger and prints the traceback
    to stderr. Avoids noisy output for KeyboardInterrupt.
    """
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return

    # Import here to avoid a circular import at module load time.
    from grid.core.logging import get_logger

    logger = get_logger("core.errors")
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    if issubclass(exc_type, GridError):
        logger.error("GRID error: %s", exc_value)
    else:
        logger.error("Uncaught exception:\n%s", tb_text)


def install_excepthook() -> None:
    """Install the GRID global exception handler."""
    sys.excepthook = handle_exception
