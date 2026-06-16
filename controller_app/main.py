from __future__ import annotations

import argparse
import socket
import threading

import uvicorn

from controller_app.api.app_factory import create_api
from controller_app.controllers.controller_controllers import (
    APIController,
    AuthController,
    ControllerCLI,
    DashboardController,
    EventController,
    ForwardingRuleController,
    PolicySecurityController,
    RouteController,
    TelemetryController,
    TopologyController,
)
from controller_app.dao.controller_daos import (
    AlertDAO,
    ControllerSessionDAO,
    EventDAO,
    ForwardingRuleDAO,
    ForwardingTableStateDAO,
    InterfaceDAO,
    LinkDAO,
    LocalMetricsDAO,
    NeighborDAO,
    PacketLogDAO,
    PolicyDAO,
    ReceivedRuleDAO,
    RouteDAO,
    RouterDAO,
    RouterStatusDAO,
    RoutingTableDAO,
    StatusLogDAO,
    TopologySnapshotDAO,
)
from controller_app.services.controller_services import (
    DashboardService,
    EventAndStateService,
    ForwardingRuleGenerationService,
    LinkManagementService,
    MaintenanceService,
    PolicyService,
    RouteComputationService,
    RouteDistributionService,
    SecurityService,
    TelemetryService,
    TopologyService,
)
from shared.config_loader import get_controller_config, load_config
from shared.database import MySQLConnectionFactory
from shared.json_protocol import build_message
from shared.networking import create_server_ssl_context, receive_tcp_message, send_tcp_message
from controller_app.web.web_controller import create_web_app


