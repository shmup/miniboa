"""Tests for TelnetClient."""
from __future__ import annotations

import socket
import time
from unittest.mock import Mock

from miniboa.telnet import (
    TelnetClient,
    TelnetOption,
    ConnectionLost,
    IAC,
    WILL,
    WONT,
    DO,
    DONT,
    SB,
    SE,
    ECHO,
    NAWS,
    SGA,
    TTYPE,
    IS,
)


def make_client(encoding: str = 'utf-8') -> TelnetClient:
    """Create a TelnetClient with a mock socket for testing."""
    mock_sock = Mock(spec=socket.socket)
    mock_sock.fileno.return_value = 42
    return TelnetClient(mock_sock, ('127.0.0.1', 12345), encoding=encoding)


class TestTelnetClientBasics:
    """Basic TelnetClient functionality tests."""

    def test_initial_state(self):
        client = make_client()
        assert client.active is True
        assert client.address == '127.0.0.1'
        assert client.port == 12345
        assert client.columns == 80
        assert client.rows == 24
        assert client.send_pending is False

    def test_addrport(self):
        client = make_client()
        assert client.addrport() == '127.0.0.1:12345'

    def test_deactivate(self):
        client = make_client()
        assert client.active is True
        client.deactivate()
        assert client.active is False

    def test_duration(self):
        client = make_client()
        time.sleep(0.01)
        assert client.duration() >= 0.01

    def test_idle(self):
        client = make_client()
        time.sleep(0.01)
        assert client.idle() >= 0.01


class TestTelnetClientSend:
    """Tests for send methods."""

    def test_send_sets_pending(self):
        client = make_client()
        assert client.send_pending is False
        client.send("Hello")
        assert client.send_pending is True

    def test_send_converts_newlines(self):
        client = make_client()
        client.send("line1\nline2")
        assert client.send_buffer == b"line1\r\nline2"

    def test_send_empty_does_nothing(self):
        client = make_client()
        client.send("")
        assert client.send_pending is False
        assert client.send_buffer == b""

    def test_send_cc_converts_colors(self):
        client = make_client()
        client.use_ansi = True
        client.send_cc("^rRed")
        assert "\x1b[22;31m" in client.send_buffer.decode("latin-1")

    def test_send_cc_strips_when_no_ansi(self):
        client = make_client()
        client.use_ansi = False
        client.send_cc("^rRed")
        assert client.send_buffer == b"Red"

    def test_send_wrapped(self):
        client = make_client()
        client.columns = 40
        client.send_wrapped("word " * 20)
        # Should have multiple lines with CRLF
        assert "\r\n" in client.send_buffer.decode("latin-1")


class TestTelnetClientRecv:
    """Tests for receive and command parsing."""

    def test_get_command_empty(self):
        client = make_client()
        assert client.get_command() is None
        assert client.cmd_ready is False

    def test_get_command_from_list(self):
        client = make_client()
        client.command_list = ['hello', 'world']
        client.cmd_ready = True

        assert client.get_command() == 'hello'
        assert client.cmd_ready is True  # still has one left

        assert client.get_command() == 'world'
        assert client.cmd_ready is False  # now empty

    def test_recv_buffer_to_command(self):
        client = make_client()
        # Simulate receiving a complete line
        client.recv_buffer = "hello\nworld"
        # Process manually what socket_recv would do
        while True:
            mark = client.recv_buffer.find('\n')
            if mark == -1:
                break
            cmd = client.recv_buffer[:mark].strip()
            client.command_list.append(cmd)
            client.cmd_ready = True
            client.recv_buffer = client.recv_buffer[mark + 1:]

        assert client.get_command() == 'hello'
        assert client.recv_buffer == 'world'


