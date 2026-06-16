# Scalability

## Scope of This Analysis

This document analyzes scalability based only on the architecture and implementation currently present in the repository. It does not assume unimplemented clustering, sharding, service discovery, or orchestration features.

## What Already Supports Scalability

### Configuration-Driven Routers

The current design already separates router instances through per-router JSON files. That means adding more routers does not require changing the router program itself.

### Centralized Topology and Rule Computation

The Controller already:

- ingests topology from multiple routers,
- builds a graph dynamically,
- recalculates routes over the active subset,
- distributes per-router rules.

That makes the current logic naturally extensible beyond exactly five routers.

### Stateless Monitoring Client

`monitoring_app` is a REST consumer only. It does not store or coordinate state, so it does not add strong scaling pressure by itself.

### Web Dashboard Polling Model

The dashboard reads controller state through HTTP endpoints. That separates visualization from the core routing logic.

## What Limits Scalability Today

### Single Controller Process

The whole system depends on one `ControllerApplication` process for:

- TCP router sessions,
- route computation,
- rule distribution,
- REST API,
- Flask dashboard,
- liveness monitoring.

This is the main architectural bottleneck.

### Full Rebuild Strategy

Several controller operations currently replace full datasets:

- neighbors per router,
- all links,
- all routes,
- all forwarding rules,
- several router-reported local-state tables.

This is simple and clear, but expensive as the topology grows.

### Per-Operation MySQL Connections

DAOs open a fresh MySQL connection for every operation. That keeps the code readable, but it adds overhead when the number of routers, events, or telemetry reports increases.

### Per-Source Dijkstra Over Full Active Graph

The Controller computes routes by running Dijkstra once per active source router. That is acceptable for a small academic topology but will grow with the number of active nodes.

### Threading Model

The system relies on Python threads for:

- TCP client handlers,
- REST server startup,
- Flask web startup,
- liveness monitor,
- router control plane,
- router data plane.

This is workable for a small lab environment, but it is not a sophisticated concurrency model for larger deployments.

### Full Status Reports

Routers send full snapshots of:

- metrics,
- packet log,
- routing table,
- forwarding table,
- received rules,
- status log.

That becomes more expensive as traffic and table sizes grow.

## Scaling from 5 Routers to More Routers

The current code can conceptually support more than five routers if you:

1. add new router config files,
2. add the new routers to the topology config used by the Controller,
3. start additional router processes,
4. ensure UDP/TCP ports do not conflict,
5. provide enough MySQL capacity for extra reports and tables.

The main code paths do not hardcode the number five in the business logic. The current mesh topology data, however, is explicitly defined in configuration, so larger topologies require more configuration maintenance.

## Changes Needed to Support More Nodes Better

Based on the present code, the biggest improvements would be:

- avoid full table replacement for links, routes, and forwarding rules,
- avoid replacing full router-reported snapshots on every report,
- introduce connection pooling for MySQL,
- separate dashboard/web workload from route-control workload,
- replace the single-process Controller with a more modular deployment,
- reduce repeated `get_all()` scans across DAOs and services,
- improve indexing and query strategy in MySQL,
- add more structured error handling and backpressure in communication loops.

These are observations about the current implementation, not features already present.

## What Happens If Traffic Increases

With more traffic:

- routers will log more packets in memory,
- `packet_log` snapshots will become larger,
- `STATUS_REPORT` payloads will grow,
- the Controller will spend more time replacing persisted packet logs,
- dashboard topology animation will have more data to render,
- simulated packet loss values may rise because the current metric model is tied to packet log size.

In short, the first pressure points are likely to be:

- router memory growth,
- TCP report payload size,
- MySQL write volume,
- dashboard rendering density.

## What Happens If Several Routers Fail at Once

With several simultaneous failures, the current Controller will:

- mark each router `down` either on disconnect or heartbeat timeout,
- rebuild links repeatedly,
- recompute routes repeatedly,
- regenerate rules repeatedly,
- redistribute rules to surviving routers repeatedly.

This is functionally correct for the current academic design, but it is not optimized. A burst of failures would trigger repeated full recomputation cycles.

## What Happens If Several Topology Changes Happen Close Together

The code currently responds to each relevant event with immediate recomputation:

- topology updates,
- link cost changes,
- liveness changes,
- recovery events.

There is no batching or debounce mechanism in the current implementation, so frequent topology changes would produce repeated recompute-and-distribute cycles.

## Frontend Scalability Notes

The dashboard currently polls periodically and renders:

- charts,
- event timeline,
- topology graph,
- animated packets,
- flow activity,
- link counters.

This is appropriate for a classroom-scale topology. With many more routers and links, the browser would likely become another bottleneck, especially on the topology page.

## Overall Assessment

The current architecture already supports academic scaling from a very small demo toward a moderately larger lab topology because:

- routers are config-driven,
- the graph is built dynamically,
- route calculation is not hardcoded to specific router names,
- the Controller centralizes state cleanly.

However, the implementation remains best suited to:

- single-controller execution,
- small to medium lab topologies,
- modest telemetry volume,
- demonstration and teaching use.

For future reuse beyond that scope, the main pressure points are:

- repeated full recomputation,
- repeated full-table replacement,
- MySQL connection overhead,
- single-process control-plane concentration,
- increasingly heavy dashboard rendering.
