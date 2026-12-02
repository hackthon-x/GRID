# GRID — Network Intelligence Platform

<p align="center">
  <strong>SEE EVERY DEVICE. TRACK EVERY CHANGE. UNDERSTAND YOUR NETWORK.</strong>
</p>

<p align="center">
  A desktop network intelligence and monitoring platform built for Kali Linux.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-1.1.0-brightgreen?style=for-the-badge">
  <img src="https://img.shields.io/badge/Platform-Kali%20Linux-blue?style=for-the-badge">
  <img src="https://img.shields.io/badge/Python-3.8%2B-yellow?style=for-the-badge&logo=python">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?style=for-the-badge">
  <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge">
</p>

---

## Overview

**GRID (Network Intelligence Platform)** is a desktop application designed to discover, identify, monitor, and analyze devices connected to a local network.

Built primarily for Kali Linux, GRID combines network discovery, device intelligence, MAC address analysis, continuous monitoring, network topology visualization, and reporting in one graphical interface.

Instead of relying on multiple terminal commands and disconnected network utilities, GRID provides a centralized view of the devices operating on your network.

Its main objective is to help users understand:

- Which devices are connected to the network?
- What IP and MAC addresses are they using?
- Who manufactured their network adapters?
- Which devices are new or have changed?
- Are MAC addresses permanent, locally administered, or potentially randomized?
- Which devices have gone offline?
- What changes have occurred over time?

GRID is designed for network administrators, cybersecurity professionals, IT engineers, security researchers, and users who want better visibility into their local networks.

## Screenshots

<!-- Add application screenshots to docs/screenshots/ and uncomment this section.

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="GRID Dashboard" width="90%">
</p>

<p align="center">
  <img src="docs/screenshots/inventory.png" alt="Device Inventory" width="90%">
</p>

<p align="center">
  <img src="docs/screenshots/topology.png" alt="Network Topology" width="90%">
</p>

-->

## Features

### 1. Network Discovery

Discover active devices on your local network.

- ARP-based network discovery using Scapy.
- ICMP fallback discovery when elevated privileges or Scapy are unavailable.
- Automatic network interface detection.
- Support for wired and wireless interfaces.
- Subnet and CIDR detection.
- Host response-time collection.
- Detection source tracking.
- Scan progress reporting.
- Configurable scan timeout and intervals.

GRID supports scanning the local subnet associated with the selected network interface.

### 2. Advanced Device Intelligence

GRID goes beyond simply listing IP addresses.

It combines available network information and local intelligence to help identify devices.

- Hostname resolution through reverse DNS.
- MAC address manufacturer identification using OUI data.
- Automatic device classification.
- Operating system estimation.
- Network interface association.
- Device labeling and notes.
- First-seen and last-seen timestamps.

Device categories can include:

- Phones
- Laptops
- Desktops
- Routers
- Printers
- IoT devices
- Network equipment
- Other unidentified devices

Device classification and operating system identification are heuristic estimates, not guaranteed identification.

### 3. Dual MAC Address Detection

<em>One of GRID 1.1.0's key capabilities.</em>

GRID distinguishes between two different MAC address values:

| MAC Address | Description |
|---|---|
| Current MAC | The address currently visible on the network. |
| Permanent MAC | The factory-assigned hardware address, when available through an authorized and reliable source. |

This distinction helps users investigate MAC address changes and possible address randomization.

**MAC classification:**

- Permanent
- Randomized (suspected)
- Locally Administered
- Unverified
- Unknown

**Permanent MAC detection sources:**

- Linux: `ethtool -P`
- Windows: PowerShell / CIM adapter information
- macOS: `networksetup`
- Authorized router or access-point management API, when explicitly configured and supported.

**Important:** GRID never invents or calculates a permanent MAC address. When a reliable value cannot be retrieved, it reports that information as unavailable.

### 4. MAC Comparison & Change Detection

GRID includes a MAC comparison engine that helps identify changes in device network identity.

Capabilities include:

- Current versus permanent MAC comparison.
- MAC change history.
- Duplicate current MAC detection.
- Suspected MAC randomization rotation events.
- MAC type classification.
- Verification status tracking.
- Historical change records.

Potentially suspicious situations are reported as observations, not automatically treated as proof of spoofing or malicious activity.

GRID does not merge separate devices merely because they share a MAC address or reuse an IP address.

### 5. Continuous Network Monitoring

GRID can periodically monitor the local network and track changes.

Monitoring capabilities include:

- New device detection.
- Device IP address changes.
- Online/offline state transitions.
- Network interface changes.
- MAC-related change events.
- Background monitoring.
- Configurable monitoring intervals.

Notifications and activity records help users understand what changed and when.

### 6. Network Topology Visualization

GRID includes an interactive network topology view.

It provides a visual representation of discovered network devices and their relationships to the monitored network.

The interface includes:

- Visual device representation.
- Network topology visualization.
- Trusted device highlighting.
- Animated connections.
- Device status visibility.

### 7. Device Inventory

Manage discovered devices through a centralized inventory.

