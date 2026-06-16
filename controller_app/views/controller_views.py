from __future__ import annotations

from typing import Any


class WebDashboardView:
    @staticmethod
    def render(data: dict[str, Any]) -> dict[str, Any]:
        # The APIController wraps dashboard sections in one object so the REST
        # endpoint can return a single payload for composite views.
        return {"dashboard": data}


class TopologyView:
    @staticmethod
    def render(topology: dict[str, Any]) -> dict[str, Any]:
        # The topology view is intentionally transparent: enrichment happens in
        # services, not in this presentation helper.
        return topology


class RoutesPathsVisualizationView:
    @staticmethod
    def render(routes: list[dict[str, Any]]) -> dict[str, Any]:
        return {"routes": routes}


class TablesRulesView:
    @staticmethod
    def render(rules: list[dict[str, Any]]) -> dict[str, Any]:
        return {"forwarding_rules": rules}


class AlertsEventsView:
    @staticmethod
    def render(events: list[dict[str, Any]], alerts: list[dict[str, Any]]) -> dict[str, Any]:
        return {"events": events, "alerts": alerts}


class CLIView:
    @staticmethod
    def print_section(title: str, payload: Any) -> None:
        # CLI output stays plain on purpose to keep demos and debugging simple.
        print(f"\n[{title}]")
        print(payload)
