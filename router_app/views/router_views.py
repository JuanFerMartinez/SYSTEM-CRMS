from __future__ import annotations

from typing import Any


class CLIConsoleView:
    @staticmethod
    def print_message(message: str) -> None:
        print(message)


class LocalTablesView:
    @staticmethod
    def render(routing_table: list[dict[str, Any]], forwarding_table: list[dict[str, Any]]) -> dict[str, Any]:
        # The router CLI groups both in-memory tables because they are the main
        # artifacts students inspect after rule installation.
        return {"routing_table": routing_table, "forwarding_table": forwarding_table}


class LocalMetricsView:
    @staticmethod
    def render(metrics: dict[str, Any] | None) -> dict[str, Any]:
        return {"local_metrics": metrics}


class ConfigurationView:
    @staticmethod
    def render(config: dict[str, Any]) -> dict[str, Any]:
        # Exposing the loaded config helps verify that each router instance is
        # running with the expected identity, ports and neighbor set.
        return {"configuration": config}