class ControllerApplication:
    def __init__(self, config_path: str | None = None) -> None:
        self.config = load_config(config_path)
        self.controller_config = get_controller_config(self.config)
        self.connection_factory = MySQLConnectionFactory(self.controller_config["database"])
        self._build_layers()

    def _build_layers(self) -> None:
        # The controller is composed manually so the boundary between DAO,
        # services and controllers stays explicit for students reading the code.
        controller_id = self.controller_config["id"]
        router_dao = RouterDAO(self.connection_factory)
        interface_dao = InterfaceDAO(self.connection_factory)
        neighbor_dao = NeighborDAO(self.connection_factory)
        link_dao = LinkDAO(self.connection_factory)
        route_dao = RouteDAO(self.connection_factory)
        forwarding_rule_dao = ForwardingRuleDAO(self.connection_factory)
        router_status_dao = RouterStatusDAO(self.connection_factory)
        event_dao = EventDAO(self.connection_factory)
        alert_dao = AlertDAO(self.connection_factory)
        policy_dao = PolicyDAO(self.connection_factory)
        snapshot_dao = TopologySnapshotDAO(self.connection_factory)
        controller_session_dao = ControllerSessionDAO(self.connection_factory)
        local_metrics_dao = LocalMetricsDAO(self.connection_factory)
        packet_log_dao = PacketLogDAO(self.connection_factory)
        routing_table_dao = RoutingTableDAO(self.connection_factory)
        forwarding_table_state_dao = ForwardingTableStateDAO(self.connection_factory)
        received_rule_dao = ReceivedRuleDAO(self.connection_factory)
        status_log_dao = StatusLogDAO(self.connection_factory)

        self.security_service = SecurityService()
        self.event_state_service = EventAndStateService(event_dao, alert_dao)
        self.topology_service = TopologyService(
            router_dao,
            interface_dao,
            neighbor_dao,
            link_dao,
            snapshot_dao,
            self.event_state_service,
        )
        self.route_computation_service = RouteComputationService(
            router_dao,
            route_dao,
            self.topology_service,
            self.event_state_service,
        )
        self.forwarding_rule_generation_service = ForwardingRuleGenerationService(
            router_dao,
            interface_dao,
            link_dao,
            route_dao,
            forwarding_rule_dao,
            self.event_state_service,
        )
        self.route_distribution_service = RouteDistributionService(
            router_dao,
            self.forwarding_rule_generation_service,
            self.security_service,
            self.event_state_service,
            controller_id,
        )
        self.maintenance_service = MaintenanceService(
            self.route_computation_service,
            self.forwarding_rule_generation_service,
            self.route_distribution_service,
        )
        self.telemetry_service = TelemetryService(
            router_dao,
            router_status_dao,
            controller_session_dao,
            local_metrics_dao,
            packet_log_dao,
            routing_table_dao,
            forwarding_table_state_dao,
            received_rule_dao,
            status_log_dao,
            self.topology_service,
            self.maintenance_service,
            self.event_state_service,
            self.controller_config["heartbeat"]["timeout_seconds"],
        )
        self.policy_service = PolicyService(policy_dao)
        self.link_management_service = LinkManagementService(self.topology_service, self.maintenance_service)
        self.dashboard_service = DashboardService(
            router_dao,
            interface_dao,
            link_dao,
            route_dao,
            forwarding_rule_dao,
            router_status_dao,
            event_dao,
            alert_dao,
            self.topology_service,
        )

        self.auth_controller = AuthController(self.security_service, controller_id)
        self.topology_controller = TopologyController(
            self.topology_service,
            self.maintenance_service,
            self.link_management_service,
        )
        self.route_controller = RouteController(self.route_computation_service)
        self.forwarding_rule_controller = ForwardingRuleController(
            self.forwarding_rule_generation_service,
            self.route_distribution_service,
        )
        self.event_controller = EventController(self.event_state_service)
        self.telemetry_controller = TelemetryController(self.telemetry_service)
        self.dashboard_controller = DashboardController(self.dashboard_service)
        self.policy_security_controller = PolicySecurityController(self.policy_service)
        self.api_controller = APIController(
            self.topology_controller,
            self.route_controller,
            self.forwarding_rule_controller,
            self.event_controller,
            self.telemetry_controller,
        )
        self.cli = ControllerCLI(
            self.topology_controller,
            self.route_controller,
            self.forwarding_rule_controller,
            self.event_controller,
            self.telemetry_controller,
        )

    def start_tcp_server(self) -> None:
        # Control-plane TCP is the entry point used by routers to register,
        # report topology and receive forwarding rules.
        ssl_context = create_server_ssl_context(self.controller_config.get("tls", {"enabled": False}))
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_socket.bind((self.controller_config["tcp_host"], self.controller_config["tcp_port"]))
        server_socket.listen()
        while True:
            client_socket, _ = server_socket.accept()
            if ssl_context is not None:
                client_socket = ssl_context.wrap_socket(client_socket, server_side=True)
            threading.Thread(target=self._handle_router_connection, args=(client_socket,), daemon=True).start()

    def _handle_router_connection(self, client_socket: socket.socket) -> None:
        router_name = None
        try:
            connection_file = client_socket.makefile("r", encoding="utf-8")
            while True:
                try:
                    message = receive_tcp_message(connection_file)
                    if message is None:
                        break
                    router_name = message["source"]
                    payload = message["payload"]
                    # Message handling is intentionally kept in the controller
                    # layer. Business decisions stay delegated to services.
                    if message["type"] == "REGISTER_ROUTER":
                        self.route_distribution_service.attach_connection(router_name, client_socket)
                        self.topology_controller.register_router_identity(payload)
                        ack_message = self.auth_controller.build_register_ack(router_name)
                        self.telemetry_service.register_session(
                            router_name,
                            self.controller_config["tcp_host"],
                            self.controller_config["tcp_port"],
                            ack_message["payload"]["session_token"],
                        )
                        self.telemetry_service.process_heartbeat(router_name)
                        send_tcp_message(client_socket, ack_message)
                    elif message["type"] == "TOPOLOGY_UPDATE":
                        self.topology_controller.register_router_topology(payload, recompute=True)
                    elif message["type"] == "HEARTBEAT":
                        self.telemetry_controller.process_heartbeat(router_name)
                    elif message["type"] == "STATUS_REPORT":
                        self.telemetry_controller.process_status_report(router_name, payload)
                    elif message["type"] == "ROUTE_RULES_ACK":
                        self.telemetry_controller.process_rules_ack(router_name, payload)
                    elif message["type"] == "LINK_COST_UPDATE":
                        self.topology_controller.update_link_cost(
                            payload["source_router"],
                            payload["target_router"],
                            int(payload["new_cost"]),
                        )
                except Exception as error:
                    self.event_state_service.record_event(
                        "ERROR",
                        "error",
                        f"TCP control-plane error for router {router_name or 'unknown'}: {error}",
                    )
                    try:
                        send_tcp_message(
                            client_socket,
                            build_message(
                                "ERROR",
                                self.controller_config["id"],
                                router_name or "unknown",
                                {"error": str(error)},
                            ),
                        )
                    except Exception:
                        pass
        finally:
            if router_name:
                # A broken TCP session is treated as a control-plane disconnect
                # so the operational topology can be updated immediately.
                self.telemetry_service.handle_router_disconnect(router_name)
                self.route_distribution_service.detach_connection(router_name)
            client_socket.close()

    def start_rest_api(self) -> None:
        app = create_api(
            self.api_controller,
            self.dashboard_controller,
            self.topology_controller,
            self.route_controller,
            self.forwarding_rule_controller,
            self.event_controller,
            self.telemetry_controller,
        )
        uvicorn.run(
            app,
            host=self.controller_config["rest_host"],
            port=self.controller_config["rest_port"],
            log_level="info",
        )

    def start_web_app(self) -> None:
        web_config = self.controller_config["web"]
        web_app = create_web_app(
            self.dashboard_service,
            self.link_management_service,
            web_config,
        )
        web_app.run(
            host=web_config["host"],
            port=web_config["port"],
            debug=web_config["debug"],
            use_reloader=False,
        )

    def start_liveness_monitor(self) -> None:
        def monitor() -> None:
            while True:
                try:
                    # Heartbeat timeout is the fallback when a router does not
                    # close its control session cleanly.
                    self.telemetry_controller.check_liveness()
                except Exception as error:
                    self.event_state_service.record_event(
                        "ERROR",
                        "error",
                        f"Liveness monitor error: {error}",
                    )
                threading.Event().wait(self.controller_config["heartbeat"]["check_interval_seconds"])

        threading.Thread(target=monitor, daemon=True).start()

    def run(self, with_cli: bool = True) -> None:
        threading.Thread(target=self.start_tcp_server, daemon=True).start()
        threading.Thread(target=self.start_rest_api, daemon=True).start()
        threading.Thread(target=self.start_web_app, daemon=True).start()
        self.start_liveness_monitor()
        if with_cli:
            threading.Thread(target=self._dashboard_loop, daemon=True).start()
            self._command_loop()
        else:
            threading.Event().wait()

    def _dashboard_loop(self) -> None:
        while True:
            self.cli.show_dashboard()
            threading.Event().wait(10)

    def _command_loop(self) -> None:
        while True:
            try:
                command_line = input("controller> ")
            except EOFError:
                threading.Event().wait(60)
                continue
            try:
                print(self.cli.run_command(command_line))
            except Exception as error:
                self.event_state_service.record_event("ERROR", "error", f"CLI error: {error}")
                print(f"CLI error: {error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CRMS Controller App")
    parser.add_argument("--config", default="controller_app/config.json")
    parser.add_argument("--no-cli", action="store_true")
    args = parser.parse_args()
    ControllerApplication(args.config).run(with_cli=not args.no_cli)


if __name__ == "__main__":
    main()
