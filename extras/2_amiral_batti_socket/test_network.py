"""Amiral Battı network.py (NetworkManager TCP Socket) Entegrasyon Testleri."""

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from network import NetworkManager  # noqa: E402


def test_network_manager_server_client_messaging():
    srv_msgs = []
    cli_msgs = []
    srv_connected = threading.Event()
    cli_connected = threading.Event()
    srv_got_msg = threading.Event()
    cli_got_msg = threading.Event()

    def on_srv_msg(m):
        srv_msgs.append(m)
        srv_got_msg.set()

    def on_cli_msg(m):
        cli_msgs.append(m)
        cli_got_msg.set()

    def on_srv_conn(ok, _info):
        if ok:
            srv_connected.set()

    def on_cli_conn(ok, _info):
        if ok:
            cli_connected.set()

    server = NetworkManager(on_srv_msg, on_srv_conn)
    client = NetworkManager(on_cli_msg, on_cli_conn)

    try:
        server.start_server("127.0.0.1", 0)
        port = server.socket.getsockname()[1]
        client.connect_to_server("127.0.0.1", port)

        assert srv_connected.wait(timeout=3.0)
        assert cli_connected.wait(timeout=3.0)

        assert client.send_message({"type": "ATTACK", "row": 3, "col": 4}) is True
        assert srv_got_msg.wait(timeout=3.0)
        assert srv_msgs[0] == {"type": "ATTACK", "row": 3, "col": 4}

        assert server.send_message({"type": "RESULT", "status": "HIT"}) is True
        assert cli_got_msg.wait(timeout=3.0)
        assert cli_msgs[0] == {"type": "RESULT", "status": "HIT"}
    finally:
        client.stop()
        server.stop()


def test_send_message_when_disconnected_returns_false():
    mgr = NetworkManager(lambda _m: None, lambda _ok, _info: None)
    assert mgr.send_message({"type": "PING"}) is False
