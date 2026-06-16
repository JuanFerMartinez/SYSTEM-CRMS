from __future__ import annotations

import argparse

from shared.config_loader import get_traffic_client_config, load_config
from traffic_client_app.controllers.traffic_controllers import TrafficController
from traffic_client_app.services.traffic_services import TrafficGenerationService


def main() -> None:
    # The traffic client is a one-shot sender by default: it creates one packet
    # and waits for PACKET_DELIVERED or a timeout.
    parser = argparse.ArgumentParser(description="CRMS Traffic Client App")
    parser.add_argument("--config", default="traffic_client_app/config.json")
    parser.add_argument("--ingress-router")
    parser.add_argument("--source-ip")
    parser.add_argument("--destination-ip")
    args = parser.parse_args()

    config = load_config(args.config)
    traffic_config = get_traffic_client_config(config)
    controller = TrafficController(TrafficGenerationService(config["routers"]))
    controller.send(
        args.ingress_router or traffic_config["default_ingress_router"],
        args.source_ip or traffic_config["default_source"],
        args.destination_ip or traffic_config["default_destination"],
        traffic_config["default_payload"],
    )


if __name__ == "__main__":
    main()
