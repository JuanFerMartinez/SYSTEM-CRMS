from __future__ import annotations

import heapq
import threading
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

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
from shared.json_protocol import build_message
from shared.networking import send_tcp_message


class SecurityService:
    def issue_session_token(self, router_id: str) -> str:
        # The project uses a lightweight token to tag control sessions; it is
        # not a full security subsystem but keeps message exchanges traceable.
        return f"session-{router_id}-{int(datetime.utcnow().timestamp())}"


class EventAndStateService:
    def __init__(self, event_dao: EventDAO, alert_dao: AlertDAO) -> None:
        self.event_dao = event_dao
        self.alert_dao = alert_dao

    def record_event(self, event_type: str, severity: str, message: str, router_id: int | None = None) -> int:
        # Alerts are derived from warning/error events so the UI and monitoring
        # tools do not need to duplicate that decision.
        event_id = self.event_dao.insert(event_type, severity, message, router_id)
        if severity in {"warning", "error"}:
            self.alert_dao.insert(event_id, message)
        return event_id

    def get_events(self) -> list[dict[str, Any]]:
        return self.event_dao.get_all()

    def get_alerts(self) -> list[dict[str, Any]]:
        return self.alert_dao.get_all()


class TelemetryService:
    def __init__(
        self,
        router_dao: RouterDAO,
        router_status_dao: RouterStatusDAO,
        controller_session_dao: ControllerSessionDAO,
        local_metrics_dao: LocalMetricsDAO,
        packet_log_dao: PacketLogDAO,
        routing_table_dao: RoutingTableDAO,
        forwarding_table_state_dao: ForwardingTableStateDAO,
        received_rule_dao: ReceivedRuleDAO,
        status_log_dao: StatusLogDAO,
        topology_service: "TopologyService",
        maintenance_service: "MaintenanceService",
        event_state_service: EventAndStateService,
        heartbeat_timeout_seconds: int,
    ) -> None:
        self.router_dao = router_dao
        self.router_status_dao = router_status_dao
        self.controller_session_dao = controller_session_dao
        self.local_metrics_dao = local_metrics_dao
        self.packet_log_dao = packet_log_dao
        self.routing_table_dao = routing_table_dao
        self.forwarding_table_state_dao = forwarding_table_state_dao
        self.received_rule_dao = received_rule_dao
        self.status_log_dao = status_log_dao
        self.topology_service = topology_service
        self.maintenance_service = maintenance_service
        self.event_state_service = event_state_service
        self.heartbeat_timeout_seconds = heartbeat_timeout_seconds

    def register_session(self, router_name: str, controller_ip: str, controller_port: int, session_token: str) -> None:
        router = self.router_dao.find_by_name(router_name)
        if router is None:
            raise ValueError(f"Router '{router_name}' is not registered")
        self.controller_session_dao.upsert_active_session(router["id"], controller_ip, controller_port, session_token)

    def close_session(self, router_name: str) -> None:
        router = self.router_dao.find_by_name(router_name)
        if router:
            self.controller_session_dao.close(router["id"])

    def handle_router_disconnect(self, router_name: str) -> None:
        router = self.router_dao.find_by_name(router_name)
        if router is None:
            return
        self.controller_session_dao.close(router["id"])
        if router["status"] == "down":
            return
        self._transition_router_down(router, "Router control session closed", "ROUTER_DOWN", "warning")

    def process_heartbeat(self, router_name: str) -> None:
        router = self.router_dao.find_by_name(router_name)
        if router:
            recovered = router["status"] == "down"
            self.router_dao.update_last_seen(router["id"], "up")
            self.controller_session_dao.touch(router["id"])
            if recovered:
                self._handle_router_recovery(router)

    def process_status_report(self, router_name: str, payload: dict[str, Any]) -> None:
        # The router reports both metrics and its in-memory operational tables.
        # The controller persists that state centrally in crms_controller.
        router = self.router_dao.find_by_name(router_name)
        if router is None:
            raise ValueError(f"Router '{router_name}' is not registered")
        recovered = router["status"] == "down"
        metrics = {
            "cpu_usage": payload["cpu_usage"],
            "memory_usage": payload["memory_usage"],
            "latency_ms": payload["latency_ms"],
            "packet_loss": payload["packet_loss"],
        }
        self.router_status_dao.insert(router["id"], metrics)
        session_token = payload.get("controller_session", {}).get("session_token")
        self.local_metrics_dao.insert(router["id"], session_token, metrics)
        self.packet_log_dao.replace_for_router(router["id"], payload.get("packet_log", []))
        self.routing_table_dao.replace_for_router(router["id"], payload.get("routing_table", []))
        self.forwarding_table_state_dao.replace_for_router(router["id"], payload.get("forwarding_table", []))
        self.received_rule_dao.replace_for_router(router["id"], payload.get("received_rules", []))
        self.status_log_dao.replace_for_router(router["id"], payload.get("status_log", []))
        self.router_dao.update_last_seen(router["id"], "up")
        self.controller_session_dao.touch(router["id"], session_token)
        if recovered:
            self._handle_router_recovery(router)
        if metrics["packet_loss"] >= 20:
            self.event_state_service.record_event(
                "PACKET_LOSS",
                "warning",
                f"High packet loss detected on {router_name}: {metrics['packet_loss']}%",
                router["id"],
            )

    def process_rules_ack(self, router_name: str, payload: dict[str, Any]) -> None:
        router = self.router_dao.find_by_name(router_name)
        if router is None:
            raise ValueError(f"Router '{router_name}' is not registered")
        recovered = router["status"] == "down"
        self.received_rule_dao.replace_for_router(router["id"], payload.get("received_rules", []))
        self.routing_table_dao.replace_for_router(router["id"], payload.get("routing_table", []))
        self.forwarding_table_state_dao.replace_for_router(router["id"], payload.get("forwarding_table", []))
        self.status_log_dao.replace_for_router(router["id"], payload.get("status_log", []))
        self.router_dao.update_last_seen(router["id"], "up")
        if recovered:
            self._handle_router_recovery(router)
        self.event_state_service.record_event(
            "ROUTE_RULES_ACK",
            "info",
            f"Router {router_name} acknowledged {payload.get('installed_rules', 0)} installed rules",
            router["id"],
        )

    def get_router_metrics(self) -> list[dict[str, Any]]:
        return self.router_status_dao.get_latest()

    def evaluate_router_liveness(self) -> list[dict[str, Any]]:
        # Liveness is computed against the router's last_seen timestamp, which
        # is refreshed by heartbeat, status reports and rule acknowledgements.
        now = datetime.utcnow()
        down_routers: list[dict[str, Any]] = []
        for router in self.router_dao.get_all():
            last_seen = router["last_seen"]
            if router["status"] == "down":
                continue
            if last_seen is None or now - last_seen > timedelta(seconds=self.heartbeat_timeout_seconds):
                down_routers.append(router)
                self._handle_router_timeout(router)
        return down_routers

    def _handle_router_timeout(self, router: dict[str, Any]) -> None:
        self._transition_router_down(router, "Router heartbeat timeout", "ROUTER_DOWN", "error")

    def _handle_router_recovery(self, router: dict[str, Any]) -> None:
        self.topology_service.rebuild_operational_links()
        self.event_state_service.record_event(
            "ROUTER_UP",
            "info",
            f"Router {router['name']} is back online",
            router["id"],
        )
        self.maintenance_service.recompute_and_distribute()

    def _transition_router_down(
        self,
        router: dict[str, Any],
        reason: str,
        event_type: str,
        severity: str,
    ) -> None:
        # A router going down has side effects beyond status: links, routes and
        # forwarding rules must all be recalculated from the active subgraph.
        self.router_dao.update_status(router["id"], "down")
        self.controller_session_dao.close(router["id"])
        self.topology_service.rebuild_operational_links()
        self.event_state_service.record_event(
            event_type,
            severity,
            f"{reason}: {router['name']}",
            router["id"],
        )
        link_summary = self.topology_service.get_router_link_status_summary(router["id"])
        self.event_state_service.record_event(
            "LINKS_DOWN_FOR_ROUTER",
            "warning",
            f"Marked {link_summary['down']} links down for router {router['name']}",
            router["id"],
        )
        self.maintenance_service.recompute_and_distribute()


