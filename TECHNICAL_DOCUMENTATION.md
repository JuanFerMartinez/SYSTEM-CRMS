# Technical Documentation

## Folder Structure

```text
CRMS/
├── controller_app/
│   ├── api/
│   ├── controllers/
│   ├── dao/
│   ├── models/
│   ├── services/
│   ├── views/
│   ├── web/
│   ├── config.json
│   └── main.py
├── router_app/
│   ├── configs/
│   ├── controllers/
│   ├── dao/
│   ├── models/
│   ├── services/
│   ├── views/
│   └── main.py
├── monitoring_app/
│   ├── controllers/
│   ├── services/
│   ├── views/
│   ├── config.json
│   └── main.py
├── traffic_client_app/
│   ├── controllers/
│   ├── services/
│   ├── views/
│   ├── config.json
│   └── main.py
├── shared/
├── sql/
└── README.md
```

## Main Files and Their Purpose

### Shared

- [shared/config_loader.py](/e:/Infoteleco/CRMS/CRMS/shared/config_loader.py): reads JSON configs and returns app-specific sections.
- [shared/json_protocol.py](/e:/Infoteleco/CRMS/CRMS/shared/json_protocol.py): JSON envelope builder, validator, encoder, decoder.
- [shared/networking.py](/e:/Infoteleco/CRMS/CRMS/shared/networking.py): TCP/UDP send/receive helpers and optional TLS context creation.
- [shared/database.py](/e:/Infoteleco/CRMS/CRMS/shared/database.py): MySQL connection factory.
- [shared/serialization.py](/e:/Infoteleco/CRMS/CRMS/shared/serialization.py): datetime-safe normalization for JSON responses and messages.

### Controller App

- [controller_app/main.py](/e:/Infoteleco/CRMS/CRMS/controller_app/main.py): assembles layers and starts TCP, REST, web, CLI, and liveness monitor.
- [controller_app/services/controller_services.py](/e:/Infoteleco/CRMS/CRMS/controller_app/services/controller_services.py): core business logic.
- [controller_app/dao/controller_daos.py](/e:/Infoteleco/CRMS/CRMS/controller_app/dao/controller_daos.py): all MySQL reads/writes.
- [controller_app/controllers/controller_controllers.py](/e:/Infoteleco/CRMS/CRMS/controller_app/controllers/controller_controllers.py): orchestration layer between services and external interfaces.
- [controller_app/api/app_factory.py](/e:/Infoteleco/CRMS/CRMS/controller_app/api/app_factory.py): FastAPI routes.
- [controller_app/web/web_controller.py](/e:/Infoteleco/CRMS/CRMS/controller_app/web/web_controller.py): Flask dashboard routes.
- [controller_app/web/templates/](/e:/Infoteleco/CRMS/CRMS/controller_app/web/templates): HTML templates.
- [controller_app/web/static/](/e:/Infoteleco/CRMS/CRMS/controller_app/web/static): CSS and JavaScript for the dashboard.

### Router App

- [router_app/main.py](/e:/Infoteleco/CRMS/CRMS/router_app/main.py): starts TCP control-plane client and UDP data plane.
- [router_app/services/router_services.py](/e:/Infoteleco/CRMS/CRMS/router_app/services/router_services.py): router memory model, rule installation, forwarding, heartbeat, and monitoring.
- [router_app/controllers/router_controllers.py](/e:/Infoteleco/CRMS/CRMS/router_app/controllers/router_controllers.py): wraps router services for control-plane logic and CLI rendering.

### Monitoring App

- [monitoring_app/main.py](/e:/Infoteleco/CRMS/CRMS/monitoring_app/main.py): polling loop.
- [monitoring_app/services/monitoring_services.py](/e:/Infoteleco/CRMS/CRMS/monitoring_app/services/monitoring_services.py): REST client to Controller.
- [monitoring_app/controllers/monitoring_controllers.py](/e:/Infoteleco/CRMS/CRMS/monitoring_app/controllers/monitoring_controllers.py): console display orchestration.

### Traffic Client App

- [traffic_client_app/main.py](/e:/Infoteleco/CRMS/CRMS/traffic_client_app/main.py): one-shot CLI sender.
- [traffic_client_app/services/traffic_services.py](/e:/Infoteleco/CRMS/CRMS/traffic_client_app/services/traffic_services.py): UDP packet creation and response waiting.
- [traffic_client_app/controllers/traffic_controllers.py](/e:/Infoteleco/CRMS/CRMS/traffic_client_app/controllers/traffic_controllers.py): thin CLI controller.

