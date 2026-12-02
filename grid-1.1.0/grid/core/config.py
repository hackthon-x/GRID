"""
Configuration management for GRID.

Handles persistent application configuration stored as JSON in the user's
config directory. Provides typed access with sensible defaults and supports
runtime updates with persistence.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, Optional


def _default_config_dir() -> Path:
    """Return the platform-appropriate config directory for GRID."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "grid"
    home = Path.home()
    return home / ".config" / "grid"


def _default_data_dir() -> Path:
    """Return the platform-appropriate data directory for GRID."""
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "grid"
    return Path.home() / ".local" / "share" / "grid"


@dataclass
class AppConfig:
    """Strongly-typed application configuration."""

    # --- Discovery ---
    scan_timeout: float = 2.0
    scan_interval_seconds: int = 300  # 5 minutes
    scan_auto_start: bool = False
    scan_arpcount: int = 0  # 0 = unlimited retries
    scan_use_arp_ping: bool = True
    scan_resolve_hostnames: bool = True

    # --- Dual MAC address detection (GRID 1.1.0) ---
    #: Read permanent MACs of THIS machine via authorized local access
    #: (Linux ethtool / Windows CIM / macOS networksetup).
    local_mac_detection: bool = True
    #: Corroborate scan results with locally readable DHCP lease tables
    #: (hostnames; current MACs only for MAC-less ICMP hosts).
    dhcp_lease_corroboration: bool = True
    #: Authorized router/AP management API (disabled by default). The URL
    #: must return a JSON client list; a permanent MAC is stored only when
    #: the API explicitly exposes one. The token is read from the
    #: GRID_ROUTER_API_TOKEN environment variable and never stored on disk.
    router_api_enabled: bool = False
    router_api_url: str = ""
    #: Only when True may an API-exposed permanent MAC be stored as verified.
    router_api_trust_permanent: bool = False

    # --- Monitoring ---
    monitor_enabled: bool = True
    monitor_interval_seconds: int = 60
    monitor_alert_new_devices: bool = True
    monitor_alert_ip_changes: bool = True
    monitor_alert_offline: bool = True

    # --- Database ---
    db_path: str = ""  # filled at runtime if empty

    # --- GUI ---
    gui_theme: str = "dark_cyber"
    gui_window_width: int = 1440
    gui_window_height: int = 900
    gui_topology_animation: bool = True
    gui_show_offline_devices: bool = True
    gui_refresh_interval_ms: int = 2000

    # --- Export ---
    export_directory: str = ""  # filled at runtime if empty

    # --- Logging ---
    log_level: str = "INFO"
    log_to_file: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        """Build a config from a dict, ignoring unknown keys."""
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        clean = {k: v for k, v in data.items() if k in known}
        return cls(**clean)


class Config:
    """
    Persistent configuration manager.

    Loads from disk on construction, saves on demand, and provides both
    attribute-style access (config.app.scan_timeout) and dict-style access.
    """

    CONFIG_FILENAME = "config.json"
    DB_FILENAME = "grid.db"

    def __init__(self, config_dir: Optional[Path] = None, data_dir: Optional[Path] = None):
        self.config_dir = Path(config_dir) if config_dir else _default_config_dir()
        self.data_dir = Path(data_dir) if data_dir else _default_data_dir()
        self.config_path = self.config_dir / self.CONFIG_FILENAME

        # Resolve runtime defaults
        self.app = AppConfig()
        if not self.app.db_path:
            self.app.db_path = str(self.data_dir / self.DB_FILENAME)
        if not self.app.export_directory:
            self.app.export_directory = str(self.data_dir / "exports")

        # Load overrides from disk
        self._load()

    # ------------------------------------------------------------------ paths
    def ensure_directories(self) -> None:
        """Create config and data directories if they do not exist."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        Path(self.app.export_directory).mkdir(parents=True, exist_ok=True)
        Path(self.app.db_path).parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ load/save
    def _load(self) -> None:
        if not self.config_path.exists():
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            self.app = AppConfig.from_dict(data)
        except (json.JSONDecodeError, OSError, TypeError):
            # Keep defaults if config is corrupt
            pass

    def save(self) -> bool:
        """Persist current configuration. Returns True on success."""
        try:
            self.config_dir.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self.app.to_dict(), fh, indent=2, sort_keys=True)
            return True
        except OSError:
            return False

    # ------------------------------------------------------------------ accessors
    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self.app, key, default)

    def set(self, key: str, value: Any) -> None:
        if not hasattr(self.app, key):
            raise KeyError(f"Unknown config key: {key}")
        setattr(self.app, key, value)

    def reset(self) -> None:
        """Reset to defaults but keep runtime paths."""
        db_path = self.app.db_path
        export_dir = self.app.export_directory
        self.app = AppConfig()
        self.app.db_path = db_path
        self.app.export_directory = export_dir
