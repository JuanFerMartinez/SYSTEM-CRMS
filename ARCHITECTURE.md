# Architecture

## Overview

CRMS is implemented as a centralized SDN-style academic system with one Controller and multiple Routers. The Controller owns the persistent state and performs route computation. Routers act as forwarding nodes with local in-memory state only. Monitoring reads the Controller through REST, and a Traffic Client injects UDP packets into the data plane.

## Main Components

### Controller App

Role in the current code:

- accepts TCP router sessions,
- registers router identity,
- receives local topology updates,
- persists topology and router state in MySQL,
- computes shortest paths with Dijkstra,
- generates forwarding rules,
- distributes rules back to active routers,
- exposes FastAPI REST endpoints,
- exposes a Flask web dashboard,
- tracks router liveness through heartbeat and session disconnects.

### Router App

Role in the current code:

- loads one router configuration file,
- keeps interfaces, neighbors, routing table, forwarding table, packet log and metrics in memory,
- opens a TCP control session to the Controller,
- sends `REGISTER_ROUTER` and `TOPOLOGY_UPDATE`,
- receives `ROUTE_RULES`,
- installs accepted rules into in-memory tables,
- forwards UDP packets to peers,
- sends `HEARTBEAT`, `STATUS_REPORT`, and `ROUTE_RULES_ACK`.

### Monitoring App

Role in the current code:

- consumes REST endpoints from the Controller,
- prints routers, topology, routes, metrics, events, and alerts in the console,
- does not connect to routers directly,
- does not use MySQL directly.

### Traffic Client App

Role in the current code:

- sends one UDP `DATA_PACKET` to a selected ingress router,
- waits for `PACKET_DELIVERED`,
- is used to validate forwarding behavior.

### Database

There is one database in the current project:

- `crms_controller`

The Controller stores both global state and router-reported local state there.

## Communication Flow

### Controller <-> Routers

- Transport: TCP
- Security: optional TLS support exists in socket helper functions; disabled by default in config
- Format: newline-delimited JSON envelopes

Main message types:

- `REGISTER_ROUTER`
- `REGISTER_ACK`
- `TOPOLOGY_UPDATE`
- `ROUTE_RULES`
- `ROUTE_RULES_ACK`
- `HEARTBEAT`
- `STATUS_REPORT`
- `LINK_COST_UPDATE`
- `ERROR`

### Router <-> Router / Traffic Client

- Transport: UDP
- Format: JSON envelopes

Main message types:

- `DATA_PACKET`
- `FORWARD_PACKET`
- `PACKET_DELIVERED`

### Monitoring <-> Controller

- Transport: HTTP/REST
- Format: JSON

## Information Exchanged Between Components

### Registration

Routers send identity data:

- router id
- management IP
- UDP host
- UDP port

The Controller replies with:

- `REGISTER_ACK`
- session token

### Topology Update

Routers send:

- interfaces
- neighbors
- local link costs

The Controller converts that into:

- `router_interfaces`
- `neighbors`
- `links`
- topology snapshots

### Rule Distribution

The Controller sends:

- per-router forwarding rules

Routers respond with:

- installation counters
- received rules
- routing table
- forwarding table
- status log

### Telemetry

Routers send:

- heartbeat
- simulated metrics
- packet log
- routing table
- forwarding table
- received rules
- status log

The Controller persists those reports centrally.

## Topology Representation

The current code represents topology in two stages:

1. Local router view from JSON:

- interfaces
- neighbors
- costs

2. Global controller view in MySQL:

- `routers`
- `router_interfaces`
- `neighbors`
- `links`

At runtime, `TopologyService.build_graph()` creates an adjacency list from active routers and active links only.

## Route Calculation and Distribution

### Route Calculation

Current implementation:

- collect active routers,
- collect active links,
- build adjacency list,
- run Dijkstra once per active source router,
- store results in `routes`.

### Rule Generation

Current implementation:

- inspect each computed route,
- find router loopback destination,
- walk the path hop by hop,
- resolve source interface and next-hop IP,
- create per-router entries in `forwarding_rules`.

### Distribution

Current implementation:

- send rules over existing TCP control sessions,
- skip routers without an active session,
- wait for `ROUTE_RULES_ACK`,
- persist the router-reported installed state.

## Link Cost Updates

Link cost changes are centralized in `LinkManagementService`.

Current flow:

1. CLI or REST submits `source_router`, `target_router`, `new_cost`.
2. The Controller updates the neighbor cost in both directions.
3. The Controller rebuilds links.
4. A topology snapshot and event are recorded.
5. Routes are recomputed.
6. Forwarding rules are regenerated.
7. Rules are redistributed to active routers.

## Events and Failure Handling

The Controller records events through `EventAndStateService`.

Current event sources include:

- router registration,
- topology update,
- route computation,
- rule generation,
- rule acknowledgement,
- packet-loss warnings,
- link-cost updates,
- router disconnect,
- heartbeat timeout,
- liveness monitor errors,
- TCP control-plane errors.

Failure/recovery behavior in current code:

- if TCP session closes, router is transitioned to `down`,
- if heartbeat timeout expires, router is transitioned to `down`,
- associated links are rebuilt as `down`,
- routes and forwarding rules are recalculated,
- `ROUTER_DOWN` and `LINKS_DOWN_FOR_ROUTER` events are recorded,
- if heartbeat/status/ack arrives again, router is treated as recovered and recomputation runs again.

## Data Storage

The Controller persists:

- router identity and liveness,
- interfaces and neighbors,
- links,
- routes,
- forwarding rules,
- router status metrics,
- events and alerts,
- topology snapshots,
- controller sessions,
- router-reported packet log,
- router-reported routing table,
- router-reported forwarding table,
- router-reported received rules,
- router-reported status log.

Routers do not persist to disk or MySQL in the current code.

## Mermaid Diagram

```mermaid
flowchart TD
    TrafficClient[Traffic Client App]
    Monitoring[Monitoring App]
    Dashboard[Controller Web Dashboard]
    API[Controller REST API]
    TCP[Controller TCP Server]
    Logic[Controller Services<br/>Topology + Dijkstra + Rules]
    DB[(crms_controller)]
    R1[Router App R1]
    R2[Router App R2]
    R3[Router App R3]
    R4[Router App R4]
    R5[Router App R5]

    Monitoring --> API
    Dashboard --> API
    API --> Logic
    TCP --> Logic
    Logic --> DB

    R1 --> TCP
    R2 --> TCP
    R3 --> TCP
    R4 --> TCP
    R5 --> TCP

    TCP --> R1
    TCP --> R2
    TCP --> R3
    TCP --> R4
    TCP --> R5

    TrafficClient --> R1

    R1 <--> R2
    R1 <--> R3
    R1 <--> R4
    R1 <--> R5
    R2 <--> R3
    R2 <--> R4
    R2 <--> R5
    R3 <--> R4
    R3 <--> R5
    R4 <--> R5
```
