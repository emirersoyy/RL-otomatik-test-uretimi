"""Amiral Battı (Battleship) Tkinter Masaüstü İstemcisi."""

from __future__ import annotations

import socket
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import List, Optional

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from game_logic import BOARD_SIZE, FLEET_SPEC, BattleshipBoard  # noqa: E402
from protocol import SocketLineReader, send_message  # noqa: E402

COLS = "ABCDEFGHIJ"

COLORS = {
    "bg": "#0f172a",
    "panel": "#1e293b",
    "water": "#1e3a5f",
    "ship": "#10b981",
    "hit": "#ef4444",
    "sunk": "#991b1b",
    "miss": "#64748b",
    "text": "#f1f5f9",
    "muted": "#94a3b8",
}


class BattleshipClientApp:
    """TCP Socket sunucusuna bağlanan Tkinter Amiral Battı istemcisi."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Amiral Battı — TCP Socket İstemcisi")
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)

        self.sock: Optional[socket.socket] = None
        self.player_id: Optional[int] = None
        self.my_turn: bool = False
        self.game_started: bool = False
        self.game_over: bool = False
        self.horizontal: bool = True

        self.local_board = BattleshipBoard()
        self.placed_specs: List[dict] = []
        self.current_ship_idx: int = 0

        self.own_buttons: List[List[tk.Button]] = []
        self.enemy_buttons: List[List[tk.Button]] = []

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        # Üst Bağlantı Çubuğu
        conn_frame = tk.Frame(self.root, bg=COLORS["panel"], padx=12, pady=10)
        conn_frame.pack(fill="x", padx=12, pady=(12, 6))

        tk.Label(conn_frame, text="Host:", bg=COLORS["panel"], fg=COLORS["text"]).pack(side="left")
        self.host_entry = tk.Entry(conn_frame, width=14)
        self.host_entry.insert(0, "127.0.0.1")
        self.host_entry.pack(side="left", padx=(4, 10))

        tk.Label(conn_frame, text="Port:", bg=COLORS["panel"], fg=COLORS["text"]).pack(side="left")
        self.port_entry = tk.Entry(conn_frame, width=7)
        self.port_entry.insert(0, "5050")
        self.port_entry.pack(side="left", padx=(4, 10))

        tk.Label(conn_frame, text="Oyuncu Adı:", bg=COLORS["panel"], fg=COLORS["text"]).pack(side="left")
        self.name_entry = tk.Entry(conn_frame, width=14)
        self.name_entry.insert(0, "Kaptan")
        self.name_entry.pack(side="left", padx=(4, 10))

        self.connect_btn = tk.Button(
            conn_frame, text="Sunucuya Bağlan", command=self.connect_to_server,
            bg="#3b82f6", fg="white", relief="flat", padx=12, pady=4,
        )
        self.connect_btn.pack(side="left")

        # Durum Çubuğu
        self.status_var = tk.StringVar(value="Sunucuya bağlanın, ardından gemilerinizi yerleştirin.")
        tk.Label(
            self.root, textvariable=self.status_var, bg=COLORS["bg"],
            fg="#93c5fd", font=("Segoe UI", 11, "bold"), pady=6,
        ).pack()

        # Gemi Yerleşim Kontrolleri
        ctrl_frame = tk.Frame(self.root, bg=COLORS["bg"], pady=4)
        ctrl_frame.pack()

        self.orient_btn = tk.Button(
            ctrl_frame, text="Yön: Yatay (H)", command=self.toggle_orientation,
            bg=COLORS["panel"], fg=COLORS["text"], relief="flat", padx=10, pady=4,
        )
        self.orient_btn.pack(side="left", padx=4)

        self.random_btn = tk.Button(
            ctrl_frame, text="Rastgele Yerleştir", command=self.place_random,
            bg=COLORS["panel"], fg=COLORS["text"], relief="flat", padx=10, pady=4,
        )
        self.random_btn.pack(side="left", padx=4)

        self.clear_btn = tk.Button(
            ctrl_frame, text="Tahtayı Temizle", command=self.clear_board,
            bg=COLORS["panel"], fg=COLORS["text"], relief="flat", padx=10, pady=4,
        )
        self.clear_btn.pack(side="left", padx=4)

        self.ready_btn = tk.Button(
            ctrl_frame, text="Hazırım (Filoyu Gönder)", command=self.send_fleet,
            bg="#10b981", fg="white", relief="flat", padx=12, pady=4, state="disabled",
        )
        self.ready_btn.pack(side="left", padx=4)

        self.rematch_btn = tk.Button(
            ctrl_frame, text="Tekrar Oyna", command=self.request_rematch,
            bg="#8b5cf6", fg="white", relief="flat", padx=12, pady=4, state="disabled",
        )
        self.rematch_btn.pack(side="left", padx=4)

        # İki Tahta Yan Yana
        boards_frame = tk.Frame(self.root, bg=COLORS["bg"], padx=12, pady=8)
        boards_frame.pack()

        self.own_buttons = self._create_grid(boards_frame, "Benim Tahtam (Yerleşim)", 0, self._on_own_click)
        self.enemy_buttons = self._create_grid(boards_frame, "Rakip Tahtası (Atış)", 1, self._on_enemy_click)

        # Hamle Kaydı
        self.log_box = tk.Text(self.root, height=6, width=84, bg=COLORS["panel"], fg=COLORS["text"], state="disabled")
        self.log_box.pack(padx=12, pady=(0, 12))

    def _create_grid(
        self,
        parent: tk.Frame,
        title: str,
        col_idx: int,
        handler,
    ) -> List[List[tk.Button]]:
        wrapper = tk.Frame(parent, bg=COLORS["panel"], padx=10, pady=10)
        wrapper.grid(row=0, column=col_idx, padx=10)

        tk.Label(wrapper, text=title, bg=COLORS["panel"], fg=COLORS["text"], font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, columnspan=BOARD_SIZE + 1, pady=(0, 6)
        )

        for c in range(BOARD_SIZE):
            tk.Label(wrapper, text=COLS[c], bg=COLORS["panel"], fg=COLORS["muted"], width=3).grid(row=1, column=c + 1)

        grid_btns: List[List[tk.Button]] = []
        for r in range(BOARD_SIZE):
            tk.Label(wrapper, text=str(r + 1), bg=COLORS["panel"], fg=COLORS["muted"], width=3).grid(row=r + 2, column=0)
            row_btns: List[tk.Button] = []
            for c in range(BOARD_SIZE):
                btn = tk.Button(
                    wrapper, text="", width=3, height=1,
                    bg=COLORS["water"], fg="white", relief="raised", bd=1,
                    command=lambda rr=r, cc=c: handler(rr, cc),
                )
                btn.grid(row=r + 2, column=c + 1, padx=1, pady=1)
                row_btns.append(btn)
            grid_btns.append(row_btns)
        return grid_btns

    def _log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def toggle_orientation(self) -> None:
        self.horizontal = not self.horizontal
        self.orient_btn.configure(text=f"Yön: {'Yatay (H)' if self.horizontal else 'Dikey (V)'}")

    def clear_board(self) -> None:
        if self.game_started:
            return
        self.local_board.clear()
        self.placed_specs.clear()
        self.current_ship_idx = 0
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                self.own_buttons[r][c].configure(bg=COLORS["water"], text="")
        self.ready_btn.configure(state="disabled")
        self._update_placement_status()

    def place_random(self) -> None:
        if self.game_started:
            return
        self.clear_board()
        ships = self.local_board.place_fleet_randomly()
        for ship in ships:
            r0, c0 = ship.cells[0]
            horiz = len(ship.cells) == 1 or ship.cells[0][0] == ship.cells[1][0]
            self.placed_specs.append({"row": r0, "col": c0, "horizontal": horiz})
            for r, c in ship.cells:
                self.own_buttons[r][c].configure(bg=COLORS["ship"], text="G")
        self.current_ship_idx = len(FLEET_SPEC)
        self.ready_btn.configure(state="normal" if self.sock else "disabled")
        self.status_var.set("Filo rastgele yerleştirildi. 'Hazırım' butonuna basın.")

    def _on_own_click(self, r: int, c: int) -> None:
        if self.game_started or self.current_ship_idx >= len(FLEET_SPEC):
            return
        name, size = FLEET_SPEC[self.current_ship_idx]
        if not self.local_board.can_place_ship(size, r, c, self.horizontal):
            self.status_var.set(f"{name} ({size}) buraya yerleştirilemez!")
            return
        ship = self.local_board.place_ship(name, size, r, c, self.horizontal)
        self.placed_specs.append({"row": r, "col": c, "horizontal": self.horizontal})
        for rr, cc in ship.cells:
            self.own_buttons[rr][cc].configure(bg=COLORS["ship"], text="G")
        self.current_ship_idx += 1
        self._update_placement_status()

    def _update_placement_status(self) -> None:
        if self.current_ship_idx < len(FLEET_SPEC):
            name, size = FLEET_SPEC[self.current_ship_idx]
            self.status_var.set(f"Sıradaki gemi: {name} ({size} kare)")
        else:
            self.status_var.set("Tüm gemiler yerleştirildi! 'Hazırım' butonuna basın.")
            if self.sock:
                self.ready_btn.configure(state="normal")

    def connect_to_server(self) -> None:
        if self.sock is not None:
            return
        host = self.host_entry.get().strip()
        try:
            port = int(self.port_entry.get().strip())
        except ValueError:
            messagebox.showerror("Hata", "Geçerli bir port numarası girin.")
            return

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((host, port))
            self.sock = sock
        except OSError as exc:
            messagebox.showerror("Bağlantı Hatası", f"Sunucuya bağlanılamadı: {exc}")
            return

        self.connect_btn.configure(state="disabled")
        send_message(sock, {"type": "JOIN", "name": self.name_entry.get().strip() or "Kaptan"})
        if self.current_ship_idx >= len(FLEET_SPEC):
            self.ready_btn.configure(state="normal")
        threading.Thread(target=self._listen_loop, daemon=True).start()

    def send_fleet(self) -> None:
        if not self.sock or len(self.placed_specs) != len(FLEET_SPEC):
            return
        send_message(self.sock, {"type": "PLACE_FLEET", "ships": self.placed_specs})
        self.ready_btn.configure(state="disabled")
        self.random_btn.configure(state="disabled")
        self.clear_btn.configure(state="disabled")

    def _on_enemy_click(self, r: int, c: int) -> None:
        if not self.sock or not self.game_started or self.game_over or not self.my_turn:
            return
        send_message(self.sock, {"type": "FIRE", "row": r, "col": c})

    def request_rematch(self) -> None:
        if not self.sock or not self.game_over:
            return
        send_message(self.sock, {"type": "REMATCH"})
        self.rematch_btn.configure(state="disabled")

    def _reset_for_rematch(self) -> None:
        self.game_started = False
        self.game_over = False
        self.my_turn = False
        self.local_board.clear()
        self.placed_specs.clear()
        self.current_ship_idx = 0
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                self.own_buttons[r][c].configure(bg=COLORS["water"], text="")
                self.enemy_buttons[r][c].configure(bg=COLORS["water"], text="", state="normal")
        self.random_btn.configure(state="normal")
        self.clear_btn.configure(state="normal")
        self.ready_btn.configure(state="disabled")
        self.rematch_btn.configure(state="disabled")
        self._update_placement_status()

    def _listen_loop(self) -> None:
        assert self.sock is not None
        reader = SocketLineReader(self.sock)
        try:
            while True:
                msg = reader.read_message()
                if msg is None:
                    break
                self.root.after(0, self._handle_server_msg, msg)
        except OSError:
            pass

    def _handle_server_msg(self, msg: dict) -> None:
        mtype = msg.get("type")
        if mtype == "WELCOME":
            self.player_id = msg["player_id"]
            self.root.title(f"Amiral Battı — Oyuncu {self.player_id}")
            self._log(f"[SİSTEM] Sunucuya Oyuncu {self.player_id} olarak bağlanıldı.")
            self._update_placement_status()

        elif mtype == "BOTH_CONNECTED":
            self._log(f"[SİSTEM] {msg.get('message')}")

        elif mtype == "FLEET_ACCEPTED":
            self.status_var.set(msg.get("message", "Filo onaylandı."))

        elif mtype == "GAME_START":
            self.game_started = True
            turn = msg["turn"]
            self.my_turn = turn == self.player_id
            self.status_var.set("Oyun Başladı! SIRA SENDE — Rakip tahtasına ateş et!" if self.my_turn else "Oyun Başladı! Rakibin hamlesi bekleniyor...")
            self._log("[OYUN] Savaş başladı!")

        elif mtype == "FIRE_RESULT":
            r, c = msg["row"], msg["col"]
            res = msg["result"]
            attacker = msg["attacker_id"]
            coord_str = f"{COLS[c]}{r + 1}"

            if attacker == self.player_id:
                btn = self.enemy_buttons[r][c]
                if res == "miss":
                    btn.configure(bg=COLORS["miss"], text="•", state="disabled")
                    self._log(f"[SEN] {coord_str} -> ISKA")
                elif res == "hit":
                    btn.configure(bg=COLORS["hit"], text="X", state="disabled")
                    self._log(f"[SEN] {coord_str} -> İSABET!")
                elif res == "sunk":
                    for sr, sc in msg.get("sunk_cells", []):
                        self.enemy_buttons[sr][sc].configure(bg=COLORS["sunk"], text="S", state="disabled")
                    self._log(f"[SEN] {coord_str} -> {msg.get('sunk_ship')} BATIRILDI!")
            else:
                btn = self.own_buttons[r][c]
                if res == "miss":
                    btn.configure(bg=COLORS["miss"], text="•")
                    self._log(f"[RAKİP] {coord_str} -> ISKA")
                elif res == "sunk":
                    for sr, sc in msg.get("sunk_cells", []):
                        self.own_buttons[sr][sc].configure(bg=COLORS["sunk"], text="S")
                    self._log(f"[RAKİP] {coord_str} -> {msg.get('sunk_ship')} BATIRILDI!")
                else:
                    btn.configure(bg=COLORS["hit"], text="X")
                    self._log(f"[RAKİP] {coord_str} -> VURULDU ({res.upper()})")

            next_turn = msg["next_turn"]
            if next_turn:
                self.my_turn = next_turn == self.player_id
                self.status_var.set("SIRA SENDE — Ateş et!" if self.my_turn else "Rakibin sırası...")

        elif mtype == "GAME_OVER":
            self.game_over = True
            self.my_turn = False
            self.rematch_btn.configure(state="normal")
            won = msg["winner_id"] == self.player_id
            text = "TEBRİKLER, KAZANDINIZ!" if won else f"Oyun Bitti! Kazanan: {msg.get('winner_name')}"
            self.status_var.set(text)
            self._log(f"[SONUÇ] {text}")
            messagebox.showinfo("Oyun Bitti", text)

        elif mtype in ("REMATCH_WAITING", "REMATCH_OFFER"):
            self.status_var.set(msg.get("message", ""))
            self._log(f"[TEKRAR] {msg.get('message', '')}")

        elif mtype == "REMATCH_START":
            self._reset_for_rematch()
            self._log(f"[TEKRAR] {msg.get('message', 'Yeni maç başladı!')}")

        elif mtype == "OPPONENT_LEFT":
            self.game_over = True
            self.status_var.set("Rakip bağlantıyı kesti.")
            self._log(f"[UYARI] {msg.get('message')}")

        elif mtype == "ERROR":
            self.status_var.set(f"Uyarı: {msg.get('message')}")

    def _on_close(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    BattleshipClientApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
