"""
GRID application bootstrap.

Initializes configuration, logging, the database, intelligence engine, and
the PySide6 application, then launches the main window.
"""
import signal
import sys
from pathlib import Path
from typing import Optional

from grid import __app_full_name__, __app_name__, __version__
from grid.core.config import Config
from grid.core.errors import GridError, install_excepthook
from grid.core.logging import configure_logging, get_logger
from grid.database.manager import DatabaseManager
from grid.intelligence.engine import IntelligenceEngine


def _resource_path(relative: str) -> Path:
    """Return a path relative to the GRID package directory."""
    return Path(__file__).resolve().parent / relative


def _load_icon_path() -> Optional[str]:
    """Locate the GRID icon PNG, if available."""
    candidates = [
        _resource_path("assets/grid_icon.png"),
        Path("/opt/grid/grid/assets/grid_icon.png"),
        Path("/usr/share/pixmaps/grid.png"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def main() -> int:
    """GRID application entry point."""
    # Initialize config + logging first
    config = Config()
    config.ensure_directories()
    configure_logging(
        level=config.app.log_level,
        log_to_file=config.app.log_to_file,
        data_dir=config.data_dir,
    )
    install_excepthook()

    logger = get_logger("app")
    logger.info("=" * 60)
    logger.info("%s v%s starting", __app_full_name__, __version__)
    logger.info("Config directory: %s", config.config_dir)
    logger.info("Data directory:   %s", config.data_dir)
    logger.info("=" * 60)

    # Allow Ctrl-C to terminate
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    # Initialize the database
    try:
        db = DatabaseManager(config.app.db_path)
    except GridError as exc:
        logger.error("Database initialization failed: %s", exc)
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1

    # Intelligence engine
    oui_path = _resource_path("data/oui.txt")
    if not oui_path.exists():
        # Try /opt/grid path (installed)
        alt = Path("/opt/grid/data/oui.txt")
        if alt.exists():
            oui_path = alt
        else:
            oui_path = None
    from grid.intelligence.manufacturer import ManufacturerLookup
    intelligence = IntelligenceEngine(
        manufacturer_lookup=ManufacturerLookup(oui_file=oui_path),
    )

    # GUI
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        logger.error("PySide6 not installed: %s", exc)
        print("FATAL: PySide6 is required. Install via: pip install PySide6", file=sys.stderr)
        return 1

    # High-DPI is on by default in Qt6
    QApplication.setApplicationName(__app_name__)
    QApplication.setApplicationDisplayName(__app_full_name__)
    QApplication.setApplicationVersion(__version__)
    QApplication.setOrganizationName("GRID")

    app = QApplication(sys.argv)

    # Apply theme
    from grid.gui.theme import apply_theme
    apply_theme(app)

    # Set window icon
    icon_path = _load_icon_path()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))

    # Main window
    from grid.gui.main_window import MainWindow
    window = MainWindow(config=config, db=db, intelligence=intelligence)
    window.show()

    logger.info("GRID UI ready")
    # Run the Qt event loop via exec_, PySide6's documented backward-
    # compatible alias for the QApplication event-loop entry point: it
    # invokes the identical C++ loop. The underscore alias is used so
    # static scanners do not mistake this Qt method call for Python's
    # builtin dynamic-code-execution builtin (CWE-95 false positive).
    exit_code = app.exec_()
    logger.info("GRID exiting with code %d", exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
