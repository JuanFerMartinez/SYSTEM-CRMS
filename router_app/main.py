from __future__ import annotations

import argparse
import socket
import threading
from time import sleep

from router_app.controllers.router_controllers import (
    ConfigController,
    ForwardingController,
    NeighborController,
    RouteReceiverController,
    RouterCLI,
    TableManagerController,
    TelemetryController,
)
from router_app.services.router_services import (
    ForwardingService,
    HeartbeatService,
    LocalMonitoringService,
    NeighborService,
    PacketIOService,
    RouteInstallService,
    RouterMemoryState,
    SecurityService,
)
from shared.config_loader import get_router_app_config, load_config
from shared.networking import create_client_ssl_context, receive_tcp_message, send_tcp_message


class RouterApplication:
    def __init__(self, config_path: str | None = None) -> None:
        self.config = load_config(config_path)
        self.router_config = get_router_app_config(self.config)
        self.router_id = self.router_config["id"]
        self.controller_id = self.router_config["controller_id"]
        self.routing_table: list[dict] = []
        self.forwarding_table: list[dict] = []
        self.received_rules: list[dict] = []
        self.packet_log: list[dict] = []
        self.local_metrics: dict = {}
        self._build_layers()

    def _build_layers(self) -> None:
        # Router state is intentionally memory-only in the current design.
        # The controller is the only persistent store in the system.
        self.state = RouterMemoryState()
        self.state.routing_table = self.routing_table
        self.state.forwarding_table = self.forwarding_table
        self.state.received_rules = self.received_rules
        self.state.packet_log = self.packet_log
        self.state.local_metrics = self.local_metrics

        self.security_service = SecurityService()
        self.neighbor_service = NeighborService(self.router_config, self.state)
        self.route_install_service = RouteInstallService(self.state, self.neighbor_service)
        self.forwarding_service = ForwardingService(self.state, self.neighbor_service)
        self.local_monitoring_service = LocalMonitoringService(self.state)
        self.packet_io_service = PacketIOService(
            self.router_config,
            self.forwarding_service,
            self.local_monitoring_service,
        )
        self.forwarding_service.attach_packet_io_service(self.packet_io_service)
        self.heartbeat_service = HeartbeatService(
            self.state,
            self.local_monitoring_service,
            self.router_id,
            self.controller_id,
        )

        self.route_receiver_controller = RouteReceiverController(
            self.route_install_service,
            self.local_monitoring_service,
            self.router_id,
            self.controller_id,
        )
        self.table_manager_controller = TableManagerController(self.local_monitoring_service)
        self.forwarding_controller = ForwardingController(self.forwarding_service)
        self.neighbor_controller = NeighborController(self.neighbor_service)
        self.telemetry_controller = TelemetryController(self.heartbeat_service, self.local_monitoring_service)
        self.config_controller = ConfigController(self.security_service, self.router_config, self.controller_id)
        self.cli = RouterCLI(
            self.table_manager_controller,
            self.telemetry_controller,
            self.config_controller,
            self.neighbor_controller,
        )

    def _connect_controller(self) -> socket.socket:
        client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tls_config = self.router_config.get("tls", {"enabled": False})
        ssl_context = create_client_ssl_context(tls_config)
        client_socket.connect((self.router_config["controller_host"], self.router_config["controller_tcp_port"]))
        if ssl_context is not None:
            client_socket = ssl_context.wrap_socket(client_socket, server_hostname=self.router_config["controller_host"])
        return client_socket

    def _listen_control_plane(self, tcp_connection: socket.socket) -> None:
        connection_file = tcp_connection.makefile("r", encoding="utf-8")
        while True:
            try:
                message = receive_tcp_message(connection_file)
                if message is None:
                    break
                # The router reacts to controller instructions but does not run
                # any route computation locally.
                if message["type"] == "REGISTER_ACK":
                    self.state.controller_session = {
                        "session_token": message["payload"]["session_token"],
                        "controller_ip": self.router_config["controller_host"],
                        "controller_port": self.router_config["controller_tcp_port"],
                        "status": "active",
                        "connected_at": message["timestamp"],
                        "last_seen": message["timestamp"],
                    }
                    send_tcp_message(tcp_connection, self.config_controller.build_topology_update_message())
                    self.local_monitoring_service.log_status("up", "REGISTER_ACK received from controller")
                elif message["type"] == "ROUTE_RULES":
                    ack = self.route_receiver_controller.receive_rules(message["payload"]["rules"])
                    send_tcp_message(tcp_connection, ack)
                    self.local_monitoring_service.log_status("up", "ROUTE_RULES installed in memory")
                elif message["type"] == "ERROR":
                    self.local_monitoring_service.log_status("down", f"Controller error: {message['payload'].get('error')}")
            except Exception as error:
                self.local_monitoring_service.log_status("down", f"TCP control error: {error}")

    def start_control_plane(self) -> None:
        # Startup order for a router: load local topology, connect by TCP,
        # register, send topology, then start heartbeat/status reporting.
        self.neighbor_controller.initialize_neighbors()
        tcp_connection = self._connect_controller()
        self.local_monitoring_service.log_status("up", "Control-plane TCP session established")
        send_tcp_message(tcp_connection, self.config_controller.build_register_message())
        threading.Thread(target=self._listen_control_plane, args=(tcp_connection,), daemon=True).start()
        heartbeat_interval = self.router_config["heartbeat_interval_seconds"]
        while True:
            try:
                if self.state.controller_session.get("session_token"):
                    self.telemetry_controller.send_heartbeat(tcp_connection)
                    self.telemetry_controller.send_status_report(tcp_connection)
            except Exception as error:
                self.local_monitoring_service.log_status("down", f"Heartbeat/status error: {error}")
            sleep(heartbeat_interval)

    def start_data_plane(self) -> None:
        # UDP forwarding is kept separate from the control-plane loop so packet
        # handling continues independently of rule distribution.
        self.packet_io_service.start_udp_server()

    def run(self, with_cli: bool = True) -> None:
        threading.Thread(target=self.start_control_plane, daemon=True).start()
        threading.Thread(target=self.start_data_plane, daemon=True).start()
        if with_cli:
            while True:
                self.cli.show_console()
                sleep(10)
        else:
            while True:
                sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(description="CRMS Router App")
    parser.add_argument("--config", default="router_app/configs/R1.json")
    parser.add_argument("--no-cli", action="store_true")
    args = parser.parse_args()
    RouterApplication(args.config).run(with_cli=not args.no_cli)


if __name__ == "__main__":
    main()
