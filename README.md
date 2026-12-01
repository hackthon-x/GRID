# 🌐 GRID – Network Intelligence Platform

> **SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.**

GRID is a powerful desktop-based Network Intelligence Platform designed for Kali Linux. It helps users discover devices on their local network, identify device manufacturers and operating systems, monitor network activity, detect changes, and generate detailed network reports.

Built with **Python, PySide6, Scapy, and SQLite**, GRID combines network discovery capabilities with a modern SOC-inspired dashboard featuring a dark cyberpunk interface and neon-green accents.

---

## ✨ Features

### 🔍 1. Network Discovery
- Automatic detection of available network interfaces.
- ARP-based network scanning powered by Scapy.
- ICMP-based fallback scanning when root privileges are unavailable.
- Discovery of active devices on the local network.
- Configurable scanning timeout and intervals.
- Support for wired, wireless, and virtual network interfaces.

### 🧠 2. Device Intelligence
GRID automatically gathers useful information about discovered devices.

- **IP Address Detection:** Identifies devices' local IP addresses.
- **MAC Address Detection:** Retrieves MAC addresses when available.
- **Manufacturer Identification:** Identifies device vendors using MAC OUI information.
- **Hostname Resolution:** Resolves device hostnames through reverse DNS.
- **Device Classification:** Categorizes devices as phones, laptops, routers, printers, IoT devices, and more.
- **Operating System Estimation:** Estimates operating systems using hostname and manufacturer information.

### 📡 3. Continuous Network Monitoring
Keep track of changes happening on your local network.

- Detect newly connected devices.
- Detect device IP address changes.
- Identify devices going offline or coming back online.
- Monitor network interface configuration changes.
- Generate alerts for detected network events.
- Perform periodic background scans.
- Start and stop monitoring directly from the dashboard.

### 💾 4. Database & Data Persistence
GRID uses SQLite to store network information locally.

- Automatic database creation.
- Device inventory storage.
- Device history tracking.
- Network event logging.
- Trusted device management.
- Scan history.
- Database schema migrations.
- Persistent information across application restarts.

### 🖥️ 5. Modern Graphical Interface

GRID provides a SOC-inspired desktop interface.

The application includes:

- **Dashboard:** Overview of discovered devices and network activity.
- **Inventory:** Detailed list of discovered network devices.
- **Topology:** Interactive visualization of network devices and their connections.
- **Analytics:** Network statistics, charts, and trends.
- **Notifications:** View alerts and detected network events.
- **Reports:** Generate and export network reports.
- **Settings:** Customize scanning, monitoring, and application preferences.

### 📊 6. Network Analytics
- Network statistics and summary cards.
- Device distribution charts.
- Network activity trends.
- Device status information.
- Visual representation of network information.

### 📄 7. Report Generation & Export

Generate reports in multiple formats:

| Format | Description |
|---|---|
| CSV | Export device and event information |
| JSON | Export structured network data |
| HTML | Generate styled, self-contained reports |
| PDF | Generate formatted PDF reports |

### 🛡️ 8. Trusted Device Management
- Mark known devices as trusted.
- Assign custom labels to devices.
- Add notes to individual devices.
- Distinguish trusted devices in the network topology.
- Reduce new-device warnings for trusted devices.

### ⚙️ 9. Customizable Settings
- Configure network scanning timeouts.
- Configure monitoring intervals.
- Customize alert behavior.
- Configure hostname resolution.
- Save application preferences.
- Reset settings to defaults.

---

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python 3 | Main programming language |
| PySide6 | Desktop graphical interface |
| Scapy | Network discovery and ARP scanning |
| SQLite | Local database |
| psutil | System and network interface information |
| ReportLab | PDF report generation |
| QThread | Background scanning and monitoring |
| JSON / CSV / HTML | Report generation |

---

## 📋 System Requirements

- **Operating System:** Kali Linux (recommended).
- **Other Supported Systems:** Debian/Ubuntu derivatives (best-effort support).
- **Python:** 3.8 or newer.
- **RAM:** Approximately 256 MB free memory.
- **Disk Space:** Approximately 200 MB.
- **Display:** Linux desktop environment with X11 or Wayland.
- **Permissions:** Root privileges or `CAP_NET_RAW` for ARP discovery.

**Note:** Without the required network permissions, GRID uses an ICMP fallback scan. MAC address and manufacturer information may therefore be unavailable.

---

## 🚀 Installation

### Method 1: Automatic Installation (Recommended)

**Step 1 – Clone the repository**

```bash
git clone https://github.com/YOUR-USERNAME/grid.git
```

**Step 2 – Enter the project directory**

```bash
cd grid
```

**Step 3 – Run the installer**

```bash
sudo bash install.sh
```

The installer automatically:

1. Checks system requirements.
2. Detects the Linux distribution.
3. Installs required system dependencies.
4. Creates the application directory at `/opt/grid/`.
5. Creates a Python virtual environment.
6. Installs Python dependencies.
7. Copies the application files.
8. Creates a desktop application entry.
9. Installs the application icon.
10. Creates the `grid` terminal command.
11. Verifies the installation.

### Method 2: Manual Installation (Development)

If you want to run GRID without installing it system-wide:

**Step 1 – Clone the repository**

```bash
git clone https://github.com/YOUR-USERNAME/grid.git
cd grid
```

