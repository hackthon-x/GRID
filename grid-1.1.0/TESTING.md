# GRID - Testing Documentation

This document describes the test plan and verification steps performed for
the GRID Network Intelligence Platform. Each test lists prerequisites,
steps, expected result, and pass/fail criteria.

---

## 1. Installation Testing

### Test 1.1 - Clean installation on Kali Linux
**Prerequisites:** Fresh Kali Linux 2024.x, no GRID previously installed.
**Steps:**
1. `sudo bash install.sh`
2. Watch the colored stage output
**Expected:** All 8 stages complete without error; final verification
reports 0 errors; completion banner displayed.
**Pass criteria:** `command -v grid` succeeds and `/usr/share/applications/grid.desktop` exists.

### Test 1.2 - Installation as non-root user
**Steps:** `bash install.sh` (without sudo)
**Expected:** Installer refuses with a clear error message: "This installer
must be run as root."
**Pass criteria:** No partial installation left behind.

### Test 1.3 - Re-installation over an existing install
**Steps:** Run `install.sh` twice.
**Expected:** Second run upgrades files in place; venv is reused if compatible.
**Pass criteria:** `grid --version` (or `python -m grid`) starts without error.

---

## 2. Launch Testing

### Test 2.1 - Launch from application menu
**Steps:** Open Kali application launcher, search for "GRID", click the icon.
**Expected:** GRID main window opens with the dark cyberpunk theme, sidebar
navigation visible, "DASHBOARD" page displayed.
**Pass criteria:** Window appears within 5 seconds.

### Test 2.2 - Launch from terminal
**Steps:** Run `grid` in a terminal.
**Expected:** GRID launches identically to Test 2.1.
**Pass criteria:** No traceback in terminal.

### Test 2.3 - Launch with sudo (for ARP scanning)
**Steps:** Run `sudo grid`.
**Expected:** GRID launches; ARP scan mode is active (visible in logs).
**Pass criteria:** Scan discovers MAC addresses for live hosts.

---

## 3. Network Interface Detection

### Test 3.1 - Interface enumeration
**Steps:** Open GRID; click the INTERFACE dropdown in the top bar.
**Expected:** All up, non-loopback interfaces are listed with their IPv4 in
parentheses (e.g., `eth0 (192.168.1.42)`).
**Pass criteria:** At least one interface listed; the active interface is preselected.

### Test 3.2 - Default interface selection
**Steps:** Without changing the dropdown, click SCAN NETWORK.
**Expected:** The default interface (the one with a gateway) is scanned.
**Pass criteria:** Scan progress updates in the status bar.

### Test 3.3 - Wireless interface detection
**Prerequisites:** A Wi-Fi adapter connected.
**Steps:** Check that `wlan0` (or similar) appears in the dropdown.
**Expected:** The interface is marked as wireless internally (visible by
its label and that it has a CIDR).

---

## 4. Authorized Local Network Discovery

### Test 4.1 - ARP scan with root
**Prerequisites:** `sudo grid`, a populated local network.
**Steps:** Click SCAN NETWORK.
**Expected:** Within `scan_timeout` seconds, all live hosts on the subnet
appear in the device table with MAC addresses and vendor info.
**Pass criteria:** Host count matches `nmap -sn <cidr>` output (±1 host).

### Test 4.2 - ICMP fallback scan without root
**Prerequisites:** Run `grid` as a normal user.
**Steps:** Click SCAN NETWORK.
**Expected:** ICMP sweep runs; live hosts appear but MAC and vendor columns
may be empty (showing "—" or a synthesized MAC starting with `02:00:`).
**Pass criteria:** Live hosts detected; status bar shows "ICMP sweep" mode.

### Test 4.3 - No internet connection
**Steps:** Disconnect the machine from the internet (but keep LAN
connectivity); scan.
**Expected:** Scan still works; hostname resolution may be slow or empty.
**Pass criteria:** No crash; devices discovered.

---

## 5. Device Identification

### Test 5.1 - Manufacturer lookup
**Steps:** Scan a network containing known devices (Apple, Dell, etc.).
**Expected:** The Vendor column shows the correct manufacturer for each MAC.
**Pass criteria:** At least 80% of known-vendor MACs resolve correctly.

### Test 5.2 - Device classification
**Steps:** Inspect the Type column for several devices.
**Expected:** Phones are labeled "Phone", laptops "Laptop", routers
"Router", etc.
**Pass criteria:** Classification is reasonable for at least 80% of devices.

### Test 5.3 - OS estimation
**Steps:** Inspect the OS column.
**Expected:** iPhones show "iOS / iPadOS", Raspberry Pis show
"Linux (Raspbian)", etc.
**Pass criteria:** Estimation is reasonable based on hostname and vendor.

