"""
Logging configuration for GRID.

Provides a centralized logging setup that writes to both the console and a
rotating log file inside the user's data directory.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_CONFIGURED = False
_LOG_DIR: Optional[Path] = None


class _ColorFormatter(logging.Formatter):
    """Adds ANSI color to console log records."""

    COLORS = {
        logging.DEBUG: "\033[37m",     # gray
        logging.INFO: "\033[97m",      # bright white
        logging.WARNING: "\033[93m",   # yellow
        logging.ERROR: "\033[91m",     # red
        logging.CRITICAL: "\033[95m",  # magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelno, self.RESET)
        record.levelname = f"{color}{record.levelname:<8}{self.RESET}"
        return super().format(record)


def configure_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    data_dir: Optional[Path] = None,
) -> None:
    """
    Configure the root GRID logger.

    Safe to call multiple times: subsequent calls will not duplicate handlers.
    """
    global _CONFIGURED, _LOG_DIR

    root = logging.getLogger("grid")
    if _CONFIGURED:
        root.setLevel(getattr(logging, level.upper(), logging.INFO))
        return

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(numeric_level)
    root.propagate = False

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # Console handler with color
    console = logging.StreamHandler()
    console.setLevel(numeric_level)
    console.setFormatter(_ColorFormatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    root.addHandler(console)

    # Rotating file handler
    if log_to_file:
        if data_dir is None:
            data_dir = Path.home() / ".local" / "share" / "grid"
        _LOG_DIR = data_dir / "logs"
        try:
            _LOG_DIR.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                _LOG_DIR / "grid.log",
                maxBytes=2_000_000,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(numeric_level)
            file_handler.setFormatter(formatter)
            root.addHandler(file_handler)
        except OSError:
            # File logging is best-effort
            pass

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a child logger of the 'grid' namespace."""
    if not name.startswith("grid."):
        name = f"grid.{name}"
    return logging.getLogger(name)
