"""Sınıf Çalışması (Labirent) - 4 — Klasik Tuğla Labirent ve Fare 2D Oyunu (Tkinter).

Özellikler:
- Görseldeki klasik kiremit tuğla duvarlı, gri koridorlu, yeşil bloklu 2D labirent arayüzü.
- Vektörel Siyah Fare ve İsviçre Peyniri çizimleri.
- Oyun Modları:
    1) Bilgisayar Peyniri Bulsun (Q-Learning algoritması ile)
    2) Kullanıcı Peyniri Bulsun (Yön Tuşları / WASD / Ekran Tuşları)
    3) Çoklu Kullanıcı Modu (2 Fare: Ağ üzerinden TCP Soket veya Yerel 2 Oyuncu)
- Hamle Modu & Slayttaki Parçalı Mavi-Kırmızı İlerleme/Sınır Çubuğu.
- Bitiş Kuralı: Fare peynire vardığı anda oyun durur ve kazanma ekranıyla sona erer.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import List, Optional, Tuple

from maze_network import MazeSocketPeer, get_local_ip
from maze_rl_core import (
    ACTION_ARROWS,
    CELL_GATE,
    CELL_GOAL,
    CELL_TRAP,
    CELL_WALL,
    MAZE_PRESETS,
    Maze2DEnvironment,
    QLearningMouseAgent,
    generate_random_maze,
)

CELL_PX = 46


class MazeRLApp:
    """Görseldeki klasik tuğla labirent tasarımına sahip çok modlu Fare-Peynir oyunu."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Sınıf Çalışması (Labirent) - 4 | Fare ve Peynir Oyunu")
        self.root.configure(bg="#f4f6f8")

        self.env = Maze2DEnvironment()
        self.agent = QLearningMouseAgent(rows=self.env.rows, cols=self.env.cols)
        self.net = MazeSocketPeer()

        self.mode_var = tk.StringVar(value="computer")  # "computer" | "user" | "multi"
        self.multi_submode_var = tk.StringVar(value="socket")  # "socket" | "local"
        self.hamle_mode_var = tk.BooleanVar(value=False)
        self.show_rl_overlay_var = tk.BooleanVar(value=True)
        self._preset_keys = list(MAZE_PRESETS.keys())
        self._preset_titles = [str(MAZE_PRESETS[k]["title"]) for k in self._preset_keys]
        self.selected_map_var = tk.StringVar(value=self._preset_titles[0])

        self.move_limit: int = 80
        self.round_no: int = 1
        self.round_history: List[str] = []
        self.last_bellman_text: str = "Q-Tablosu sıfır (0.0) — Henüz hiçbir kare öğrenilmedi"
        self.running_ai: bool = False
        self._after_id: Optional[str] = None
        self._status_banner: str = (
            "Canlı Q-Learning hazır (Hafıza: Sıfır). '▶ Başlat' ile fare keşfederek peyniri arar."
        )

        self._build_ui()
        self._bind_keys()
        self._apply_hamle_limit()
        self.env.reset()
        self._redraw_all()
        self._poll_network()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        # Üst Başlık Şeridi (Slayt başlığı estetiğinde)
        header = tk.Frame(self.root, bg="#e0f2fe", padx=18, pady=10, bd=1, relief=tk.SOLID)
        header.pack(fill=tk.X, padx=14, pady=(12, 6))

        tk.Label(
            header,
            text="Sınıf Çalışması (Labirent) - 4",
            fg="#0e5a7a",
            bg="#e0f2fe",
            font=("Segoe UI", 17, "bold"),
        ).pack(side=tk.LEFT)

        self.lbl_top_moves = tk.Label(
            header,
            text="Hamle: 0",
            fg="#0f172a",
            bg="#ffffff",
            padx=12,
            pady=4,
            font=("Segoe UI", 11, "bold"),
            bd=1,
            relief=tk.SOLID,
        )
        self.lbl_top_moves.pack(side=tk.RIGHT)

        # Ana Gövde: Sol = Tuğla Labirent + Mavi/Kırmızı Bar, Sağ = Oyun Modları & Kontroller
        body = tk.Frame(self.root, bg="#f4f6f8", padx=14, pady=6)
        body.pack(fill=tk.BOTH, expand=True)

        left_col = tk.Frame(body, bg="#ffffff", padx=12, pady=12, bd=1, relief=tk.SOLID)
        left_col.grid(row=0, column=0, padx=(0, 12), sticky="n")

        w = self.env.cols * CELL_PX
        h = self.env.rows * CELL_PX
        self.canvas = tk.Canvas(
            left_col,
            width=w,
            height=h,
            bg="#c2c2c2",
            highlightthickness=2,
            highlightbackground="#7c2d12",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_grid_click)

        # Slayttaki Parçalı Mavi-Beyaz Düğme-Kırmızı Hamle Barı
        bar_frame = tk.Frame(left_col, bg="#ffffff", pady=8)
        bar_frame.pack(fill=tk.X)

        self.lbl_bar_caption = tk.Label(
            bar_frame,
            text="Hamle Durumu (0 / 50) — Sınırı değiştirmek için çubuğa tıklayın:",
            fg="#334155",
            bg="#ffffff",
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_bar_caption.pack(anchor="w")

        self.seg_bar = tk.Canvas(
            bar_frame,
            width=w,
            height=36,
            bg="#ffffff",
            highlightthickness=0,
            cursor="hand2",
        )
        self.seg_bar.pack(pady=(2, 0))
        self.seg_bar.bind("<Button-1>", self._on_seg_bar_click)

        self.lbl_status = tk.Label(
            left_col,
            text=self._status_banner,
            fg="#1e293b",
            bg="#f1f5f9",
            padx=10,
            pady=6,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        )
        self.lbl_status.pack(fill=tk.X, pady=(4, 0))

        # Sağ Kontrol Paneli
        right_col = tk.Frame(
            body, bg="#ffffff", padx=14, pady=12, bd=1, relief=tk.SOLID, width=320
        )
        right_col.grid(row=0, column=1, sticky="ns")

        # 0. Labirent Haritası Seçimi + Rastgele Harita Üretici
        map_box = tk.LabelFrame(
            right_col,
            text="Labirent Seçimi",
            bg="#f8fafc",
            fg="#0e5a7a",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
        )
        map_box.pack(fill=tk.X, pady=(0, 8))

        map_row = tk.Frame(map_box, bg="#f8fafc")
        map_row.pack(fill=tk.X)

        self.map_combo = ttk.Combobox(
            map_row,
            textvariable=self.selected_map_var,
            values=self._preset_titles,
            state="readonly",
            width=23,
            font=("Segoe UI", 8, "bold"),
        )
        self.map_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.map_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        tk.Button(
            map_row,
            text="🎲 Rastgele",
            command=self._on_random_maze,
            bg="#7c3aed",
            fg="white",
            font=("Segoe UI", 8, "bold"),
            padx=6,
            pady=2,
        ).pack(side=tk.RIGHT)

        # 1. Oyun Modları Seçimi
        tk.Label(
            right_col,
            text="Oyun Modları",
            fg="#0e5a7a",
            bg="#ffffff",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        modes = [
            ("Bilgisayar peyniri bulsun (Q-Learning)", "computer"),
            ("Kullanıcı peyniri bulsun (Klavye)", "user"),
            ("Çoklu Kullanıcı Modu (2 Fare)", "multi"),
        ]
        for label_txt, val in modes:
            tk.Radiobutton(
                right_col,
                text=label_txt,
                variable=self.mode_var,
                value=val,
                command=self._on_mode_change,
                bg="#ffffff",
                fg="#0f172a",
                selectcolor="#e0f2fe",
                activebackground="#ffffff",
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=1)

        # Hamle Modu Kutusu
        hamle_box = tk.Frame(right_col, bg="#f8fafc", padx=8, pady=6, bd=1, relief=tk.SOLID)
        hamle_box.pack(fill=tk.X, pady=(8, 8))

        tk.Checkbutton(
            hamle_box,
            text="Hamle Modu Aktif (Hamle Sınırı Uygula)",
            variable=self.hamle_mode_var,
            command=self._apply_hamle_limit,
            bg="#f8fafc",
            fg="#0f172a",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        limit_row = tk.Frame(hamle_box, bg="#f8fafc")
        limit_row.pack(fill=tk.X, pady=(4, 0))
        tk.Label(
            limit_row,
            text="Maksimum Hamle:",
            bg="#f8fafc",
            fg="#475569",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)
        self.limit_spin = tk.Spinbox(
            limit_row,
            from_=30,
            to=200,
            increment=5,
            width=6,
            command=self._on_spin_limit,
            font=("Segoe UI", 9, "bold"),
        )
        self.limit_spin.delete(0, tk.END)
        self.limit_spin.insert(0, str(self.move_limit))
        self.limit_spin.pack(side=tk.RIGHT)

        # Ana Aksiyon Butonları
        btn_row = tk.Frame(right_col, bg="#ffffff")
        btn_row.pack(fill=tk.X, pady=6)

        self.btn_start = tk.Button(
            btn_row,
            text="▶ Başlat",
            command=self.start_or_pause,
            bg="#0284c7",
            fg="white",
            font=("Segoe UI", 10, "bold"),
            padx=10,
            pady=5,
        )
        self.btn_start.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        tk.Button(
            btn_row,
            text="🔄 Yeni Tur",
            command=self.new_game,
            bg="#16a34a",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=5,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        tk.Button(
            btn_row,
            text="🧠 Sıfırla",
            command=self.reset_brain,
            bg="#dc2626",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=5,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Canlı Q-Learning Telemetri Kutusu
        rl_box = tk.LabelFrame(
            right_col,
            text="Canlı Q-Learning Durumu (Ezbersiz)",
            bg="#f8fafc",
            fg="#0e5a7a",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=5,
        )
        rl_box.pack(fill=tk.X, pady=(2, 6))

        self.lbl_rl_telemetry = tk.Label(
            rl_box,
            text="Tur: 1 | Keşif (ε): %14\nQ-Tablosu: 0.0 (Sıfır Hafıza)",
            bg="#f8fafc",
            fg="#1e293b",
            justify=tk.LEFT,
            anchor="w",
            font=("Consolas", 8),
        )
        self.lbl_rl_telemetry.pack(fill=tk.X)

        self.lbl_round_hist = tk.Label(
            rl_box,
            text="Tur Geçmişi: Henüz tamamlanan tur yok",
            bg="#f8fafc",
            fg="#0f766e",
            justify=tk.LEFT,
            anchor="w",
            wraplength=285,
            font=("Segoe UI", 8, "bold"),
        )
        self.lbl_round_hist.pack(fill=tk.X, pady=(3, 0))

        # Bilgisayar Hız Ayarı
        self.speed_scale = tk.Scale(
            right_col,
            from_=20,
            to=300,
            orient=tk.HORIZONTAL,
            label="Bilgisayar Adım Hızı (ms)",
            bg="#ffffff",
            fg="#334155",
            highlightthickness=0,
            font=("Segoe UI", 8, "bold"),
        )
        self.speed_scale.set(55)
        self.speed_scale.pack(fill=tk.X, pady=(2, 6))

        # Ekran Üstü Yön Tuşları (D-Pad)
        dpad_box = tk.LabelFrame(
            right_col,
            text="Yön Kontrolü (Ok Tuşları / WASD)",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
        )
        dpad_box.pack(fill=tk.X, pady=4)

        dpad_grid = tk.Frame(dpad_box, bg="#ffffff")
        dpad_grid.pack()
        tk.Button(
            dpad_grid,
            text="▲",
            width=4,
            command=lambda: self._manual_move(0, player=1),
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=1, pady=1)
        tk.Button(
            dpad_grid,
            text="◀",
            width=4,
            command=lambda: self._manual_move(3, player=1),
            font=("Segoe UI", 9, "bold"),
        ).grid(row=1, column=0, padx=2)
        tk.Button(
            dpad_grid,
            text="▼",
            width=4,
            command=lambda: self._manual_move(2, player=1),
            font=("Segoe UI", 9, "bold"),
        ).grid(row=1, column=1, pady=1)
        tk.Button(
            dpad_grid,
            text="▶",
            width=4,
            command=lambda: self._manual_move(1, player=1),
            font=("Segoe UI", 9, "bold"),
        ).grid(row=1, column=2, padx=2)

        # Çoklu Kullanıcı / Soket Ağ Paneli
        self.net_box = tk.LabelFrame(
            right_col,
            text="Çoklu Kullanıcı (Ağ Soketi / 2 Fare)",
            bg="#f8fafc",
            fg="#0e5a7a",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
        )
        self.net_box.pack(fill=tk.X, pady=6)

        sub_row = tk.Frame(self.net_box, bg="#f8fafc")
        sub_row.pack(fill=tk.X)
        tk.Radiobutton(
            sub_row,
            text="Ağ (TCP Soket)",
            variable=self.multi_submode_var,
            value="socket",
            bg="#f8fafc",
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT)
        tk.Radiobutton(
            sub_row,
            text="Aynı PC (Oklar + WASD)",
            variable=self.multi_submode_var,
            value="local",
            bg="#f8fafc",
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.RIGHT)

        ip_row = tk.Frame(self.net_box, bg="#f8fafc")
        ip_row.pack(fill=tk.X, pady=4)
        tk.Label(ip_row, text="IP:", bg="#f8fafc", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        self.ent_ip = tk.Entry(ip_row, width=13, font=("Consolas", 9))
        self.ent_ip.insert(0, "127.0.0.1")
        self.ent_ip.pack(side=tk.LEFT, padx=3)
        tk.Label(ip_row, text="Port:", bg="#f8fafc", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        self.ent_port = tk.Entry(ip_row, width=6, font=("Consolas", 9))
        self.ent_port.insert(0, "5055")
        self.ent_port.pack(side=tk.LEFT, padx=2)

        net_btns = tk.Frame(self.net_box, bg="#f8fafc")
        net_btns.pack(fill=tk.X, pady=2)
        tk.Button(
            net_btns,
            text="Oda Kur (Host)",
            command=self._host_room,
            bg="#0f766e",
            fg="white",
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        tk.Button(
            net_btns,
            text="Bağlan (Client)",
            command=self._join_room,
            bg="#4f46e5",
            fg="white",
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_net_info = tk.Label(
            self.net_box,
            text=f"Yerel IP: {get_local_ip()} | Bağlantı yok",
            bg="#f8fafc",
            fg="#475569",
            font=("Segoe UI", 8),
        )
        self.lbl_net_info.pack(anchor="w", pady=(3, 0))

        # İsteğe Bağlı Q-Learning Okları Gösterimi & Harita İpucu
        tk.Checkbutton(
            right_col,
            text="Q-Learning Yön Oklarını Göster",
            variable=self.show_rl_overlay_var,
            command=self._redraw_grid,
            bg="#ffffff",
            fg="#475569",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(4, 0))

        tk.Label(
            right_col,
            text="İpucu: İç duvar/koridor karelerine tıklayarak\nharitayı düzenleyebilirsiniz.",
            bg="#ffffff",
            fg="#64748b",
            justify=tk.LEFT,
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))

    def _bind_keys(self) -> None:
        key_map_p1 = {
            "<Up>": 0,
            "<Right>": 1,
            "<Down>": 2,
            "<Left>": 3,
        }
        key_map_wasd = {
            "w": 0,
            "W": 0,
            "d": 1,
            "D": 1,
            "s": 2,
            "S": 2,
            "a": 3,
            "A": 3,
        }
        for key, act in key_map_p1.items():
            self.root.bind(key, lambda _e, a=act: self._on_arrow_key(a))
        for key, act in key_map_wasd.items():
            self.root.bind(key, lambda _e, a=act: self._on_wasd_key(a))

    def _on_arrow_key(self, action: int) -> None:
        if isinstance(self.root.focus_get(), tk.Entry):
            return
        mode = self.mode_var.get()
        if mode == "user":
            self._manual_move(action, player=1)
        elif mode == "multi":
            if self.multi_submode_var.get() == "local":
                self._manual_move(action, player=1)
            else:
                my_player = 2 if self.net.role == "client" else 1
                self._manual_move(action, player=my_player, broadcast=True)

    def _on_wasd_key(self, action: int) -> None:
        if isinstance(self.root.focus_get(), tk.Entry):
            return
        mode = self.mode_var.get()
        if mode == "user":
            self._manual_move(action, player=1)
        elif mode == "multi":
            if self.multi_submode_var.get() == "local":
                self._manual_move(action, player=2)
            else:
                my_player = 2 if self.net.role == "client" else 1
                self._manual_move(action, player=my_player, broadcast=True)

    def _on_spin_limit(self) -> None:
        try:
            self.move_limit = max(15, min(250, int(self.limit_spin.get())))
        except ValueError:
            self.move_limit = 50
        self._apply_hamle_limit()
        self._redraw_seg_bar()

    def _apply_hamle_limit(self) -> None:
        self.env.move_limit = self.move_limit if self.hamle_mode_var.get() else None
        self._redraw_seg_bar()

    def _on_seg_bar_click(self, event: tk.Event) -> None:
        w = max(1, int(self.seg_bar.cget("width")))
        ratio = max(0.05, min(1.0, event.x / w))
        # Çubuğa tıklayarak hamle sınırını 30..120 arasında hızlıca ayarla
        self.move_limit = int(round((30 + ratio * 90) / 5.0) * 5)
        self.limit_spin.delete(0, tk.END)
        self.limit_spin.insert(0, str(self.move_limit))
        self._apply_hamle_limit()
        self._update_labels()

    def _on_mode_change(self) -> None:
        self._stop_ai_timer()
        self.new_game()

    def _apply_new_layout(
        self, layout: List[str], label: str, broadcast: bool = True
    ) -> None:
        self._stop_ai_timer()
        self.env.load_layout(layout)
        self.agent = QLearningMouseAgent(rows=self.env.rows, cols=self.env.cols)
        self.round_no = 1
        self.round_history.clear()
        self.last_bellman_text = "Yeni harita yüklendi: Tüm Q(s,a) = 0.0"
        self._apply_hamle_limit()
        self._status_banner = (
            f"🗺️ '{label}' yüklendi! Q-Tablosu sıfırlandı, fare yeni haritayı sıfırdan öğrenecek."
        )
        if broadcast and self.mode_var.get() == "multi" and self.net.connected:
            self.net.send({"type": "sync_map", "layout": layout, "label": label})
        self._redraw_all()

    def _on_preset_selected(self, _event: Optional[tk.Event] = None) -> None:
        chosen = self.selected_map_var.get()
        for key in self._preset_keys:
            if str(MAZE_PRESETS[key]["title"]) == chosen:
                layout = list(MAZE_PRESETS[key]["layout"])  # type: ignore[arg-type]
                self._apply_new_layout(layout, chosen, broadcast=True)
                return

    def _on_random_maze(self) -> None:
        layout = generate_random_maze(rows=self.env.rows, cols=self.env.cols)
        self.selected_map_var.set("🎲 Rastgele Labirent")
        self._apply_new_layout(layout, "Rastgele Üretilen Labirent", broadcast=True)

    def _on_grid_click(self, event: tk.Event) -> None:
        if self.running_ai:
            return
        c = event.x // CELL_PX
        r = event.y // CELL_PX
        if 0 <= r < self.env.rows and 0 <= c < self.env.cols:
            self.env.toggle_wall_only(r, c)
            self._redraw_grid()

    def _stop_ai_timer(self) -> None:
        self.running_ai = False
        self.btn_start.configure(text="▶ Başlat")
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None

    def reset_brain(self) -> None:
        """Q-Learning hafızasını tamamen sıfırlar; fare haritayı tamamen unutur ve yeni rastgele keşif yapar."""
        self._stop_ai_timer()
        self.agent.epsilon = 0.14
        self.agent.reset_q_table()
        self.round_no = 1
        self.round_history.clear()
        self.last_bellman_text = "Hafıza sıfırlandı: Tüm Q(s,a) = 0.0"
        self.env.reset()
        self._apply_hamle_limit()
        self._status_banner = (
            "🧠 Q-Tablosu tamamen sıfırlandı! Fare hiçbir yolu bilmiyor, sıfırdan keşfedecek."
        )
        self._redraw_all()

    def new_game(self, broadcast: bool = True) -> None:
        self._stop_ai_timer()
        self._apply_hamle_limit()
        self.env.reset()
        self.agent.clear_traces()
        mode = self.mode_var.get()
        if mode == "computer":
            self._status_banner = (
                f"{self.round_no}. Tur hazır (ε=%{int(round(self.agent.epsilon * 100))}). "
                "'▶ Başlat' ile canlı Q-Learning başlar."
            )
        elif mode == "user":
            self._status_banner = "Yön tuşları veya WASD ile fareyi peynire ulaştırın!"
        else:
            self._status_banner = "2 Fare Yarışı hazır! Peynire ilk ulaşan oyunu kazanır."

        if broadcast and mode == "multi" and self.net.connected:
            self.net.send({"type": "reset"})
        self._redraw_all()

    def start_or_pause(self) -> None:
        mode = self.mode_var.get()
        if mode != "computer":
            if self.env.game_over:
                self.new_game()
            else:
                self._status_banner = "Oyun aktif! Yön tuşları / WASD ile fareyi hareket ettirin."
                self._update_labels()
            return

        if self.env.game_over:
            self.new_game()

        if self.running_ai:
            self._stop_ai_timer()
            self._status_banner = "Canlı Q-Learning duraklatıldı."
            self._update_labels()
            return

        # GİZLİ ÖN-EĞİTİM YOK! Fare mevcut Q-tablosuyla (ilk turda tamamen 0.0) canlı keşfeder!
        self.running_ai = True
        self.btn_start.configure(text="⏸ Duraklat")
        self._status_banner = (
            f"{self.round_no}. Tur: Fare canlı Q-Learning (ε=%{int(round(self.agent.epsilon * 100))}) ile keşfediyor..."
        )
        self._update_labels()
        self._ai_tick()

    def _ai_tick(self) -> None:
        if not self.running_ai or self.env.game_over:
            self._stop_ai_timer()
            return

        state = self.env.mouse_pos
        old_q = list(self.agent.q_table[state])
        # greedy_only=False -> Gerçek canlı ε-greedy keşif + iyimser (optimistic) Q seçimi!
        action = self.agent.choose_action(state, greedy_only=False, env=self.env)
        outcome = self.env.step(action, player=1)
        new_q = self.agent.update(
            state,
            action,
            outcome.reward,
            outcome.next_state,
            outcome.done,
            env=self.env,
        )
        self.last_bellman_text = (
            f"Q({state[0]},{state[1]},{ACTION_ARROWS[action]}): "
            f"{old_q[action]:.2f} -> {new_q:.2f} (r={outcome.reward:+.1f})"
        )

        if outcome.event == "goal":
            # FARE PEYNİRE VARDI -> OYUN BİTER (Q-tablosu korunur, sonraki turda daha az hamlede bulur!)
            self._stop_ai_timer()
            moves = self.env.move_count
            self.round_history.append(f"{self.round_no}.Tur:{moves}")
            self.agent.decay_epsilon()
            self._status_banner = (
                f"🧀 OYUN BİTTİ! {self.round_no}. Turda peynir {moves} hamlede bulundu! "
                "('Yeni Tur' ile öğrendiğiyle tekrar oynatın)"
            )
            self.round_no += 1
            self._redraw_all()
            return

        if outcome.done:
            self._stop_ai_timer()
            self.round_history.append(f"{self.round_no}.Tur:X({self.env.move_count})")
            self._status_banner = (
                f"⛔ Oyun Bitti! Hamle sınırı ({self.env.move_count}) doldu."
            )
            self.round_no += 1
            self._redraw_all()
            return

        self._redraw_all()
        self._after_id = self.root.after(int(self.speed_scale.get()), self._ai_tick)

    def _manual_move(self, action: int, player: int = 1, broadcast: bool = False) -> None:
        if self.env.game_over or self.running_ai:
            return

        outcome = self.env.step(action, player=player)
        if broadcast and self.net.connected:
            self.net.send({"type": "move", "player": player, "action": action})

        moves = self.env.move_count if player == 1 else self.env.move2_count
        if outcome.event == "goal":
            if self.mode_var.get() == "multi":
                self._status_banner = (
                    f"🏆 OYUN BİTTİ! {player}. Fare peynire {moves} hamlede ulaştı ve KAZANDI!"
                )
            else:
                self._status_banner = (
                    f"🧀 TEBRİKLER! Peyniri {moves} hamlede buldunuz! Oyun Bitti."
                )
        elif outcome.event == "wall":
            self._status_banner = "Tuğla duvara çarptınız! Başka yöne ilerleyin."
        elif outcome.done:
            self._status_banner = f"⛔ Hamle hakkı ({moves}) doldu! Oyun Bitti."
        else:
            self._status_banner = f"Hamle yapıldı ({moves}. hamle)."

        self._redraw_all()

    # --- Ağ (TCP Soket) İşlemleri ---
    def _host_room(self) -> None:
        try:
            port = int(self.ent_port.get().strip() or "5055")
            bound = self.net.start_host("0.0.0.0", port)
            self.mode_var.set("multi")
            self.multi_submode_var.set("socket")
            self.lbl_net_info.configure(
                text=f"Oda kuruldu ({get_local_ip()}:{bound}) — 2. Fare bekleniyor...",
                fg="#0f766e",
            )
            self.new_game(broadcast=False)
        except OSError as exc:
            messagebox.showerror("Soket Hatası", f"Oda kurulamadı: {exc}")

    def _join_room(self) -> None:
        host = self.ent_ip.get().strip() or "127.0.0.1"
        try:
            port = int(self.ent_port.get().strip() or "5055")
            self.net.connect_to_host(host, port)
            self.mode_var.set("multi")
            self.multi_submode_var.set("socket")
            self.lbl_net_info.configure(
                text=f"Bağlandı ({host}:{port}) — Siz 2. Faresiniz!",
                fg="#4f46e5",
            )
            self.new_game(broadcast=False)
        except OSError as exc:
            messagebox.showerror("Bağlantı Hatası", f"Sunucuya bağlanılamadı: {exc}")

    def _poll_network(self) -> None:
        for msg in self.net.poll_messages():
            mtype = msg.get("type")
            if mtype == "connected":
                if msg.get("role") == "host":
                    self.lbl_net_info.configure(
                        text=f"2. Fare bağlandı ({msg.get('peer')})! Yarış başladı!",
                        fg="#16a34a",
                    )
                    cur_layout = ["".join(row) for row in self.env.grid]
                    self.net.send(
                        {
                            "type": "sync_map",
                            "layout": cur_layout,
                            "label": self.selected_map_var.get(),
                        }
                    )
                    self.new_game(broadcast=True)
            elif mtype == "sync_map":
                raw_layout = msg.get("layout")
                if isinstance(raw_layout, list) and raw_layout:
                    lbl = str(msg.get("label") or "Ağ Haritası")
                    self.selected_map_var.set(lbl)
                    self._apply_new_layout(
                        [str(r) for r in raw_layout], lbl, broadcast=False
                    )
            elif mtype == "move":
                p = int(msg.get("player", 2))
                act = int(msg.get("action", 0))
                self._manual_move(act, player=p, broadcast=False)
            elif mtype == "reset":
                self.new_game(broadcast=False)
            elif mtype == "disconnected":
                self.lbl_net_info.configure(
                    text="Karşı oyuncunun bağlantısı koptu.", fg="#dc2626"
                )
        self.root.after(40, self._poll_network)

    def _on_close(self) -> None:
        self._stop_ai_timer()
        self.net.close()
        self.root.destroy()

    # --- Görsel Çizim (Tuğla Duvar, Peynir, Siyah Fare ve Parçalı Mavi-Kırmızı Bar) ---
    def _redraw_all(self) -> None:
        self._redraw_grid()
        self._redraw_seg_bar()
        self._update_labels()

    def _update_labels(self) -> None:
        if self.mode_var.get() == "multi":
            self.lbl_top_moves.configure(
                text=f"1. Fare Hamle: {self.env.move_count}  |  2. Fare Hamle: {self.env.move2_count}"
            )
        else:
            lim_txt = f" / {self.move_limit}" if self.hamle_mode_var.get() else ""
            self.lbl_top_moves.configure(text=f"Hamle: {self.env.move_count}{lim_txt}")

        self.lbl_status.configure(
            text=self._status_banner,
            bg="#dcfce7" if self.env.won else ("#fee2e2" if self.env.game_over else "#f1f5f9"),
            fg="#166534" if self.env.won else ("#991b1b" if self.env.game_over else "#1e293b"),
        )
        learned_cells = sum(
            1
            for qv in self.agent.q_table.values()
            if any(abs(x) > 1e-6 for x in qv)
        )
        self.lbl_rl_telemetry.configure(
            text=(
                f"Tur: {self.round_no} | Keşif (ε): %{int(round(self.agent.epsilon * 100))} "
                f"| Öğrenilen Kare: {learned_cells}\n{self.last_bellman_text}"
            )
        )
        hist_txt = (
            " -> ".join(self.round_history[-6:])
            if self.round_history
            else "Henüz tamamlanan tur yok"
        )
        self.lbl_round_hist.configure(text=f"Tur Hamleleri: {hist_txt}")

    def _draw_brick_tile(
        self, x1: int, y1: int, size: int, green: bool = False
    ) -> None:
        base = "#18d918" if green else "#c4421a"
        hi = "#4ade80" if green else "#d95b32"
        mortar = "#0a5c0a" if green else "#5c1d0c"

        self.canvas.create_rectangle(
            x1, y1, x1 + size, y1 + size, fill=base, outline=mortar, width=1
        )
        # Üst parlaklık çizgisi ve 3 sıra şaşırtmalı tuğla derzleri
        row_h = size / 3.0
        for row_idx in range(3):
            ry1 = y1 + row_idx * row_h
            ry2 = ry1 + row_h
            self.canvas.create_line(x1, ry1, x1 + size, ry1, fill=mortar, width=2)
            self.canvas.create_line(x1 + 1, ry1 + 2, x1 + size - 1, ry1 + 2, fill=hi, width=1)
            offset = (size * 0.5) if (row_idx % 2 == 1) else (size * 0.25)
            jx = x1 + offset
            self.canvas.create_line(jx, ry1, jx, ry2, fill=mortar, width=2)
            if jx + size * 0.5 < x1 + size:
                self.canvas.create_line(
                    jx + size * 0.5, ry1, jx + size * 0.5, ry2, fill=mortar, width=2
                )

    def _draw_cheese(self, cx: int, cy: int) -> None:
        # Slayttaki sarı delikli peynir dilimi
        self.canvas.create_polygon(
            cx - 14,
            cy + 2,
            cx + 8,
            cy - 13,
            cx + 14,
            cy + 2,
            fill="#fef08a",
            outline="#78350f",
            width=1.5,
        )
        self.canvas.create_rectangle(
            cx - 14,
            cy + 2,
            cx + 14,
            cy + 13,
            fill="#facc15",
            outline="#78350f",
            width=1.5,
        )
        # Peynir delikleri
        for hx, hy, r in [(-6, 7, 2.5), (3, 5, 3), (8, 9, 2), (2, -3, 2)]:
            self.canvas.create_oval(
                cx + hx - r,
                cy + hy - r,
                cx + hx + r,
                cy + hy + r,
                fill="#ca8a04",
                outline="#854d0e",
            )

    def _draw_mouse(
        self,
        cx: int,
        cy: int,
        direction: int,
        body_color: str = "#111111",
        ear_color: str = "#27272a",
        badge: str = "",
    ) -> None:
        # Yöne göre kuyruk, gövde, kulak ve burun (görseldeki siyah fare silüeti)
        facing_left = direction in (3, 0)
        sign = -1 if facing_left else 1

        # Kıvrık kuyruk
        self.canvas.create_line(
            cx - sign * 9,
            cy + 1,
            cx - sign * 16,
            cy - 5,
            cx - sign * 19,
            cy + 1,
            fill=body_color,
            width=2,
            smooth=True,
        )
        # Oval fare gövdesi
        self.canvas.create_oval(
            cx - 11,
            cy - 8,
            cx + 11,
            cy + 8,
            fill=body_color,
            outline="#000000",
            width=1,
        )
        # Kulaklar
        self.canvas.create_oval(
            cx + sign * 2 - 5,
            cy - 13,
            cx + sign * 2 + 5,
            cy - 4,
            fill=ear_color,
            outline="#000000",
        )
        # Göz ve burun ucu
        self.canvas.create_oval(
            cx + sign * 6 - 1.5,
            cy - 3,
            cx + sign * 6 + 1.5,
            cy,
            fill="#ffffff",
            outline="",
        )
        self.canvas.create_oval(
            cx + sign * 11 - 2,
            cy - 1,
            cx + sign * 11 + 2,
            cy + 3,
            fill="#ef4444",
            outline="",
        )
        if badge:
            self.canvas.create_text(
                cx, cy + 1, text=badge, fill="#ffffff", font=("Segoe UI", 7, "bold")
            )

    def _redraw_grid(self) -> None:
        self.canvas.delete("all")
        arrows = (
            self.agent.policy_arrow_matrix(self.env)
            if self.show_rl_overlay_var.get()
            else None
        )

        for r in range(self.env.rows):
            for c in range(self.env.cols):
                x1, y1 = c * CELL_PX, r * CELL_PX
                cell = self.env.grid[r][c]
                cx, cy = x1 + CELL_PX // 2, y1 + CELL_PX // 2

                if cell == CELL_WALL:
                    self._draw_brick_tile(x1, y1, CELL_PX, green=False)
                elif cell == CELL_GATE:
                    self._draw_brick_tile(x1, y1, CELL_PX, green=True)
                else:
                    # Görseldeki kesintisiz açık gri koridor
                    self.canvas.create_rectangle(
                        x1, y1, x1 + CELL_PX, y1 + CELL_PX, fill="#c2c2c2", outline="#c2c2c2"
                    )
                    if cell == CELL_TRAP:
                        self.canvas.create_oval(
                            cx - 10, cy - 10, cx + 10, cy + 10, fill="#dc2626", outline="#7f1d1d"
                        )
                    elif cell == CELL_GOAL:
                        self._draw_cheese(cx, cy)

                    if arrows is not None and cell != CELL_GOAL and arrows[r][c] != "·":
                        self.canvas.create_text(
                            cx,
                            cy,
                            text=arrows[r][c],
                            fill="#475569",
                            font=("Segoe UI", 12, "bold"),
                        )

        # 2. Fare (Çoklu kullanıcı modunda)
        if self.mode_var.get() == "multi":
            r2, c2 = self.env.mouse2_pos
            offset = -5 if self.env.mouse2_pos == self.env.mouse_pos else 0
            self._draw_mouse(
                c2 * CELL_PX + CELL_PX // 2 - offset,
                r2 * CELL_PX + CELL_PX // 2 - offset,
                self.env.mouse2_dir,
                body_color="#1d4ed8",
                ear_color="#3b82f6",
                badge="2",
            )

        # 1. Fare (Klasik Siyah Fare)
        r1, c1 = self.env.mouse_pos
        self._draw_mouse(
            c1 * CELL_PX + CELL_PX // 2,
            r1 * CELL_PX + CELL_PX // 2,
            self.env.mouse_dir,
            body_color="#111111",
            ear_color="#27272a",
            badge="1" if self.mode_var.get() == "multi" else "",
        )

        # Oyun Bitti Zafer / Bitiş Bandı
        if self.env.game_over:
            w = self.env.cols * CELL_PX
            h = self.env.rows * CELL_PX
            self.canvas.create_rectangle(
                w * 0.14,
                h * 0.38,
                w * 0.86,
                h * 0.62,
                fill="#0f172a",
                outline="#facc15" if self.env.won else "#ef4444",
                width=3,
            )
            title = (
                "🧀 OYUN BİTTİ — PEYNİR BULUNDU!"
                if self.env.won
                else "⛔ OYUN BİTTİ — HAMLE HAKKI DOLDU"
            )
            sub = (
                f"{self._status_banner}\nTekrar oynamak için 'Yeni Oyun' butonuna basın."
            )
            self.canvas.create_text(
                w / 2,
                h * 0.46,
                text=title,
                fill="#fef08a" if self.env.won else "#fca5a5",
                font=("Segoe UI", 14, "bold"),
            )
            self.canvas.create_text(
                w / 2,
                h * 0.55,
                text=sub,
                fill="#f8fafc",
                font=("Segoe UI", 9, "bold"),
                justify=tk.CENTER,
            )

    def _redraw_seg_bar(self) -> None:
        """Slayttaki 10 parçalı Mavi - Beyaz Yuvarlak Düğme - Kırmızı Hamle Çubuğu."""
        self.seg_bar.delete("all")
        w = int(self.seg_bar.cget("width"))
        segments = 10
        pad = 10
        gap = 5
        seg_w = (w - 2 * pad - (segments - 1) * gap) / segments
        y1, y2 = 11, 25

        used = self.env.move_count
        limit = max(1, self.move_limit)
        if self.hamle_mode_var.get():
            ratio = min(1.0, used / limit)
            knob_seg = int(round(ratio * segments))
        else:
            knob_seg = min(7, max(1, used % (segments + 1)))

        for i in range(segments):
            sx1 = pad + i * (seg_w + gap)
            sx2 = sx1 + seg_w
            # Sol segmentler koyu mavi, sağ segmentler kırmızı (slayttaki gibi)
            color = "#0018f0" if i < max(1, segments - 3) and i <= knob_seg + 5 else "#e61919"
            if i >= 7:
                color = "#e61919"
            else:
                color = "#0018f0"
            self.seg_bar.create_rectangle(
                sx1, y1, sx2, y2, fill=color, outline=color, width=1
            )

        knob_x = pad + min(1.0, (used / limit) if self.hamle_mode_var.get() else 0.7) * (
            w - 2 * pad
        )
        self.seg_bar.create_oval(
            knob_x - 13, 5, knob_x + 13, 31, fill="#e2e8f0", outline="#cbd5e1", width=2
        )
        self.seg_bar.create_oval(
            knob_x - 11, 7, knob_x + 11, 29, fill="#ffffff", outline=""
        )

        lim_str = f"{used} / {self.move_limit}" if self.hamle_mode_var.get() else f"{used} (Sınırsız)"
        self.lbl_bar_caption.configure(
            text=f"Hamle Modu Çubuğu ({lim_str}) — Sınırı ayarlamak için tıklayın:"
        )


def main() -> None:
    root = tk.Tk()
    MazeRLApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