### Test 5.4 - Hostname resolution
**Steps:** Click on a device with a resolvable hostname.
**Expected:** The Hostname field in the detail panel is populated.
**Pass criteria:** At least one device shows a non-empty hostname.

---

## 6. Monitoring & Alerts

### Test 6.1 - New device alert
**Steps:** With monitoring enabled, connect a new device to the network.
Wait for the next monitor cycle (default 60s).
**Expected:** A `new_device` event appears in the activity feed and
notifications view, with `warning` severity.
**Pass criteria:** Event is recorded in the database (query: `SELECT *
FROM network_events WHERE event_type='new_device' ORDER BY id DESC LIMIT 1`).

### Test 6.2 - IP change detection
**Steps:** Manually change a device's IP (e.g., renew DHCP lease with a
different address); wait for next scan.
**Expected:** An `ip_change` event is logged with old and new IPs.
**Pass criteria:** Event message contains `old_ip -> new_ip`.

### Test 6.3 - Device offline detection
**Steps:** Disconnect a device; trigger a scan.
**Expected:** The device's status changes to OFFLINE; an `offline` event
is logged.
**Pass criteria:** Device row shows OFFLINE; event in feed.

### Test 6.4 - Continuous monitoring
**Steps:** Click START MONITOR; wait 2 cycles.
**Expected:** The status bar updates with each cycle; devices refresh
automatically; topology updates.
**Pass criteria:** At least 2 monitor cycles logged without GUI freeze.

### Test 6.5 - Stop monitoring
**Steps:** Click STOP MONITOR.
**Expected:** Monitor worker exits cleanly; sidebar status returns to
"MONITORING IDLE".
**Pass criteria:** No lingering background activity.

---

## 7. Database & Persistence

### Test 7.1 - First-launch database creation
**Steps:** Delete `~/.local/share/grid/grid.db`; launch GRID.
**Expected:** Database and all tables are created on first launch; no
errors.
**Pass criteria:** `sqlite3 ~/.local/share/grid/grid.db ".tables"` lists
`devices`, `device_history`, `network_events`, `trusted_devices`,
`scan_runs`, `schema_version`.

### Test 7.2 - Schema migrations
**Steps:** With an old v1 schema, launch a newer GRID.
**Expected:** Migrations run on startup; `schema_version` table updated.
**Pass criteria:** `SELECT MAX(version) FROM schema_version` returns the
latest version.

### Test 7.3 - Device history
**Steps:** Cause an IP change for a device.
**Expected:** A row is inserted in `device_history` with the field name,
old value, new value, and timestamp.
**Pass criteria:** `SELECT * FROM device_history WHERE field_name='ip'
ORDER BY id DESC LIMIT 1` returns a row.

### Test 7.4 - Duplicate device prevention
**Steps:** Scan the same network twice.
**Expected:** Devices with the same MAC are not duplicated; `last_seen` is
updated.
**Pass criteria:** `SELECT COUNT(*) FROM devices` does not double after
the second scan.

### Test 7.5 - Persistence across restarts
**Steps:** Scan, close GRID, reopen.
**Expected:** All devices and events from the previous session are visible.
**Pass criteria:** Device count is unchanged after restart.

---

## 8. Exports

### Test 8.1 - CSV export
**Steps:** Reports view → CSV → choose directory → Generate.
**Expected:** A `grid-report-YYYYMMDD.csv` file is created with all device
columns, including Current MAC, Original (Permanent) MAC, MAC Type,
Verification, Manufacturer, Network Interface and Detection Method.
Missing MACs are exported honestly - "Not Available" for local adapters,
"Not available remotely" for remote devices - never a generated value.
**Pass criteria:** File opens in LibreOffice Calc with correct columns.

### Test 8.2 - JSON export
**Steps:** Reports view → JSON → Generate.
**Expected:** Valid JSON file with `summary`, `mac_summary`, `devices`,
`events` keys. Each device carries `current_mac`, `permanent_mac`,
`mac_type`, `verification` and `permanent_mac_source`.
**Pass criteria:** `python -c "import json; json.load(open('...'))"` succeeds.

### Test 8.3 - HTML report
**Steps:** Reports view → HTML → Generate.
**Expected:** Self-contained HTML file with the GRID dark theme, summary
cards, a Dual MAC Address Analysis table, the device table with MAC type /
verification pills, and the event table.
**Pass criteria:** File opens in a browser with no broken styles.

### Test 8.4 - PDF report
**Steps:** Reports view → PDF → Generate.
**Expected:** Branded PDF with title, summary table, a Dual MAC Address
Analysis section, the device inventory (Current/Original MAC columns), and
events.
**Pass criteria:** PDF opens in a viewer with correct colors and tables.