class TopologyService:
    def __init__(
        self,
        router_dao: RouterDAO,
        interface_dao: InterfaceDAO,
        neighbor_dao: NeighborDAO,
        link_dao: LinkDAO,
        snapshot_dao: TopologySnapshotDAO,
        event_state_service: EventAndStateService,
    ) -> None:
        self.router_dao = router_dao
        self.interface_dao = interface_dao
        self.neighbor_dao = neighbor_dao
        self.link_dao = link_dao
        self.snapshot_dao = snapshot_dao
        self.event_state_service = event_state_service

    def get_active_routers(self) -> list[dict[str, Any]]:
        return [router for router in self.router_dao.get_all() if router["status"] == "up"]

    def get_active_router_ids(self) -> set[int]:
        return {router["id"] for router in self.get_active_routers()}

    def register_router_topology(self, router_payload: dict[str, Any]) -> dict[str, Any]:
        # Routers only send local interfaces and neighbors. The controller turns
        # those local views into a global link inventory.
        router = self.router_dao.find_by_name(router_payload["router_id"])
        if router is None:
            raise ValueError(f"Router '{router_payload['router_id']}' must be registered before TOPOLOGY_UPDATE")
        router_id = router["id"]
        self.interface_dao.replace_for_router(router_id, router_payload["interfaces"])

        resolved_neighbors = []
        for neighbor in router_payload["neighbors"]:
            source_interface = self.interface_dao.find_by_router_and_name(router_id, neighbor["local_interface"])
            resolved_neighbors.append(
                {
                    "interface_id": source_interface["id"] if source_interface else None,
                    "interface_name": neighbor["local_interface"],
                    "neighbor_router_name": neighbor["neighbor_id"],
                    "neighbor_ip": neighbor["neighbor_ip"],
                    "udp_host": neighbor["udp_host"],
                    "udp_port": neighbor["udp_port"],
                    "cost": neighbor["cost"],
                    "status": "up",
                }
            )

        self.neighbor_dao.replace_for_router(router_id, resolved_neighbors)
        self._rebuild_links_from_neighbors()
        self.snapshot_dao.insert(
            f"snapshot-{router_payload['router_id']}",
            f"Topology update received from {router_payload['router_id']}",
        )
        self.event_state_service.record_event(
            "TOPOLOGY_UPDATE",
            "info",
            f"Router {router_payload['router_id']} updated topology",
            router_id,
        )
        return {"router_db_id": router_id}

    def register_router_identity(self, router_payload: dict[str, Any]) -> dict[str, Any]:
        router_id = self.router_dao.upsert(
            router_payload["router_id"],
            router_payload["ip_address"],
            router_payload["ip_address"],
            router_payload["udp_host"],
            router_payload["udp_port"],
            "up",
        )
        self.event_state_service.record_event(
            "REGISTER_ROUTER",
            "info",
            f"Router {router_payload['router_id']} registered identity",
            router_id,
        )
        return {"router_db_id": router_id}

    def _rebuild_links_from_neighbors(self) -> None:
        # Links are reconstructed from neighbor declarations instead of being
        # mutated incrementally, which keeps the operational topology coherent.
        rebuilt_links: list[dict[str, Any]] = []
        routers_by_id = {router["id"]: router for router in self.router_dao.get_all()}
        routers_by_name = {router["name"]: router for router in routers_by_id.values()}
        for neighbor in self.neighbor_dao.get_all():
            source_interface = self.interface_dao.find_by_router_and_name(neighbor["router_id"], neighbor["interface_name"])
            source_router = routers_by_id.get(neighbor["router_id"])
            target_router = routers_by_name.get(neighbor["neighbor_router_name"])
            target_interface = self.interface_dao.find_by_ip(neighbor["neighbor_ip"])
            link_status = "down"
            if (
                neighbor.get("status", "up") == "up"
                and source_router is not None
                and source_router["status"] == "up"
                and target_router is not None
                and target_router["status"] == "up"
            ):
                link_status = "up"
            rebuilt_links.append(
                {
                    "source_router_id": neighbor["router_id"],
                    "source_interface_id": source_interface["id"] if source_interface else None,
                    "target_router_id": target_router["id"] if target_router else None,
                    "target_interface_id": target_interface["id"] if target_interface else None,
                    "cost": neighbor["cost"],
                    "status": link_status,
                }
            )
        self.link_dao.replace_all(rebuilt_links)

    def rebuild_operational_links(self) -> None:
        self._rebuild_links_from_neighbors()

    def get_router_link_status_summary(self, router_id: int) -> dict[str, int]:
        associated_links = [
            link
            for link in self.link_dao.get_all()
            if link["source_router_id"] == router_id or link["target_router_id"] == router_id
        ]
        return {
            "total": len(associated_links),
            "up": sum(1 for link in associated_links if link["status"] == "up"),
            "down": sum(1 for link in associated_links if link["status"] == "down"),
        }

    def get_topology(self) -> dict[str, Any]:
        return {
            "routers": self.router_dao.get_all(),
            "neighbors": self.neighbor_dao.get_all(),
            "links": self.link_dao.get_all(),
            "snapshots": self.snapshot_dao.get_all(),
        }

    def update_link_cost(self, source_router_name: str, target_router_name: str, new_cost: int) -> dict[str, Any]:
        source_router = self.router_dao.find_by_name(source_router_name)
        target_router = self.router_dao.find_by_name(target_router_name)
        if source_router is None or target_router is None:
            raise ValueError("Both source and target routers must exist before updating link cost")
        self.neighbor_dao.update_cost_between_routers(source_router["id"], target_router_name, new_cost)
        self.neighbor_dao.update_cost_between_routers(target_router["id"], source_router_name, new_cost)
        self._rebuild_links_from_neighbors()
        self.snapshot_dao.insert(
            f"link-cost-{source_router_name}-{target_router_name}",
            f"Updated cost between {source_router_name} and {target_router_name} to {new_cost}",
        )
        self.event_state_service.record_event(
            "LINK_COST_UPDATE",
            "warning",
            f"Link cost updated between {source_router_name} and {target_router_name}: {new_cost}",
            source_router["id"],
        )
        return {
            "source_router": source_router_name,
            "target_router": target_router_name,
            "new_cost": new_cost,
        }

    def build_graph(self) -> dict[int, list[tuple[int, int]]]:
        # Dijkstra runs only on the operational graph: active routers plus
        # active links between them.
        graph: dict[int, list[tuple[int, int]]] = defaultdict(list)
        active_router_ids = self.get_active_router_ids()
        for link in self.link_dao.get_all():
            source_router_id = link["source_router_id"]
            target_router_id = link["target_router_id"]
            if source_router_id not in active_router_ids or target_router_id not in active_router_ids:
                continue
            if link["status"] == "up" and target_router_id is not None:
                graph[source_router_id].append((target_router_id, link["cost"]))
        for router_id in active_router_ids:
            graph.setdefault(router_id, [])
        return graph


