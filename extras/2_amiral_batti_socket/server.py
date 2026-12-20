"""Amiral Battı 2 Oyunculu TCP Socket Sunucusu."""

from __future__ import annotations

import argparse
import socket
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from game_logic import FLEET_SPEC, BattleshipBoard  # noqa: E402
from protocol import SocketLineReader, send_message  # noqa: E402


@dataclass
class PlayerSession:
    """Sunucuya bağlı tek bir oyuncunun oturumu."""

    player_id: int
    name: str
    sock: socket.socket
    board: BattleshipBoard = field(default_factory=BattleshipBoard)
    ready: bool = False
    rematch_requested: bool = False


class BattleshipServer:
    """TCP Socket üzerinden 2 oyunculu Amiral Battı oyununu yöneten sunucu."""

    def __init__(self, host: str = "127.0.0.1", port: int = 5050) -> None:
        self.host = host
        self.port = port
        self._server_sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._players: Dict[int, PlayerSession] = {}
        self._current_turn: int = 1
        self._game_started: bool = False
        self._game_over: bool = False
        self._running: bool = False
        self._threads: List[threading.Thread] = []

    @property
    def bound_port(self) -> int:
        if self._server_sock is None:
            return self.port
        return int(self._server_sock.getsockname()[1])

    def start(self, blocking: bool = True) -> None:
        """Sunucu soketini açar ve 2 oyuncunun bağlanmasını bekler."""
        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind((self.host, self.port))
        self._server_sock.listen(2)
        self._server_sock.settimeout(0.5)
        self._running = True
        print(f"[SUNUCU] {self.host}:{self.bound_port} adresinde dinleniyor...")

        accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        accept_thread.start()
        self._threads.append(accept_thread)

        if blocking:
            try:
                while self._running:
                    time_alive = any(t.is_alive() for t in list(self._threads))
                    if self._game_over and not time_alive:
                        break
                    accept_thread.join(timeout=0.3)
                    for t in list(self._threads):
                        if t is not accept_thread and t.is_alive():
                            t.join(timeout=0.2)
            except KeyboardInterrupt:
                print("\n[SUNUCU] Kapatılıyor...")
                self.stop()

    def _accept_loop(self) -> None:
        assert self._server_sock is not None
        while self._running and len(self._players) < 2:
            try:
                client_sock, addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with self._lock:
                pid = 1 if 1 not in self._players else 2
                session = PlayerSession(player_id=pid, name=f"Oyuncu {pid}", sock=client_sock)
                self._players[pid] = session

            print(f"[SUNUCU] Oyuncu {pid} bağlandı: {addr}")
            t = threading.Thread(target=self._handle_client, args=(session,), daemon=True)
            t.start()
            self._threads.append(t)

    def _handle_client(self, session: PlayerSession) -> None:
        reader = SocketLineReader(session.sock)
        try:
            self._safe_send(
                session.sock,
                {
                    "type": "WELCOME",
                    "player_id": session.player_id,
                    "fleet": [{"name": n, "size": s} for n, s in FLEET_SPEC],
                },
            )
            if len(self._players) == 2:
                self._broadcast({"type": "BOTH_CONNECTED", "message": "İki oyuncu da bağlandı. Gemileri yerleştirin!"})

            while self._running:
                msg = reader.read_message()
                if msg is None:
                    break
                if msg.get("type") == "REMATCH" or not self._game_over:
                    self._dispatch_message(session, msg)
        except (OSError, ValueError) as exc:
            print(f"[SUNUCU] Oyuncu {session.player_id} hata/kopma: {exc}")
        finally:
            self._handle_disconnect(session.player_id)

    def _dispatch_message(self, session: PlayerSession, msg: dict) -> None:
        mtype = msg.get("type")

        if mtype == "JOIN":
            name = str(msg.get("name") or f"Oyuncu {session.player_id}").strip()[:24]
            with self._lock:
                session.name = name or session.name
            self._safe_send(session.sock, {"type": "JOINED", "player_id": session.player_id, "name": session.name})

        elif mtype == "PLACE_FLEET":
            self._handle_place_fleet(session, msg.get("ships", []))

        elif mtype == "FIRE":
            self._handle_fire(session, msg.get("row"), msg.get("col"))

        elif mtype == "REMATCH":
            self._handle_rematch(session)

    def _handle_rematch(self, session: PlayerSession) -> None:
        with self._lock:
            if not self._game_over or len(self._players) < 2:
                return
            session.rematch_requested = True
            both_want = all(p.rematch_requested for p in self._players.values())
            if both_want:
                self._game_over = False
                self._game_started = False
                self._current_turn = 1
                for p in self._players.values():
                    p.board = BattleshipBoard()
                    p.ready = False
                    p.rematch_requested = False

        if both_want:
            self._broadcast({"type": "REMATCH_START", "message": "Yeni maç başladı! Gemilerinizi yerleştirin."})
        else:
            self._safe_send(session.sock, {"type": "REMATCH_WAITING", "message": "Rakibin tekrar oynama onayı bekleniyor..."})
            other_id = 2 if session.player_id == 1 else 1
            other = self._players.get(other_id)
            if other:
                self._safe_send(other.sock, {"type": "REMATCH_OFFER", "message": f"{session.name} tekrar oynamak istiyor! 'Tekrar Oyna' butonuna basın."})

    def _handle_place_fleet(self, session: PlayerSession, ships_payload: list) -> None:
        board = BattleshipBoard()
        try:
            if len(ships_payload) != len(FLEET_SPEC):
                raise ValueError("Eksik veya fazla gemi sayısı.")
            for item, (expected_name, expected_size) in zip(ships_payload, FLEET_SPEC):
                board.place_ship(
                    name=expected_name,
                    size=expected_size,
                    row=int(item["row"]),
                    col=int(item["col"]),
                    horizontal=bool(item["horizontal"]),
                )
        except (KeyError, TypeError, ValueError) as exc:
            self._safe_send(session.sock, {"type": "ERROR", "message": f"Geçersiz filo yerleşimi: {exc}"})
            return

        with self._lock:
            session.board = board
            session.ready = True
            both_ready = len(self._players) == 2 and all(p.ready for p in self._players.values())
            if both_ready:
                self._game_started = True
                self._current_turn = 1

        self._safe_send(session.sock, {"type": "FLEET_ACCEPTED", "message": "Filonuz onaylandı. Rakip bekleniyor..."})
        if both_ready:
            self._broadcast(
                {
                    "type": "GAME_START",
                    "turn": self._current_turn,
                    "players": {str(p.player_id): p.name for p in self._players.values()},
                }
            )

    def _handle_fire(self, attacker: PlayerSession, row: object, col: object) -> None:
        with self._lock:
            if not self._game_started or self._game_over:
                self._safe_send(attacker.sock, {"type": "ERROR", "message": "Oyun henüz başlamadı veya bitti."})
                return
            if attacker.player_id != self._current_turn:
                self._safe_send(attacker.sock, {"type": "ERROR", "message": "Sıra sizde değil!"})
                return

            defender_id = 2 if attacker.player_id == 1 else 1
            defender = self._players.get(defender_id)
            if defender is None:
                return

            try:
                r, c = int(row), int(col)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                self._safe_send(attacker.sock, {"type": "ERROR", "message": "Geçersiz koordinat."})
                return

            outcome = defender.board.receive_shot(r, c)
            if not outcome["valid"]:
                self._safe_send(attacker.sock, {"type": "ERROR", "message": outcome["reason"]})
                return

            if outcome["all_sunk"]:
                self._game_over = True
                next_turn = 0
            else:
                # İsabet halinde sıra kalır, ıska halinde rakibe geçer
                next_turn = attacker.player_id if outcome["result"] in ("hit", "sunk") else defender_id
                self._current_turn = next_turn

        self._broadcast(
            {
                "type": "FIRE_RESULT",
                "attacker_id": attacker.player_id,
                "target_id": defender_id,
                "row": r,
                "col": c,
                "result": outcome["result"],
                "sunk_ship": outcome["sunk_ship"],
                "sunk_cells": outcome["sunk_cells"],
                "next_turn": next_turn,
            }
        )

        if outcome["all_sunk"]:
            self._broadcast(
                {
                    "type": "GAME_OVER",
                    "winner_id": attacker.player_id,
                    "winner_name": attacker.name,
                }
            )

    def _handle_disconnect(self, player_id: int) -> None:
        with self._lock:
            session = self._players.pop(player_id, None)
            if session:
                try:
                    session.sock.close()
                except OSError:
                    pass
            if not self._game_over and self._players:
                self._game_over = True
                self._broadcast({"type": "OPPONENT_LEFT", "message": f"Oyuncu {player_id} bağlantıyı kesti."})

    def _safe_send(self, sock: socket.socket, payload: dict) -> None:
        try:
            send_message(sock, payload)
        except OSError:
            pass

    def _broadcast(self, payload: dict) -> None:
        for p in list(self._players.values()):
            self._safe_send(p.sock, payload)

    def stop(self) -> None:
        self._running = False
        with self._lock:
            for p in list(self._players.values()):
                try:
                    p.sock.close()
                except OSError:
                    pass
            self._players.clear()
        if self._server_sock:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None


def main() -> None:
    parser = argparse.ArgumentParser(description="Amiral Battı TCP Socket Sunucusu")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5050)
    args = parser.parse_args()
    BattleshipServer(host=args.host, port=args.port).start(blocking=True)


if __name__ == "__main__":
    main()
