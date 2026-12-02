# GRID 1.1.0 - Advanced Dual MAC Address Detection & Identification System

Upgrade notes and completion report for the Dual MAC Address Detection System.

**Final requirement honored:** GRID always distinguishes between a
network-visible MAC address and a verified factory-assigned permanent MAC
address. If the original MAC cannot be retrieved, GRID reports it honestly
instead of guessing: **"Not Available"** for GRID's own (local) adapters and
**"Not available remotely"** for remote devices - scanning can never reveal
a factory MAC.

---

## 1. What changed

GRID now collects, identifies, stores, and displays **two separate MAC
addresses** per device:

| Field | Meaning |
|---|---|
| **Current MAC Address** | The MAC currently visible on the network (may be randomized, spoofed, or factory-assigned). |
| **Original / Permanent MAC Address** | The factory-assigned MAC of the physical adapter, retrieved **only** through authorized sources when reliably available. |

A 1.0.1 defect is fixed as part of this upgrade: the ICMP fallback used to
*generate* a placeholder MAC (`02:00:<ip bytes>`) and display it as if it
were hardware MAC. That fabricated value is now banned. MAC-less hosts are
keyed internally as `unavailable:<ip>` and the UI reports
**"Not Available (no MAC observed)"**.

### MAC address types (devices.mac_type)

- **Permanent** - current MAC equals a verified permanent MAC.
- **Randomized (suspected)** - current MAC differs from the *verified*
  permanent MAC, or the address is locally administered with an
  unresolvable manufacturer OUI. Always labeled "(suspected)".
- **Locally Administered** - U/L bit set but with positive vendor evidence
  (virtualization OUIs, resolvable manufacturer). **Not** labeled randomized.
- **Unverified** - globally administered address observed remotely; the
  factory MAC cannot be confirmed.
- **Unknown** - no MAC observed (or multicast/broadcast garbage).

### Verification statuses

- **Verified** - permanent MAC came from a driver-level authoritative
  source (Linux `ethtool -P`, Windows `MSFT_NetAdapter.PermanentAddress`).
- **Unverified** - permanent MAC exists but from a weaker source
  (e.g. macOS `networksetup`, which only exposes the active address; an
  authorized router API whose permanent field is not marked trusted).
- **Unavailable** - nothing retrievable; the UI shows "Not Available" for
  GRID's own adapters and "Not available remotely" for remote devices
  (ARP/DHCP/DNS/OUI cannot expose a factory MAC; only an authorized
  management API can, and only when it explicitly provides the field).

### Placeholder wording (context-aware)

The permanent-MAC placeholder is honest **and** context-aware:

- **"Not Available"** - GRID's own adapters (`detection_method = local`)
  when the OS could not provide a factory MAC.
- **"Not available remotely"** - every remote device; ARP, DHCP, DNS and
  OUI lookups can never reveal a factory MAC. Only an authorized
  management API can, and only when it explicitly provides the field.
- **"Not Available (no MAC observed)"** - no MAC was seen on the network.

Implemented by `permanent_display_text()` in `grid/discovery/mac_analysis.py`,
used consistently by the Device model, Device Inventory, and the CSV / JSON /
HTML / PDF / Excel exports.

### Comparison engine

`grid/intelligence/mac_comparison.py`:

1. Compares current and verified permanent MACs (match / mismatch /
   not available), surfaced in the Device Details panel.
2. Records MAC changes over time in `mac_change_history` and emits
   `mac_change` warning events.
3. Detects duplicate current MACs answering for multiple IPs
   (`duplicate_mac` warning events) - MAC cloning, VM bridging or
   proxy-ARP. One MAC-keyed record is stored and the fact is flagged;
   no guessing about which device is "real".
4. Suspected randomization rotations: when a device goes offline and a
   different MAC reuses its IP within 24 h, an informational
   `mac_rotation_suspected` event plus a `mac_change_history` row are
   recorded. The devices are **never merged** - the link is labeled a
   suspicion (`detected_via = ip_reuse_heuristic`).

---

## 2. Detection architecture

### A. Remote network MAC detection (existing functionality, reused)