class RouteComputationService:
    def __init__(
        self,
        router_dao: RouterDAO,
        route_dao: RouteDAO,
        topology_service: TopologyService,
        event_state_service: EventAndStateService,
    ) -> None:
        self.router_dao = router_dao
        self.route_dao = route_dao
        self.topology_service = topology_service
        self.event_state_service = event_state_service

    def compute_all_routes(self) -> list[dict[str, Any]]:
        # The current implementation computes all-pairs shortest paths by
        # running Dijkstra from each active router.
        graph = self.topology_service.build_graph()
        routers = self.topology_service.get_active_routers()
        computed_routes: list[dict[str, Any]] = []
        for source_router in routers:
            distances, predecessors = self._dijkstra(graph, source_router["id"])
            for destination_router in routers:
                if destination_router["id"] == source_router["id"]:
                    continue
                if destination_router["id"] not in distances:
                    continue
                path = self._reconstruct_path(predecessors, source_router["id"], destination_router["id"])
                computed_routes.append(
                    {
                        "source_router_id": source_router["id"],
                        "destination_router_id": destination_router["id"],
                        "path": ",".join(str(node) for node in path),
                        "cost": distances[destination_router["id"]],
                    }
                )
        self.route_dao.replace_all(computed_routes)
        self.event_state_service.record_event(
            "ROUTES_COMPUTED",
            "info",
            f"Computed {len(computed_routes)} routes with Dijkstra",
        )
        return computed_routes

    def get_routes(self) -> list[dict[str, Any]]:
        active_router_ids = self.topology_service.get_active_router_ids()
        return [
            route
            for route in self.route_dao.get_all()
            if route["source_router_id"] in active_router_ids
            and route["destination_router_id"] in active_router_ids
            and all(int(node_id) in active_router_ids for node_id in route["path"].split(","))
        ]

    def _dijkstra(self, graph: dict[int, list[tuple[int, int]]], source_router_id: int) -> tuple[dict[int, int], dict[int, int]]:
        distances: dict[int, int] = {source_router_id: 0}
        predecessors: dict[int, int] = {}
        priority_queue: list[tuple[int, int]] = [(0, source_router_id)]
        while priority_queue:
            current_distance, current_router = heapq.heappop(priority_queue)
            if current_distance > distances[current_router]:
                continue
            for neighbor_router, cost in graph.get(current_router, []):
                candidate_distance = current_distance + cost
                if candidate_distance < distances.get(neighbor_router, float("inf")):
                    distances[neighbor_router] = candidate_distance
                    predecessors[neighbor_router] = current_router
                    heapq.heappush(priority_queue, (candidate_distance, neighbor_router))
        return distances, predecessors

    def _reconstruct_path(self, predecessors: dict[int, int], source_router_id: int, destination_router_id: int) -> list[int]:
        path = [destination_router_id]
        current_node = destination_router_id
        while current_node != source_router_id:
            current_node = predecessors[current_node]
            path.append(current_node)
        path.reverse()
        return path