**Step 2 – Install system dependencies**

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv libpcap-dev
```

**Step 3 – Create a virtual environment**

```bash
python3 -m venv venv
```

**Step 4 – Activate the environment**

```bash
source venv/bin/activate
```

**Step 5 – Install Python dependencies**

```bash
pip install -r requirements.txt
```

**Step 6 – Launch GRID**

```bash
python run_grid.py
```

---

## ▶️ How to Use GRID

### 1. Launch the Application

After installation, launch GRID using:

```bash
grid
```

For full ARP scanning capabilities, use:

```bash
sudo grid
```

You can also launch GRID from your Kali Linux application menu.

### 2. Select a Network Interface

When GRID opens:

- Locate the network interface selector in the top bar.
- Select your active network interface.
- Examples include `eth0` and `wlan0`.

### 3. Scan Your Network

Click:

**SCAN NETWORK**

GRID will scan the selected local network and display discovered devices.

Depending on available permissions, it uses ARP discovery or ICMP fallback scanning.

### 4. Explore Discovered Devices

Navigate to **DEVICE INVENTORY** to inspect discovered devices.

You can review:

- IP address.
- MAC address.
- Hostname.
- Manufacturer.
- Device type.
- Estimated operating system.
- Online/offline status.

You can also assign custom labels, add notes, and mark devices as trusted.

### 5. Enable Continuous Monitoring

Click:

**START MONITOR**

GRID will periodically scan the network and track changes.

It can detect:

- New devices.
- IP address changes.
- Offline devices.
- Network interface changes.

Detected events appear in the activity feed and notifications section.

To stop monitoring, click:

**STOP MONITOR**

### 6. View Network Topology

Open the **TOPOLOGY** section to explore the interactive visualization of discovered network devices.

Trusted devices are visually distinguished in the topology.

### 7. Analyze Network Activity

Open **ANALYTICS** to view network statistics, device distribution, and activity trends.

### 8. Generate Network Reports

Navigate to **REPORTS**.

Choose your preferred format:

- CSV
- JSON
- HTML
- PDF

Select an output directory and click **GENERATE REPORT**.

### 9. Customize Application Settings

Open **SETTINGS** to configure:

- Scan timeout.
- Monitoring interval.
- Alerts.
- Hostname resolution.
- Other application preferences.

Your settings are saved automatically when you save your configuration.

---

## 📁 Project Structure

```text
grid/
│
├── grid/
│   ├── core/
│   │   ├── config.py
│   │   ├── errors.py
│   │   └── logging.py
│   │
│   ├── database/
│   │   ├── manager.py
│   │   ├── models.py
│   │   └── migrations.py
│   │
│   ├── discovery/
│   │   ├── scanner.py
│   │   └── interfaces.py
│   │
│   ├── intelligence/
│   │   ├── engine.py
│   │   ├── classifier.py
│   │   ├── manufacturer.py
│   │   ├── hostname.py
│   │   └── os_detect.py
│   │
│   ├── monitoring/
│   │   ├── monitor.py
│   │   └── workers.py
│   │
│   ├── export/
│   │   ├── csv_export.py
│   │   ├── json_export.py
│   │   ├── html_report.py
│   │   └── pdf_report.py
│   │
│   ├── gui/
│   │   ├── views/
│   │   ├── widgets/
│   │   ├── main_window.py
│   │   └── theme.py
│   │
│   ├── assets/
│   │
│   ├── app.py
│   └── __main__.py
│
├── install.sh
├── uninstall.sh
├── run_grid.py
├── requirements.txt
├── TESTING.md
├── LICENSE
└── README.md
```

---

## 🗄️ Application Data Locations

GRID stores its information locally.

| Data | Location |
|---|---|
| Application installation | `/opt/grid/` |
| Configuration | `~/.config/grid/config.json` |
| SQLite database | `~/.local/share/grid/grid.db` |
| Application logs | `~/.local/share/grid/logs/grid.log` |

---

## 🔐 Security & Privacy

GRID is designed for authorized local network discovery and monitoring.

- Network information is stored locally using SQLite.
- GRID does not send discovered network data to remote servers.
- GRID does not perform active exploitation.
- GRID does not perform vulnerability scanning.
- GRID does not intercept network traffic.
- GRID does not intentionally modify network configurations.

**Important:** Only scan networks that you own or have explicit permission to monitor. Unauthorized network scanning may violate applicable laws and policies.

---

## 🧪 Testing

GRID includes a testing document covering:

- Installation and uninstallation.
- Application launching.
- Network interface detection.
- ARP and ICMP discovery.
- Device identification.
- Continuous monitoring.
- Database persistence.
- Report generation.
- GUI responsiveness.
- Settings persistence.
- Performance testing.

See [TESTING.md](TESTING.md) for the testing procedures.

---

## 🗑️ Uninstallation

To remove GRID from your system:

```bash
sudo bash uninstall.sh
```

The uninstaller removes:

- `/opt/grid/`
- Desktop application entry.
- System application icon.
- Terminal launcher.

It asks whether you want to delete your configuration, database, and logs. Your user data is preserved by default.

---

## 🛠️ Troubleshooting

| Problem | Possible Solution |
|---|---|
| Permission denied during ARP scanning | Launch with `sudo grid` |
| No devices discovered | Check your network interface and local connectivity |
| Missing MAC addresses | Use ARP scanning with appropriate privileges |
| Hostname resolution is slow | Disable hostname resolution in Settings |
| GRID command not found | Run `hash -r` or open a new terminal |
| Application fails to launch | Check the application log file |
| Missing desktop icon | Refresh the desktop application database |

---

## 🤝 Contributing

Contributions, bug reports, feature suggestions, and improvements are welcome.

1. Fork this repository.
2. Create a new feature branch.
3. Make your changes.
4. Test your changes.
5. Submit a pull request.

---

## 📜 License

This project is licensed under the **MIT License**.

See the [LICENSE](LICENSE) file for details.

---

## 📌 Version

**Current Version:** 1.0.0

**Project:** GRID – Network Intelligence Platform

**Platform:** Kali Linux / Debian-based Linux

---

<p align="center">
  <b>GRID – SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.</b>
</p>
