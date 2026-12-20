"""Amiral Battı (Battleship) 10x10 Oyun Mantığı ve Kuralları."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

BOARD_SIZE = 10

# Klasik Amiral Battı gemi filosu: (Gemi Adı, Uzunluk)
FLEET_SPEC: List[Tuple[str, int]] = [
    ("Uçak Gemisi", 5),
    ("Kruvazör", 4),
    ("Denizaltı", 3),
    ("Muhrip", 3),
    ("Hücumbot", 2),
]

Coord = Tuple[int, int]


@dataclass
class Ship:
    """Tahtadaki tek bir gemiyi temsil eder."""

    name: str
    size: int
    cells: List[Coord]
    hits: Set[Coord] = field(default_factory=set)

    @property
    def is_sunk(self) -> bool:
        return len(self.hits) >= len(self.cells)


class BattleshipBoard:
    """10x10 Amiral Battı tahtası, gemi yerleşimi ve atış değerlendirmesi."""

    def __init__(self, size: int = BOARD_SIZE) -> None:
        self.size = size
        self.ships: List[Ship] = []
        self.cell_to_ship: Dict[Coord, Ship] = {}
        self.shots_received: Set[Coord] = set()

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.size and 0 <= c < self.size

    def can_place_ship(self, size: int, row: int, col: int, horizontal: bool) -> bool:
        coords = self._ship_coords(size, row, col, horizontal)
        for r, c in coords:
            if not self.in_bounds(r, c) or (r, c) in self.cell_to_ship:
                return False
        return True

    def place_ship(self, name: str, size: int, row: int, col: int, horizontal: bool) -> Ship:
        if not self.can_place_ship(size, row, col, horizontal):
            raise ValueError(f"Gemi yerleştirilemedi: {name} ({row}, {col}, yatay={horizontal})")
        coords = self._ship_coords(size, row, col, horizontal)
        ship = Ship(name=name, size=size, cells=coords)
        self.ships.append(ship)
        for cell in coords:
            self.cell_to_ship[cell] = ship
        return ship

    def place_fleet_randomly(self, seed: Optional[int] = None) -> List[Ship]:
        """Tüm filoyu rastgele ve çakışmasız yerleştirir."""
        rng = random.Random(seed)
        self.clear()
        for name, size in FLEET_SPEC:
            placed = False
            for _ in range(500):
                horizontal = rng.choice([True, False])
                r = rng.randint(0, self.size - 1)
                c = rng.randint(0, self.size - 1)
                if self.can_place_ship(size, r, c, horizontal):
                    self.place_ship(name, size, r, c, horizontal)
                    placed = True
                    break
            if not placed:
                raise RuntimeError(f"Rastgele yerleşim başarısız oldu: {name}")
        return list(self.ships)

    def clear(self) -> None:
        self.ships.clear()
        self.cell_to_ship.clear()
        self.shots_received.clear()

    def is_fleet_ready(self) -> bool:
        return len(self.ships) == len(FLEET_SPEC)

    def receive_shot(self, row: int, col: int) -> dict:
        """Gelen atışı değerlendirir ve sonuç sözlüğü döndürür."""
        if not self.in_bounds(row, col):
            return {"valid": False, "reason": "Koordinat tahta sınırları dışında."}
        if (row, col) in self.shots_received:
            return {"valid": False, "reason": "Bu kareye daha önce ateş edildi."}

        self.shots_received.add((row, col))
        ship = self.cell_to_ship.get((row, col))
        if ship is None:
            return {
                "valid": True,
                "result": "miss",
                "sunk_ship": None,
                "sunk_cells": [],
                "all_sunk": False,
            }

        ship.hits.add((row, col))
        sunk = ship.is_sunk
        return {
            "valid": True,
            "result": "sunk" if sunk else "hit",
            "sunk_ship": ship.name if sunk else None,
            "sunk_cells": [list(c) for c in ship.cells] if sunk else [],
            "all_sunk": self.all_ships_sunk(),
        }

    def all_ships_sunk(self) -> bool:
        return bool(self.ships) and all(s.is_sunk for s in self.ships)

    @staticmethod
    def _ship_coords(size: int, row: int, col: int, horizontal: bool) -> List[Coord]:
        if horizontal:
            return [(row, col + i) for i in range(size)]
        return [(row + i, col) for i in range(size)]