class ForwardingRuleGenerationService:
    def __init__(
        self,
        router_dao: RouterDAO,
        interface_dao: InterfaceDAO,
        link_dao: LinkDAO,
        route_dao: RouteDAO,
        forwarding_rule_dao: ForwardingRuleDAO,
        event_state_service: EventAndStateService,
    ) -> None:
        self.router_dao = router_dao
        self.interface_dao = interface_dao
        self.link_dao = link_dao
        self.route_dao = route_dao
        self.forwarding_rule_dao = forwarding_rule_dao
        self.event_state_service = event_state_service

    def generate_forwarding_rules(self) -> list[dict[str, Any]]:
        # Global routes are converted into per-router next-hop rules by walking
        # each path hop by hop and mapping it to the source interface.
        loopbacks = self._get_router_loopbacks()
        active_router_ids = {router["id"] for router in self.router_dao.get_all() if router["status"] == "up"}
        links = self.link_dao.get_all()
        link_index = {
            (link["source_router_id"], link["target_router_id"]): link
            for link in links
            if link["status"] == "up"
            and link["source_router_id"] in active_router_ids
            and link["target_router_id"] in active_router_ids
        }
        rules: list[dict[str, Any]] = []
        for route in self.route_dao.get_all():
            path_ids = [int(node_id) for node_id in route["path"].split(",")]
            if (
                route["source_router_id"] not in active_router_ids
                or route["destination_router_id"] not in active_router_ids
                or any(node_id not in active_router_ids for node_id in path_ids)
            ):
                continue
            destination_loopback = loopbacks.get(route["destination_router_id"])
            if destination_loopback is None:
                continue
            destination_ip = destination_loopback["ip_address"]
            for current_router_id, next_router_id in zip(path_ids, path_ids[1:]):
                link = link_index.get((current_router_id, next_router_id))
                if not link:
                    continue
                target_interface = self.interface_dao.find_by_id(link["target_interface_id"]) if link["target_interface_id"] else None
                rules.append(
                    {
                        "router_id": current_router_id,
                        "destination": destination_ip,
                        "next_hop": target_interface["ip_address"] if target_interface else destination_ip,
                        "interface_id": link["source_interface_id"],
                        "metric": route["cost"],
                        "is_active": True,
                    }
                )
        self.forwarding_rule_dao.replace_all(rules)
        self.event_state_service.record_event(
            "RULES_GENERATED",
            "info",
            f"Generated {len(rules)} forwarding rules",
        )
        return rules

    def get_rules_for_router(self, router_id: int) -> list[dict[str, Any]]:
        return [rule for rule in self._get_operational_rules() if rule["router_id"] == router_id]

    def get_all_rules(self) -> list[dict[str, Any]]:
        return self._get_operational_rules()

    def _get_router_loopbacks(self) -> dict[int, dict[str, Any]]:
        loopbacks: dict[int, dict[str, Any]] = {}
        for router in self.router_dao.get_all():
            for interface in self.interface_dao.find_by_router_id(router["id"]):
                if interface["subnet"].endswith("/32"):
                    loopbacks[router["id"]] = interface
                    break
        return loopbacks

    def _get_operational_rules(self) -> list[dict[str, Any]]:
        routers = self.router_dao.get_all()
        active_router_ids = {router["id"] for router in routers if router["status"] == "up"}
        interface_router_ids: dict[str, int] = {}
        active_destination_ips: set[str] = set()
        for router in routers:
            for interface in self.interface_dao.find_by_router_id(router["id"]):
                interface_router_ids[interface["ip_address"]] = router["id"]
                if router["status"] == "up" and interface["subnet"].endswith("/32"):
                    active_destination_ips.add(interface["ip_address"])
        operational_rules = []
        for rule in self.forwarding_rule_dao.get_all():
            if rule["router_id"] not in active_router_ids:
                continue
            next_hop_router_id = interface_router_ids.get(rule["next_hop"])
            if next_hop_router_id is not None and next_hop_router_id not in active_router_ids:
                continue
            if rule["destination"] not in active_destination_ips:
                continue
            operational_rules.append(rule)
        return operational_rules


