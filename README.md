# CRMS

Centralized Routing Management System for an academic SDN-style network.

## General Objective

CRMS simulates a centralized routing environment where one Controller computes routes for multiple Routers, distributes forwarding rules, receives telemetry, and exposes the network state through a REST API and a web dashboard.

## Problem It Solves

The project demonstrates how a centralized control plane can:

- collect topology information from routers,
- calculate shortest paths with Dijkstra,
- generate forwarding rules centrally,
- distribute those rules to routers,
- keep a global operational view of links, routes, metrics, events, and alerts.

It is designed as an academic prototype for understanding SDN control/data plane separation, not as a production router stack.

## General Architecture

The repository is organized into four executable applications and one shared support package:

- `controller_app`: control plane, persistence, REST API, and web dashboard.
- `router_app`: data plane router instances with in-memory tables only.
- `monitoring_app`: console monitoring client that consumes controller REST endpoints.
- `traffic_client_app`: UDP traffic generator used to test forwarding.
- `shared`: configuration loading, JSON protocol, networking helpers, and MySQL connection utilities.

The code follows the repository's current layering style:

- `Controllers`: orchestrate sockets, API entry points, and CLI flows.
- `Services`: business logic such as topology management, Dijkstra, forwarding, telemetry processing, and rule distribution.
- `DAO`: MySQL access, used only by `controller_app`.
- `Views`: CLI rendering and HTML templates for the dashboard.

## Architecture Diagrams

The repository includes presentation-ready diagrams in [Arquitecturas](Arquitecturas/).

### General System

![CRMS General System Architecture](Arquitecturas/general_system.png)

### Controller App

![CRMS Controller App Architecture](Arquitecturas/controller_app.png)

### Router App

![CRMS Router App Architecture](Arquitecturas/router_app.png)

### Monitoring App

![CRMS Monitoring App Architecture](Arquitecturas/monitoring_app.png)

## Main Components

### Controller

The Controller is the central component of the system.

It currently:

- accepts TCP router connections,
- registers routers,
- receives local topology updates,
- builds the operational graph,
- computes routes with Dijkstra,
- generates forwarding rules,
- distributes rules back to routers,
- persists global and reported state in MySQL,
- exposes REST endpoints through FastAPI,
- exposes a dashboard web UI through Flask,
- monitors router liveness through heartbeat timeout.

### Routers

Each router instance:

- loads a local JSON config,
- connects to the Controller through TCP,
- sends `REGISTER_ROUTER` and `TOPOLOGY_UPDATE`,
- receives `ROUTE_RULES`,
- installs rules in memory only,
- forwards UDP packets to neighbors,
- replies with `ROUTE_RULES_ACK`,
- sends `HEARTBEAT` and `STATUS_REPORT`.

Routers do not use MySQL in the current repository.

### Monitoring

`monitoring_app` is a console client that polls the Controller REST API and prints:

- routers,
- topology,
- routes,
- metrics,
- events,
- alerts.

### Database

There is a single MySQL database:

- `crms_controller`

It stores controller-side topology, routes, forwarding rules, router status, events, alerts, controller sessions, metrics, and snapshots reported from routers.

### Dashboard and API

The Controller exposes:

- a FastAPI REST API on the configured REST port,
- a Flask dashboard web application on the configured web port.

The dashboard includes pages for:

- summary dashboard,
- routers,
- topology,
- routes,
- forwarding rules,
- events,
- metrics.

## Technologies Used

- Python 3.10+
- FastAPI
- Flask
- Uvicorn
- MySQL
- `mysql-connector-python`
- `requests`
- TCP sockets
- UDP sockets
- optional TLS support in control-plane socket helpers
- HTML, CSS, JavaScript for the dashboard
- `vis-network` and `Chart.js` loaded from CDN in the web UI

## Installation Requirements

- Python 3.10 or newer
- MySQL server
- ability to create the `crms_controller` database

Install dependencies:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Database Setup

Create the controller database only:

```sql
SOURCE sql/create_controller_db.sql;
```

The current code expects the credentials defined in [controller_app/config.json](/e:/Infoteleco/CRMS/CRMS/controller_app/config.json).

## Configuration Files

Runtime configuration is stored in JSON files:

- [controller_app/config.json](/e:/Infoteleco/CRMS/CRMS/controller_app/config.json)
- [router_app/configs/R1.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R1.json)
- [router_app/configs/R2.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R2.json)
- [router_app/configs/R3.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R3.json)
- [router_app/configs/R4.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R4.json)
- [router_app/configs/R5.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R5.json)
- [monitoring_app/config.json](/e:/Infoteleco/CRMS/CRMS/monitoring_app/config.json)
- [traffic_client_app/config.json](/e:/Infoteleco/CRMS/CRMS/traffic_client_app/config.json)

