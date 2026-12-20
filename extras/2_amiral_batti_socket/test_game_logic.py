"""Amiral Battı game_logic.py (Board ve Ship) Birim Testleri."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game_logic import Board, Ship  # noqa: E402


def test_ship_placement_horizontal_vertical_and_overlap():
    board = Board(size=10)
    s1 = Ship("Kruvazör", 4)
    assert board.place_ship(s1, 0, 0, "H") is True
    assert s1.coordinates == [(0, 0), (0, 1), (0, 2), (0, 3)]

    # Çakışma ve sınır dışı yerleşimler reddedilmeli
    s_overlap = Ship("Muhrip", 3)
    assert board.place_ship(s_overlap, 0, 2, "V") is False
    assert board.place_ship(s_overlap, 0, 8, "H") is False
    assert board.place_ship(s_overlap, 8, 0, "V") is False


def test_receive_attack_hit_miss_sunk_and_bounds():
    board = Board(size=10)
    sub = Ship("Denizaltı", 2)
    assert board.place_ship(sub, 2, 3, "H") is True

    assert board.receive_attack(-1, 0) == "OUT_OF_BOUNDS"
    assert board.receive_attack(0, 0) == "MISS"
    assert board.receive_attack(0, 0) == "ALREADY_ATTACKED"
    assert board.receive_attack(2, 3) == "HIT"
    assert board.receive_attack(2, 4) == "SUNK Denizaltı"
    assert board.is_all_ships_sunk() is True


def test_radar_scan_4x4_and_torpedo_3x3():
    board = Board(size=10)
    ship = Ship("Uçak Gemisi", 3)
    assert board.place_ship(ship, 5, 5, "H") is True

    found = board.get_radar_scan(4, 4)
    assert (5, 5) in found and (5, 6) in found and (5, 7) in found

    hits = board.receive_torpedo(5, 6)
    assert set(hits) == {(5, 5), (5, 6), (5, 7)}
    assert ship.is_sunk() is True
    assert board.is_all_ships_sunk() is True
