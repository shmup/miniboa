"""
Async Telnet Server using asyncio.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable, ValuesView
from typing import TYPE_CHECKING

from .telnet import TelnetClient

if TYPE_CHECKING:
    pass

LOG = logging.getLogger(__name__)


async def _on_connect(client: TelnetClient) -> None:
    """Default connection handler."""
    LOG.info(f"++ Opened connection to {client.addrport()}")
    client.send("Hello, my friend. Stay awhile and listen.\n")


async def _on_disconnect(client: TelnetClient) -> None:
    """Default disconnect handler."""
    LOG.info(f"-- Lost connection to {client.addrport()}")


class AsyncTelnetServer:
    """
    Async Telnet server using asyncio.

    Reuses TelnetClient for protocol handling while managing socket I/O
    through asyncio streams.
    """

    def __init__(
        self,
        port: int = 7777,
        address: str = '',
        on_connect: Callable[[TelnetClient], Awaitable[None] | None] = _on_connect,
        on_disconnect: Callable[[TelnetClient], Awaitable[None] | None] = _on_disconnect,
        encoding: str = 'cp1252',
    ) -> None:
        """
        Create a new async Telnet server.

        port -- Port to listen on.
        address -- Address to bind to (empty for all interfaces).
        on_connect -- Async or sync callback for new connections.
        on_disconnect -- Async or sync callback for lost connections.
        encoding -- Character encoding for client communication.
        """
        self.port = port
        self.address = address
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self.encoding = encoding

        self._server: asyncio.Server | None = None
        self._clients: dict[int, tuple[TelnetClient, asyncio.Task, asyncio.StreamWriter]] = {}
        self._running = False

    async def start(self) -> None:
        """Start accepting connections. Blocks until stop() is called."""
        self._running = True
        self._server = await asyncio.start_server(
            self._handle_client,
            self.address,
            self.port,
        )
        LOG.info(f"AsyncTelnetServer listening on {self.address}:{self.port}")

        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        """Disconnect all clients and stop the server."""
        self._running = False

        # Cancel all client tasks and close writers
        for fileno, (client, task, writer) in list(self._clients.items()):
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

        self._clients.clear()

        # Stop the server
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def client_count(self) -> int:
        """Return the number of active connections."""
        return len(self._clients)

    def client_list(self) -> ValuesView[TelnetClient]:
        """Return a view of connected clients."""
        return _ClientsView(self._clients)

    async def _call_handler(
        self,
        handler: Callable[[TelnetClient], Awaitable[None] | None],
        client: TelnetClient,
    ) -> None:
        """Call a handler, awaiting if it's a coroutine."""
        result = handler(client)
        if inspect.isawaitable(result):
            await result

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle a single client connection."""
        # Get client info
        peername = writer.get_extra_info('peername')
        sock = writer.get_extra_info('socket')

        # Create TelnetClient instance
        client = TelnetClient(sock, peername, encoding=self.encoding)
        fileno = client.fileno

        # Store client with task and writer
        task = asyncio.current_task()
        self._clients[fileno] = (client, task, writer)

        try:
            # Call connect handler
            await self._call_handler(self.on_connect, client)

            # Main I/O loop
            while self._running and client.active:
                # Check for pending sends
                if client.send_pending:
                    try:
                        data = client.send_buffer.encode(self.encoding)
                        writer.write(data)
                        await writer.drain()
                        client.bytes_sent += len(data)
                        client.send_buffer = ''
                        client.send_pending = False
                    except (OSError, ConnectionError):
                        break

                # Read incoming data with timeout
                try:
                    data = await asyncio.wait_for(
                        reader.read(2048),
                        timeout=0.1,
                    )
                    if not data:
                        # Connection closed
                        break

                    # Feed bytes to TelnetClient for protocol parsing
                    text = data.decode(self.encoding)
                    client.bytes_received += len(data)
                    for byte in text:
                        client._iac_sniffer(byte)

                    # Process complete lines
                    while True:
                        mark = client.recv_buffer.find('\n')
                        if mark == -1:
                            break
                        cmd = client.recv_buffer[:mark].strip()
                        client.command_list.append(cmd)
                        client.cmd_ready = True
                        client.recv_buffer = client.recv_buffer[mark + 1:]

                except asyncio.TimeoutError:
                    # No data available, continue loop
                    pass
                except (OSError, ConnectionError):
                    break

        except asyncio.CancelledError:
            pass
        finally:
            # Clean up
            client.active = False
            if fileno in self._clients:
                del self._clients[fileno]

            # Call disconnect handler
            try:
                await self._call_handler(self.on_disconnect, client)
            except Exception:
                pass

            # Close writer
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass


class _ClientsView:
    """View that yields only TelnetClient objects from the clients dict."""

    def __init__(
        self, clients: dict[int, tuple[TelnetClient, asyncio.Task, asyncio.StreamWriter]]
    ) -> None:
        self._clients = clients

    def __iter__(self):
        for client, _, _ in self._clients.values():
            yield client

    def __len__(self):
        return len(self._clients)
