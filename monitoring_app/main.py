from __future__ import annotations

import argparse
from time import sleep

from monitoring_app.controllers.monitoring_controllers import MonitoringController
from monitoring_app.services.monitoring_services import ControllerMonitoringService
from shared.config_loader import get_monitoring_config, load_config


def main() -> None:
    # Monitoring is a read-only client over REST. It does not connect to MySQL
    # or directly to routers in the current implementation.
    parser = argparse.ArgumentParser(description="CRMS Monitoring App")
    parser.add_argument("--config", default="monitoring_app/config.json")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    config = get_monitoring_config(load_config(args.config))
    service = ControllerMonitoringService(config["controller_base_url"])
    controller = MonitoringController(service)

    if args.once:
        controller.show_all()
        return

    while True:
        controller.show_all()
        sleep(config["poll_interval_seconds"])


if __name__ == "__main__":
    main()
