# GRID Network Intelligence Platform

> **SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.**

GRID is a complete, standalone Kali Linux desktop application for authorized
local network discovery, device intelligence, and continuous monitoring.
Built with Python 3 and PySide6, it provides a sophisticated dark
cyberpunk-themed SOC-style dashboard with neon-green accents and interactive
network topology visualization.

![GRID](grid/assets/grid_icon.png)

---

## Features

### Network Discovery
- ARP-based local network discovery powered by Scapy
- Automatic detection of network interfaces (wired, wireless, virtual)
- ICMP fallback sweep when running without root privileges
- Configurable scan timeout and intervals

### Device Intelligence
- Hostname resolution via reverse DNS
- MAC OUI manufacturer identification (built-in + IEEE oui.txt support)
- Automatic device type classification (Phone, Laptop, Router, IoT, Printer, etc.)
- Passive OS estimation from hostname and vendor heuristics

### Dual MAC Address Detection (GRID 1.1.0)
- **Current MAC** (network-visible) and **Original/Permanent MAC**
  (factory-assigned) tracked as two separate values per device
- Permanent MACs read only through authorized access: Linux `ethtool -P`,
  Windows `MSFT_NetAdapter.PermanentAddress` (PowerShell/CIM), macOS
  `networksetup` - with honest reporting ("Not Available" for local
  adapters, "Not available remotely" for scanned devices) when the OS or
  the network does not expose them
- MAC type classification: Permanent / Randomized (suspected) /
  Locally Administered / Unverified / Unknown - a locally administered
  address is **not** automatically labeled randomized
- Comparison engine: current-vs-permanent verdicts, MAC change history
  (`mac_change_history` table), duplicate-current-MAC detection, and
  suspected randomization rotation events (devices are never falsely
  merged)
- DHCP lease corroboration (hostnames; current MACs only for MAC-less
  hosts) and an optional authorized router/AP client API
- GRID never generates, calculates, or guesses a permanent MAC address

### Continuous Monitoring
- New device detection with alerts
- IP change detection
- Online/offline state transitions
- Network configuration change detection (interfaces added/removed/changed)
- Periodic background scanning via QThread

### Database & Persistence
- SQLite database with auto-creation and schema migrations
- Device records, change history, network events, trusted devices, scan runs
- Safe transactions with rollback on error
- Indexes on hot columns for fast queries

### User Interface
- Custom PySide6 dark cyberpunk theme with neon-green accents
- Sidebar navigation: Dashboard, Inventory, Topology, Analytics, Notifications, Reports, Settings
- Custom-painted interactive network topology with animated connections
- Donut + trend charts (custom QPainter - no external chart dependency)
- Stat cards, device table, activity feed, notifications table
- Multi-format export: CSV, Excel, JSON, HTML, PDF

### Export & Reporting
- CSV export of devices and events (incl. dual MAC columns)
- **Excel (XLSX)** export with Devices, MAC Summary and Events sheets
- JSON export with full structured report + MAC analysis summary
- Self-contained styled HTML report
- Branded PDF report via ReportLab

---

## System Requirements

- **OS:** Kali Linux (also runs on Debian/Ubuntu derivatives); dual-MAC
  local detection also supports Windows (PowerShell/CIM) and macOS
  (networksetup) when GRID runs there
- **Python:** 3.8 or newer
- **Privileges:** Root or `CAP_NET_RAW` for ARP discovery (ICMP fallback works unprivileged)
- **Optional:** `ethtool` (Linux permanent MACs), `openpyxl` (Excel export)
- **Display:** X11 or Wayland desktop session
- **Disk:** ~200 MB for installation
- **Memory:** 256 MB free RAM

---

## Installation

### Quick install

```bash
sudo bash install.sh
```

The installer will:
1. Verify Kali Linux and Python 3.8+
2. Install APT dependencies (python3-pip, python3-venv, libpcap-dev, Qt runtime libs)
3. Create `/opt/grid/` with a Python virtual environment
4. Install Python dependencies (PySide6, scapy, psutil, reportlab)
5. Copy application files
6. Install the desktop entry at `/usr/share/applications/grid.desktop`
7. Install the icon at `/usr/share/pixmaps/grid.png`
8. Create the terminal launcher at `/usr/local/bin/grid`
9. Verify the installation

### Manual install

```bash
git clone <repo-url> grid
cd grid
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m grid
```

---

## Launching GRID

After installation, GRID can be launched in any of these ways:

1. **Application menu:** Click the GRID icon in the Kali Linux application launcher (under Network or Security category).

2. **Terminal command:**
   ```bash
   grid
   ```

3. **With root privileges (recommended for ARP scanning):**
   ```bash
   sudo grid
   ```

