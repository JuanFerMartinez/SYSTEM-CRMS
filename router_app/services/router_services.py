from __future__ import annotations

import random
import socket
from datetime import datetime
from dataclasses import dataclass, field
from typing import Any

from shared.json_protocol import build_message, decode_message, utc_timestamp
from shared.networking import send_tcp_message, send_udp_message


@dataclass
class RouterMemoryState:
    # This dataclass groups the router's runtime state so services can share it
    # without introducing persistence or a DI framework.
    interfaces: list[dict[str, Any]] = field(default_factory=list)
    neighbors: list[dict[str, Any]] = field(default_factory=list)
    routing_table: list[dict[str, Any]] = field(default_factory=list)
    forwarding_table: list[dict[str, Any]] = field(default_factory=list)
    received_rules: list[dict[str, Any]] = field(default_factory=list)
    packet_log: list[dict[str, Any]] = field(default_factory=list)
    local_metrics: dict[str, Any] = field(default_factory=dict)
    status_log: list[dict[str, Any]] = field(default_factory=list)
    controller_session: dict[str, Any] = field(default_factory=dict)


def db_timestamp() -> str:
    # Router reports use a DB-friendly string format because the controller
    # persists the state it receives from routers.
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


class SecurityService:
    def build_register_payload(self, router_config: dict[str, Any]) -> dict[str, Any]:
        # Router registration sends only identity and UDP ingress data. Local
        # interfaces and neighbors are sent later in TOPOLOGY_UPDATE.
        return {
            "router_id": router_config["id"],
            "ip_address": router_config["management_ip"],
            "udp_host": router_config["udp_host"],
            "udp_port": router_config["udp_port"],
        }

    def build_topology_payload(self, router_config: dict[str, Any]) -> dict[str, Any]:
        return {
            "router_id": router_config["id"],
            "interfaces": router_config["interfaces"],
            "neighbors": router_config["neighbors"],
        }


class NeighborService:
    def __init__(self, router_config: dict[str, Any], state: RouterMemoryState) -> None:
        self.router_config = router_config
        self.state = state

    def initialize_local_topology(self) -> None:
        # Routers bootstrap their in-memory local view from config files.
        self.state.interfaces = [dict(interface) for interface in self.router_config["interfaces"]]
        self.state.neighbors = [dict(neighbor) for neighbor in self.router_config["neighbors"]]

    def get_neighbors(self) -> list[dict[str, Any]]:
        return self.state.neighbors

    def resolve_neighbor_endpoint(self, next_hop_ip: str) -> dict[str, Any] | None:
        for neighbor in self.state.neighbors:
            if neighbor["neighbor_ip"] == next_hop_ip:
                return neighbor
        return None

    def resolve_local_interface(self, next_hop_ip: str) -> dict[str, Any] | None:
        for neighbor in self.state.neighbors:
            if neighbor["neighbor_ip"] == next_hop_ip:
                return self.find_interface(neighbor["local_interface"])
        return None

    def find_interface(self, interface_name: str) -> dict[str, Any] | None:
        for interface in self.state.interfaces:
            if interface["name"] == interface_name:
                return interface
        return None

    def get_local_loopback(self) -> dict[str, Any]:
        for interface in self.state.interfaces:
            if interface["type"] == "loopback":
                return interface
        raise ValueError("A loopback interface is required in router_app/configs/*.json")