class TestTelnetClientEcho:
    """Tests for echo modes."""

    def test_echo_off_by_default(self):
        client = make_client()
        assert client.telnet_echo is False

    def test_request_will_echo(self):
        client = make_client()
        client.request_will_echo()
        assert client.telnet_echo is True
        # Should send IAC WILL ECHO
        assert f"{IAC}{WILL}{ECHO}" in client.send_buffer.decode("latin-1")

    def test_request_wont_echo(self):
        client = make_client()
        client.telnet_echo = True
        client.request_wont_echo()
        assert client.telnet_echo is False
        assert f"{IAC}{WONT}{ECHO}" in client.send_buffer.decode("latin-1")

    def test_password_mode_on(self):
        client = make_client()
        client.password_mode_on()
        # Should send IAC WILL ECHO (so client doesn't echo)
        assert f"{IAC}{WILL}{ECHO}" in client.send_buffer.decode("latin-1")

    def test_password_mode_off(self):
        client = make_client()
        client.password_mode_off()
        # Should send IAC WONT ECHO
        assert f"{IAC}{WONT}{ECHO}" in client.send_buffer.decode("latin-1")


class TestTelnetClientLineEditing:
    """Backspace and Enter from clients that send each key as it's typed."""

    def test_backspace_edits_the_line(self):
        client = make_client()
        client._process_data(b'lok\x7f\x08ook\r\n')
        assert client.get_command() == 'look'
        assert client.send_buffer == b''

    def test_backspace_erases_echoed_character(self):
        client = make_client()
        client.telnet_echo = True
        client._process_data('é\x7f'.encode())
        assert client.recv_buffer == ''
        assert client.send_buffer == 'é\b \b'.encode()

    def test_backspace_stops_at_line_start(self):
        client = make_client()
        client.telnet_echo = True
        client._process_data(b'\x7f')
        assert client.send_buffer == b''
        client._process_data(b'look\r\n\x7fnorth\r\n')
        assert client.command_list == ['look', 'north']

    def test_password_echo_has_no_star_for_enter(self):
        client = make_client()
        client.telnet_echo = True
        client.telnet_echo_password = True
        client._process_data(b'abc\r\n')
        assert client.send_buffer == b'***\r\r\n'

    def test_enter_as_cr_nul(self):
        client = make_client()
        client._process_data(b'look\r')
        client._process_data(b'\x00north\r\x00')
        assert client.command_list == ['look', 'north']
        assert client.recv_buffer == ''


class TestTelnetClientIAC:
    """Tests for IAC command handling."""

    def test_iac_sniffer_normal_byte(self):
        client = make_client()
        client._iac_sniffer('a')
        assert client.recv_buffer == 'a'

    def test_iac_sniffer_starts_sequence(self):
        client = make_client()
        client._iac_sniffer(IAC)
        assert client.telnet_got_iac is True
        assert client.recv_buffer == ''

    def test_iac_do_command(self):
        client = make_client()
        # Simulate IAC DO ECHO
        client._iac_sniffer(IAC)
        client._iac_sniffer(DO)
        assert client.telnet_got_cmd == DO
        client._iac_sniffer(ECHO)
        # Should have processed the 3-byte command
        assert client.telnet_got_iac is False
        assert client.telnet_got_cmd is None

    def test_iac_will_command(self):
        client = make_client()
        # First request NAWS so client knows we want it
        client.request_naws()
        client.send_buffer = b''  # clear the request

        # Simulate IAC WILL NAWS response
        client._iac_sniffer(IAC)
        client._iac_sniffer(WILL)
        client._iac_sniffer(NAWS)

        # Should be ready to receive window size
        assert client.telnet_got_iac is False

    def test_request_naws(self):
        client = make_client()
        client.request_naws()
        assert f"{IAC}{DO}{NAWS}" in client.send_buffer.decode("latin-1")

    def test_request_do_sga(self):
        client = make_client()
        client.request_do_sga()
        assert f"{IAC}{DO}{SGA}" in client.send_buffer.decode("latin-1")

    def test_request_terminal_type(self):
        client = make_client()
        client.request_terminal_type()
        assert f"{IAC}{DO}{TTYPE}" in client.send_buffer.decode("latin-1")