> **Note:** Without root, GRID falls back to a less-accurate ICMP ping sweep
> that cannot reliably capture MAC addresses or vendor information.

---

## Usage

### First launch
1. Select your primary network interface from the top bar (e.g., `eth0`, `wlan0`).
2. Click **SCAN NETWORK** to perform an immediate discovery sweep.
3. Review discovered devices on the Dashboard.
4. (Optional) Click **START MONITOR** to enable periodic background scanning.

### Marking trusted devices
- Open **DEVICE INVENTORY**, select a device, click **Mark Trusted**.
- Trusted devices appear green in the topology and won't trigger "new device" warnings.

### Reading a device's MAC information
- Select a device in **DEVICE INVENTORY**: the detail panel shows the
  Current MAC Address, Permanent MAC Address (or "Not Available" for
  GRID's own adapters, "Not available remotely" for scanned devices), the
  MAC Comparison verdict, MAC Type, Verification, Detection Source and
  the MAC Change History feed.
- A **green** Verification value means the permanent MAC came from a
  driver-level source on an authorized machine; **Unavailable** means no
  factory MAC could be retrieved - GRID reports that honestly instead of
  guessing.

### Custom labels & notes
- Use the **CUSTOM LABEL** field to give devices friendly names (e.g., "Living Room TV").
- Add free-form notes for any device.

### Reports
- Open **REPORTS**, choose a format (CSV, Excel, JSON, HTML, PDF), and click **Generate Report**.
- Reports are saved to your chosen output directory and include both MAC
  addresses, MAC type, verification status and detection sources.

### Dual MAC detection settings
- Open **SETTINGS > DUAL MAC ADDRESS DETECTION** to toggle local permanent
  MAC reading, DHCP lease corroboration and the authorized router API
  (token read from `GRID_ROUTER_API_TOKEN`, never stored on disk).

### Settings
- Adjust scan timeout, monitor interval, alerts, and UI options in **SETTINGS**.
- Changes are saved to `~/.config/grid/config.json`.

---

## Architecture

GRID follows a clean, modular architecture:

```
grid/
├── core/              # Application init, config, logging, errors
├── database/          # SQLite manager, models, migrations (v3: dual MAC)
├── discovery/         # Scanner, interfaces, MAC analysis, local permanent
│                      #   MAC detection, DHCP leases, authorized router API
├── intelligence/      # Hostname, MAC vendor, classifier, OS estimation,
│                      #   MAC comparison engine
├── monitoring/        # QThread workers, monitoring engine
├── export/            # CSV, JSON, HTML, PDF, Excel exporters
├── gui/
│   ├── widgets/       # Custom Qt widgets (stat card, topology, charts, etc.)
│   └── views/         # Dashboard, inventory, topology, analytics, etc.
├── assets/            # Application icon
└── app.py             # Application bootstrap
```

Each component has its own dedicated modules and responsibilities. Long
operations (scanning, hostname resolution, monitoring) run inside QThread
workers so the GUI stays responsive.

---

## Configuration

Configuration is stored at `~/.config/grid/config.json`. The database is at
`~/.local/share/grid/grid.db`. Logs at `~/.local/share/grid/logs/grid.log`.

---

## Uninstallation

```bash
sudo bash uninstall.sh
```

The uninstaller:
- Removes `/opt/grid/`
- Removes the desktop entry, system icon, and terminal launcher
- Asks before deleting your local database and configuration
- Does NOT remove APT packages that may be used by other applications

---

## Permissions & Security

GRID performs **local** network discovery only. It does not:
- Send any data to remote servers
- Perform active exploitation or vulnerability scanning
- Modify network configurations
- Intercept traffic

ARP-based discovery requires root or `CAP_NET_RAW`. When unavailable, GRID
falls back to an unprivileged ICMP echo sweep. All discovered data is stored
locally in SQLite.

**Authorization notice:** Only use GRID on networks you own or are
authorized to monitor. Unauthorized network scanning may be illegal in your
jurisdiction.

---

## Troubleshooting

| Symptom | Solution |
|---------|----------|
| "Permission denied sending ARP packets" | Run with `sudo grid` or grant `CAP_NET_RAW` |
| No devices found | Verify interface selection; some networks block ICMP |
| Hostname resolution slow | Disable "Resolve hostnames" in Settings |
| GUI does not launch | Check `~/.local/share/grid/logs/grid.log` |
| `grid: command not found` | Open a new terminal or run `hash -r` |
| Icon missing in menu | Run `update-desktop-database /usr/share/applications/` |

---

## License

MIT — see [LICENSE](LICENSE).

---

## Version

1.1.0
