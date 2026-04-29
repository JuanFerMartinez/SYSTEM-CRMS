from __future__ import annotations

from typing import Any


class MonitoringConsoleView:
    @staticmethod
    def render(title: str, payload: Any) -> None:
        print(f"\n[{title}]")
        print(payload)

