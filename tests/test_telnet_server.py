"""Tests for TelnetServer."""
from __future__ import annotations

import socket

import pytest
from conftest import raw_socket

from miniboa import TelnetServer, TelnetClient


class TestTelnetServerBasics:
    """Basic server functionality tests."""

    def test_accepts_connection(self, server, clients):
        with raw_socket() as sock:
            server.poll()
            assert len(clients) == 1

    def test_sends_data_to_client(self, server, clients):
        with raw_socket() as sock:
            server.poll()
            clients[-1].send("test")
            server.poll()
            data = sock.recv(4)
            assert data.decode("utf-8") == "test"

    def test_client_count(self, server, clients):
        assert server.client_count() == 0
        with raw_socket() as sock:
            server.poll()
            assert server.client_count() == 1

    def test_client_list(self, server, clients):
        with raw_socket() as sock:
            server.poll()
            client_list = list(server.client_list())
            assert len(client_list) == 1
            assert isinstance(client_list[0], TelnetClient)


class TestTelnetServerLifecycle:
    """Server lifecycle and callback tests."""

    def test_on_connect_called(self, clients):
        connected = []
        srv = TelnetServer(
            port=7778,
            on_connect=lambda c: connected.append(c),
            timeout=0.05,
        )
        try:
            with raw_socket(port=7778):
                srv.poll()
                assert len(connected) == 1
        finally:
            srv.stop()

    def test_on_disconnect_called_when_client_closes(self, clients):
        disconnected = []
        srv = TelnetServer(
            port=7779,
            on_connect=lambda c: None,
            on_disconnect=lambda c: disconnected.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.connect(('127.0.0.1', 7779))
            srv.poll()
            sock.close()
            srv.poll()  # detect disconnect
            srv.poll()  # process disconnect
            assert len(disconnected) == 1
        finally:
            srv.stop()

    def test_stop_closes_server(self, server, clients):
        server.stop()
        # Trying to connect after stop should fail
        sock = socket.socket()
        sock.settimeout(0.5)
        try:
            sock.connect(('127.0.0.1', 7777))
            assert False, "Should not be able to connect after stop"
        except (ConnectionRefusedError, OSError):
            pass  # expected
        finally:
            sock.close()


class TestTelnetServerMaxConnections:
    """Max connections enforcement tests."""

    def test_respects_max_connections(self):
        srv = TelnetServer(
            port=7780,
            max_connections=2,
            on_connect=lambda c: None,
            timeout=0.05,
        )
        sockets = []
        try:
            # Connect max_connections clients
            for _ in range(2):
                sock = socket.socket()
                sock.connect(('127.0.0.1', 7780))
                sockets.append(sock)
                srv.poll()

            assert srv.client_count() == 2

            # Third connection should be refused
            sock3 = socket.socket()
            sock3.connect(('127.0.0.1', 7780))
            sockets.append(sock3)
            srv.poll()

            # Server should still only have 2 clients
            assert srv.client_count() == 2
        finally:
            for sock in sockets:
                sock.close()
            srv.stop()


class TestTelnetServerConfiguration:
    """Server configuration tests."""

    def test_custom_encoding(self, utf8_server, clients):
        with raw_socket() as sock:
            utf8_server.poll()
            clients[-1].send("⁒⁄")
            utf8_server.poll()
            data = sock.recv(8)
            assert data.decode("utf-8") == "⁒⁄"

    def test_custom_client_class(self):
        class CustomClient(TelnetClient):
            custom_attr = True

        srv = TelnetServer(
            port=7781,
            client_class=CustomClient,
            on_connect=lambda c: None,
            timeout=0.05,
        )
        try:
            with raw_socket(port=7781):
                srv.poll()
                client = list(srv.client_list())[0]
                assert isinstance(client, CustomClient)
                assert client.custom_attr is True
        finally:
            srv.stop()

    def test_invalid_client_class_raises(self):
        class NotAClient:
            pass

        try:
            TelnetServer(
                port=7782,
                client_class=NotAClient,
                timeout=0.05,
            )
            assert False, "Should raise TypeError"
        except TypeError:
            pass  # expected


class MockSocket:
    def __init__(self):
        self._recv_queue = []

    def fileno(self):
        return 999

    def queue_recv(self, data):
        self._recv_queue.append(data)

    def recv(self, size):
        return self._recv_queue.pop(0) if self._recv_queue else b''


@pytest.mark.parametrize("chunk1,chunk2,expected", [
    # here we have unicode encoded as utf-8 bytes, they are in "broken" up chunks, that the first
    # read call only receives up to 'chunk1', and the second 'chunk2' -- prove that the full
    # completed sequence is received by successful use of incrementaldecoder.
    (b'caf\xc3', b'\xa9\n', 'café'),
    (b'price: \xe2', b'\x82\xac100\n', 'price: €100'),
    (b'hi \xf0\x9f', b'\x98\x80\n', 'hi 😀'),
])
def test_incremental_decoder_split_utf8(chunk1, chunk2, expected):
    mock_sock = MockSocket()
    client = TelnetClient(mock_sock, ('127.0.0.1', 12345), encoding='utf-8')

    mock_sock.queue_recv(chunk1)
    client.socket_recv()

    mock_sock.queue_recv(chunk2)
    client.socket_recv()

    assert client.cmd_ready is True
    assert client.get_command() == expected


def test_encoding_change_reinitializes_decoder():
    mock_sock = MockSocket()
    client = TelnetClient(mock_sock, ('127.0.0.1', 12345), encoding='cp1252')
    assert client.encoding == 'cp1252'

    client.encoding = 'utf-8'
    assert client.encoding == 'utf-8'

    mock_sock.queue_recv(b'caf\xc3\xa9\n')
    client.socket_recv()
    assert client.get_command() == 'café'