class RouteDistributionService:
    def __init__(
        self,
        router_dao: RouterDAO,
        forwarding_rule_generation_service: ForwardingRuleGenerationService,
        security_service: SecurityService,
        event_state_service: EventAndStateService,
        controller_id: str,
    ) -> None:
        self.router_dao = router_dao
        self.forwarding_rule_generation_service = forwarding_rule_generation_service
        self.security_service = security_service
        self.event_state_service = event_state_service
        self.controller_id = controller_id
        self.connection_registry: dict[str, Any] = {}
        self.registry_lock = threading.Lock()

    def attach_connection(self, router_name: str, connection: Any) -> None:
        with self.registry_lock:
            self.connection_registry[router_name] = connection

    def detach_connection(self, router_name: str) -> None:
        with self.registry_lock:
            self.connection_registry.pop(router_name, None)

    def distribute_rules_to_router(self, router_name: str) -> None:
        # Rules are pushed only to routers with an active control-plane session.
        router = self.router_dao.find_by_name(router_name)
        if not router:
            raise ValueError(f"Router '{router_name}' not registered")
        if router["status"] != "up":
            return
        rules = self.forwarding_rule_generation_service.get_rules_for_router(router["id"])
        control_message = build_message(
            "ROUTE_RULES",
            self.controller_id,
            router_name,
            {
                "session_token": self.security_service.issue_session_token(router_name),
                "rules": rules,
            },
        )
        with self.registry_lock:
            connection = self.connection_registry.get(router_name)
        if connection is None:
            self.event_state_service.record_event(
                "ROUTER_OFFLINE",
                "warning",
                f"Skipping distribution to {router_name}; no active control session",
                router["id"],
            )
            return
        send_tcp_message(connection, control_message)
        self.event_state_service.record_event(
            "ROUTE_RULES",
            "info",
            f"Distributed {len(rules)} rules to {router_name}",
            router["id"],
        )

    def distribute_rules_to_all(self) -> None:
        for router in self.router_dao.get_all():
            if router["status"] != "up":
                continue
            self.distribute_rules_to_router(router["name"])


