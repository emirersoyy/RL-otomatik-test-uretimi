"""2D Labirent ve Fare — Tkinter Masaüstü Görsel Simülasyon Oyunu (K1-6).

Özellikler:
- Canlı 2D Labirent Izgarası (Fare, Peynir, Tuzaklar, Kırıntılar, Duvarlar)
- Hücre içi Q-Değeri Isı Haritası (Kırmızı -> Yeşil) ve Politika Yön Okları (↑→↓←)
- Fare ile hücreye tıklayarak canlı Harita Düzenleme (Boş -> Duvar -> Tuzak)
- Hız (ms), Epsilon (Keşif) ve Alpha (Öğrenme Oranı) kaydırıcıları
- Canlı Bölüm Ödül Eğrisi (Episode Reward Chart)
"""

from __future__ import annotations

import tkinter as tk
from typing import Optional

from maze_rl_core import (
    CELL_BONUS,
    CELL_GOAL,
    CELL_START,
    CELL_TRAP,
    CELL_WALL,
    Maze2DEnvironment,
    QLearningMouseAgent,
)

CELL_PX = 62


class MazeRLApp:
    """Tkinter tabanlı 2D Q-Learning Labirent ve Fare görsel uygulaması."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Labirent ve Fare — Q-Learning 2D Görsel Simülasyonu (Yazılım Sınama)")
        self.root.configure(bg="#0f172a")

        self.env = Maze2DEnvironment()
        self.agent = QLearningMouseAgent(rows=self.env.rows, cols=self.env.cols)
        self.running = False
        self.ep_reward = 0.0
        self.current_ep = 1
        self._after_id: Optional[str] = None

        self._build_ui()
        self.env.reset()
        self._redraw_all()

    def _build_ui(self) -> None:
        main = tk.Frame(self.root, bg="#0f172a", padx=16, pady=16)
        main.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(main, bg="#1e293b", padx=12, pady=12)
        left.grid(row=0, column=0, padx=(0, 14), sticky="n")

        tk.Label(
            left,
            text="2D Labirent & Canlı Q-Tablosu Isı Haritası (Hücreye Tıkla: Duvar/Tuzak)",
            fg="#f1f5f9",
            bg="#1e293b",
            font=("Segoe UI", 10, "bold"),
        ).pack(pady=(0, 8))

        w = self.env.cols * CELL_PX
        h = self.env.rows * CELL_PX
        self.canvas = tk.Canvas(left, width=w, height=h, bg="#0b1220", highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_grid_click)

        right = tk.Frame(main, bg="#1e293b", padx=14, pady=12)
        right.grid(row=0, column=1, sticky="ns")

        self.lbl_stats = tk.Label(
            right,
            text="Bölüm: 1 | Adım: 0 | Ödül: 0.0 | Başarı: %0",
            fg="#93c5fd",
            bg="#1e293b",
            font=("Segoe UI", 10, "bold"),
            justify=tk.LEFT,
        )
        self.lbl_stats.pack(anchor="w", pady=(0, 10))

        btn_row = tk.Frame(right, bg="#1e293b")
        btn_row.pack(fill=tk.X, pady=4)

        self.btn_toggle = tk.Button(
            btn_row,
            text="▶ Başlat",
            command=self.toggle_run,
            bg="#3b82f6",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=12,
        )
        self.btn_toggle.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_row,
            text="⚡ +100 Bölüm Eğit",
            command=self.fast_train_100,
            bg="#10b981",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=16,
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_row,
            text="↺ Sıfırla",
            command=self.reset_all,
            bg="#ef4444",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=9,
        ).pack(side=tk.LEFT)

        self.speed_scale = tk.Scale(
            right,
            from_=10,
            to=300,
            orient=tk.HORIZONTAL,
            label="Adım Gecikmesi (ms)",
            bg="#1e293b",
            fg="#cbd5e1",
            highlightthickness=0,
        )
        self.speed_scale.set(45)
        self.speed_scale.pack(fill=tk.X, pady=4)

        self.eps_scale = tk.Scale(
            right,
            from_=0.0,
            to=1.0,
            resolution=0.05,
            orient=tk.HORIZONTAL,
            label="Epsilon (Keşif Oranı)",
            bg="#1e293b",
            fg="#cbd5e1",
            highlightthickness=0,
            command=self._on_eps_change,
        )
        self.eps_scale.set(self.agent.epsilon)
        self.eps_scale.pack(fill=tk.X, pady=4)

        self.alpha_scale = tk.Scale(
            right,
            from_=0.05,
            to=0.90,
            resolution=0.05,
            orient=tk.HORIZONTAL,
            label="Alpha (Öğrenme Hızı)",
            bg="#1e293b",
            fg="#cbd5e1",
            highlightthickness=0,
            command=self._on_alpha_change,
        )
        self.alpha_scale.set(self.agent.alpha)
        self.alpha_scale.pack(fill=tk.X, pady=4)

        tk.Label(
            right,
            text="Bölüm Bazlı Toplam Ödül Eğrisi",
            fg="#f1f5f9",
            bg="#1e293b",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(10, 4))

        self.chart = tk.Canvas(right, width=330, height=190, bg="#0b1220", highlightthickness=1)
        self.chart.pack()

    def _on_eps_change(self, val: str) -> None:
        self.agent.epsilon = float(val)

    def _on_alpha_change(self, val: str) -> None:
        self.agent.alpha = float(val)

    def _on_grid_click(self, event: tk.Event) -> None:
        c = event.x // CELL_PX
        r = event.y // CELL_PX
        if 0 <= r < self.env.rows and 0 <= c < self.env.cols:
            self.env.toggle_cell(r, c)
            self._redraw_grid()

    def toggle_run(self) -> None:
        self.running = not self.running
        self.btn_toggle.configure(text="⏸ Duraklat" if self.running else "▶ Başlat")
        if self.running:
            self._tick()

    def fast_train_100(self) -> None:
        self.agent.train_episodes(self.env, num_episodes=100)
        self.current_ep = len(self.agent.history) + 1
        self.eps_scale.set(round(self.agent.epsilon, 2))
        self.env.reset()
        self.ep_reward = 0.0
        self._redraw_all()

    def reset_all(self) -> None:
        self.running = False
        self.btn_toggle.configure(text="▶ Başlat")
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self.agent.epsilon = 0.90
        self.eps_scale.set(0.90)
        self.agent.reset_q_table()
        self.env.reset()
        self.current_ep = 1
        self.ep_reward = 0.0
        self._redraw_all()

    def _tick(self) -> None:
        if not self.running:
            return
        state = self.env.mouse_pos
        act = self.agent.choose_action(state)
        out = self.env.step(act)
        self.agent.update(state, act, out.reward, out.next_state, out.done)
        self.ep_reward += out.reward

        if out.done:
            from maze_rl_core import EpisodeSummary

            self.agent.history.append(
                EpisodeSummary(
                    episode=self.current_ep,
                    total_reward=round(self.ep_reward, 2),
                    steps=self.env.steps_taken,
                    reached_goal=(out.event == "goal"),
                    epsilon=round(self.agent.epsilon, 3),
                )
            )
            self.agent.decay_epsilon()
            self.eps_scale.set(round(self.agent.epsilon, 2))
            self.current_ep += 1
            self.ep_reward = 0.0
            self.env.reset()
            self._redraw_chart()

        self._redraw_grid()
        self._update_stats_label()
        self._after_id = self.root.after(int(self.speed_scale.get()), self._tick)

    def _heat_color(self, q_val: float) -> str:
        if abs(q_val) < 0.05:
            return "#0f172a"
        if q_val > 0:
            ratio = min(1.0, q_val / 50.0)
            g = int(45 + 145 * ratio)
            b = int(35 + 55 * ratio)
            return f"#10{g:02x}{b:02x}"
        ratio = min(1.0, abs(q_val) / 25.0)
        r = int(55 + 155 * ratio)
        return f"#{r:02x}1824"

    def _redraw_all(self) -> None:
        self._redraw_grid()
        self._redraw_chart()
        self._update_stats_label()

    def _update_stats_label(self) -> None:
        recent = self.agent.history[-30:]
        win_rate = (
            int(round(sum(1 for h in recent if h.reached_goal) / len(recent) * 100))
            if recent
            else 0
        )
        self.lbl_stats.configure(
            text=(
                f"Bölüm: {self.current_ep} | Adım: {self.env.steps_taken} | "
                f"Ödül: {self.ep_reward:.1f} | Son 30 Başarı: %{win_rate}"
            )
        )

    def _redraw_grid(self) -> None:
        self.canvas.delete("all")
        q_mat = self.agent.max_q_matrix()
        arrows = self.agent.policy_arrow_matrix()

        for r in range(self.env.rows):
            for c in range(self.env.cols):
                x1, y1 = c * CELL_PX, r * CELL_PX
                x2, y2 = x1 + CELL_PX, y1 + CELL_PX
                cell = self.env.grid[r][c]

                if cell == CELL_WALL:
                    fill = "#334155"
                elif cell == CELL_TRAP:
                    fill = "#7f1d1d"
                elif cell == CELL_GOAL:
                    fill = "#ca8a04"
                else:
                    fill = self._heat_color(q_mat[r][c])

                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline="#1e293b", width=2)

                cx, cy = x1 + CELL_PX // 2, y1 + CELL_PX // 2
                if cell == CELL_WALL:
                    self.canvas.create_text(cx, cy, text="DUVAR", fill="#94a3b8", font=("Segoe UI", 8, "bold"))
                elif cell == CELL_TRAP:
                    self.canvas.create_text(cx, cy, text="TUZAK\n-25", fill="#fecaca", font=("Segoe UI", 8, "bold"))
                elif cell == CELL_GOAL:
                    self.canvas.create_text(cx, cy, text="PEYNİR\n+50", fill="#fef08a", font=("Segoe UI", 8, "bold"))
                else:
                    if cell == CELL_BONUS and (r, c) not in self.env.collected_bonuses:
                        self.canvas.create_oval(x2 - 16, y1 + 6, x2 - 6, y1 + 16, fill="#fbbf24", outline="")
                    if cell == CELL_START:
                        self.canvas.create_text(x1 + 12, y1 + 10, text="S", fill="#93c5fd", font=("Segoe UI", 8, "bold"))
                    self.canvas.create_text(cx, cy - 8, text=arrows[r][c], fill="#e2e8f0", font=("Segoe UI", 13, "bold"))
                    self.canvas.create_text(
                        cx,
                        cy + 14,
                        text=f"{q_mat[r][c]:.1f}",
                        fill="#94a3b8",
                        font=("Consolas", 8),
                    )

        mr, mc = self.env.mouse_pos
        mx = mc * CELL_PX + CELL_PX // 2
        my = mr * CELL_PX + CELL_PX // 2
        self.canvas.create_oval(mx - 17, my - 17, mx + 17, my + 17, fill="#38bdf8", outline="#ffffff", width=2)
        self.canvas.create_text(mx, my, text="FARE", fill="#0f172a", font=("Segoe UI", 7, "bold"))

    def _redraw_chart(self) -> None:
        self.chart.delete("all")
        hist = self.agent.history[-80:]
        if len(hist) < 2:
            self.chart.create_text(165, 95, text="Eğitim başladığında ödül eğrisi çizilir", fill="#64748b")
            return

        vals = [h.total_reward for h in hist]
        lo, hi = min(vals + [-30.0]), max(vals + [52.0])
        span = max(1.0, hi - lo)
        w, h = 320, 175
        pts = []
        for i, v in enumerate(vals):
            px = 8 + (i / (len(vals) - 1)) * (w - 16)
            py = h - 8 - ((v - lo) / span) * (h - 20)
            pts.extend([px, py])

        zero_y = h - 8 - ((0.0 - lo) / span) * (h - 20)
        self.chart.create_line(8, zero_y, w, zero_y, fill="#334155", dash=(3, 3))
        self.chart.create_line(*pts, fill="#10b981", width=2)


def main() -> None:
    root = tk.Tk()
    MazeRLApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
