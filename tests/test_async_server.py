"""Tests for AsyncTelnetServer."""
from __future__ import annotations

import asyncio

import pytest

from miniboa import TelnetClient
from miniboa.async_server import AsyncTelnetServer


class TestAsyncTelnetServerBasics:
    """Basic AsyncTelnetServer functionality tests."""

    @pytest.mark.asyncio
    async def test_accepts_connection(self):
        clients: list[TelnetClient] = []

        async def on_connect(client: TelnetClient) -> None:
            clients.append(client)

        server = AsyncTelnetServer(
            port=7800,
            on_connect=on_connect,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)  # let server start

            reader, writer = await asyncio.open_connection('127.0.0.1', 7800)
            await asyncio.sleep(0.1)  # let connection be processed

            assert len(clients) == 1
            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_sends_data_to_client(self):
        clients: list[TelnetClient] = []

        async def on_connect(client: TelnetClient) -> None:
            clients.append(client)

        server = AsyncTelnetServer(
            port=7801,
            on_connect=on_connect,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7801)
            await asyncio.sleep(0.1)

            clients[0].send("Hello!")
            await asyncio.sleep(0.1)

            data = await asyncio.wait_for(reader.read(100), timeout=1.0)
            assert b"Hello!" in data

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_client_count(self):
        server = AsyncTelnetServer(
            port=7802,
            on_connect=lambda c: None,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)
            assert server.client_count() == 0

            reader, writer = await asyncio.open_connection('127.0.0.1', 7802)
            await asyncio.sleep(0.1)

            assert server.client_count() == 1

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_client_list(self):
        server = AsyncTelnetServer(
            port=7803,
            on_connect=lambda c: None,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7803)
            await asyncio.sleep(0.1)

            client_list = list(server.client_list())
            assert len(client_list) == 1
            assert isinstance(client_list[0], TelnetClient)

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


class TestAsyncTelnetServerLifecycle:
    """Lifecycle and callback tests."""

    @pytest.mark.asyncio
    async def test_on_disconnect_called(self):
        disconnected: list[TelnetClient] = []

        async def on_disconnect(client: TelnetClient) -> None:
            disconnected.append(client)

        server = AsyncTelnetServer(
            port=7804,
            on_connect=lambda c: None,
            on_disconnect=on_disconnect,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7804)
            await asyncio.sleep(0.1)

            writer.close()
            await writer.wait_closed()
            await asyncio.sleep(0.2)  # let disconnect be processed

            assert len(disconnected) == 1
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_stop_disconnects_clients(self):
        clients: list[TelnetClient] = []

        server = AsyncTelnetServer(
            port=7805,
            on_connect=lambda c: clients.append(c),
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7805)
            await asyncio.sleep(0.1)

            assert server.client_count() == 1

            await server.stop()
            await asyncio.sleep(0.1)

            assert server.client_count() == 0
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


class TestAsyncTelnetServerData:
    """Data send/receive tests."""

    @pytest.mark.asyncio
    async def test_receives_command(self):
        clients: list[TelnetClient] = []

        async def on_connect(client: TelnetClient) -> None:
            clients.append(client)

        server = AsyncTelnetServer(
            port=7806,
            on_connect=on_connect,
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7806)
            await asyncio.sleep(0.1)

            writer.write(b"hello world\r\n")
            await writer.drain()
            await asyncio.sleep(0.2)

            assert clients[0].cmd_ready is True
            assert clients[0].get_command() == "hello world"

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_custom_encoding(self):
        clients: list[TelnetClient] = []

        server = AsyncTelnetServer(
            port=7807,
            on_connect=lambda c: clients.append(c),
            encoding='utf-8',
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7807)
            await asyncio.sleep(0.1)

            clients[0].send("⁒⁄")
            await asyncio.sleep(0.1)

            data = await asyncio.wait_for(reader.read(100), timeout=1.0)
            assert "⁒⁄".encode('utf-8') in data

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @pytest.mark.asyncio
    async def test_send_then_deactivate(self):
        """Text queued before deactivate() arrives before the disconnect."""
        clients: list[TelnetClient] = []

        server = AsyncTelnetServer(
            port=7808,
            on_connect=lambda c: clients.append(c),
        )
        task = asyncio.create_task(server.start())
        try:
            await asyncio.sleep(0.1)

            reader, writer = await asyncio.open_connection('127.0.0.1', 7808)
            await asyncio.sleep(0.1)

            clients[0].send("Goodbye!")
            clients[0].deactivate()

            data = await asyncio.wait_for(reader.read(), timeout=1.0)
            assert data == b"Goodbye!"

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