## Main Classes

### Controller

- `ControllerApplication`: runtime assembly and startup.
- `TopologyService`: router identity/topology ingestion and link rebuilding.
- `RouteComputationService`: Dijkstra over the active graph.
- `ForwardingRuleGenerationService`: route-to-rule conversion.
- `RouteDistributionService`: TCP rule push to routers.
- `TelemetryService`: heartbeat, status reports, liveness, failure/recovery.
- `DashboardService`: read model for REST and dashboard pages.

### Router

- `RouterApplication`: runtime startup for one router instance.
- `RouterMemoryState`: in-memory router state container.
- `NeighborService`: local interface/neighbor lookup.
- `RouteInstallService`: installs controller rules in memory.
- `ForwardingService`: processes packets against the forwarding table.
- `PacketIOService`: UDP receive/send.
- `HeartbeatService`: heartbeat and status report messages.
- `LocalMonitoringService`: simulated metrics and local state exposure.

### Monitoring and Traffic

- `ControllerMonitoringService`: REST client for monitoring.
- `TrafficGenerationService`: sends a UDP packet to the ingress router and waits for delivery.

## Main Functions and Runtime Flows

### Controller Startup

`controller_app.main.ControllerApplication.run()` starts:

- TCP server thread,
- FastAPI REST thread,
- Flask web thread,
- liveness monitor thread,
- optional CLI loop.

### Router Startup

`router_app.main.RouterApplication.run()` starts:

- control-plane TCP client thread,
- UDP server thread,
- optional CLI display loop.

### Monitoring Startup

`monitoring_app.main.main()` builds a REST client and repeatedly polls the Controller.

### Traffic Startup

`traffic_client_app.main.main()` sends one UDP packet using config or CLI overrides.

## Important Configuration Variables

### Controller

Key values in [controller_app/config.json](/e:/Infoteleco/CRMS/CRMS/controller_app/config.json):

- `controller.id`
- `controller.tcp_host`
- `controller.tcp_port`
- `controller.rest_host`
- `controller.rest_port`
- `controller.database.*`
- `controller.heartbeat.timeout_seconds`
- `controller.heartbeat.check_interval_seconds`
- `controller.tls.*`
- `controller.web.host`
- `controller.web.port`
- `controller.web.auto_refresh_seconds`
- `controller.web.theme.*`
- `controller.web.animation.*`

### Routers

Key values in `router_app/configs/Rx.json`:

- `router.id`
- `router.controller_id`
- `router.management_ip`
- `router.controller_host`
- `router.controller_tcp_port`
- `router.udp_host`
- `router.udp_port`
- `router.heartbeat_interval_seconds`
- `router.interfaces`
- `router.neighbors`

### Monitoring

- `monitoring.controller_base_url`
- `monitoring.poll_interval_seconds`

### Traffic Client

- `traffic_client.default_ingress_router`
- `traffic_client.default_source`
- `traffic_client.default_destination`
- `traffic_client.default_payload`
- `routers[]` for UDP ingress resolution

## JSON Message Format

Current shared envelope from `shared/json_protocol.py`:

```json
{
  "type": "MESSAGE_TYPE",
  "source": "entity_id",
  "destination": "entity_id",
  "timestamp": "ISO-8601 timestamp",
  "payload": {}
}
```

### Control-plane message types

- `REGISTER_ROUTER`
- `TOPOLOGY_UPDATE`
- `REGISTER_ACK`
- `ROUTE_RULES`
- `ROUTE_RULES_ACK`
- `HEARTBEAT`
- `STATUS_REPORT`
- `LINK_COST_UPDATE`
- `ERROR`

### Data-plane message types

- `DATA_PACKET`
- `FORWARD_PACKET`
- `PACKET_DELIVERED`

## REST Endpoints

### FastAPI endpoints

- `GET /`
- `GET /routers`
- `GET /api/routers`
- `GET /topology`
- `GET /api/topology`
- `GET /routes`
- `GET /api/routes`
- `GET /metrics`
- `GET /api/metrics`
- `GET /events`
- `GET /api/events`
- `GET /alerts`
- `GET /api/alerts`
- `GET /forwarding-rules`
- `GET /api/forwarding-rules`
- `GET /dashboard`
- `GET /api/summary`
- `POST /links/update-cost`
- `POST /api/links/update-cost`