class PolicyService:
    def __init__(self, policy_dao: PolicyDAO) -> None:
        self.policy_dao = policy_dao

    def get_policies(self) -> list[dict[str, Any]]:
        return self.policy_dao.get_all()


class MaintenanceService:
    def __init__(
        self,
        route_computation_service: RouteComputationService,
        forwarding_rule_generation_service: ForwardingRuleGenerationService,
        route_distribution_service: RouteDistributionService,
    ) -> None:
        self.route_computation_service = route_computation_service
        self.forwarding_rule_generation_service = forwarding_rule_generation_service
        self.route_distribution_service = route_distribution_service

    def recompute_and_distribute(self) -> None:
        # A topology or liveness change always triggers the same pipeline:
        # recompute routes, rebuild forwarding rules, redistribute them.
        self.route_computation_service.compute_all_routes()
        self.forwarding_rule_generation_service.generate_forwarding_rules()
        self.route_distribution_service.distribute_rules_to_all()


class LinkManagementService:
    def __init__(self, topology_service: TopologyService, maintenance_service: MaintenanceService) -> None:
        self.topology_service = topology_service
        self.maintenance_service = maintenance_service

    def update_link_cost(self, source_router: str, target_router: str, new_cost: int) -> dict[str, Any]:
        # Link cost changes are centralized here so CLI and REST can reuse the
        # same recomputation path.
        result = self.topology_service.update_link_cost(source_router, target_router, new_cost)
        self.maintenance_service.recompute_and_distribute()
        return result


