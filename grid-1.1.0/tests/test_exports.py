"""Integration tests for all five export formats with dual-MAC fields."""
import json
import sys
from pathlib import Path
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grid.database.models import Device, NetworkEvent
from grid.export.csv_export import CSVExporter
from grid.export.excel_export import ExcelExporter
from grid.export.html_report import HTMLReporter
from grid.export.json_export import JSONExporter
from grid.export.pdf_report import PDFReporter


def _sample_devices():
    verified = Device(
        id=1, mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10", hostname="kali-box",
        vendor="Acme Corp", device_type="Desktop", os_guess="Linux",
        is_trusted=True, is_online=True, label="My Workstation",
        current_mac="aa:bb:cc:dd:ee:01", permanent_mac="aa:bb:cc:dd:ee:01",
        permanent_mac_source="ethtool", permanent_mac_verified=True,
        mac_observed=True, mac_type="Permanent",
        detection_method="arp", network_interface="eth0",
    )
    randomized = Device(
        id=2, mac="c2:11:22:33:44:55", ip="192.168.1.20", hostname="android-phone",
        device_type="Phone", os_guess="Android",
        current_mac="c2:11:22:33:44:55", permanent_mac="",
        mac_observed=True, mac_type="Randomized (suspected)",
        detection_method="arp", network_interface="wlan0",
    )
    nomac = Device(
        id=3, mac="unavailable:192.168.1.30", ip="192.168.1.30", hostname="quiet-host",
        current_mac="", mac_observed=False, mac_type="Unknown",
        detection_method="icmp", network_interface="eth0",
    )
    return [verified, randomized, nomac]


def _sample_events():
    return [
        NetworkEvent(
            event_type="mac_change", severity="warning",
            message="MAC address change for kali-box: aa:bb:cc:dd:ee:01 -> 9a:bb:cc:dd:ee:09",
            mac="9a:bb:cc:dd:ee:09", ip="192.168.1.10",
        ),
    ]


class TestCSV:
    def test_headers_and_content(self, tmp_path):
        path = tmp_path / "devices.csv"
        CSVExporter.export_devices(_sample_devices(), path)
        content = path.read_text(encoding="utf-8")
        assert "Current MAC" in content
        assert "Original (Permanent) MAC" in content
        assert "MAC Type" in content
        assert "Verification" in content
        assert "Randomized (suspected)" in content
        assert "Not Available" in content  # honest placeholder for missing MACs
        assert "Not available remotely" in content  # remote-device placeholder
        assert "ethtool" in content
        rows = content.strip().split("\n")
        assert len(rows) == 4  # header + 3 devices


class TestJSON:
    def test_full_report_mac_summary(self, tmp_path):
        path = tmp_path / "report.json"
        JSONExporter.export_full_report(_sample_devices(), _sample_events(), path)
        data = json.loads(path.read_text(encoding="utf-8"))
        summary = data["mac_summary"]
        assert summary["permanent_mac_verified"] == 1
        assert summary["permanent_mac_not_available"] == 2
        assert summary["randomized_suspected"] == 1
        assert summary["current_mac_not_observed"] == 1
        assert "never generates" in summary["policy"]
        device = data["devices"][1]
        assert device["permanent_mac_display"] == "Not available remotely"
        assert device["verification"] == "Unavailable"


class TestHTML:
    def test_report_contains_dual_mac_sections(self, tmp_path):
        path = tmp_path / "report.html"
        HTMLReporter.generate(_sample_devices(), _sample_events(), path)
        html = path.read_text(encoding="utf-8")
        assert "Dual MAC Address Analysis" in html
        assert "Original MAC" in html
        assert "not-available" in html
        assert "pill-randomized" in html
        assert "never generates or guesses" in html


class TestPDF:
    def test_report_renders(self, tmp_path):
        path = tmp_path / "report.pdf"
        PDFReporter.generate(_sample_devices(), _sample_events(), path)
        raw = path.read_bytes()
        assert raw.startswith(b"%PDF")
        assert len(raw) > 2000


class TestExcel:
    def test_workbook_sheets_and_columns(self, tmp_path):
        path = tmp_path / "report.xlsx"
        ExcelExporter.export_full_report(_sample_devices(), _sample_events(), path)
        assert zipfile.is_zipfile(path)

        from openpyxl import load_workbook
        wb = load_workbook(str(path))
        assert wb.sheetnames == ["Devices", "MAC Summary", "Events"]

        ws = wb["Devices"]
        headers = [c.value for c in ws[4]]
        assert "Current MAC" in headers
        assert "Original (Permanent) MAC" in headers
        assert "MAC Type" in headers
        assert "Verification" in headers
        assert "Detection Method" in headers
        assert "Network Interface" in headers

        # Find the randomized device row and check the honest placeholders
        values = list(ws.values)
        mac_col = headers.index("Original (Permanent) MAC") + 1
        placeholder_found = False
        for row in values[4:]:
            if row and row[mac_col - 1] == "Not available remotely":
                placeholder_found = True
        assert placeholder_found

        summary = wb["MAC Summary"]
        summary_text = "\n".join(str(r[0]) for r in summary.values if r and r[0])
        assert "Permanent MAC verified" in summary_text
        assert "never generates or guesses" in summary_text or \
            any("never generates" in str(cell.value) for row in summary.values for cell in row if cell)

    def test_missing_openpyxl_raises_export_error(self, tmp_path, monkeypatch):
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "openpyxl":
                raise ImportError("No module named 'openpyxl'")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        from grid.core.errors import ExportError
        try:
            ExcelExporter.export_devices([], tmp_path / "x.xlsx")
            raised = False
        except ExportError:
            raised = True
        assert raised
