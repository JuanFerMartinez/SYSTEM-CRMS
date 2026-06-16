from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Interface:
    # Router-side dataclasses document the intended local state shape; the
    # current router runtime itself uses in-memory dictionaries.
    id: int | None
    name: str
    ip_address: str
    interface_type: str
    is_up: bool
    created_at: datetime | None = None


@dataclass
class Neighbor:
    id: int | None
    interface_id: int
    neighbor_ip: str
    last_hello: datetime | None
    status: str
    rtt_ms: int
    created_at: datetime | None = None


@dataclass
class ControllerSession:
    id: int | None
    controller_ip: str
    controller_port: int
    session_token: str | None
    connected_at: datetime | None
    last_seen: datetime | None
    status: str


@dataclass
class LocalMetric:
    id: int | None
    session_id: int
    cpu_usage: float
    memory_usage: float
    latency_ms: int
    packet_loss: float
    timestamp: datetime | None = None


@dataclass
class PacketLog:
    id: int | None
    src_ip: str
    dst_ip: str
    protocol: str
    size_bytes: int
    in_interface_id: int | None
    out_interface_id: int | None
    result: str
    timestamp: datetime | None = None


@dataclass
class RoutingTableEntry:
    # These fields mirror the controller-provided routes once they are accepted
    # locally by the router.
    id: int | None
    destination: str
    prefix_length: int
    next_hop: str
    metric: int
    source: str
    installed_at: datetime | None = None
    is_active: bool = True


@dataclass
class ForwardingTableEntry:
    id: int | None
    destination: str
    prefix_length: int
    next_hop: str
    interface_id: int
    action: str
    installed_at: datetime | None = None
    is_active: bool = True


@dataclass
class ReceivedRule:
    id: int | None
    rule_id_controller: str
    rule_type: str
    payload: str
    received_at: datetime | None = None
    installed: bool = False


@dataclass
class StatusLog:
    # Status log entries are reported back to the controller for centralized
    # persistence and later inspection in the dashboard.
    id: int | None
    status: str
    message: str
    timestamp: datetime | None = None