- View discovered devices.
- Inspect device details.
- Identify current and permanent MAC information.
- View MAC verification status.
- Assign custom device names.
- Add notes.
- Mark trusted devices.
- Review device history.
- Monitor online/offline status.

### 8. Dashboard & Analytics

The dashboard provides an overview of the monitored network.

It includes:

- Device statistics.
- Network activity information.
- Device inventory summaries.
- Monitoring events.
- Device status information.
- Charts and analytics.
- Recent activity feed.

### 9. Notifications & Event Tracking

GRID records network events to help users investigate changes.

Examples include:

- New device detected.
- Device IP changed.
- Device went offline.
- Device came online.
- Duplicate MAC detected.
- MAC address changed.
- Suspected MAC rotation.
- Network interface configuration changed.

Events include timestamps and severity information, with notification acknowledgement support.

### 10. Multi-Format Reporting

Export network inventory and monitoring information in multiple formats.

| Format | Description |
|---|---|
| CSV | Device and event data |
| Excel | Structured workbook with multiple sheets |
| JSON | Machine-readable structured report |
| HTML | Self-contained styled report |
| PDF | Formatted PDF report |

Reports can include:

- Device names
- IP addresses
- Current MAC addresses
- Permanent MAC addresses
- Manufacturer information
- MAC classification
- Verification status
- Detection sources
- Network interfaces
- Device types
- Operating system estimates
- Trusted status
- Online status
- MAC change history
- Network events

---

## What's New in GRID 1.1.0

GRID 1.1.0 introduces an expanded dual MAC address detection and identification system.

Highlights:

- Separate current and permanent MAC address storage.
- Permanent MAC verification status.
- Improved MAC classification.
- Current-versus-permanent MAC comparison.
- MAC change history.
- Duplicate MAC detection.
- Suspected MAC rotation detection.
- DHCP lease corroboration.
- Optional authorized router/AP client API.
- Expanded device inventory details.
- Updated CSV, Excel, JSON, HTML, and PDF exports.
- Database schema migration support.

### Honest MAC Identification

A network scan can reveal a device's currently visible MAC address. It generally cannot reveal the factory-assigned permanent MAC address of a remote device.

GRID therefore distinguishes between verified information, unverified information, and unavailable information.

This prevents fabricated hardware identities from being presented as real evidence.

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3 |
| Desktop GUI | PySide6 / Qt |
| Network Discovery | Scapy |
| Network Interfaces | psutil |
| Database | SQLite |
| Data Persistence | Python sqlite3 |
| Device Intelligence | Custom Python modules |
| MAC Vendor Identification | OUI lookup |
| Configuration | JSON |
| CSV Export | Python csv |
| Excel Export | openpyxl |
| PDF Reports | ReportLab |
| Logging | Python logging |
| Background Tasks | QThread |

## Application Architecture

GRID follows a modular Python architecture.

```text
GRID/
│
├── grid/
│   ├── core/
│   │   ├── config.py
│   │   ├── errors.py
│   │   └── logging.py
│   │
│   ├── database/
│   │   ├── manager.py
│   │   ├── migrations.py
│   │   └── models.py
│   │
│   ├── discovery/
│   │   ├── scanner.py
│   │   ├── interfaces.py
│   │   ├── local_mac.py
│   │   ├── mac_analysis.py
│   │   ├── dhcp_leases.py
│   │   └── remote_sources.py
│   │
│   ├── intelligence/
│   │   ├── engine.py
│   │   ├── classifier.py
│   │   ├── hostname.py
│   │   ├── manufacturer.py
│   │   ├── os_detect.py
│   │   └── mac_comparison.py
│   │
│   ├── monitoring/
│   │   ├── monitor.py
│   │   └── workers.py
│   │
│   ├── export/
│   │   ├── csv_export.py
│   │   ├── excel_export.py
│   │   ├── json_export.py
│   │   ├── html_report.py
│   │   └── pdf_report.py
│   │
│   ├── gui/
│   │   ├── main_window.py
│   │   ├── theme.py
│   │   ├── views/
│   │   └── widgets/
│   │
│   ├── assets/
│   ├── app.py
│   └── __main__.py
│
├── tests/
├── install.sh
├── uninstall.sh
├── requirements.txt
├── run_grid.py
├── README.md
├── TESTING.md
├── DUAL_MAC_UPGRADE.md
└── LICENSE
```

Long-running operations such as scanning, enrichment, and monitoring are handled through background workers to keep the graphical interface responsive.

## System Requirements

| Requirement | Minimum / Supported |
|---|---|
| Primary OS | Kali Linux |
| Other Linux distributions | Debian / Ubuntu derivatives |
| Python | 3.8 or newer |
| Display | X11 or Wayland desktop session |
| Network | Active local network interface |
| Database | SQLite |
| Disk space | Approximately 200 MB |
| Memory | Approximately 256 MB free RAM |

Additional requirements:

- Root privileges or `CAP_NET_RAW` for ARP discovery.
- `ethtool` for authoritative Linux permanent MAC detection where supported.
- Optional Python packages for Excel and PDF reporting.

The dual-MAC local detection routines also contain platform-specific support for Windows and macOS. The packaged desktop installer is primarily designed for Kali Linux.