### Test 8.5 - Excel (XLSX) export
**Steps:** Reports view → Excel (XLSX) → Generate.
**Expected:** Workbook with sheets Devices, MAC Summary, Events; styled
headers; honest "Not Available" placeholders.
**Pass criteria:** File opens in LibreOffice Calc / Excel with 3 sheets.
Requires `pip install openpyxl`.

---

## 8A. Dual MAC Address Detection & Verification (GRID 1.1.0)

The ten required scenarios. Automated unit/integration coverage for the
logic behind these scenarios lives in `tests/` (run `python3 -m pytest tests/`).

### Test 8A.1 - Windows Wi-Fi with MAC randomization enabled
**Steps:** Enable "Random hardware addresses" for the Wi-Fi network; run
GRID on that machine (or scan the phone from GRID).
**Expected:** Current MAC = the random address (locally administered,
unresolvable OUI); MAC Type = "Randomized (suspected)"; Permanent MAC =
"Not Available" when GRID runs on that machine (local detection) and
"Not available remotely" when the phone is only scanned from the network.
A remote scan can never learn a factory MAC.
**Pass criteria:** The randomized address is never stored as a permanent
MAC; locally administered ≠ automatically randomized when a vendor OUI is
resolvable.

### Test 8A.2 - Windows Ethernet
**Steps:** Run GRID on a Windows machine with `Get-NetAdapter` access.
**Expected:** GRID host record shows current MAC from Get-NetAdapter and
PermanentAddress from MSFT_NetAdapter when the driver exposes it
(Verification = Verified); otherwise honest "Not Available".
**Pass criteria:** Permanent MAC matches
`Get-CimInstance -Namespace root/standardcimv2 -ClassName MSFT_NetAdapter`.

### Test 8A.3 - Linux Wi-Fi
**Steps:** Run GRID with ethtool installed on a machine with wlan0.
**Expected:** `ethtool -P wlan0` result shown as permanent MAC (Verified)
when the driver reports one; otherwise "Not Available" with a note.
**Pass criteria:** Value matches `ethtool -P wlan0` exactly.

### Test 8A.4 - Linux Ethernet
**Steps:** Same as 8A.3 for eth0; also test with ethtool uninstalled.
**Expected:** Without ethtool: "Not Available" + note "ethtool is not
installed"; no crash, no fabricated value.
**Pass criteria:** Installing ethtool and rescanning upgrades the record
from Unavailable to Verified.

### Test 8A.5 - macOS network adapters
**Steps:** Run GRID on macOS with Private Wi-Fi Address enabled, then with
it off / on wired Ethernet.
**Expected:** Wi-Fi (randomized active): "Not Available". Wired / global
OUI: current MAC reported as permanent with Verification = Unverified and
an explanatory note.
**Pass criteria:** GRID never claims macOS Wi-Fi randomization is the
factory address.

### Test 8A.6 - Virtual network adapters
**Steps:** Scan a network containing VMware/KVM/VirtualBox VMs; also run
GRID on a machine with docker0/virbr interfaces.
**Expected:** VM OUIs classified "Locally Administered" (NOT "Randomized");
virtual adapters listed and scannable; ethtool on VM NICs typically yields
"Not Available".
**Pass criteria:** No VM is labeled randomized solely for its U/L bit.

### Test 8A.7 - Remote Android devices
**Steps:** Scan an Android phone (randomization on by default on Android
10+).
**Expected:** Current MAC = per-network random address; Permanent MAC =
"Not Available"; vendor lookup empty for the random OUI.
**Pass criteria:** No permanent MAC invented from ARP/DHCP/OUI data.

### Test 8A.8 - Remote iPhones
**Steps:** Scan an iPhone with "Private Wi-Fi Address" enabled.
**Expected:** Same honesty rules as 8A.7; joining a network with Private
Address OFF reveals the real factory OUI (Apple vendor) and MAC Type
becomes "Unverified".
**Pass criteria:** Type transitions Randomized (suspected) -> Unverified
with no permanent claim.

### Test 8A.9 - Devices where permanent MAC information is unavailable
**Steps:** Scan any device without authorized management access; also run
GRID unprivileged (ICMP fallback) with no leases.
**Expected:** Detail panel and all exports show exactly
"Permanent MAC Address: Not available remotely" for scanned devices and
"Permanent MAC Address: Not Available" for GRID's own adapters; MAC-less
hosts show "Not Available (no MAC observed)".
**Pass criteria:** No generated placeholder (the old `02:00:<ip>` values
are migrated to honest keys by schema v3).

### Test 8A.10 - Devices that change their randomized MAC addresses
**Steps:** Toggle Wi-Fi randomization between scans (or rejoin the network)
while GRID monitors.
**Expected:** Notifications emit `mac_change` / `mac_rotation_suspected`
events; Device Details → MAC Change History lists old → new with
timestamps; devices remain separate records (no false merges).
**Pass criteria:** The `mac_change_history` table contains the structured
change rows.

