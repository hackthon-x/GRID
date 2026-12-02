"""GUI views: dashboard, inventory, topology, analytics, notifications, reports, settings."""

from grid.gui.views.dashboard import DashboardView
from grid.gui.views.inventory import InventoryView
from grid.gui.views.topology import TopologyView as TopologyViewPage
from grid.gui.views.analytics import AnalyticsView
from grid.gui.views.notifications import NotificationsView
from grid.gui.views.reports import ReportsView
from grid.gui.views.settings import SettingsView

__all__ = [
    "DashboardView",
    "InventoryView",
    "TopologyViewPage",
    "AnalyticsView",
    "NotificationsView",
    "ReportsView",
    "SettingsView",
]