- ARP scanning (Scapy) and the unprivileged ICMP fallback - unchanged, now
  additionally reporting the scan interface per host.
- DHCP lease corroboration (`grid/discovery/dhcp_leases.py`): reads
  dnsmasq / ISC dhcpd / dhclient lease tables when the GRID host has
  authorized access to them. Leases supply **hostnames** freely; a lease
  MAC is adopted **only** for hosts where no MAC was observed (fresh
  leases only) and is never treated as permanent.
- Authorized router/AP client API (`grid/discovery/remote_sources.py`):
  disabled by default, configured in Settings. The endpoint must return a
  JSON client list. A permanent MAC is stored **only when the API
  explicitly exposes one** (`permanent_mac`, `permanent_address`,
  `hardware_mac`, `factory_mac` fields). API tokens are read from the
  `GRID_ROUTER_API_TOKEN` environment variable and never stored on disk.
- ARP, DHCP, DNS and OUI lookups are never used to derive a permanent MAC.

### B. Local permanent MAC detection (`grid/discovery/local_mac.py`)

| Platform | Method | Permanent MAC | Note |
|---|---|---|---|
| Linux | `ethtool -P <iface>` (ETHTOOL_GPERMADDR) | Verified when ethtool is installed and the driver answers | Missing ethtool / permission problems handled gracefully with an honest note |
| Windows | `Get-NetAdapter` + `Get-CimInstance ... MSFT_NetAdapter` (`PermanentAddress`) | Verified when the driver reports it | Empty value -> Not Available |
| macOS | `networksetup -listallhardwareports` | Not exposed by macOS when Private Wi-Fi Address is active | Wi-Fi randomized -> Not Available; wired/global OUI -> Unverified with note |

The GRID host itself is always inventoried as a trusted device record with
its dual MACs (detection method `local`). Its permanent MAC is attached
only when both IP and MAC of an observed host match a local adapter, so a
foreign device can never inherit this machine's factory address.

---

## 3. Modified files

**New modules**

| File | Purpose |
|---|---|
| `grid/discovery/mac_analysis.py` | MAC normalization, IEEE bit analysis, type/verification classification, verdicts |
| `grid/discovery/local_mac.py` | Platform-specific permanent MAC detection (Linux/Windows/macOS) |
| `grid/discovery/dhcp_leases.py` | DHCP lease table parsers + freshness filtering |
| `grid/discovery/remote_sources.py` | Authorized router/AP management API client |
| `grid/intelligence/mac_comparison.py` | Comparison engine, change records, duplicate + rotation detection |
| `grid/export/excel_export.py` | New Excel (XLSX) export with styled Devices / MAC Summary / Events sheets |
| `tests/` (4 files, 72 tests) | Unit + integration tests for all non-Qt logic |

**Modified files**

| File | Change |
|---|---|
| `grid/__init__.py` | Version 1.1.0 |
| `grid/core/config.py` | New `local_mac_detection`, `dhcp_lease_corroboration`, `router_api_*` keys |
| `grid/database/models.py` | Device dual-MAC fields, display helpers, `MacChangeRecord` model |
| `grid/database/migrations.py` | **Migration v3** (see below) |
| `grid/database/manager.py` | Dual-MAC upsert with verified-permanent protection, `record_mac_change`, `get_mac_change_history`, `find_duplicate_current_macs`, `count_mac_stats` |
| `grid/database/__init__.py` | Export `MacChangeRecord` |
| `grid/discovery/scanner.py` | Per-host interface, duplicate-MAC groups on `ScanResult` |
| `grid/discovery/interfaces.py` | `is_virtual` support (physical + virtual adapters) |
| `grid/discovery/__init__.py` | Export new discovery APIs |
| `grid/intelligence/engine.py` | Honest identity keys, dual-MAC enrichment, local-adapter attach, fabricated-MAC logic removed |
| `grid/intelligence/classifier.py` | No longer labels every locally administered MAC "Virtual Machine" |
| `grid/intelligence/__init__.py` | Export comparison engine |
| `grid/monitoring/workers.py` | Local-MAC attach, DHCP/API corroboration, self-device record, duplicate / mac-change / rotation events |
| `grid/monitoring/monitor.py` | Facade passes dual-MAC options to workers |
| `grid/gui/widgets/device_table.py` | New columns: Current MAC, Original MAC, MAC Type, Verification + status colors |
| `grid/gui/views/inventory.py` | Detail panel: Permanent MAC, MAC Comparison, MAC Type, Verification, Detection Source, MAC Change History |
| `grid/gui/views/dashboard.py` | "MAC Verified" stat card, topology shows current MAC |
| `grid/gui/views/reports.py` | Excel (XLSX) format option |
| `grid/gui/views/settings.py` | "Dual MAC Address Detection" settings group |
| `grid/gui/main_window.py` | Excel export wiring, MAC stats, MAC change history wiring |
| `grid/export/csv_export.py` | Dual-MAC columns |
| `grid/export/json_export.py` | Dual-MAC fields + `mac_summary` block |
| `grid/export/html_report.py` | Dual-MAC table, status pills, MAC analysis section |
| `grid/export/pdf_report.py` | Dual-MAC columns + MAC analysis summary |
| `grid/export/__init__.py` | Export `ExcelExporter` |
| `requirements.txt` | `openpyxl` (optional, for Excel) |
| `install.sh` | Adds the `ethtool` APT package |
| `README.md`, `TESTING.md` | Dual-MAC documentation and test matrix |