class TestTelnetClientNAWS:
    """Tests for NAWS (Negotiate About Window Size)."""

    def test_naws_subnegotiation(self):
        client = make_client()
        # Request NAWS first
        client.request_naws()
        client.send_buffer = b''

        # Simulate client sending window size: 120 x 40
        # Format: IAC SB NAWS <width-high> <width-low> <height-high> <height-low> IAC SE
        client._iac_sniffer(IAC)
        client._iac_sniffer(SB)
        assert client.telnet_got_sb is True

        # Window size bytes: 120 = 0x0078, 40 = 0x0028
        client._iac_sniffer(NAWS)
        client._iac_sniffer(chr(0))   # width high byte
        client._iac_sniffer(chr(120)) # width low byte
        client._iac_sniffer(chr(0))   # height high byte
        client._iac_sniffer(chr(40))  # height low byte

        client._iac_sniffer(IAC)
        client._iac_sniffer(SE)

        assert client.columns == 120
        assert client.rows == 40


class TestTelnetClientTerminalType:
    """Tests for terminal type negotiation."""

    def test_terminal_type_default(self):
        client = make_client()
        assert client.terminal_type == 'ANSI'

    def test_terminal_type_subnegotiation(self):
        client = make_client()
        # Request terminal type first
        client.request_terminal_type()
        client.send_buffer = b''

        # Simulate client responding with terminal type
        # Format: IAC SB TTYPE IS <type> IAC SE
        client._iac_sniffer(IAC)
        client._iac_sniffer(SB)

        client._iac_sniffer(TTYPE)
        client._iac_sniffer(IS)
        for char in 'xterm-256color':
            client._iac_sniffer(char)

        client._iac_sniffer(IAC)
        client._iac_sniffer(SE)

        assert client.terminal_type == 'xterm-256color'


class TestTelnetOption:
    """Tests for TelnetOption dataclass."""

    def test_default_values(self):
        opt = TelnetOption()
        assert opt.local_option == -1  # UNKNOWN
        assert opt.remote_option == -1
        assert opt.reply_pending is False

    def test_custom_values(self):
        opt = TelnetOption(local_option=1, remote_option=0, reply_pending=True)
        assert opt.local_option == 1
        assert opt.remote_option == 0
        assert opt.reply_pending is True


class TestConnectionLost:
    """Tests for ConnectionLost exception."""

    def test_can_raise(self):
        try:
            raise ConnectionLost()
        except ConnectionLost:
            pass  # expected

    def test_with_message(self):
        try:
            raise ConnectionLost("Client disconnected")
        except ConnectionLost as e:
            assert str(e) == "Client disconnected"


class TestNonLatinEncoding:
    """Telnet sequences must survive whatever the text encoding is."""

    def test_negotiation_mixed_with_text(self):
        client = make_client('utf-8')
        client.request_naws()
        assert client.send_buffer == b'\xff\xfd\x1f'

        # a NAWS reply landing in the middle of a two-byte character
        client._process_data(b'caf\xc3\xff\xfb\x1f\xff\xfa\x1f\x00\x78\x00\x28\xff\xf0\xa9\n')
        assert (client.columns, client.rows) == (120, 40)
        assert client.get_command() == 'café'

    def test_partial_character_is_not_a_disconnect(self):
        client = make_client('utf-8')
        client.sock.recv.side_effect = [b'\xc3', b'\xa9\n']
        client.socket_recv()
        client.socket_recv()
        assert client.get_command() == 'é'

    def test_partial_send_keeps_remaining_bytes(self):
        client = make_client('utf-8')
        client.send('ééé')
        client.sock.send.return_value = 3
        client.socket_send()
        assert client.send_buffer == 'ééé'.encode()[3:]

    def test_echo_of_undecodable_byte(self):
        client = make_client('cp1252')
        client.telnet_echo = True
        client._process_data(b'\x81')
        assert client.send_buffer == b'?'
        assert client.send_pending is True
