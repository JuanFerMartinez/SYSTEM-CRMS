from __future__ import annotations

from fastapi import Body, FastAPI
from fastapi.responses import HTMLResponse

from shared.serialization import normalize_for_json


def create_api(
    api_controller,
    dashboard_controller,
    topology_controller,
    route_controller,
    forwarding_rule_controller,
    event_controller,
    telemetry_controller,
):
    # This FastAPI app exposes the controller state for monitoring tools and
    # also mirrors the same data consumed by the dashboard's JS polling layer.
    app = FastAPI(title="CRMS Controller API")

    @app.get("/", response_class=HTMLResponse)
    def home():
        return """
        <html>
            <head><title>CRMS Controller Dashboard</title></head>
            <body>
                <h1>CRMS Controller Dashboard</h1>
                <p>Vista de gestión del Control Plane.</p>
                <ul>
                    <li><a href="/dashboard">/dashboard</a></li>
                    <li><a href="/routers">/routers</a></li>
                    <li><a href="/topology">/topology</a></li>
                    <li><a href="/routes">/routes</a></li>
                    <li><a href="/forwarding-rules">/forwarding-rules</a></li>
                    <li><a href="/metrics">/metrics</a></li>
                    <li><a href="/events">/events</a></li>
                    <li><a href="/alerts">/alerts</a></li>
                </ul>
            </body>
        </html>
        """

    @app.get("/routers")
    def get_routers():
        return normalize_for_json(topology_controller.get_topology()["routers"])

    @app.get("/api/routers")
    def get_routers_api():
        return normalize_for_json(dashboard_controller.get_routers())

    @app.get("/topology")
    def get_topology():
        return normalize_for_json(topology_controller.get_topology())

    @app.get("/api/topology")
    def get_topology_api():
        return normalize_for_json(dashboard_controller.get_topology())

    @app.get("/routes")
    def get_routes():
        return normalize_for_json({"routes": dashboard_controller.get_routes()})

    @app.get("/api/routes")
    def get_routes_api():
        return normalize_for_json(dashboard_controller.get_routes())

    @app.get("/metrics")
    def get_metrics():
        return normalize_for_json(telemetry_controller.get_metrics())

    @app.get("/api/metrics")
    def get_metrics_api():
        return normalize_for_json(dashboard_controller.get_metrics())

    @app.get("/events")
    def get_events():
        return normalize_for_json(event_controller.get_events_and_alerts()["events"])

    @app.get("/api/events")
    def get_events_api():
        return normalize_for_json(dashboard_controller.get_events())

    @app.get("/alerts")
    def get_alerts():
        return normalize_for_json(event_controller.get_events_and_alerts()["alerts"])

    @app.get("/api/alerts")
    def get_alerts_api():
        return normalize_for_json(dashboard_controller.get_alerts())

    @app.get("/forwarding-rules")
    def get_forwarding_rules():
        return normalize_for_json({"forwarding_rules": dashboard_controller.get_forwarding_rules()})

    @app.get("/api/forwarding-rules")
    def get_forwarding_rules_api():
        return normalize_for_json(dashboard_controller.get_forwarding_rules())

    @app.get("/dashboard")
    def get_dashboard():
        return normalize_for_json(api_controller.get_dashboard())

    @app.get("/api/summary")
    def get_summary_api():
        return normalize_for_json(dashboard_controller.get_summary())

    @app.post("/links/update-cost")
    def update_link_cost(payload=Body(...)):
        return normalize_for_json(
            topology_controller.update_link_cost(
            payload["source_router"],
            payload["target_router"],
            int(payload["new_cost"]),
        )
        )

    @app.post("/api/links/update-cost")
    def update_link_cost_api(payload=Body(...)):
        return normalize_for_json(
            topology_controller.update_link_cost(
            payload["source_router"],
            payload["target_router"],
            int(payload["new_cost"]),
        )
        )

    return app
