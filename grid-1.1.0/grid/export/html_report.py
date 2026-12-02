"""HTML report generation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List

from grid.core.errors import ExportError
from grid.core.logging import get_logger
from grid.database.models import Device, NetworkEvent
from grid import __version__, __app_full_name__

logger = get_logger("export.html")


_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>GRID Network Intelligence Report</title>
<style>
  :root {{
    --bg: #0a0e0a;
    --panel: #0f1a14;
    --accent: #00ff7f;
    --accent-soft: #1a6e3a;
    --text: #c8d4cc;
    --muted: #6b7a72;
    --warn: #ffb000;
    --crit: #ff4d4d;
    --border: #1c2a22;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px;
    font-family: 'JetBrains Mono', 'Fira Code', monospace;
    background: var(--bg); color: var(--text);
  }}
  header {{ border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 24px; }}
  h1 {{ color: var(--accent); font-size: 24px; margin: 0; letter-spacing: 2px; }}
  .meta {{ color: var(--muted); font-size: 12px; margin-top: 8px; }}
  .summary {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin: 24px 0; }}
  .card {{
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 8px; padding: 16px;
  }}
  .card .label {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 1px; }}
  .card .value {{ color: var(--accent); font-size: 28px; margin-top: 6px; font-weight: bold; }}
  h2 {{ color: var(--accent); font-size: 16px; margin-top: 32px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 12px; }}
  th {{ text-align: left; color: var(--accent); padding: 8px 10px; border-bottom: 1px solid var(--border); }}
  td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); }}
  tr:hover td {{ background: var(--panel); }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 10px; }}
  .pill-online {{ background: rgba(0,255,127,0.15); color: var(--accent); }}
  .pill-offline {{ background: rgba(255,77,77,0.15); color: var(--crit); }}
  .pill-trusted {{ background: rgba(0,255,127,0.1); color: var(--accent); }}
  .pill-unknown {{ background: rgba(255,176,0,0.15); color: var(--warn); }}
  .pill-verified {{ background: rgba(0,255,127,0.15); color: var(--accent); }}
  .pill-unverified {{ background: rgba(255,176,0,0.15); color: var(--warn); }}
  .pill-unavailable {{ background: rgba(107,122,114,0.15); color: var(--muted); }}
  .pill-permanent {{ background: rgba(0,255,127,0.15); color: var(--accent); }}
  .pill-randomized {{ background: rgba(255,77,77,0.18); color: var(--crit); }}
  .pill-locally {{ background: rgba(255,176,0,0.18); color: var(--warn); }}
  .not-available {{ color: var(--muted); font-style: italic; }}
  .severity-info {{ color: var(--accent); }}
  .severity-warning {{ color: var(--warn); }}
  .severity-critical {{ color: var(--crit); }}
  .policy {{ color: var(--muted); font-size: 11px; margin-top: 8px; }}
  footer {{ margin-top: 32px; color: var(--muted); font-size: 11px; text-align: center; }}
</style>
</head>
<body>
<header>
  <h1>GRID NETWORK INTELLIGENCE REPORT</h1>
  <div class="meta">
    Generated {generated_at} &middot; {app} v{version}
  </div>
</header>

<section class="summary">
  <div class="card"><div class="label">Total Devices</div><div class="value">{total}</div></div>
  <div class="card"><div class="label">Online</div><div class="value">{online}</div></div>
  <div class="card"><div class="label">Offline</div><div class="value">{offline}</div></div>
  <div class="card"><div class="label">Trusted</div><div class="value">{trusted}</div></div>
  <div class="card"><div class="label">Unknown</div><div class="value">{unknown}</div></div>
</section>

<h2>Dual MAC Address Analysis</h2>
<table>
  <thead>
    <tr>
      <th>Current MAC Observed</th><th>Current MAC Not Observed</th>
      <th>Permanent Verified</th><th>Permanent Unverified</th>
      <th>Permanent Not Available</th><th>Randomized (suspected)</th>
      <th>Locally Administered</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>{mac_observed}</td><td>{mac_not_observed}</td>
      <td>{perm_verified}</td><td>{perm_unverified}</td>
      <td>{perm_unavailable}</td><td>{mac_randomized}</td><td>{mac_locally}</td>
    </tr>
  </tbody>
</table>
<p class="policy">{policy}</p>

<h2>Device Inventory</h2>
<table>
  <thead>
    <tr>
      <th>Device Name</th><th>IP</th><th>Current MAC</th>
      <th>Original MAC</th><th>MAC Type</th><th>Verification</th>
      <th>Vendor</th><th>Type</th><th>Source</th>
      <th>Status</th><th>Trust</th><th>Last Seen</th>
    </tr>
  </thead>
  <tbody>
    {device_rows}
  </tbody>
</table>

<h2>Recent Events</h2>
<table>
  <thead>
    <tr><th>Timestamp</th><th>Type</th><th>Severity</th><th>Message</th><th>MAC</th><th>IP</th></tr>
  </thead>
  <tbody>
    {event_rows}
  </tbody>
</table>

<footer>
  {app} &middot; "SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK."
</footer>
</body>
</html>
"""