class RouteInstallService:
    def __init__(self, state: RouterMemoryState, neighbor_service: NeighborService) -> None:
        self.state = state
        self.neighbor_service = neighbor_service

    def install_rules(self, rules: list[dict[str, Any]]) -> dict[str, Any]:
        # The router validates each received rule against its local interfaces
        # before exposing it in routing_table and forwarding_table.
        installed_count = 0
        rejected_count = 0
        new_received_rules: list[dict[str, Any]] = []
        new_routing_table: list[dict[str, Any]] = []
        new_forwarding_table: list[dict[str, Any]] = []

        for rule in rules:
            interface = self.neighbor_service.resolve_local_interface(rule["next_hop"])
            installed = interface is not None
            new_received_rules.append(
                {
                    "rule_id_controller": str(rule["id"]),
                    "type": "rule",
                    "payload": dict(rule),
                    "received_at": db_timestamp(),
                    "installed": installed,
                }
            )
            if not installed:
                rejected_count += 1
                continue
            installed_count += 1
            new_routing_table.append(
                {
                    "destination": rule["destination"],
                    "prefix_length": 32,
                    "next_hop": rule["next_hop"],
                    "metric": rule["metric"],
                    "source": "controller",
                    "installed_at": db_timestamp(),
                    "is_active": True,
                }
            )
            new_forwarding_table.append(
                {
                    "destination": rule["destination"],
                    "prefix_length": 32,
                    "next_hop": rule["next_hop"],
                    "interface_name": interface["name"],
                    "action": "forward",
                    "installed_at": db_timestamp(),
                    "is_active": True,
                }
            )

        self.state.received_rules.clear()
        self.state.received_rules.extend(new_received_rules)
        self.state.routing_table.clear()
        self.state.routing_table.extend(new_routing_table)
        self.state.forwarding_table.clear()
        self.state.forwarding_table.extend(new_forwarding_table)
        return {"installed_rules": installed_count, "rejected_rules": rejected_count}


class ForwardingService:
    def __init__(
        self,
        state: RouterMemoryState,
        neighbor_service: NeighborService,
        packet_io_service: "PacketIOService | None" = None,
    ) -> None:
        self.state = state
        self.neighbor_service = neighbor_service
        self.packet_io_service = packet_io_service

    def attach_packet_io_service(self, packet_io_service: "PacketIOService") -> None:
        self.packet_io_service = packet_io_service

    def process_packet(self, message: dict[str, Any], sender_address: tuple[str, int] | None = None) -> None:
        # Packets are either delivered locally to the loopback destination or
        # forwarded hop by hop using the in-memory forwarding table.
        destination_ip = message["payload"]["destination_ip"]
        source_ip = message["payload"]["source_ip"]
        local_loopback = self.neighbor_service.get_local_loopback()
        if destination_ip == local_loopback["ip_address"]:
            self._log_packet(source_ip, destination_ip, None, None, "forwarded", message)
            if self.packet_io_service:
                delivered = build_message(
                    "PACKET_DELIVERED",
                    local_loopback["ip_address"],
                    source_ip,
                    {
                        "delivered_by": self.neighbor_service.router_config["id"],
                        "payload": message["payload"].get("payload", {}),
                    },
                )
                client_host = message["payload"].get("client_host")
                client_port = message["payload"].get("client_port")
                if client_host and client_port:
                    self.packet_io_service.forward_packet(client_host, client_port, delivered)
                elif sender_address:
                    self.packet_io_service.reply_udp(sender_address, delivered)
            return

        forwarding_entry = self._find_forwarding_entry(destination_ip)
        if forwarding_entry is None:
            self._log_packet(source_ip, destination_ip, None, None, "dropped", message)
            return

        if self.packet_io_service is None:
            raise RuntimeError("PacketIOService is not attached")

        neighbor_endpoint = self.neighbor_service.resolve_neighbor_endpoint(forwarding_entry["next_hop"])
        if neighbor_endpoint is None:
            self._log_packet(source_ip, destination_ip, None, forwarding_entry["interface_name"], "dropped", message)
            return

        forward_message = build_message(
            "FORWARD_PACKET",
            self.neighbor_service.router_config["id"],
            neighbor_endpoint["neighbor_id"],
            message["payload"],
        )
        self.packet_io_service.forward_packet(
            neighbor_endpoint["udp_host"],
            neighbor_endpoint["udp_port"],
            forward_message,
        )
        self._log_packet(source_ip, destination_ip, None, forwarding_entry["interface_name"], "forwarded", message)

    def _find_forwarding_entry(self, destination_ip: str) -> dict[str, Any] | None:
        for entry in self.state.forwarding_table:
            if entry["destination"] == destination_ip and entry.get("is_active", True):
                return entry
        return None

    def _log_packet(
        self,
        source_ip: str,
        destination_ip: str,
        in_interface_name: str | None,
        out_interface_name: str | None,
        result: str,
        message: dict[str, Any],
    ) -> None:
        self.state.packet_log.append(
            {
                "src_ip": source_ip,
                "dst_ip": destination_ip,
                "protocol": "UDP",
                "size_bytes": len(str(message["payload"]).encode("utf-8")),
                "in_interface_name": in_interface_name,
                "out_interface_name": out_interface_name,
                "result": result,
                "timestamp": db_timestamp(),
            }
        )


