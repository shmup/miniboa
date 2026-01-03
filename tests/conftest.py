from __future__ import annotations

import contextlib
import socket
from typing import TYPE_CHECKING

import pytest

from miniboa import TelnetServer, TelnetClient

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture
def clients() -> list[TelnetClient]:
    """Fresh client list per test - no global state pollution."""
    return []


@pytest.fixture
def server(clients: list[TelnetClient]) -> Generator[TelnetServer]:
    """TelnetServer with automatic cleanup after test."""
    srv = TelnetServer(
        port=7777,
        address='',
        on_connect=lambda x: clients.append(x),
        timeout=0.05,
    )
    yield srv
    srv.stop()


@pytest.fixture
def utf8_server(clients: list[TelnetClient]) -> Generator[TelnetServer]:
    """UTF-8 encoded TelnetServer with automatic cleanup."""
    srv = TelnetServer(
        port=7777,
        address='',
        on_connect=lambda x: clients.append(x),
        timeout=0.05,
        encoding='utf-8',
    )
    yield srv
    srv.stop()


@contextlib.contextmanager
def raw_socket(host: str = '127.0.0.1', port: int = 7777) -> Generator[socket.socket]:
    """Context manager for raw socket connections with proper cleanup."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(1.0)
    try:
        sock.connect((host, port))
        yield sock
    finally:
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        sock.close()
