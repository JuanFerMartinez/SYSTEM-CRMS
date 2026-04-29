from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


CONTROL_MESSAGE_TYPES = {
    "REGISTER_ROUTER",
    "TOPOLOGY_UPDATE",
    "REGISTER_ACK",
    "ROUTE_RULES",
    "ROUTE_RULES_ACK",
    "HEARTBEAT",
    "STATUS_REPORT",
    "LINK_COST_UPDATE",
    "ERROR",
}

DATA_MESSAGE_TYPES = {
    "DATA_PACKET",
    "FORWARD_PACKET",
    "PACKET_DELIVERED",
}

ALL_MESSAGE_TYPES = CONTROL_MESSAGE_TYPES | DATA_MESSAGE_TYPES


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_message(
    message_type: str,
    source: str,
    destination: str,
    payload: dict[str, Any],
    timestamp: str | None = None,
) -> dict[str, Any]:
    if message_type not in ALL_MESSAGE_TYPES:
        raise ValueError(f"Unsupported message type: {message_type}")
    return {
        "type": message_type,
        "source": source,
        "destination": destination,
        "timestamp": timestamp or utc_timestamp(),
        "payload": payload,
    }


def validate_message(message: dict[str, Any]) -> None:
    required_fields = {"type", "source", "destination", "timestamp", "payload"}
    missing_fields = required_fields - message.keys()
    if missing_fields:
        raise ValueError(f"Message missing fields: {sorted(missing_fields)}")
    if message["type"] not in ALL_MESSAGE_TYPES:
        raise ValueError(f"Unsupported message type: {message['type']}")
    if not isinstance(message["payload"], dict):
        raise ValueError("Message payload must be a JSON object")


def encode_message(message: dict[str, Any]) -> bytes:
    validate_message(message)
    return (json.dumps(message) + "\n").encode("utf-8")


def decode_message(raw_data: bytes | str) -> dict[str, Any]:
    if isinstance(raw_data, bytes):
        raw_data = raw_data.decode("utf-8")
    message = json.loads(raw_data.strip())
    validate_message(message)
    return message
