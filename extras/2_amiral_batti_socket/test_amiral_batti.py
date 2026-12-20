"""Amiral Battı Oyun Mantığı, Protokol ve TCP Socket İstemci-Sunucu Birim Testleri."""

import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game_logic import FLEET_SPEC, BattleshipBoard  # noqa: E402
from protocol import SocketLineReader, encode_message, send_message  # noqa: E402
from server import BattleshipServer  # noqa: E402


def _sample_fleet_payload():
    return [
        {"row": idx, "col": 0, "horizontal": True}
        for idx, _ in enumerate(FLEET_SPEC)
    ]


def _recv_until(reader: SocketLineReader, expected_type: str, max_msgs: int = 10) -> dict:
    for _ in range(max_msgs):
        msg = reader.read_message()
        assert msg is not None
        if msg.get("type") == expected_type:
            return msg
    raise AssertionError(f"{expected_type} mesajı alınamadı.")


def test_board_placement_bounds_and_overlap():
    board = BattleshipBoard()
    assert board.can_place_ship(5, 0, 0, horizontal=True)
    board.place_ship("Uçak Gemisi", 5, 0, 0, horizontal=True)

    # Çakışma ve sınır dışı kontrolleri
    assert not board.can_place_ship(4, 0, 2, horizontal=False)
    assert not board.can_place_ship(4, 8, 8, horizontal=True)


def test_board_random_fleet_and_sinking():
    board = BattleshipBoard()
    ships = board.place_fleet_randomly(seed=7)
    assert len(ships) == len(FLEET_SPEC)
    assert board.is_fleet_ready()

    # Tüm gemi karelerini vurarak batırma ve oyun sonu doğrulaması
    for ship in ships:
        for idx, (r, c) in enumerate(ship.cells):
            res = board.receive_shot(r, c)
            assert res["valid"] is True
            if idx < len(ship.cells) - 1:
                assert res["result"] == "hit"
            else:
                assert res["result"] == "sunk"
                assert res["sunk_ship"] == ship.name
    assert board.all_ships_sunk()


def test_duplicate_shot_rejected():
    board = BattleshipBoard()
    board.place_ship("Hücumbot", 2, 0, 0, horizontal=True)
    first = board.receive_shot(5, 5)
    second = board.receive_shot(5, 5)
    assert first["valid"] is True and first["result"] == "miss"
    assert second["valid"] is False


def test_ndjson_protocol_framing():
    raw = encode_message({"type": "PING", "n": 1}) + encode_message({"type": "PONG", "n": 2})
    assert raw.count(b"\n") == 2


def test_tcp_server_two_clients_turn_and_win():
    srv = BattleshipServer(host="127.0.0.1", port=0)
    srv_thread = threading.Thread(target=srv.start, kwargs={"blocking": False}, daemon=True)
    srv_thread.start()

    # Sunucu portunun bağlanmasını bekle
    for _ in range(30):
        if srv.bound_port != 0:
            break
        time.sleep(0.05)
    port = srv.bound_port
    assert port > 0

    c1 = socket.create_connection(("127.0.0.1", port), timeout=5)
    c2 = socket.create_connection(("127.0.0.1", port), timeout=5)
    r1 = SocketLineReader(c1)
    r2 = SocketLineReader(c2)

    try:
        w1 = _recv_until(r1, "WELCOME")
        w2 = _recv_until(r2, "WELCOME")
        assert {w1["player_id"], w2["player_id"]} == {1, 2}

        send_message(c1, {"type": "JOIN", "name": "Emir"})
        send_message(c2, {"type": "JOIN", "name": "Rakip"})

        fleet = _sample_fleet_payload()
        send_message(c1, {"type": "PLACE_FLEET", "ships": fleet})
        send_message(c2, {"type": "PLACE_FLEET", "ships": fleet})

        gs1 = _recv_until(r1, "GAME_START")
        gs2 = _recv_until(r2, "GAME_START")
        assert gs1["turn"] == 1 and gs2["turn"] == 1

        # Sıra Oyuncu 1'de iken Oyuncu 2 ateş edememeli
        p1_sock, p1_reader = (c1, r1) if w1["player_id"] == 1 else (c2, r2)
        p2_sock, p2_reader = (c2, r2) if w1["player_id"] == 1 else (c1, r1)

        send_message(p2_sock, {"type": "FIRE", "row": 0, "col": 0})
        err = _recv_until(p2_reader, "ERROR")
        assert "Sıra" in err["message"]

        # Oyuncu 1 tüm gemi karelerini (satır 0..4) vurup oyunu kazanır
        for row_idx, (_, size) in enumerate(FLEET_SPEC):
            for col_idx in range(size):
                send_message(p1_sock, {"type": "FIRE", "row": row_idx, "col": col_idx})
                res1 = _recv_until(p1_reader, "FIRE_RESULT")
                res2 = _recv_until(p2_reader, "FIRE_RESULT")
                assert res1["result"] in ("hit", "sunk")
                assert res2["result"] == res1["result"]

        over1 = _recv_until(p1_reader, "GAME_OVER")
        over2 = _recv_until(p2_reader, "GAME_OVER")
        assert over1["winner_id"] == 1
        assert over2["winner_id"] == 1

        # Tekrar Oyna (Rematch) akışı doğrulaması
        send_message(p1_sock, {"type": "REMATCH"})
        _recv_until(p1_reader, "REMATCH_WAITING")
        _recv_until(p2_reader, "REMATCH_OFFER")
        send_message(p2_sock, {"type": "REMATCH"})
        _recv_until(p1_reader, "REMATCH_START")
        _recv_until(p2_reader, "REMATCH_START")
    finally:
        c1.close()
        c2.close()
        srv.stop()
