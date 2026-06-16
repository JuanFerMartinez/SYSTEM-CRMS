from __future__ import annotations

from monitoring_app.services.monitoring_services import ControllerMonitoringService
from monitoring_app.views.monitoring_views import MonitoringConsoleView


class MonitoringController:
    def __init__(self, controller_monitoring_service: ControllerMonitoringService) -> None:
        self.controller_monitoring_service = controller_monitoring_service

    def show_all(self) -> None:
        # Console monitoring prints each controller endpoint in sequence to make
        # manual inspection easy during demos or grading.
        MonitoringConsoleView.render("ROUTERS", self.controller_monitoring_service.get_routers())
        MonitoringConsoleView.render("TOPOLOGY", self.controller_monitoring_service.get_topology())
        MonitoringConsoleView.render("ROUTES", self.controller_monitoring_service.get_routes())
        MonitoringConsoleView.render("METRICS", self.controller_monitoring_service.get_metrics())
        MonitoringConsoleView.render("EVENTS", self.controller_monitoring_service.get_events())
        MonitoringConsoleView.render("ALERTS", self.controller_monitoring_service.get_alerts())
