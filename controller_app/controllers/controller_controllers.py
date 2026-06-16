from __future__ import annotations

from typing import Any

from controller_app.services.controller_services import (
    DashboardService,
    EventAndStateService,
    ForwardingRuleGenerationService,
    LinkManagementService,
    MaintenanceService,
    PolicyService,
    RouteComputationService,
    RouteDistributionService,
    SecurityService,
    TelemetryService,
    TopologyService,
)
from controller_app.views.controller_views import (
    AlertsEventsView,
    CLIView,
    RoutesPathsVisualizationView,
    TablesRulesView,
    TopologyView,
    WebDashboardView,
)
from shared.json_protocol import build_message


class AuthController:
    def __init__(self, security_service: SecurityService, controller_id: str) -> None:
        self.security_service = security_service
        self.controller_id = controller_id

    def build_register_ack(self, router_id: str) -> dict[str, Any]:
        # REGISTER_ACK is the first message that turns a raw TCP connection into
        # a tracked controller session for a router.
        return build_message(
            "REGISTER_ACK",
            self.controller_id,
            router_id,
            {"session_token": self.security_service.issue_session_token(router_id)},
        )


class TopologyController:
    def __init__(
        self,
        topology_service: TopologyService,
        maintenance_service: MaintenanceService,
        link_management_service: LinkManagementService,
    ) -> None:
        self.topology_service = topology_service
        self.maintenance_service = maintenance_service
        self.link_management_service = link_management_service

    def register_router_identity(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.topology_service.register_router_identity(payload)

    def register_router_topology(self, payload: dict[str, Any], recompute: bool = True) -> dict[str, Any]:
        # Recompute is enabled for normal operation so every topology refresh
        # can immediately affect routes and forwarding rules.
        result = self.topology_service.register_router_topology(payload)
        if recompute:
            self.maintenance_service.recompute_and_distribute()
        return result

    def recompute_routes(self) -> None:
        self.maintenance_service.recompute_and_distribute()

    def update_link_cost(self, source_router: str, target_router: str, new_cost: int) -> dict[str, Any]:
        return self.link_management_service.update_link_cost(source_router, target_router, new_cost)

    def get_topology(self) -> dict[str, Any]:
        return TopologyView.render(self.topology_service.get_topology())


class RouteController:
    def __init__(self, route_computation_service: RouteComputationService) -> None:
        self.route_computation_service = route_computation_service

    def get_routes(self) -> dict[str, Any]:
        return RoutesPathsVisualizationView.render(self.route_computation_service.get_routes())


class ForwardingRuleController:
    def __init__(
        self,
        forwarding_rule_generation_service: ForwardingRuleGenerationService,
        route_distribution_service: RouteDistributionService,
    ) -> None:
        self.forwarding_rule_generation_service = forwarding_rule_generation_service
        self.route_distribution_service = route_distribution_service

    def get_rules(self) -> dict[str, Any]:
        return TablesRulesView.render(self.forwarding_rule_generation_service.get_all_rules())

    def distribute_to_all(self) -> None:
        self.route_distribution_service.distribute_rules_to_all()


class EventController:
    def __init__(self, event_state_service: EventAndStateService) -> None:
        self.event_state_service = event_state_service

    def get_events_and_alerts(self) -> dict[str, Any]:
        return AlertsEventsView.render(
            self.event_state_service.get_events(),
            self.event_state_service.get_alerts(),
        )


class PolicySecurityController:
    def __init__(self, policy_service: PolicyService) -> None:
        self.policy_service = policy_service

    def get_policies(self) -> list[dict[str, Any]]:
        return self.policy_service.get_policies()


class APIController:
    def __init__(
        self,
        topology_controller: TopologyController,
        route_controller: RouteController,
        forwarding_rule_controller: ForwardingRuleController,
        event_controller: EventController,
        telemetry_controller: "TelemetryController",
    ) -> None:
        self.topology_controller = topology_controller
        self.route_controller = route_controller
        self.forwarding_rule_controller = forwarding_rule_controller
        self.event_controller = event_controller
        self.telemetry_controller = telemetry_controller

    def get_dashboard(self) -> dict[str, Any]:
        dashboard_payload = {
            "topology": self.topology_controller.get_topology(),
            "routes": self.route_controller.get_routes(),
            "metrics": self.telemetry_controller.get_metrics(),
        }
        return WebDashboardView.render(dashboard_payload)


class DashboardController:
    def __init__(self, dashboard_service: DashboardService) -> None:
        self.dashboard_service = dashboard_service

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


class TelemetryController:
    def __init__(self, telemetry_service: TelemetryService) -> None:
        self.telemetry_service = telemetry_service

    def process_heartbeat(self, router_id: str) -> None:
        self.telemetry_service.process_heartbeat(router_id)

    def process_status_report(self, router_id: str, payload: dict[str, Any]) -> None:
        self.telemetry_service.process_status_report(router_id, payload)

    def process_rules_ack(self, router_id: str, payload: dict[str, Any]) -> None:
        self.telemetry_service.process_rules_ack(router_id, payload)

    def get_metrics(self) -> dict[str, Any]:
        return {"metrics": self.telemetry_service.get_router_metrics()}

    def check_liveness(self) -> list[dict[str, Any]]:
        return self.telemetry_service.evaluate_router_liveness()


class ControllerCLI:
    def __init__(
        self,
        topology_controller: TopologyController,
        route_controller: RouteController,
        forwarding_rule_controller: ForwardingRuleController,
        event_controller: EventController,
        telemetry_controller: TelemetryController,
    ) -> None:
        self.topology_controller = topology_controller
        self.route_controller = route_controller
        self.forwarding_rule_controller = forwarding_rule_controller
        self.event_controller = event_controller
        self.telemetry_controller = telemetry_controller

    def show_dashboard(self) -> None:
        CLIView.print_section("TOPOLOGY", self.topology_controller.get_topology())
        CLIView.print_section("ROUTES", self.route_controller.get_routes())
        CLIView.print_section("RULES", self.forwarding_rule_controller.get_rules())
        CLIView.print_section("METRICS", self.telemetry_controller.get_metrics())
        CLIView.print_section("EVENTS", self.event_controller.get_events_and_alerts())

    def update_link_cost(self, source_router: str, target_router: str, new_cost: int) -> dict[str, Any]:
        return self.topology_controller.update_link_cost(source_router, target_router, new_cost)

    def run_command(self, command_line: str) -> str:
        # The CLI is intentionally minimal: it is used mostly for demos and
        # manual link-cost changes during presentations.
        command_parts = command_line.strip().split()
        if not command_parts:
            return "Empty command."
        if command_parts[0] == "show":
            self.show_dashboard()
            return "Dashboard refreshed."
        if command_parts[0] == "link-cost" and len(command_parts) == 4:
            result = self.update_link_cost(command_parts[1], command_parts[2], int(command_parts[3]))
            return str(result)
        return "Supported commands: show | link-cost <source_router> <target_router> <new_cost>"
