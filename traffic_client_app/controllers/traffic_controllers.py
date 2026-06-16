from __future__ import annotations

from traffic_client_app.services.traffic_services import TrafficGenerationService
from traffic_client_app.views.traffic_views import TrafficConsoleView


class TrafficController:
    def __init__(self, traffic_generation_service: TrafficGenerationService) -> None:
        self.traffic_generation_service = traffic_generation_service

    def send(self, ingress_router_id: str, source_ip: str, destination_ip: str, payload: dict) -> None:
        # This controller keeps the CLI thin and delegates packet creation and
        # response waiting to the service layer.
        response = self.traffic_generation_service.send_packet(
            ingress_router_id,
            source_ip,
            destination_ip,
            payload,
        )
        if response is None:
            TrafficConsoleView.print_result("No PACKET_DELIVERED response received within timeout.")
            return
        TrafficConsoleView.print_result(str(response))
