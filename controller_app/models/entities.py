from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Router:
    # These dataclasses describe the domain entities used by the controller,
    # even though the current runtime mostly passes dictionaries between layers.
    id: int | None
    name: str
    ip_address: str
    status: str
    last_seen: datetime | None = None
    created_at: datetime | None = None


@dataclass
class RouterInterface:
    id: int | None
    router_id: int
    ip_address: str
    subnet: str
    interface_name: str
    is_active: bool
    created_at: datetime | None = None


@dataclass
class Link:
    # A link is directional in the stored model: source and target are kept as
    # explicit fields because forwarding rules are generated hop by hop.
    id: int | None
    source_router_id: int
    source_interface_id: int | None
    target_router_id: int | None
    target_interface_id: int | None
    cost: int
    status: str
    created_at: datetime | None = None


@dataclass
class Route:
    # The current code stores a path as comma-separated router ids in MySQL.
    id: int | None
    source_router_id: int
    destination_router_id: int
    path: str
    cost: int
    created_at: datetime | None = None


@dataclass
class ForwardingRule:
    id: int | None
    router_id: int
    destination: str
    next_hop: str
    interface_id: int
    metric: int
    created_at: datetime | None = None
    is_active: bool = True


@dataclass
class RouterStatus:
    id: int | None
    router_id: int
    cpu_usage: float
    memory_usage: float
    latency_ms: int
    packet_loss: float
    timestamp: datetime | None = None


@dataclass
class Event:
    id: int | None
    type: str
    severity: str
    message: str
    router_id: int | None
    created_at: datetime | None = None
    is_resolved: bool = False


@dataclass
class Alert:
    id: int | None
    event_id: int
    message: str
    acknowledged: bool = False
    created_at: datetime | None = None
    ack_at: datetime | None = None


@dataclass
class Policy:
    id: int | None
    name: str
    description: str
    created_at: datetime | None = None


@dataclass
class TopologySnapshot:
    # Snapshots are used to keep a historical trace of major topology changes
    # and to feed replay-like behavior in the dashboard.
    id: int | None
    name: str
    description: str
    created_at: datetime | None = None
