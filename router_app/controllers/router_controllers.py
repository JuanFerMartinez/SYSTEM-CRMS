from __future__ import annotations

from typing import Any

from router_app.services.router_services import (
    ForwardingService,
    HeartbeatService,
    LocalMonitoringService,
    NeighborService,
    RouteInstallService,
    SecurityService,
)
from router_app.views.router_views import CLIConsoleView, ConfigurationView, LocalMetricsView, LocalTablesView
from shared.json_protocol import build_message


class RouteReceiverController:
    def __init__(
        self,
        route_install_service: RouteInstallService,
        local_monitoring_service: LocalMonitoringService,
        router_id: str,
        controller_id: str,
    ) -> None:
        self.route_install_service = route_install_service
        self.local_monitoring_service = local_monitoring_service
        self.router_id = router_id
        self.controller_id = controller_id

    def receive_rules(self, rules: list[dict[str, Any]]) -> dict[str, Any]:
        # The ACK echoes the router's installed state so the controller can
        # persist what this router accepted in memory.
        install_result = self.route_install_service.install_rules(rules)
        state = self.local_monitoring_service.get_local_state()
        return build_message(
            "ROUTE_RULES_ACK",
            self.router_id,
            self.controller_id,
            {
                **install_result,
                "received_rules": state["received_rules"],
                "routing_table": state["routing_table"],
                "forwarding_table": state["forwarding_table"],
                "status_log": state["status_log"],
            },
        )


class TableManagerController:
    def __init__(self, local_monitoring_service: LocalMonitoringService) -> None:
        self.local_monitoring_service = local_monitoring_service

    def get_tables(self) -> dict[str, Any]:
        state = self.local_monitoring_service.get_local_state()
        return LocalTablesView.render(state["routing_table"], state["forwarding_table"])


class ForwardingController:
    def __init__(self, forwarding_service: ForwardingService) -> None:
        self.forwarding_service = forwarding_service

    def handle_packet(self, message: dict[str, Any], sender_address: tuple[str, int] | None = None) -> None:
        self.forwarding_service.process_packet(message, sender_address)


class NeighborController:
    def __init__(self, neighbor_service: NeighborService) -> None:
        self.neighbor_service = neighbor_service

    def initialize_neighbors(self) -> None:
        self.neighbor_service.initialize_local_topology()

    def get_neighbors(self) -> list[dict[str, Any]]:
        return self.neighbor_service.get_neighbors()


class TelemetryController:
    def __init__(self, heartbeat_service: HeartbeatService, local_monitoring_service: LocalMonitoringService) -> None:
        self.heartbeat_service = heartbeat_service
        self.local_monitoring_service = local_monitoring_service

    def send_heartbeat(self, tcp_connection: Any) -> None:
        self.heartbeat_service.send_heartbeat(tcp_connection)

    def send_status_report(self, tcp_connection: Any) -> None:
        self.heartbeat_service.send_status_report(tcp_connection)

    def get_metrics(self) -> dict[str, Any]:
        return LocalMetricsView.render(self.local_monitoring_service.get_local_state()["metrics"])


class ConfigController:
    def __init__(self, security_service: SecurityService, router_config: dict[str, Any], controller_id: str) -> None:
        self.security_service = security_service
        self.router_config = router_config
        self.controller_id = controller_id

    def build_register_message(self) -> dict[str, Any]:
        payload = self.security_service.build_register_payload(self.router_config)
        return build_message("REGISTER_ROUTER", self.router_config["id"], self.controller_id, payload)

    def build_topology_update_message(self) -> dict[str, Any]:
        # Topology update is the router's local view only; the global graph is
        # reconstructed by the controller from all routers' updates.
        payload = self.security_service.build_topology_payload(self.router_config)
        return build_message("TOPOLOGY_UPDATE", self.router_config["id"], self.controller_id, payload)

    def get_configuration(self) -> dict[str, Any]:
        return ConfigurationView.render(self.router_config)


class RouterCLI:
    def __init__(
        self,
        table_manager_controller: TableManagerController,
        telemetry_controller: TelemetryController,
        config_controller: ConfigController,
        neighbor_controller: NeighborController,
    ) -> None:
        self.table_manager_controller = table_manager_controller
        self.telemetry_controller = telemetry_controller
        self.config_controller = config_controller
        self.neighbor_controller = neighbor_controller

    def show_console(self) -> None:
        CLIConsoleView.print_message(str(self.config_controller.get_configuration()))
        CLIConsoleView.print_message(str(self.neighbor_controller.get_neighbors()))
        CLIConsoleView.print_message(str(self.table_manager_controller.get_tables()))
        CLIConsoleView.print_message(str(self.telemetry_controller.get_metrics()))