### Test 8A.11 - Verified permanent MAC protection
**Steps:** With the GRID host's verified permanent MAC stored, run a scan
that returns no permanent data / a bogus unverified value for the record.
**Expected:** The verified permanent MAC and its source are preserved;
`mac_change_history` records only genuine verified changes.
**Pass criteria:** `permanent_mac_verified` never flips 1 -> 0 via upserts.

### Test 8A.12 - Duplicate current MAC detection
**Steps:** Answer ARP for a second IP (vm/stress tool) so one MAC answers
for two IPs.
**Expected:** A `duplicate_mac` warning event listing both IPs; one
MAC-keyed record; devices never silently associated.
**Pass criteria:** Event text names both IPs and the condition.

---

## 9. GUI & Thread Safety

### Test 9.1 - GUI responsiveness during scan
**Steps:** Start a scan; immediately try to switch views.
**Expected:** UI switches views instantly; scan continues in the
background.
**Pass criteria:** No frozen UI; status bar updates progress.

### Test 9.2 - Thread cleanup on close
**Steps:** Start a scan; immediately close the window.
**Expected:** Application exits cleanly within 3 seconds; no orphan
threads.
**Pass criteria:** `ps aux | grep grid` shows no running process after
exit.

### Test 9.3 - Cancel scan mid-flight
**Steps:** Start a scan; click the scan button again (or close window).
**Expected:** Worker exits at the next safe point; partial results are
not committed in an inconsistent state.
**Pass criteria:** No traceback in logs.

---

## 10. Settings

### Test 10.1 - Settings persistence
**Steps:** Change scan timeout in Settings → Save → close → reopen.
**Expected:** The new value is retained.
**Pass criteria:** `cat ~/.config/grid/config.json` shows the new value.

### Test 10.2 - Reset to defaults
**Steps:** Settings → Reset to Defaults.
**Expected:** All values return to defaults; data is preserved.
**Pass criteria:** `grid.db` still contains devices.

---

## 11. Uninstallation

### Test 11.1 - Clean uninstall
**Steps:** `sudo bash uninstall.sh`; decline user-data deletion.
**Expected:** `/opt/grid/`, desktop entry, icon, and launcher are removed;
user data preserved.
**Pass criteria:** `command -v grid` fails; `~/.local/share/grid/grid.db`
still exists.

### Test 11.2 - Full uninstall with user data
**Steps:** `sudo bash uninstall.sh`; accept user-data deletion.
**Expected:** All GRID traces removed including `~/.config/grid/` and
`~/.local/share/grid/`.
**Pass criteria:** Neither directory exists.

### Test 11.3 - No unrelated files touched
**Steps:** Compare `dpkg -l` before and after uninstall.
**Expected:** No system packages removed without explicit user consent.
**Pass criteria:** Output of `dpkg -l | wc -l` unchanged (after autoremove
declined).

---

## 12. Performance

### Test 12.1 - Large network scan
**Prerequisites:** /24 network with 100+ live hosts.
**Steps:** Scan.
**Expected:** Scan completes within `2 × timeout` seconds; GUI responsive
throughout.
**Pass criteria:** No GUI freeze; database writes complete without locking.

### Test 12.2 - Long-running monitoring
**Steps:** Enable monitoring; leave for 24 hours.
**Expected:** Memory growth < 50 MB; no crashes; events logged correctly.
**Pass criteria:** Process still alive; database size reasonable (< 50 MB).

---

## Manual Test Execution Log

| Test ID | Date | Tester | Result | Notes |
|---------|------|--------|--------|-------|
| 1.1     |      |        |        |       |
| 2.1     |      |        |        |       |
| 3.1     |      |        |        |       |
| 4.1     |      |        |        |       |
| 5.1     |      |        |        |       |
| 6.1     |      |        |        |       |
| 7.1     |      |        |        |       |
| 8.1     |      |        |        |       |
| 9.1     |      |        |        |       |
| 10.1    |      |        |        |       |
| 11.1    |      |        |        |       |

---

## Notes for Features Requiring Additional Permissions

- **ARP discovery:** Requires `root` or `CAP_NET_RAW`. Without it, GRID
  falls back to ICMP, which has reduced accuracy (no MAC, no vendor).
- **Hostname resolution:** Uses `gethostbyaddr` which may require DNS
  access. On isolated networks, hostnames will be empty.
- **Wireless interface detection:** Reads `/sys/class/net/<name>/wireless`
  to detect Wi-Fi adapters. Read-only; no special permissions required.
- **Gateway detection:** Reads `/proc/net/route` on Linux. Read-only;
  no special permissions required.

---

GRID Testing Documentation - Version 1.1.0