---

## 4. Database migration details

**Schema version 3** (`_v3_dual_mac`, applied automatically at startup
inside a transaction; a failure rolls back and GRID reports the error):

1. `devices` gains columns:
   - `current_mac TEXT DEFAULT ''`
   - `permanent_mac TEXT DEFAULT ''`
   - `mac_type TEXT DEFAULT 'Unknown'`
   - `permanent_mac_source TEXT DEFAULT ''`
   - `permanent_mac_verified INTEGER DEFAULT 0`
   - `mac_observed INTEGER DEFAULT 1`
   - `detection_method TEXT DEFAULT ''`
   - `network_interface TEXT DEFAULT ''`
2. Backfill (safe, preserves existing records):
   - Rows whose `mac` is a real MAC keep it as identity and gain
     `current_mac = mac`, `mac_observed = 1`, `mac_type = 'Unverified'`.
   - Rows keyed by the old fabricated `02:00:<ip octets>` placeholder are
     re-keyed to `unavailable:<ip>` with `mac_observed = 0`,
     `mac_type = 'Unknown'` - the generated address is never displayed.
3. New table `mac_change_history` (device_id FK with ON DELETE CASCADE,
   device_key_mac, old/new current + permanent MAC, old/new IP, mac_type,
   detected_via, verified_change, timestamp, note) plus indexes
   (`idx_macchg_device`, `idx_macchg_key`, `idx_macchg_time`,
   `idx_devices_mac_type`, `idx_devices_perm_verified`).

`first_seen` / `last_seen` already existed in v1 and are reused as-is.
Historical events, history and trusted-device rows are untouched.

**Data protection rules enforced in `upsert_device`:**

- A verified `permanent_mac` is never overwritten by empty or unverified
  values; only a new verified value may replace it, and every replacement
  is recorded.
- `detection_method` / `network_interface` are refreshed only with
  non-empty values.
- Duplicate database entries are prevented by the unique identity key.

---

## 5. Installation requirements

```bash
# APT (Kali/Debian) - install.sh now includes these
sudo apt install python3 python3-pip python3-venv build-essential \
     libpcap-dev ethtool          # ethtool enables verified permanent MACs

# Python
pip install PySide6>=6.5 scapy>=2.5 psutil>=5.9 reportlab>=4.0 openpyxl>=3.1
```

Optional components degrade gracefully when missing:

| Missing | Effect |
|---|---|
| `ethtool` | Linux permanent MAC = "Not Available" (honest note in UI) |
| `openpyxl` | Excel export raises a clear "install openpyxl" error |
| `reportlab` | PDF export raises a clear "install reportlab" error |
| scapy / root | ICMP fallback scan (MACs only via neighbor cache or DHCP leases) |

Upgrade from 1.0.1: replace the application files and start GRID; migration
v3 runs automatically. No manual database steps are required.

---

