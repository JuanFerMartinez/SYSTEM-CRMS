from __future__ import annotations

import socket
from typing import Any

from shared.json_protocol import build_message, decode_message
from shared.networking import send_udp_message


class TrafficGenerationService:
    def __init__(self, routers_config: list[dict[str, Any]]) -> None:
        self.routers_config = routers_config

    def send_packet(
        self,
        ingress_router_id: str,
        source_ip: str,
        destination_ip: str,
        payload: dict[str, Any],
    ) -> dict[str, Any] | None:
        # The client sends traffic to the ingress router over UDP and includes
        # its temporary UDP endpoint so a delivered packet can be returned.
        ingress_router = self._find_router(ingress_router_id)
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.bind(("", 0))
        udp_socket.settimeout(5)
        local_host, local_port = udp_socket.getsockname()
        packet = build_message(
            "DATA_PACKET",
            source_ip,
            ingress_router_id,
            {
                "source_ip": source_ip,
                "destination_ip": destination_ip,
                "payload": payload,
                "client_host": local_host,
                "client_port": local_port,
            },
        )
        send_udp_message(udp_socket, ingress_router["udp_host"], ingress_router["udp_port"], packet)
        try:
            data, _ = udp_socket.recvfrom(65535)
            return decode_message(data)
        except socket.timeout:
            return None
        finally:
            udp_socket.close()

    def _find_router(self, router_id: str) -> dict[str, Any]:
        for router in self.routers_config:
            if router["id"] == router_id:
                return router
        raise ValueError(f"Ingress router '{router_id}' not found in traffic_client_app/config.json")