class DashboardService:
    def __init__(
        self,
        router_dao: RouterDAO,
        interface_dao: InterfaceDAO,
        link_dao: LinkDAO,
        route_dao: RouteDAO,
        forwarding_rule_dao: ForwardingRuleDAO,
        router_status_dao: RouterStatusDAO,
        event_dao: EventDAO,
        alert_dao: AlertDAO,
        topology_service: TopologyService,
    ) -> None:
        self.router_dao = router_dao
        self.interface_dao = interface_dao
        self.link_dao = link_dao
        self.route_dao = route_dao
        self.forwarding_rule_dao = forwarding_rule_dao
        self.router_status_dao = router_status_dao
        self.event_dao = event_dao
        self.alert_dao = alert_dao
        self.topology_service = topology_service

    def get_summary(self) -> dict[str, Any]:
        routers = self.router_dao.get_all()
        links = self.link_dao.get_all()
        routes = self.route_dao.get_all()
        forwarding_rules = self.forwarding_rule_dao.get_all()
        latest_events = self.get_events(limit=5)
        latest_metrics = self.get_metrics(limit=5)
        routers_up = sum(1 for router in routers if router["status"] == "up")
        routers_down = sum(1 for router in routers if router["status"] == "down")
        system_status = "healthy"
        if routers_down > 0:
            system_status = "critical"
        elif any(event["severity"] == "warning" for event in latest_events):
            system_status = "degraded"
        return {
            "total_routers": len(routers),
            "routers_up": routers_up,
            "routers_down": routers_down,
            "total_links": len(links),
            "total_routes": len(routes),
            "total_forwarding_rules": len(forwarding_rules),
            "system_status": system_status,
            "latest_events": latest_events,
            "latest_metrics": latest_metrics,
        }

    def get_routers(self) -> list[dict[str, Any]]:
        return self.router_dao.get_all()

    def get_topology(self) -> dict[str, Any]:
        # The dashboard enriches raw links with human-readable router/interface
        # names so templates and API consumers do not need extra joins.
        topology = self.topology_service.get_topology()
        router_names = {router["id"]: router["name"] for router in topology["routers"]}
        interface_names: dict[int, str] = {}
        for router in topology["routers"]:
            for interface in self.interface_dao.find_by_router_id(router["id"]):
                interface_names[interface["id"]] = interface["interface_name"]
        enriched_links = []
        for link in topology["links"]:
            enriched_links.append(
                {
                    **link,
                    "source_router_name": router_names.get(link["source_router_id"], f"router-{link['source_router_id']}"),
                    "target_router_name": router_names.get(link["target_router_id"], f"router-{link['target_router_id']}") if link["target_router_id"] else "pending",
                    "source_interface_name": interface_names.get(link["source_interface_id"], "n/a"),
                    "target_interface_name": interface_names.get(link["target_interface_id"], "n/a"),
                }
            )
        return {
            "routers": topology["routers"],
            "neighbors": topology["neighbors"],
            "links": enriched_links,
            "snapshots": topology["snapshots"],
        }

    def get_routes(self) -> list[dict[str, Any]]:
        routes = self.route_dao.get_all()
        routers = self.router_dao.get_all()
        router_names = {router["id"]: router["name"] for router in routers}
        active_router_ids = {router["id"] for router in routers if router["status"] == "up"}
        return [
            {
                **route,
                "source_router_name": router_names.get(route["source_router_id"], str(route["source_router_id"])),
                "destination_router_name": router_names.get(route["destination_router_id"], str(route["destination_router_id"])),
            }
            for route in routes
            if route["source_router_id"] in active_router_ids
            and route["destination_router_id"] in active_router_ids
            and all(int(node_id) in active_router_ids for node_id in route["path"].split(","))
        ]

    def get_forwarding_rules(self) -> list[dict[str, Any]]:
        routers = self.router_dao.get_all()
        router_names = {router["id"]: router["name"] for router in routers}
        active_router_ids = {router["id"] for router in routers if router["status"] == "up"}
        interface_router_ids: dict[str, int] = {}
        active_destination_ips: set[str] = set()
        for router in routers:
            for interface in self.interface_dao.find_by_router_id(router["id"]):
                interface_router_ids[interface["ip_address"]] = router["id"]
                if router["status"] == "up" and interface["subnet"].endswith("/32"):
                    active_destination_ips.add(interface["ip_address"])
        rules = []
        for rule in self.forwarding_rule_dao.get_all():
            if rule["router_id"] not in active_router_ids:
                continue
            next_hop_router_id = interface_router_ids.get(rule["next_hop"])
            if next_hop_router_id is not None and next_hop_router_id not in active_router_ids:
                continue
            if rule["destination"] not in active_destination_ips:
                continue
            interface = self.interface_dao.find_by_id(rule["interface_id"])
            rules.append(
                {
                    **rule,
                    "router_name": router_names.get(rule["router_id"], str(rule["router_id"])),
                    "interface_name": interface["interface_name"] if interface else "n/a",
                }
            )
        return rules

    def get_events(self, limit: int | None = None) -> list[dict[str, Any]]:
        events = self.event_dao.get_recent(limit) if limit else self.event_dao.get_all()
        router_names = {router["id"]: router["name"] for router in self.router_dao.get_all()}
        return [
            {
                **event,
                "router_name": router_names.get(event["router_id"], "controller") if event["router_id"] else "controller",
            }
            for event in events
        ]

    def get_alerts(self) -> list[dict[str, Any]]:
        events_by_id = {event["id"]: event for event in self.get_events()}
        alerts = []
        for alert in self.alert_dao.get_all():
            parent_event = events_by_id.get(alert["event_id"])
            alerts.append(
                {
                    **alert,
                    "event_type": parent_event["type"] if parent_event else "unknown",
                    "severity": parent_event["severity"] if parent_event else "info",
                    "router_name": parent_event["router_name"] if parent_event else "controller",
                }
            )
        return alerts

    def get_metrics(self, limit: int | None = None) -> list[dict[str, Any]]:
        metrics = self.router_status_dao.get_latest()
        router_names = {router["id"]: router["name"] for router in self.router_dao.get_all()}
        enriched_metrics = [
            {
                **metric,
                "router_name": router_names.get(metric["router_id"], str(metric["router_id"])),
            }
            for metric in metrics
        ]
        return enriched_metrics[:limit] if limit else enriched_metrics
