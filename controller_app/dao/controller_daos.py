from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from shared.database import MySQLConnectionFactory


class BaseControllerDAO:
    def __init__(self, connection_factory: MySQLConnectionFactory) -> None:
        self.connection_factory = connection_factory

    def _fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connection_factory.get_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            rows = cursor.fetchall()
            cursor.close()
            return rows

    def _fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connection_factory.get_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            row = cursor.fetchone()
            cursor.close()
            return row

    def _execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        with self.connection_factory.get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(query, params)
            last_row_id = cursor.lastrowid
            cursor.close()
            return last_row_id


class RouterDAO(BaseControllerDAO):
    def upsert(
        self,
        name: str,
        ip_address: str,
        management_ip: str,
        udp_host: str,
        udp_port: int,
        status: str,
    ) -> int:
        # Router identity arrives repeatedly over REGISTER_ROUTER, so the DAO
        # keeps registration idempotent and refreshes last_seen on updates.
        existing = self.find_by_name(name)
        now = datetime.utcnow()
        if existing:
            self._execute(
                """
                UPDATE routers
                SET ip_address = %s,
                    management_ip = %s,
                    udp_host = %s,
                    udp_port = %s,
                    status = %s,
                    last_seen = %s
                WHERE id = %s
                """,
                (ip_address, management_ip, udp_host, udp_port, status, now, existing["id"]),
            )
            return existing["id"]
        return self._execute(
            """
            INSERT INTO routers (
                name,
                ip_address,
                management_ip,
                udp_host,
                udp_port,
                status,
                last_seen,
                created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (name, ip_address, management_ip, udp_host, udp_port, status, now, now),
        )

    def find_by_name(self, name: str) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM routers WHERE name = %s", (name,))

    def find_by_id(self, router_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM routers WHERE id = %s", (router_id,))

    def update_last_seen(self, router_id: int, status: str) -> None:
        self._execute(
            "UPDATE routers SET last_seen = %s, status = %s WHERE id = %s",
            (datetime.utcnow(), status, router_id),
        )

    def update_status(self, router_id: int, status: str) -> None:
        self._execute(
            "UPDATE routers SET status = %s WHERE id = %s",
            (status, router_id),
        )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM routers ORDER BY name")


class InterfaceDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, interfaces: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM router_interfaces WHERE router_id = %s", (router_id,))
        for interface in interfaces:
            self._execute(
                """
                INSERT INTO router_interfaces (
                    router_id,
                    ip_address,
                    subnet,
                    interface_name,
                    interface_type,
                    is_active,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    interface["ip_address"],
                    interface["subnet"],
                    interface["name"],
                    interface["type"],
                    1 if interface.get("is_up", True) else 0,
                    datetime.utcnow(),
                ),
            )

    def find_by_router_id(self, router_id: int) -> list[dict[str, Any]]:
        return self._fetch_all(
            "SELECT * FROM router_interfaces WHERE router_id = %s ORDER BY interface_name",
            (router_id,),
        )

    def find_by_ip(self, ip_address: str) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM router_interfaces WHERE ip_address = %s", (ip_address,))

    def find_by_router_and_name(self, router_id: int, interface_name: str) -> dict[str, Any] | None:
        return self._fetch_one(
            "SELECT * FROM router_interfaces WHERE router_id = %s AND interface_name = %s",
            (router_id, interface_name),
        )

    def find_by_id(self, interface_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM router_interfaces WHERE id = %s", (interface_id,))


class NeighborDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, neighbors: list[dict[str, Any]]) -> None:
        # A router sends its full neighbor inventory on each topology update,
        # so replacement is simpler than partial patch logic here.
        self._execute("DELETE FROM neighbors WHERE router_id = %s", (router_id,))
        for neighbor in neighbors:
            self._execute(
                """
                INSERT INTO neighbors (
                    router_id,
                    interface_id,
                    interface_name,
                    neighbor_router_name,
                    neighbor_ip,
                    udp_host,
                    udp_port,
                    cost,
                    status,
                    last_hello,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    neighbor.get("interface_id"),
                    neighbor["interface_name"],
                    neighbor["neighbor_router_name"],
                    neighbor["neighbor_ip"],
                    neighbor["udp_host"],
                    neighbor["udp_port"],
                    neighbor["cost"],
                    neighbor.get("status", "up"),
                    datetime.utcnow(),
                    datetime.utcnow(),
                ),
            )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM neighbors ORDER BY router_id, neighbor_router_name")

    def update_cost_between_routers(self, source_router_id: int, target_router_name: str, new_cost: int) -> None:
        self._execute(
            """
            UPDATE neighbors
            SET cost = %s, last_hello = %s
            WHERE router_id = %s AND neighbor_router_name = %s
            """,
            (new_cost, datetime.utcnow(), source_router_id, target_router_name),
        )


class LinkDAO(BaseControllerDAO):
    def replace_all(self, links: list[dict[str, Any]]) -> None:
        # Links are derived data rebuilt from neighbors, not edited manually.
        self._execute("DELETE FROM links")
        for link in links:
            self._execute(
                """
                INSERT INTO links (
                    source_router_id,
                    source_interface_id,
                    target_router_id,
                    target_interface_id,
                    cost,
                    status,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    link["source_router_id"],
                    link["source_interface_id"],
                    link["target_router_id"],
                    link["target_interface_id"],
                    link["cost"],
                    link["status"],
                    datetime.utcnow(),
                ),
            )

    def replace_for_router(self, source_router_id: int, links: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM links WHERE source_router_id = %s", (source_router_id,))
        for link in links:
            self._execute(
                """
                INSERT INTO links (
                    source_router_id,
                    source_interface_id,
                    target_router_id,
                    target_interface_id,
                    cost,
                    status,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    source_router_id,
                    link["source_interface_id"],
                    link["target_router_id"],
                    link["target_interface_id"],
                    link["cost"],
                    link["status"],
                    datetime.utcnow(),
                ),
            )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM links ORDER BY source_router_id, target_router_id")

    def update_cost_between_router_ids(self, source_router_id: int, target_router_id: int, new_cost: int) -> None:
        self._execute(
            """
            UPDATE links
            SET cost = %s
            WHERE source_router_id = %s AND target_router_id = %s
            """,
            (new_cost, source_router_id, target_router_id),
        )


class RouteDAO(BaseControllerDAO):
    def replace_all(self, routes: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM routes")
        for route in routes:
            self._execute(
                """
                INSERT INTO routes (
                    source_router_id,
                    destination_router_id,
                    path,
                    cost,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    route["source_router_id"],
                    route["destination_router_id"],
                    route["path"],
                    route["cost"],
                    datetime.utcnow(),
                ),
            )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM routes ORDER BY source_router_id, destination_router_id")


class ForwardingRuleDAO(BaseControllerDAO):
    def replace_all(self, rules: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM forwarding_rules")
        for rule in rules:
            self._execute(
                """
                INSERT INTO forwarding_rules (
                    router_id,
                    destination,
                    next_hop,
                    interface_id,
                    metric,
                    created_at,
                    is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    rule["router_id"],
                    rule["destination"],
                    rule["next_hop"],
                    rule["interface_id"],
                    rule["metric"],
                    datetime.utcnow(),
                    1 if rule.get("is_active", True) else 0,
                ),
            )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM forwarding_rules ORDER BY router_id, destination")

    def get_by_router_id(self, router_id: int) -> list[dict[str, Any]]:
        return self._fetch_all(
            "SELECT * FROM forwarding_rules WHERE router_id = %s AND is_active = 1 ORDER BY destination",
            (router_id,),
        )


class RouterStatusDAO(BaseControllerDAO):
    def insert(self, router_id: int, metrics: dict[str, Any]) -> None:
        self._execute(
            """
            INSERT INTO router_status (
                router_id,
                cpu_usage,
                memory_usage,
                latency_ms,
                packet_loss,
                timestamp
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                router_id,
                metrics["cpu_usage"],
                metrics["memory_usage"],
                metrics["latency_ms"],
                metrics["packet_loss"],
                datetime.utcnow(),
            ),
        )

    def get_latest(self) -> list[dict[str, Any]]:
        return self._fetch_all(
            """
            SELECT rs.*
            FROM router_status rs
            INNER JOIN (
                SELECT router_id, MAX(timestamp) AS max_ts
                FROM router_status
                GROUP BY router_id
            ) latest
            ON rs.router_id = latest.router_id AND rs.timestamp = latest.max_ts
            ORDER BY rs.router_id
            """
        )


class EventDAO(BaseControllerDAO):
    def insert(self, event_type: str, severity: str, message: str, router_id: int | None = None) -> int:
        return self._execute(
            """
            INSERT INTO events (type, severity, message, router_id, created_at, is_resolved)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (event_type, severity, message, router_id, datetime.utcnow(), 0),
        )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM events ORDER BY created_at DESC")

    def get_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM events ORDER BY created_at DESC LIMIT %s", (limit,))


class AlertDAO(BaseControllerDAO):
    def insert(self, event_id: int, message: str) -> int:
        return self._execute(
            """
            INSERT INTO alerts (event_id, message, acknowledged, created_at, ack_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (event_id, message, 0, datetime.utcnow(), None),
        )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM alerts ORDER BY created_at DESC")


class PolicyDAO(BaseControllerDAO):
    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM policies ORDER BY name")


class TopologySnapshotDAO(BaseControllerDAO):
    def insert(self, name: str, description: str) -> int:
        return self._execute(
            """
            INSERT INTO topology_snapshots (name, description, created_at)
            VALUES (%s, %s, %s)
            """,
            (name, description, datetime.utcnow()),
        )

    def get_all(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM topology_snapshots ORDER BY created_at DESC")


class ControllerSessionDAO(BaseControllerDAO):
    def upsert_active_session(
        self,
        router_id: int,
        controller_ip: str,
        controller_port: int,
        session_token: str,
    ) -> None:
        # There should be a single active controller session per router in the
        # current architecture, so re-registration refreshes the same row.
        existing = self._fetch_one(
            "SELECT * FROM controller_sessions WHERE router_id = %s AND status = 'active'",
            (router_id,),
        )
        if existing:
            self._execute(
                """
                UPDATE controller_sessions
                SET controller_ip = %s,
                    controller_port = %s,
                    session_token = %s,
                    connected_at = %s,
                    last_seen = %s
                WHERE id = %s
                """,
                (
                    controller_ip,
                    controller_port,
                    session_token,
                    datetime.utcnow(),
                    datetime.utcnow(),
                    existing["id"],
                ),
            )
            return
        self._execute(
            """
            INSERT INTO controller_sessions (
                router_id,
                controller_ip,
                controller_port,
                session_token,
                connected_at,
                last_seen,
                status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                router_id,
                controller_ip,
                controller_port,
                session_token,
                datetime.utcnow(),
                datetime.utcnow(),
                "active",
            ),
        )

    def touch(self, router_id: int, session_token: str | None = None) -> None:
        if session_token:
            self._execute(
                """
                UPDATE controller_sessions
                SET last_seen = %s, session_token = %s
                WHERE router_id = %s AND status = 'active'
                """,
                (datetime.utcnow(), session_token, router_id),
            )
            return
        self._execute(
            "UPDATE controller_sessions SET last_seen = %s WHERE router_id = %s AND status = 'active'",
            (datetime.utcnow(), router_id),
        )

    def close(self, router_id: int) -> None:
        self._execute(
            "UPDATE controller_sessions SET status = 'closed', last_seen = %s WHERE router_id = %s AND status = 'active'",
            (datetime.utcnow(), router_id),
        )


class LocalMetricsDAO(BaseControllerDAO):
    def insert(self, router_id: int, session_token: str | None, metrics: dict[str, Any]) -> None:
        self._execute(
            """
            INSERT INTO local_metrics (
                router_id,
                session_token,
                cpu_usage,
                memory_usage,
                latency_ms,
                packet_loss,
                timestamp
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                router_id,
                session_token,
                metrics["cpu_usage"],
                metrics["memory_usage"],
                metrics["latency_ms"],
                metrics["packet_loss"],
                datetime.utcnow(),
            ),
        )


class PacketLogDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, packet_log: list[dict[str, Any]]) -> None:
        # The router reports its latest in-memory packet log snapshot rather
        # than append-only deltas, so the controller replaces the stored view.
        self._execute("DELETE FROM packet_log WHERE router_id = %s", (router_id,))
        for entry in packet_log:
            self._execute(
                """
                INSERT INTO packet_log (
                    router_id,
                    src_ip,
                    dst_ip,
                    protocol,
                    size_bytes,
                    in_interface_name,
                    out_interface_name,
                    result,
                    timestamp
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    entry["src_ip"],
                    entry["dst_ip"],
                    entry["protocol"],
                    entry["size_bytes"],
                    entry.get("in_interface_name"),
                    entry.get("out_interface_name"),
                    entry["result"],
                    entry["timestamp"],
                ),
            )


class RoutingTableDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, routes: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM routing_table WHERE router_id = %s", (router_id,))
        for route in routes:
            self._execute(
                """
                INSERT INTO routing_table (
                    router_id,
                    destination,
                    prefix_length,
                    next_hop,
                    metric,
                    source,
                    installed_at,
                    is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    route["destination"],
                    route["prefix_length"],
                    route["next_hop"],
                    route["metric"],
                    route["source"],
                    route["installed_at"],
                    1 if route.get("is_active", True) else 0,
                ),
            )


class ForwardingTableStateDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, rules: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM forwarding_table WHERE router_id = %s", (router_id,))
        for rule in rules:
            self._execute(
                """
                INSERT INTO forwarding_table (
                    router_id,
                    destination,
                    prefix_length,
                    next_hop,
                    interface_name,
                    action,
                    installed_at,
                    is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    rule["destination"],
                    rule["prefix_length"],
                    rule["next_hop"],
                    rule["interface_name"],
                    rule["action"],
                    rule["installed_at"],
                    1 if rule.get("is_active", True) else 0,
                ),
            )


class ReceivedRuleDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, rules: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM received_rules WHERE router_id = %s", (router_id,))
        for rule in rules:
            self._execute(
                """
                INSERT INTO received_rules (
                    router_id,
                    rule_id_controller,
                    type,
                    payload,
                    received_at,
                    installed
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    router_id,
                    rule["rule_id_controller"],
                    rule["type"],
                    json.dumps(rule["payload"]),
                    rule["received_at"],
                    1 if rule["installed"] else 0,
                ),
            )


class StatusLogDAO(BaseControllerDAO):
    def replace_for_router(self, router_id: int, entries: list[dict[str, Any]]) -> None:
        self._execute("DELETE FROM status_log WHERE router_id = %s", (router_id,))
        for entry in entries:
            self._execute(
                """
                INSERT INTO status_log (
                    router_id,
                    status,
                    message,
                    timestamp
                ) VALUES (%s, %s, %s, %s)
                """,
                (router_id, entry["status"], entry["message"], entry["timestamp"]),
            )
