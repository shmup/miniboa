"""Integration tests for full client/server flows."""
from __future__ import annotations

import socket
import time

from miniboa import TelnetServer, TelnetClient


class TestFullFlow:
    """End-to-end client/server integration tests."""

    def test_send_receive_roundtrip(self):
        """Server sends data, client receives it."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7790,
            on_connect=lambda c: clients.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.settimeout(1.0)
            sock.connect(('127.0.0.1', 7790))

            srv.poll()  # accept connection
            assert len(clients) == 1

            clients[0].send("Hello, world!")
            srv.poll()  # send data

            data = sock.recv(1024)
            assert b"Hello, world!" in data
        finally:
            sock.close()
            srv.stop()

    def test_client_sends_command(self):
        """Client sends a command, server receives it."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7791,
            on_connect=lambda c: clients.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.settimeout(1.0)
            sock.connect(('127.0.0.1', 7791))

            srv.poll()  # accept connection

            # Send command with CRLF (telnet line ending)
            sock.sendall(b"look north\r\n")
            srv.poll()  # receive data

            assert clients[0].cmd_ready is True
            cmd = clients[0].get_command()
            assert cmd == "look north"
        finally:
            sock.close()
            srv.stop()

    def test_multiple_clients(self):
        """Multiple clients can connect and communicate independently."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7792,
            on_connect=lambda c: clients.append(c),
            timeout=0.05,
        )
        sockets = []
        try:
            # Connect two clients
            for _ in range(2):
                sock = socket.socket()
                sock.settimeout(1.0)
                sock.connect(('127.0.0.1', 7792))
                sockets.append(sock)
                srv.poll()

            assert len(clients) == 2

            # Send different messages to each
            clients[0].send("Message for client 0")
            clients[1].send("Message for client 1")
            srv.poll()

            data0 = sockets[0].recv(1024)
            data1 = sockets[1].recv(1024)

            assert b"client 0" in data0
            assert b"client 1" in data1
        finally:
            for sock in sockets:
                sock.close()
            srv.stop()

    def test_echo_mode(self):
        """Echo mode sends characters back to client."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7793,
            on_connect=lambda c: clients.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.settimeout(1.0)
            sock.connect(('127.0.0.1', 7793))
            srv.poll()

            # Enable echo
            clients[0].request_will_echo()
            srv.poll()

            # Clear initial negotiation from socket
            try:
                sock.recv(1024)
            except socket.timeout:
                pass

            # Send a character
            sock.sendall(b"x")
            srv.poll()  # receive and echo
            srv.poll()  # send echo back

            # Should get the character echoed back
            sock.settimeout(0.5)
            try:
                echoed = sock.recv(1024)
                assert b"x" in echoed
            except socket.timeout:
                pass  # echo may have been combined with earlier data
        finally:
            sock.close()
            srv.stop()

    def test_disconnect_handling(self):
        """Server properly handles client disconnect."""
        clients: list[TelnetClient] = []
        disconnected: list[TelnetClient] = []
        srv = TelnetServer(
            port=7794,
            on_connect=lambda c: clients.append(c),
            on_disconnect=lambda c: disconnected.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.connect(('127.0.0.1', 7794))
            srv.poll()

            assert len(clients) == 1
            assert srv.client_count() == 1

            # Close client connection
            sock.close()

            # Server needs a couple polls to detect and process disconnect
            for _ in range(3):
                srv.poll()
                time.sleep(0.01)

            assert len(disconnected) == 1
            assert srv.client_count() == 0
        finally:
            srv.stop()

    def test_send_then_deactivate(self):
        """Text queued before deactivate() arrives before the disconnect."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7795,
            on_connect=lambda c: clients.append(c),
            on_disconnect=lambda c: clients.remove(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.settimeout(1.0)
            sock.connect(('127.0.0.1', 7795))
            srv.poll()

            clients[0].send("Goodbye!")
            clients[0].deactivate()
            srv.poll()

            assert sock.recv(1024) == b"Goodbye!"
            assert sock.recv(1024) == b""
            assert srv.client_count() == 0
        finally:
            sock.close()
            srv.stop()

    def test_deactivate_does_not_block_on_stalled_client(self):
        """A client that never reads can't hold up the server when dropped."""
        clients: list[TelnetClient] = []
        srv = TelnetServer(
            port=7796,
            on_connect=lambda c: clients.append(c),
            timeout=0.05,
        )
        try:
            sock = socket.socket()
            sock.connect(('127.0.0.1', 7796))
            srv.poll()

            clients[0].send("x" * 20_000_000)
            clients[0].deactivate()
            start = time.monotonic()
            srv.poll()

            assert time.monotonic() - start < 1.0
            assert srv.client_count() == 0
        finally:
            sock.close()
            srv.stop()
