from __future__ import annotations

from typing import Any

import requests


class ControllerMonitoringService:
    def __init__(self, controller_base_url: str) -> None:
        self.controller_base_url = controller_base_url.rstrip("/")

    def get_routers(self) -> list[dict[str, Any]]:
        # The monitoring app consumes the controller's public REST surface.
        return requests.get(f"{self.controller_base_url}/routers", timeout=5).json()

    def get_topology(self) -> dict[str, Any]:
        return requests.get(f"{self.controller_base_url}/topology", timeout=5).json()

    def get_routes(self) -> dict[str, Any]:
        return requests.get(f"{self.controller_base_url}/routes", timeout=5).json()

    def get_metrics(self) -> dict[str, Any]:
        return requests.get(f"{self.controller_base_url}/metrics", timeout=5).json()

    def get_events(self) -> list[dict[str, Any]]:
        return requests.get(f"{self.controller_base_url}/events", timeout=5).json()

    def get_alerts(self) -> list[dict[str, Any]]:
        return requests.get(f"{self.controller_base_url}/alerts", timeout=5).json()