class PacketIOService:
    def __init__(
        self,
        router_config: dict[str, Any],
        forwarding_service: ForwardingService,
        local_monitoring_service: "LocalMonitoringService",
    ) -> None:
        self.router_config = router_config
        self.forwarding_service = forwarding_service
        self.local_monitoring_service = local_monitoring_service
        self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def start_udp_server(self) -> None:
        # The router accepts both DATA_PACKET from the traffic client and
        # FORWARD_PACKET from peer routers through the same UDP socket.
        self.udp_socket.bind((self.router_config["udp_host"], self.router_config["udp_port"]))
        while True:
            try:
                data, address = self.udp_socket.recvfrom(65535)
                message = decode_message(data)
                self.forwarding_service.process_packet(message, address)
            except Exception as error:
                self.local_monitoring_service.log_status("down", f"UDP error: {error}")

    def forward_packet(self, host: str, port: int, message: dict[str, Any]) -> None:
        send_udp_message(self.udp_socket, host, port, message)

    def reply_udp(self, address: tuple[str, int], message: dict[str, Any]) -> None:
        send_udp_message(self.udp_socket, address[0], address[1], message)


class HeartbeatService:
    def __init__(
        self,
        state: RouterMemoryState,
        local_monitoring_service: "LocalMonitoringService",
        router_id: str,
        controller_id: str,
    ) -> None:
        self.state = state
        self.local_monitoring_service = local_monitoring_service
        self.router_id = router_id
        self.controller_id = controller_id

    def send_heartbeat(self, tcp_connection: Any) -> None:
        heartbeat = build_message("HEARTBEAT", self.router_id, self.controller_id, {})
        send_tcp_message(tcp_connection, heartbeat)
        self.state.controller_session["last_seen"] = utc_timestamp()

    def send_status_report(self, tcp_connection: Any) -> None:
        # The status report is the router's full observable snapshot at that
        # moment: metrics plus local tables and packet/status logs.
        metrics = self.local_monitoring_service.collect_metrics()
        report_payload = {
            **metrics,
            "controller_session": dict(self.state.controller_session),
            "packet_log": list(self.state.packet_log),
            "routing_table": list(self.state.routing_table),
            "forwarding_table": list(self.state.forwarding_table),
            "received_rules": list(self.state.received_rules),
            "status_log": list(self.state.status_log),
        }
        report = build_message("STATUS_REPORT", self.router_id, self.controller_id, report_payload)
        send_tcp_message(tcp_connection, report)
        self.state.controller_session["last_seen"] = utc_timestamp()


class LocalMonitoringService:
    def __init__(self, state: RouterMemoryState) -> None:
        self.state = state

    def collect_metrics(self) -> dict[str, Any]:
        # Metrics are simulated from local state size and random variation; they
        # are suitable for demos, not for real performance measurement.
        routes_count = len(self.state.routing_table)
        forwarding_count = len(self.state.forwarding_table)
        packet_log_size = len(self.state.packet_log)
        metrics = {
            "cpu_usage": round(min(95.0, 10 + routes_count * 2 + random.uniform(0, 5)), 2),
            "memory_usage": round(min(95.0, 15 + forwarding_count * 1.5 + random.uniform(0, 5)), 2),
            "latency_ms": max(1, int(1 + random.uniform(0, 10))),
            "packet_loss": round(min(50.0, packet_log_size * 0.1), 2),
            "timestamp": db_timestamp(),
        }
        self.state.local_metrics.clear()
        self.state.local_metrics.update(metrics)
        return dict(self.state.local_metrics)

    def get_local_state(self) -> dict[str, Any]:
        return {
            "metrics": dict(self.state.local_metrics),
            "packet_log": list(self.state.packet_log),
            "routing_table": list(self.state.routing_table),
            "forwarding_table": list(self.state.forwarding_table),
            "received_rules": list(self.state.received_rules),
            "status_log": list(self.state.status_log),
        }

    def log_status(self, status: str, message: str) -> None:
        self.state.status_log.append(
            {
                "status": status,
                "message": message,
                "timestamp": db_timestamp(),
            }
        )
