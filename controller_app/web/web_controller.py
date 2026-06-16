from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from flask import Flask, jsonify, redirect, render_template, request, url_for

from shared.serialization import normalize_for_json


class ControllerWebViewController:
    def __init__(self, dashboard_service, link_management_service, web_config: dict[str, Any]) -> None:
        self.dashboard_service = dashboard_service
        self.link_management_service = link_management_service
        self.web_config = web_config

    def get_summary(self) -> dict[str, Any]:
        return self.dashboard_service.get_summary()

    def get_routers(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_routers()

    def get_topology(self) -> dict[str, Any]:
        return self.dashboard_service.get_topology()

    def get_routes(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_routes()

    def get_forwarding_rules(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_forwarding_rules()

    def get_events(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_events()

    def get_alerts(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_alerts()

    def get_metrics(self) -> list[dict[str, Any]]:
        return self.dashboard_service.get_metrics()

    def update_link_cost(self, source_router: str, target_router: str, new_cost: int) -> dict[str, Any]:
        return self.link_management_service.update_link_cost(source_router, target_router, new_cost)


def create_web_app(dashboard_service, link_management_service, web_config: dict[str, Any]) -> Flask:
    # The Flask app is the presentation layer only; it reads from services and
    # never reaches directly into the database.
    base_dir = Path(__file__).resolve().parent
    app = Flask(
        __name__,
        template_folder=str(base_dir / "templates"),
        static_folder=str(base_dir / "static"),
    )
    web_controller = ControllerWebViewController(dashboard_service, link_management_service, web_config)

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        # UI refresh and animation settings come from JSON config so the demo
        # can be tuned without editing frontend code.
        animation_defaults = {
            "packet_duration_multiplier": 0.9,
            "delivered_duration_multiplier": 0.18,
            "flow_tick_multiplier": 0.45,
            "replay_frame_multiplier": 0.6,
            "min_packet_duration_ms": 1400,
            "min_delivered_duration_ms": 280,
            "min_flow_tick_ms": 900,
            "min_replay_frame_ms": 1200,
            "min_throughput_window_ms": 600,
        }
        theme_defaults = {
            "bg": "#0b1220",
            "bg_soft": "#121c31",
            "panel": "rgba(18, 28, 49, 0.88)",
            "panel_border": "rgba(120, 160, 220, 0.16)",
            "text": "#edf4ff",
            "text_soft": "#9fb3d9",
            "accent": "#36c1ff",
            "accent_strong": "#1d8fff",
            "success": "#29c26a",
            "warning": "#ffb648",
            "danger": "#ff5e73",
            "timeline_glow": "rgba(54, 193, 255, 0.25)",
            "packet_normal": "#36c1ff",
            "packet_delivered": "#29c26a",
            "packet_error": "#ff5e73",
            "link_active": "#29c26a",
            "link_down": "#ff5e73",
            "link_high_cost": "#ffb648",
        }
        return {
            "auto_refresh_seconds": web_config["auto_refresh_seconds"],
            "animation_config": {**animation_defaults, **web_config.get("animation", {})},
            "theme_config": {**theme_defaults, **web_config.get("theme", {})},
        }

    def load_data(loader: Callable[[], Any], fallback: Any) -> tuple[Any, str | None]:
        try:
            return loader(), None
        except Exception as error:
            return fallback, str(error)

    def render_page(
        template_name: str,
        title: str,
        active_page: str,
        context_builder: Callable[[], dict[str, Any]],
        fallback_context: dict[str, Any] | None = None,
        ):
        # Template rendering is guarded so the dashboard can show partial data
        # instead of crashing if one service call fails.
        context, error_message = load_data(context_builder, fallback_context or {})
        if not isinstance(context, dict):
            context = {"data": context}
        context = normalize_for_json(context)
        context.update(
            {
                "page_title": title,
                "active_page": active_page,
                "error_message": error_message,
            }
        )
        return render_template(template_name, **context)

    def jsonify_loader(loader: Callable[[], Any], status_code: int = 200):
        try:
            return jsonify(normalize_for_json(loader())), status_code
        except Exception as error:
            return jsonify({"error": str(error)}), 500

    @app.get("/")
    def root():
        return redirect(url_for("web_dashboard"))

    @app.get("/web/dashboard")
    def web_dashboard():
        return render_page(
            "dashboard.html",
            "Dashboard",
            "dashboard",
            lambda: {
                "summary": web_controller.get_summary(),
            },
            {"summary": {}},
        )

    @app.get("/web/routers")
    def web_routers():
        return render_page(
            "routers.html",
            "Routers",
            "routers",
            lambda: {"routers": web_controller.get_routers()},
            {"routers": []},
        )

    @app.get("/web/topology")
    def web_topology():
        return render_page(
            "topology.html",
            "Topology",
            "topology",
            lambda: {"topology": web_controller.get_topology()},
            {"topology": {"routers": [], "neighbors": [], "links": [], "snapshots": []}},
        )

    @app.get("/web/routes")
    def web_routes():
        return render_page(
            "routes.html",
            "Routes",
            "routes",
            lambda: {"routes": web_controller.get_routes()},
            {"routes": []},
        )

    @app.get("/web/forwarding")
    def web_forwarding():
        return render_page(
            "forwarding.html",
            "Forwarding Rules",
            "forwarding",
            lambda: {"forwarding_rules": web_controller.get_forwarding_rules()},
            {"forwarding_rules": []},
        )

    @app.get("/web/events")
    def web_events():
        return render_page(
            "events.html",
            "Events and Alerts",
            "events",
            lambda: {
                "events": web_controller.get_events(),
                "alerts": web_controller.get_alerts(),
            },
            {"events": [], "alerts": []},
        )

    @app.get("/web/metrics")
    def web_metrics():
        return render_page(
            "metrics.html",
            "Metrics",
            "metrics",
            lambda: {"metrics": web_controller.get_metrics()},
            {"metrics": []},
        )

    @app.get("/api/summary")
    def api_summary():
        return jsonify_loader(web_controller.get_summary)

    @app.get("/api/routers")
    def api_routers():
        return jsonify_loader(web_controller.get_routers)

    @app.get("/api/topology")
    def api_topology():
        return jsonify_loader(web_controller.get_topology)

    @app.get("/api/routes")
    def api_routes():
        return jsonify_loader(web_controller.get_routes)

    @app.get("/api/forwarding-rules")
    def api_forwarding_rules():
        return jsonify_loader(web_controller.get_forwarding_rules)

    @app.get("/api/events")
    def api_events():
        return jsonify_loader(web_controller.get_events)

    @app.get("/api/alerts")
    def api_alerts():
        return jsonify_loader(web_controller.get_alerts)

    @app.get("/api/metrics")
    def api_metrics():
        return jsonify_loader(web_controller.get_metrics)

    @app.post("/api/links/update-cost")
    def api_update_link_cost():
        payload = request.get_json(silent=True) or {}
        if not {"source_router", "target_router", "new_cost"} <= payload.keys():
            return jsonify({"error": "source_router, target_router and new_cost are required"}), 400
        try:
            result = web_controller.update_link_cost(
                payload["source_router"],
                payload["target_router"],
                int(payload["new_cost"]),
            )
        except Exception as error:
            return jsonify({"error": str(error)}), 500
        return jsonify(normalize_for_json(result)), 200

    return app