class HTMLReporter:
    """Generate a self-contained HTML report."""

    @staticmethod
    def _mac_type_pill(mac_type: str) -> str:
        css_map = {
            "Permanent": "pill-permanent",
            "Randomized (suspected)": "pill-randomized",
            "Locally Administered": "pill-locally",
            "Unverified": "pill-unverified",
        }
        css = css_map.get(mac_type, "pill-unavailable")
        return f'<span class="pill {css}">{mac_type}</span>'

    @staticmethod
    def _verification_pill(verification: str) -> str:
        css_map = {
            "Verified": "pill-verified",
            "Unverified": "pill-unverified",
        }
        css = css_map.get(verification, "pill-unavailable")
        return f'<span class="pill {css}">{verification}</span>'

    @staticmethod
    def generate(devices: List[Device], events: List[NetworkEvent], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            online = sum(1 for d in devices if d.is_online)
            trusted = sum(1 for d in devices if d.is_trusted)
            unknown = sum(1 for d in devices if not d.is_trusted)

            device_rows = []
            for d in devices:
                status = (
                    '<span class="pill pill-online">ONLINE</span>'
                    if d.is_online
                    else '<span class="pill pill-offline">OFFLINE</span>'
                )
                trust = (
                    '<span class="pill pill-trusted">TRUSTED</span>'
                    if d.is_trusted
                    else '<span class="pill pill-unknown">UNKNOWN</span>'
                )
                permanent_cell = (
                    d.permanent_mac
                    if d.permanent_mac
                    else f'<span class="not-available">{d.permanent_mac_display}</span>'
                )
                current_cell = (
                    d.current_mac
                    if d.mac_observed and d.current_mac
                    else '<span class="not-available">Not Available</span>'
                )
                device_rows.append(
                    f"<tr><td>{d.display_name}</td><td>{d.ip}</td><td>{current_cell}</td>"
                    f"<td>{permanent_cell}</td><td>{HTMLReporter._mac_type_pill(d.mac_type)}</td>"
                    f"<td>{HTMLReporter._verification_pill(d.verification_display)}</td>"
                    f"<td>{d.vendor or '—'}</td><td>{d.device_type}</td>"
                    f"<td>{d.detection_method or '—'}</td>"
                    f"<td>{status}</td><td>{trust}</td>"
                    f"<td>{d.last_seen}</td></tr>"
                )

            event_rows = []
            for e in events[:200]:
                event_rows.append(
                    f"<tr><td>{e.timestamp}</td><td>{e.event_type}</td>"
                    f'<td class="severity-{e.severity}">{e.severity}</td>'
                    f"<td>{e.message}</td><td>{e.mac or '—'}</td><td>{e.ip or '—'}</td></tr>"
                )

            total = len(devices)
            mac_stats = {
                "mac_observed": sum(1 for d in devices if d.mac_observed),
                "mac_not_observed": sum(1 for d in devices if not d.mac_observed),
                "perm_verified": sum(1 for d in devices if d.permanent_mac_verified),
                "perm_unverified": sum(
                    1 for d in devices if d.permanent_mac and not d.permanent_mac_verified
                ),
                "perm_unavailable": sum(1 for d in devices if not d.permanent_mac),
                "mac_randomized": sum(
                    1 for d in devices if d.mac_type == "Randomized (suspected)"
                ),
                "mac_locally": sum(
                    1 for d in devices if d.mac_type == "Locally Administered"
                ),
            }
            policy = (
                "GRID never generates or guesses permanent MAC addresses. "
                "\u201cNot Available\u201d means the factory MAC could not be "
                "retrieved through an authorized source; locally administered "
                "addresses are NOT automatically labeled randomized."
            )

            html = _HTML_TEMPLATE.format(
                generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                app=__app_full_name__,
                version=__version__,
                total=total,
                online=online,
                offline=total - online,
                trusted=trusted,
                unknown=unknown,
                **mac_stats,
                policy=policy,
                device_rows="\n    ".join(device_rows),
                event_rows="\n    ".join(event_rows),
            )
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(html)
            logger.info("HTML report written to %s", path)
            return str(path)
        except OSError as exc:
            raise ExportError(f"HTML report failed: {exc}", cause=exc) from exc