## Installation

### Method 1: Kali Linux Installer

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/GRID.git
```

Enter the project directory:

```bash
cd GRID
```

Run the installer:

```bash
sudo bash install.sh
```

The installer is designed to:

1. Check system requirements.
2. Detect the operating system.
3. Install required system dependencies.
4. Create an isolated Python virtual environment.
5. Install Python dependencies.
6. Install GRID under `/opt/grid/`.
7. Create the desktop application launcher.
8. Install the application icon.
9. Create the `grid` terminal command.
10. Verify the installation.

### Method 2: Manual Installation

Install system dependencies:

```bash
sudo apt update

sudo apt install -y \
    python3 \
    python3-pip \
    python3-venv \
    python3-dev \
    build-essential \
    libpcap-dev \
    ethtool
```

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/GRID.git
cd GRID
```

Create a virtual environment:

```bash
python3 -m venv venv
```

Activate it:

```bash
source venv/bin/activate
```

Install Python dependencies:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Launch GRID:

```bash
python -m grid
```

Alternatively:

```bash
python run_grid.py
```

---

## Launching GRID

After installation, GRID can be opened in three ways.

**1. Application Menu**

Open the Kali application launcher and search for:

`GRID`

**2. Terminal**

```bash
grid
```

**3. ARP Discovery with Elevated Privileges**

```bash
sudo grid
```

Root privileges are required for the application's Scapy-based ARP discovery path.

Without the required privileges, GRID attempts an ICMP fallback scan. This mode may provide less device information, particularly MAC and manufacturer details.

---

## Getting Started

### Step 1 — Launch GRID

Open GRID from the Kali application menu or terminal.

### Step 2 — Select a Network Interface

Choose your active network interface, for example:

- `eth0`
- `wlan0`
- `wlp2s0`

### Step 3 — Discover Devices

Click **SCAN NETWORK** to discover devices on the selected interface's local subnet.

### Step 4 — Review Device Inventory

Open the Device Inventory to inspect discovered devices and their available information.

### Step 5 — Enable Monitoring

Click **START MONITOR** to enable periodic background monitoring.

### Step 6 — Investigate Changes

Review notifications, activity records, device history, and MAC comparison results.

### Step 7 — Export Reports

Open the Reports section and select your preferred export format.

---

## Dual MAC Detection Explained

A particularly important part of GRID is its handling of MAC addresses.

A device can use a network-visible MAC address that differs from its factory-assigned permanent MAC.

For example:

| Field | Example |
|---|---|
| Current MAC | `02:11:22:33:44:55` |
| Permanent MAC | `A4:5E:60:12:34:56` |
| Classification | Randomized (suspected) |
| Verification | Verified |

The example above is illustrative only.

GRID uses the available evidence to classify and compare addresses.

### Verification statuses

- **Verified:** Retrieved from an authoritative driver-level source.
- **Unverified:** Available from a weaker or non-authoritative source.
- **Unavailable:** No reliable permanent MAC information could be obtained.

A locally administered MAC address is not automatically classified as randomized. GRID considers available manufacturer and address evidence before assigning its classification.

### Important limitations

- Remote ARP scans cannot reveal a remote adapter's factory MAC.
- DHCP lease data does not prove a permanent MAC.
- A changed MAC does not automatically prove spoofing.
- Multiple IP addresses sharing a MAC do not necessarily represent one device.
- Suspected MAC rotation is a heuristic observation, not definitive proof.

---

## Configuration & Data Storage

GRID stores its configuration and application data locally.

| Purpose | Location |
|---|---|
| Configuration | `~/.config/grid/config.json` |
| SQLite database | `~/.local/share/grid/grid.db` |
| Export directory | `~/.local/share/grid/exports/` |
| Logs | `~/.local/share/grid/logs/` |

Available configuration options include:

- Scan timeout.
- Automatic scanning.
- Scan interval.
- Hostname resolution.
- Local permanent MAC detection.
- DHCP lease corroboration.
- Router API integration.
- Monitoring interval.
- New device alerts.
- IP change alerts.
- Offline device alerts.
- Interface and GUI preferences.
- Export settings.

### Optional Router/API Integration

GRID supports an optional authorized router or access-point client API.

It is disabled by default.

When enabled, the API token is read from the environment variable:

```bash
GRID_ROUTER_API_TOKEN
```

The token is not stored in GRID's configuration file.

Only use router management APIs that you own or are explicitly authorized to access.

---

## Optional Dependencies

Some functionality depends on optional packages or system tools.

| Dependency | Purpose | If unavailable |
|---|---|---|
| Scapy | ARP discovery | ICMP fallback |
| ethtool | Linux permanent MAC detection | Permanent MAC reported unavailable |
| openpyxl | Excel export | Excel export unavailable |
| ReportLab | PDF export | PDF export unavailable |
| psutil | Network interface information | Required for normal operation |

---

## Uninstallation

To remove GRID:

```bash
sudo bash uninstall.sh
```

The uninstaller removes the system installation, desktop launcher, icon, and terminal command.

**Your personal