### Flask web routes

- `GET /`
- `GET /web/dashboard`
- `GET /web/routers`
- `GET /web/topology`
- `GET /web/routes`
- `GET /web/forwarding`
- `GET /web/events`
- `GET /web/metrics`
- `GET /api/summary`
- `GET /api/routers`
- `GET /api/topology`
- `GET /api/routes`
- `GET /api/forwarding-rules`
- `GET /api/events`
- `GET /api/alerts`
- `GET /api/metrics`
- `POST /api/links/update-cost`

## Database Tables

Current schema from [sql/create_controller_db.sql](/e:/Infoteleco/CRMS/CRMS/sql/create_controller_db.sql):

- `routers`
- `router_interfaces`
- `neighbors`
- `links`
- `routes`
- `forwarding_rules`
- `router_status`
- `events`
- `alerts`
- `policies`
- `topology_snapshots`
- `controller_sessions`
- `local_metrics`
- `packet_log`
- `routing_table`
- `forwarding_table`
- `received_rules`
- `status_log`

## Complete Flow: Router Registration to Route Reception

1. Router loads its JSON config.
2. Router initializes its local interfaces and neighbors in memory.
3. Router opens a TCP socket to the Controller.
4. Router sends `REGISTER_ROUTER`.
5. Controller upserts router identity in `routers`.
6. Controller replies with `REGISTER_ACK` including a session token.
7. Controller creates or refreshes `controller_sessions`.
8. Router stores controller session data locally.
9. Router sends `TOPOLOGY_UPDATE` with interfaces and neighbors.
10. Controller replaces `router_interfaces` and `neighbors` for that router.
11. Controller rebuilds `links`.
12. Controller stores a topology snapshot and event.
13. Controller runs Dijkstra over active routers and active links.
14. Controller replaces `routes`.
15. Controller generates per-router `forwarding_rules`.
16. Controller distributes `ROUTE_RULES` to each active router with an active TCP session.
17. Router validates each rule against its local neighbor/interface information.
18. Router updates in-memory `received_rules`, `routing_table`, and `forwarding_table`.
19. Router responds with `ROUTE_RULES_ACK`.
20. Controller persists the router-reported state centrally.

## Complete Flow: Link Cost Update

1. User submits a cost change by REST or CLI.
2. `TopologyController` delegates to `LinkManagementService`.
3. `TopologyService.update_link_cost()` updates neighbor costs in both directions.
4. Controller rebuilds links from neighbors.
5. Controller inserts a topology snapshot.
6. Controller records `LINK_COST_UPDATE`.
7. `MaintenanceService.recompute_and_distribute()` runs:
   - route recomputation,
   - rule generation,
   - rule distribution.

## Complete Flow: Router or Link Failure / Recovery

### Failure

Failure can be detected in two ways:

- TCP control session closes,
- heartbeat timeout expires.

Current flow:

1. Controller marks router `down`.
2. Controller closes the controller session.
3. Controller rebuilds links from neighbors.
4. Links touching that router become `down`.
5. Controller records `ROUTER_DOWN`.
6. Controller records `LINKS_DOWN_FOR_ROUTER`.
7. Controller recomputes routes and rules.
8. Controller distributes new rules only to active routers.
9. Dashboard and monitoring start showing the reduced operational topology.

### Recovery

Recovery is triggered when a router sends heartbeat, status report, or rules ACK while previously marked `down`.

Current flow:

1. Controller marks router `up`.
2. Controller rebuilds links.
3. Controller records `ROUTER_UP`.
4. Controller recomputes routes and rules.
5. Controller redistributes rules to active routers.

## How Metrics and Events Are Displayed

### Metrics

- Routers generate simulated metrics in `LocalMonitoringService.collect_metrics()`.
- Metrics are sent inside `STATUS_REPORT`.
- Controller persists them in `router_status` and `local_metrics`.
- REST exposes them through `/metrics` and `/api/metrics`.
- Dashboard uses them for tables and charts.

### Events and Alerts

- Services call `EventAndStateService.record_event()`.
- Warning and error events also generate alert rows.
- REST exposes them through `/events`, `/alerts`, `/api/events`, `/api/alerts`.
- Dashboard renders them in dedicated pages and summary sections.

### Topology View

The current dashboard topology page:

- polls controller web API endpoints,
- renders nodes and links with `vis-network`,
- animates packets on the graph,
- updates counters and flow activity,
- reflects router and link state through color changes.
