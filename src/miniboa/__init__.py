"""Asynchronous, single-threaded, poll-based Telnet server."""
from __future__ import annotations

from .async_server import AsyncTelnetServer
from .server import TelnetServer
from .telnet import ConnectionLost, TelnetClient

__version__ = "2.0.0"
__all__ = ["TelnetServer", "TelnetClient", "ConnectionLost", "AsyncTelnetServer"]