## 6. Testing results

Automated suite (this repository, `tests/`): **66 passed / 0 failed**
(Python 3.12; sqlite3, openpyxl 3.1.5, reportlab 4.4.9).

Covers: MAC normalization + IEEE bit analysis; all five MAC types and three
verification states; classification honesty rules (locally administered !=
randomized); comparison verdicts; duplicate grouping; rotation heuristic
gates; dnsmasq/ISC lease parsing + freshness; Windows PermanentAddress
shapes (string/byte-array/empty); adapter verification states; graceful
detection on unsupported platforms; router API trust rules; engine
enrichment (remote, randomized, MAC-less, local-adapter attach,
foreign-host non-inheritance, normalized identities); v2 -> v3 migration
preserving records and converting fabricated keys; verified-permanent
protection; change history; MAC statistics; all five export formats.

Manual platform matrix (GUI + hardware paths) is documented in
`TESTING.md` section 9 - it includes the ten required scenarios
(Windows Wi-Fi randomization, Windows Ethernet, Linux Wi-Fi/Ethernet,
macOS adapters, virtual adapters, Android, iPhone, unavailable permanent
MACs, rotating randomized MACs).

---

## 7. Known operating-system limitations

- **Windows:** `PermanentAddress` is only present when the miniport driver
  supports NDIS permanent address; many USB/virtual adapters do not. A
  user-set registry `NetworkAddress` override changes the *current* MAC,
  not the permanent one - GRID never treats it as factory data.
- **macOS:** There is no public API for the burned-in Wi-Fi address while
  Private Wi-Fi Address (randomization) is enabled - GRID reports
  "Not Available" for such interfaces. Wired adapters are reported as
  "Unverified" because macOS only exposes the active address.
- **Linux:** `ethtool -P` depends on driver support; some Wi-Fi drivers
  return an error or the same address as the current one. Missing ethtool
  or restricted permissions yield "Not Available" with a note - GRID never
  escalates privileges or bypasses security.
- **Remote devices (Android/iPhone/IoT):** ARP/DHCP expose only the current
  (possibly randomized) MAC. A permanent MAC for remote devices exists only
  if an authorized management API explicitly provides it.
- **Virtual adapters** (VMware/KVM/VirtualBox/Xen): ethtool usually reports
  no permanent address -> "Not Available"; their OUIs are classified
  "Locally Administered", never "Randomized".
- **ICMP fallback scans:** MACs come from the kernel neighbor cache or
  fresh DHCP leases; if neither is available the device reports
  "Not Available (no MAC observed)" instead of a placeholder.

---

## 8. How to verify both MAC addresses

1. **This machine (verified permanent):**
   - Linux: `ethtool -P <iface>` must match GRID's "Permanent MAC Address".
   - Windows: `Get-CimInstance -Namespace root/standardcimv2 -ClassName
     MSFT_NetAdapter | Select-Object Name, PermanentAddress`.
   - macOS: System Information > Network. (Wi-Fi + Private MAC = Not
     Available in GRID, by design.)
   - In GRID: Device Inventory -> the trusted "GRID host" row ->
     Verification = **Verified**, MAC Comparison = **MATCH** (or MISMATCH
     while randomization is active).
2. **Randomized remote device:** enable MAC randomization on a phone,
   scan: Current MAC is the random address, Original MAC = "Not Available",
   MAC Type = "Randomized (suspected)". Disable randomization (or join with
   device default): MAC Type becomes "Unverified" with the real OUI vendor.
3. **MAC change over time:** toggle randomization between scans on the
   same network -> Notifications shows `mac_change` /
   `mac_rotation_suspected`; the Device Details "MAC Change History" panel
   lists old -> new values with timestamps.
4. **Duplicate detection:** answer ARP for a second IP (or bridge a VM) ->
   `duplicate_mac` warning appears; the inventory keeps one MAC-keyed
   record and flags the condition.
5. **Exports:** Reports -> any format (CSV/Excel/JSON/HTML/PDF) contains
   Current MAC, Original MAC, MAC Type, Verification, Detection Method,
   Permanent MAC Source, plus the honest "Not Available" placeholders and
   the policy note.
