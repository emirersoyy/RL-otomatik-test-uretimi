"""2D Labirent ve Fare — Tabular Q-Learning Çekirdek Ortamı ve Ajanı (K1-6).

MDP (Markov Karar Süreci) Tanımı:
- Durum Uzayı (S): (satır, sütun) ızgara koordinatları
- Aksiyon Uzayı (A): {0: Yukarı (↑), 1: Sağ (→), 2: Aşağı (↓), 3: Sol (←)}
- Ödül Fonksiyonu (R):
    * Peynir / Hedef (G) : +50.0 (Bölüm başarıyla tamamlanır)
    * Kedi / Tuzak (T)   : -25.0 (Bölüm başarısız sonlanır)
    * Peynir Kırıntısı(B): +4.0  (Bölüm başına tek seferlik ara ödül)
    * Duvar / Sınır (#)  : -2.0  (Konum değişmez)
    * Normal Adım (.)    : -0.4  (En kısa yolu teşvik eden adım maliyeti)
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

ACTIONS: Tuple[int, ...] = (0, 1, 2, 3)
ACTION_DELTAS: Dict[int, Tuple[int, int]] = {
    0: (-1, 0),  # Yukarı
    1: (0, 1),   # Sağ
    2: (1, 0),   # Aşağı
    3: (0, -1),  # Sol
}
ACTION_ARROWS: Dict[int, str] = {0: "↑", 1: "→", 2: "↓", 3: "←"}

CELL_EMPTY = "."
CELL_WALL = "#"
CELL_TRAP = "T"
CELL_BONUS = "B"
CELL_START = "S"
CELL_GOAL = "G"

DEFAULT_MAZE_LAYOUT: List[str] = [
    "S..#....",
    ".#.T.#B.",
    "...#....",
    ".###.##.",
    ".B...T..",
    ".#.##.#.",
    "...T..#.",
    ".#....#G",
]


@dataclass
class StepOutcome:
    """Tek bir ortam adımının sonucu."""

    next_state: Tuple[int, int]
    reward: float
    done: bool
    event: str  # "move", "wall", "trap", "bonus", "goal", "max_steps"


@dataclass
class EpisodeSummary:
    """Tamamlanan bir eğitim bölümünün istatistik özeti."""

    episode: int
    total_reward: float
    steps: int
    reached_goal: bool
    epsilon: float


class Maze2DEnvironment:
    """Fare, Peynir, Tuzaklar ve Duvarlardan oluşan 2D Izgara Labirent Ortamı."""

    def __init__(
        self,
        layout: Optional[List[str]] = None,
        max_steps: int = 120,
    ) -> None:
        raw_grid = layout if layout is not None else DEFAULT_MAZE_LAYOUT
        self.rows = len(raw_grid)
        self.cols = len(raw_grid[0]) if self.rows > 0 else 0
        self.grid: List[List[str]] = [list(row) for row in raw_grid]
        self.max_steps = max_steps

        self.start_pos: Tuple[int, int] = (0, 0)
        self.goal_pos: Tuple[int, int] = (self.rows - 1, self.cols - 1)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] == CELL_START:
                    self.start_pos = (r, c)
                elif self.grid[r][c] == CELL_GOAL:
                    self.goal_pos = (r, c)

        self.mouse_pos: Tuple[int, int] = self.start_pos
        self.collected_bonuses: Set[Tuple[int, int]] = set()
        self.steps_taken: int = 0

    def reset(self) -> Tuple[int, int]:
        """Ortamı başlangıç durumuna sıfırlar ve başlangıç koordinatını döner."""
        self.mouse_pos = self.start_pos
        self.collected_bonuses.clear()
        self.steps_taken = 0
        return self.mouse_pos

    def toggle_cell(self, r: int, c: int) -> str:
        """Harita düzenleyici için hücre tipini (. -> # -> T -> .) döngüsel değiştirir."""
        if (r, c) in (self.start_pos, self.goal_pos):
            return self.grid[r][c]
        cur = self.grid[r][c]
        nxt = CELL_WALL if cur == CELL_EMPTY else (CELL_TRAP if cur == CELL_WALL else CELL_EMPTY)
        self.grid[r][c] = nxt
        return nxt

    def step(self, action: int) -> StepOutcome:
        """Verilen aksiyonu uygular ve (yeni_durum, ödül, bitti_mi, olay) döner."""
        if action not in ACTION_DELTAS:
            raise ValueError(f"Geçersiz aksiyon: {action}")

        self.steps_taken += 1
        dr, dc = ACTION_DELTAS[action]
        nr, nc = self.mouse_pos[0] + dr, self.mouse_pos[1] + dc

        if nr < 0 or nr >= self.rows or nc < 0 or nc >= self.cols or self.grid[nr][nc] == CELL_WALL:
            done = self.steps_taken >= self.max_steps
            return StepOutcome(
                next_state=self.mouse_pos,
                reward=-2.0,
                done=done,
                event="max_steps" if done else "wall",
            )

        self.mouse_pos = (nr, nc)
        cell = self.grid[nr][nc]

        if cell == CELL_GOAL:
            return StepOutcome(next_state=self.mouse_pos, reward=50.0, done=True, event="goal")

        if cell == CELL_TRAP:
            return StepOutcome(next_state=self.mouse_pos, reward=-25.0, done=True, event="trap")

        if cell == CELL_BONUS and (nr, nc) not in self.collected_bonuses:
            self.collected_bonuses.add((nr, nc))
            done = self.steps_taken >= self.max_steps
            return StepOutcome(
                next_state=self.mouse_pos,
                reward=4.0,
                done=done,
                event="bonus",
            )

        done = self.steps_taken >= self.max_steps
        return StepOutcome(
            next_state=self.mouse_pos,
            reward=-0.4,
            done=done,
            event="max_steps" if done else "move",
        )


@dataclass
class QLearningMouseAgent:
    """Bellman denklemi ve epsilon-greedy keşif kullanan Tabular Q-Learning ajanı."""

    rows: int
    cols: int
    alpha: float = 0.25
    gamma: float = 0.92
    epsilon: float = 0.90
    epsilon_min: float = 0.05
    epsilon_decay: float = 0.96
    seed: int = 42
    q_table: Dict[Tuple[int, int], List[float]] = field(default_factory=dict)
    history: List[EpisodeSummary] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self.reset_q_table()

    def reset_q_table(self) -> None:
        self.q_table = {
            (r, c): [0.0, 0.0, 0.0, 0.0]
            for r in range(self.rows)
            for c in range(self.cols)
        }
        self.history.clear()

    def choose_action(self, state: Tuple[int, int], greedy_only: bool = False) -> int:
        if not greedy_only and self._rng.random() < self.epsilon:
            return self._rng.choice(ACTIONS)
        q_vals = self.q_table[state]
        max_q = max(q_vals)
        best = [a for a, val in enumerate(q_vals) if val == max_q]
        return self._rng.choice(best)

    def update(
        self,
        state: Tuple[int, int],
        action: int,
        reward: float,
        next_state: Tuple[int, int],
        done: bool,
    ) -> float:
        """Bellman Q-güncellemesi: Q(s,a) <- Q(s,a) + alpha * [r + gamma * max Q(s',a') - Q(s,a)]."""
        cur_q = self.q_table[state][action]
        next_max = 0.0 if done else max(self.q_table[next_state])
        td_target = reward + self.gamma * next_max
        new_q = cur_q + self.alpha * (td_target - cur_q)
        self.q_table[state][action] = new_q
        return new_q

    def decay_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def train_episodes(self, env: Maze2DEnvironment, num_episodes: int = 100) -> List[EpisodeSummary]:
        """Belirtilen bölüm sayısı boyunca ajanı eğitir ve bölüm özetlerini kaydeder."""
        added: List[EpisodeSummary] = []
        start_ep = len(self.history) + 1
        for ep in range(start_ep, start_ep + num_episodes):
            state = env.reset()
            total_reward = 0.0
            reached = False

            while True:
                action = self.choose_action(state)
                outcome = env.step(action)
                self.update(state, action, outcome.reward, outcome.next_state, outcome.done)
                state = outcome.next_state
                total_reward += outcome.reward
                if outcome.done:
                    reached = outcome.event == "goal"
                    break

            summary = EpisodeSummary(
                episode=ep,
                total_reward=round(total_reward, 2),
                steps=env.steps_taken,
                reached_goal=reached,
                epsilon=round(self.epsilon, 3),
            )
            self.history.append(summary)
            added.append(summary)
            self.decay_epsilon()
        return added

    def get_greedy_path(self, env: Maze2DEnvironment, max_hops: int = 64) -> List[Tuple[int, int]]:
        """Öğrenilen politikaya göre başlangıçtan peynire en iyi rotayı çıkarır."""
        saved_pos = env.mouse_pos
        saved_steps = env.steps_taken
        saved_bonuses = set(env.collected_bonuses)
        try:
            pos = env.reset()
            path = [pos]
            for _ in range(max_hops):
                q_vals = self.q_table[pos]
                best_act = q_vals.index(max(q_vals))
                out = env.step(best_act)
                path.append(out.next_state)
                pos = out.next_state
                if out.done:
                    break
            return path
        finally:
            env.mouse_pos = saved_pos
            env.steps_taken = saved_steps
            env.collected_bonuses = saved_bonuses

    def max_q_matrix(self) -> List[List[float]]:
        """Canlı ısı haritası (Heatmap) için hücre bazlı maksimum Q değerlerini döner."""
        return [
            [round(max(self.q_table[(r, c)]), 2) for c in range(self.cols)]
            for r in range(self.rows)
        ]

    def policy_arrow_matrix(self) -> List[List[str]]:
        """Hücre bazlı öğrenilmiş en iyi aksiyon oklarını (↑→↓←) döner."""
        arrows: List[List[str]] = []
        for r in range(self.rows):
            row_arr: List[str] = []
            for c in range(self.cols):
                q_vals = self.q_table[(r, c)]
                if all(abs(v) < 1e-9 for v in q_vals):
                    row_arr.append("·")
                else:
                    row_arr.append(ACTION_ARROWS[q_vals.index(max(q_vals))])
            arrows.append(row_arr)
        return arrows
