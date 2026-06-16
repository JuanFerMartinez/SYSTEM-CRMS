from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_config(config_path: str | None = None) -> dict[str, Any]:
    # Every executable module resolves its runtime behavior from JSON files,
    # so this loader stays intentionally small and reusable across apps.
    path = Path(config_path or "config.json")
    with path.open("r", encoding="utf-8") as config_file:
        return json.load(config_file)


def get_controller_config(config: dict[str, Any]) -> dict[str, Any]:
    # The controller JSON stores its runtime settings under the "controller" key.
    return config["controller"]


def get_topology_config(config: dict[str, Any]) -> dict[str, Any]:
    return config.get("topology", {})


def get_router_app_config(config: dict[str, Any]) -> dict[str, Any]:
    # Each router file is a self-contained JSON document for one router instance.
    return config["router"]


def get_monitoring_config(config: dict[str, Any]) -> dict[str, Any]:
    return config["monitoring"]


def get_traffic_client_config(config: dict[str, Any]) -> dict[str, Any]:
    return config["traffic_client"]
