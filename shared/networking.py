from __future__ import annotations

import socket
import ssl
from typing import Any

from shared.json_protocol import decode_message, encode_message


def create_server_ssl_context(tls_config: dict[str, Any]) -> ssl.SSLContext | None:
    # TLS is optional in the current project; when disabled, the caller simply
    # continues with raw sockets to keep the academic setup lightweight.
    if not tls_config.get("enabled", False):
        return None
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(tls_config["certfile"], tls_config["keyfile"])
    cafile = tls_config.get("cafile")
    if cafile:
        context.load_verify_locations(cafile)
    context.verify_mode = ssl.CERT_REQUIRED if tls_config.get("verify_client", False) else ssl.CERT_NONE
    return context


def create_client_ssl_context(tls_config: dict[str, Any]) -> ssl.SSLContext | None:
    if not tls_config.get("enabled", False):
        return None
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    cafile = tls_config.get("cafile")
    if cafile:
        context.load_verify_locations(cafile)
    else:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def send_tcp_message(connection: socket.socket, message: dict[str, Any]) -> None:
    # TCP messages use a newline-delimited JSON stream.
    connection.sendall(encode_message(message))


def receive_tcp_message(connection_file: Any) -> dict[str, Any] | None:
    # makefile(...).readline() lets the controller and routers consume one
    # JSON envelope at a time over a long-lived socket session.
    raw_line = connection_file.readline()
    if not raw_line:
        return None
    return decode_message(raw_line)


def send_udp_message(sock: socket.socket, host: str, port: int, message: dict[str, Any]) -> None:
    sock.sendto(encode_message(message), (host, port))