Because these are JSON files, inline comments are not used inside them.

## Recommended Startup Order

1. Start MySQL and create `crms_controller`.
2. Start the Controller.
3. Start router instances.
4. Open the dashboard web UI.
5. Optionally start Monitoring.
6. Optionally send test traffic with Traffic Client.

## How to Run the Project

### 1. Start Controller

```powershell
python -m controller_app.main --config controller_app/config.json
```

### 2. Start Routers

```powershell
python -m router_app.main --config router_app/configs/R1.json
python -m router_app.main --config router_app/configs/R2.json
python -m router_app.main --config router_app/configs/R3.json
python -m router_app.main --config router_app/configs/R4.json
python -m router_app.main --config router_app/configs/R5.json
```

### 3. Start Monitoring

```powershell
python -m monitoring_app.main --config monitoring_app/config.json
```

### 4. Send Test Traffic

```powershell
python -m traffic_client_app.main --config traffic_client_app/config.json
```

## Ports Used

Current default ports from the repository configuration:

- Controller TCP control plane: `5500`
- Controller REST API: `8000`
- Controller web dashboard: `8080`
- Router R1 UDP: `6001`
- Router R2 UDP: `6002`
- Router R3 UDP: `6003`
- Router R4 UDP: `6004`
- Router R5 UDP: `6005`

Monitoring and Traffic Client do not expose listening servers in the current implementation.

## REST and Web Access

### REST API

Main controller endpoints currently available:

- `GET /routers`
- `GET /topology`
- `GET /routes`
- `GET /forwarding-rules`
- `GET /metrics`
- `GET /events`
- `GET /alerts`
- `GET /api/summary`
- `POST /links/update-cost`
- `POST /api/links/update-cost`

### Dashboard

Web pages currently available:

- `http://127.0.0.1:8080/web/dashboard`
- `http://127.0.0.1:8080/web/routers`
- `http://127.0.0.1:8080/web/topology`
- `http://127.0.0.1:8080/web/routes`
- `http://127.0.0.1:8080/web/forwarding`
- `http://127.0.0.1:8080/web/events`
- `http://127.0.0.1:8080/web/metrics`

## Basic Example of How the System Works

1. `R1` starts and opens a TCP connection to the Controller.
2. The router sends `REGISTER_ROUTER`.
3. The Controller returns `REGISTER_ACK`.
4. The router sends `TOPOLOGY_UPDATE` with its interfaces and neighbors.
5. When all routers are online, the Controller rebuilds links and computes routes with Dijkstra.
6. The Controller generates `forwarding_rules`.
7. The Controller sends `ROUTE_RULES` to each active router.
8. The router validates the rules against its local interfaces, stores them in memory, and responds with `ROUTE_RULES_ACK`.
9. The router starts forwarding UDP packets according to its in-memory forwarding table.
10. The router keeps sending `HEARTBEAT` and `STATUS_REPORT`.
11. The dashboard and monitoring client read the resulting state from the Controller.

## Current State of the Project

The repository currently contains:

- a working controller-side persistence model in MySQL,
- TCP registration and rule distribution,
- UDP packet forwarding between routers,
- centralized Dijkstra computation,
- link-cost update support,
- heartbeat-based liveness handling,
- REST API,
- a dashboard web UI with topology visualization and packet animation,
- a console monitoring client,
- a simple traffic generation client.

## Known Limitations

The following limitations are visible in the current codebase:

- Router metrics are simulated in code and are not based on real system telemetry.
- Session tokens are lightweight identifiers, not a full authentication model.
- TLS exists as optional socket support but is disabled in the default configs.
- Topology and router state are rebuilt and replaced frequently instead of updated incrementally.
- The Controller opens short-lived MySQL connections per DAO operation and does not implement pooling.
- The current implementation assumes a single Controller.
- The router topology is configuration-driven and there is no automatic discovery beyond the provided neighbor definitions.
- The Monitoring app is console-only in the current repository.
- There is no automated test suite included in the repository at this time.

## Additional Documentation

- [ARCHITECTURE.md](/e:/Infoteleco/CRMS/CRMS/ARCHITECTURE.md)
- [TECHNICAL_DOCUMENTATION.md](/e:/Infoteleco/CRMS/CRMS/TECHNICAL_DOCUMENTATION.md)
- [SCALABILITY.md](/e:/Infoteleco/CRMS/CRMS/SCALABILITY.md)
