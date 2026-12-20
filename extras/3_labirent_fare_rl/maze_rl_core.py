"""2D Labirent ve Fare — Q-Learning & Çok Modlu Oyun Çekirdek Motoru (Sınıf Çalışması - 4).

Özellikler:
- Slayttaki klasik tuğla duvarlı 11x16 labirent haritası (Fare, Peynir, Yeşil Kapı Bloğu).
- Oyun Modları:
    1) Bilgisayar Peyniri Bulsun (Tabular Q-Learning + Bellman güncellemesi)
    2) Kullanıcı Peyniri Bulsun (Klavye / Buton kontrollü)
    3) Çoklu Kullanıcı Modu (2 Fare — LAN TCP Soket veya Yerel 2 Oyuncu)
- Hamle Modu: Her modda hamle sayısı tutulur; opsiyonel hamle sınırı desteklenir.
- Bitiş Kuralı: Fare peynire (G) vardığı anda oyun kesin olarak sona erer (game_over=True).
"""

from __future__ import annotations

import random
from collections import deque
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
CELL_GATE = "D"   # Görseldeki sağ koridor yeşil tuğla bloğu
CELL_TRAP = "T"
CELL_BONUS = "B"
CELL_START = "S"
CELL_GOAL = "G"

SOLID_CELLS: Set[str] = {CELL_WALL, CELL_GATE}

# 5 Farklı Hazır Tuğla Labirent Haritası (11x16)
MAZE_PRESETS: Dict[str, Dict[str, object]] = {
    "klasik": {
        "title": "1. Klasik Slayt Labirenti",
        "layout": [
            "################",
            "#.##..#...##G..#",
            "#..S..#.#.##.#.#",
            "#.###...#......#",
            "#.#..##...####D#",
            "#.#.###.#.....##",
            "#.#.###.#.#.#.##",
            "#........#..#..#",
            "#.###.###.#.##.#",
            "#...#.....#....#",
            "################",
        ],
    },
    "sarmal": {
        "title": "2. Sarmal İç Kale",
        "layout": [
            "################",
            "#S............D#",
            "#############..#",
            "#...........#..#",
            "#.#.#######.#..#",
            "#.#.#..G..#.#..#",
            "#.#.#####.#.#..#",
            "#.#.......#.#..#",
            "#.#########.#..#",
            "#..............#",
            "################",
        ],
    },
    "zindan": {
        "title": "3. Dört Oda ve Köprüler",
        "layout": [
            "################",
            "#....#....#..G.#",
            "#.##.#.##.#.##.#",
            "#.#....#.....#.#",
            "#.#.####.###.#.#",
            "#...D......#...#",
            "###.######.###.#",
            "#...#....#.....#",
            "#.###.##.#####.#",
            "#S....#........#",
            "################",
        ],
    },
    "ikiz_yaris": {
        "title": "4. Simetrik İkiz Yarış Pisti",
        "layout": [
            "################",
            "#......##......#",
            "#.####....####.#",
            "#.#..#.##.#..#.#",
            "#.#.##....##.#.#",
            "#S.....D......G#",
            "#.#.##....##.#.#",
            "#.#..#.##.#..#.#",
            "#.####....####.#",
            "#......##......#",
            "################",
        ],
    },
    "zikzak": {
        "title": "5. Zikzak Slalom Kulesi",
        "layout": [
            "################",
            "#S.#...#...#..D#",
            "#..#.#.#.#.#.###",
            "#.##.#...#.#...#",
            "#....#####.###.#",
            "####.....#.#...#",
            "#....###.#.#.###",
            "#.####...#.#...#",
            "#.#....###.###.#",
            "#...##........G#",
            "################",
        ],
    },
}

DEFAULT_MAZE_LAYOUT: List[str] = list(MAZE_PRESETS["klasik"]["layout"])  # type: ignore[arg-type]


def generate_random_maze(
    rows: int = 11,
    cols: int = 16,
    seed: Optional[int] = None,
) -> List[str]:
    """DFS Recursive Backtracker + döngü kısayollarıyla her seferinde çözülebilir yeni tuğla labirent üretir."""
    rng = random.Random(seed)
    grid = [[CELL_WALL for _ in range(cols)] for _ in range(rows)]

    def carve(r: int, c: int) -> None:
        grid[r][c] = CELL_EMPTY
        dirs = [(-2, 0), (2, 0), (0, -2), (0, 2)]
        rng.shuffle(dirs)
        for dr, dc in dirs:
            nr, nc = r + dr, c + dc
            if 1 <= nr <= rows - 2 and 1 <= nc <= cols - 2 and grid[nr][nc] == CELL_WALL:
                grid[r + dr // 2][c + dc // 2] = CELL_EMPTY
                carve(nr, nc)

    carve(1, 1)

    # Çift sayılı sütun genişliğinde (cols=16 -> c=14) sağ koridor cepleri aç
    for r in range(1, rows - 1):
        if grid[r][cols - 3] == CELL_EMPTY and rng.random() < 0.65:
            grid[r][cols - 2] = CELL_EMPTY

    # Çoklu rota oluşması için birkaç iç duvarı kır (braid maze)
    candidates = [
        (r, c)
        for r in range(2, rows - 2)
        for c in range(2, cols - 2)
        if grid[r][c] == CELL_WALL
        and (
            (grid[r - 1][c] == CELL_EMPTY and grid[r + 1][c] == CELL_EMPTY)
            or (grid[r][c - 1] == CELL_EMPTY and grid[r][c + 1] == CELL_EMPTY)
        )
    ]
    rng.shuffle(candidates)
    for r, c in candidates[:5]:
        grid[r][c] = CELL_EMPTY

    start = (1, 1)
    grid[start[0]][start[1]] = CELL_START

    # BFS ile başlangıca en uzak erişilebilir noktaya Peynir (G) yerleştir
    dist: Dict[Tuple[int, int], int] = {start: 0}
    q: deque[Tuple[int, int]] = deque([start])
    furthest = start
    while q:
        cr, cc = q.popleft()
        if dist[(cr, cc)] > dist[furthest]:
            furthest = (cr, cc)
        for dr, dc in ACTION_DELTAS.values():
            nr, nc = cr + dr, cc + dc
            if (
                1 <= nr < rows - 1
                and 1 <= nc < cols - 1
                and grid[nr][nc] != CELL_WALL
                and (nr, nc) not in dist
            ):
                dist[(nr, nc)] = dist[(cr, cc)] + 1
                q.append((nr, nc))

    grid[furthest[0]][furthest[1]] = CELL_GOAL

    # Dekoratif yeşil tuğla bloğu (D) için iç duvarlardan birini seç
    inner_walls = [
        (r, c)
        for r in range(1, rows - 1)
        for c in range(2, cols - 1)
        if grid[r][c] == CELL_WALL
    ]
    if inner_walls:
        gr, gc = rng.choice(inner_walls)
        grid[gr][gc] = CELL_GATE

    return ["".join(row) for row in grid]


@dataclass
class StepOutcome:
    """Tek bir ortam adımının sonucu."""

    next_state: Tuple[int, int]
    reward: float
    done: bool
    event: str  # "move", "wall", "trap", "bonus", "goal", "max_steps", "game_over"


@dataclass
class EpisodeSummary:
    """Tamamlanan bir Q-Learning eğitim bölümünün istatistik özeti."""

    episode: int
    total_reward: float
    steps: int
    reached_goal: bool
    epsilon: float


class Maze2DEnvironment:
    """Fare, Peynir ve Tuğla Duvarlardan oluşan 2D Izgara Labirent Oyun Ortamı."""

    def __init__(
        self,
        layout: Optional[List[str]] = None,
        max_steps: int = 800,
        move_limit: Optional[int] = None,
    ) -> None:
        raw_grid = layout if layout is not None else DEFAULT_MAZE_LAYOUT
        self.rows = len(raw_grid)
        self.cols = len(raw_grid[0]) if self.rows > 0 else 0
        self.grid: List[List[str]] = [list(row) for row in raw_grid]
        self.max_steps = max_steps
        self.move_limit = move_limit

        self.start_pos: Tuple[int, int] = (0, 0)
        self.goal_pos: Tuple[int, int] = (self.rows - 1, self.cols - 1)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] == CELL_START:
                    self.start_pos = (r, c)
                elif self.grid[r][c] == CELL_GOAL:
                    self.goal_pos = (r, c)

        self.mouse_pos: Tuple[int, int] = self.start_pos
        self.mouse_dir: int = 3  # Başlangıçta sola dönük (görseldeki gibi)
        self.mouse2_pos: Tuple[int, int] = self.start_pos
        self.mouse2_dir: int = 1
        self.collected_bonuses: Set[Tuple[int, int]] = set()
        self.steps_taken: int = 0
        self.move_count: int = 0
        self.move2_count: int = 0
        self.game_over: bool = False
        self.won: bool = False
        self.winner: Optional[str] = None

    def reset(self) -> Tuple[int, int]:
        """Oyunu / bölümü başlangıç durumuna sıfırlar."""
        self.mouse_pos = self.start_pos
        self.mouse_dir = 3
        self.mouse2_pos = self.start_pos
        self.mouse2_dir = 1
        self.collected_bonuses.clear()
        self.steps_taken = 0
        self.move_count = 0
        self.move2_count = 0
        self.game_over = False
        self.won = False
        self.winner = None
        return self.mouse_pos

    def load_layout(self, layout: List[str]) -> Tuple[int, int]:
        """Yeni bir labirent haritası yükler ve başlangıç/peynir koordinatlarını günceller."""
        self.rows = len(layout)
        self.cols = len(layout[0]) if self.rows > 0 else 0
        self.grid = [list(row) for row in layout]
        self.start_pos = (0, 0)
        self.goal_pos = (self.rows - 1, self.cols - 1)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] == CELL_START:
                    self.start_pos = (r, c)
                elif self.grid[r][c] == CELL_GOAL:
                    self.goal_pos = (r, c)
        return self.reset()

    def is_blocked(self, r: int, c: int) -> bool:
        if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
            return True
        return self.grid[r][c] in SOLID_CELLS

    def toggle_cell(self, r: int, c: int) -> str:
        """Harita düzenleyici için hücre tipini (. -> # -> T -> .) döngüsel değiştirir."""
        if (r, c) in (self.start_pos, self.goal_pos):
            return self.grid[r][c]
        # Dış çerçeve duvarlarını koru (iç hücreler düzenlenebilir)
        cur = self.grid[r][c]
        if cur == CELL_EMPTY:
            nxt = CELL_WALL
        elif cur == CELL_WALL:
            nxt = CELL_TRAP
        else:
            nxt = CELL_EMPTY
        self.grid[r][c] = nxt
        return nxt

    def toggle_wall_only(self, r: int, c: int) -> str:
        """Oyun arayüzünde tıklanan koridor/tuğla hücresini (. <-> #) değiştirir."""
        if (r, c) in (self.start_pos, self.goal_pos):
            return self.grid[r][c]
        if r in (0, self.rows - 1) or c in (0, self.cols - 1):
            return self.grid[r][c]
        cur = self.grid[r][c]
        nxt = CELL_EMPTY if cur in SOLID_CELLS else CELL_WALL
        self.grid[r][c] = nxt
        return nxt

    def step(self, action: int, player: int = 1) -> StepOutcome:
        """Verilen aksiyonu uygular; fare peynire varınca oyun kesin olarak biter."""
        if action not in ACTION_DELTAS:
            raise ValueError(f"Geçersiz aksiyon: {action}")

        if self.game_over:
            pos = self.mouse_pos if player == 1 else self.mouse2_pos
            return StepOutcome(
                next_state=pos,
                reward=0.0,
                done=True,
                event="game_over",
            )

        cur_pos = self.mouse_pos if player == 1 else self.mouse2_pos
        if player == 1:
            self.mouse_dir = action
            self.steps_taken += 1
        else:
            self.mouse2_dir = action

        dr, dc = ACTION_DELTAS[action]
        nr, nc = cur_pos[0] + dr, cur_pos[1] + dc

        effective_limit = (
            self.move_limit if self.move_limit is not None else self.max_steps
        )

        if self.is_blocked(nr, nc):
            done = player == 1 and self.steps_taken >= self.max_steps
            if done:
                self.game_over = True
            return StepOutcome(
                next_state=cur_pos,
                reward=-2.0,
                done=done,
                event="max_steps" if done else "wall",
            )

        new_pos = (nr, nc)
        if player == 1:
            self.mouse_pos = new_pos
            self.move_count += 1
            p_moves = self.move_count
        else:
            self.mouse2_pos = new_pos
            self.move2_count += 1
            p_moves = self.move2_count

        cell = self.grid[nr][nc]

        # PEYNİRE ULAŞILDI -> OYUN BİTER!
        if cell == CELL_GOAL:
            self.game_over = True
            self.won = True
            self.winner = f"Oyuncu {player}"
            return StepOutcome(
                next_state=new_pos,
                reward=50.0,
                done=True,
                event="goal",
            )

        if cell == CELL_TRAP:
            self.game_over = True
            self.won = False
            return StepOutcome(
                next_state=new_pos,
                reward=-25.0,
                done=True,
                event="trap",
            )

        if cell == CELL_BONUS and new_pos not in self.collected_bonuses:
            self.collected_bonuses.add(new_pos)
            limit_hit = (
                (self.move_limit is not None and p_moves >= self.move_limit)
                or (player == 1 and self.steps_taken >= effective_limit)
            )
            if limit_hit:
                self.game_over = True
            return StepOutcome(
                next_state=new_pos,
                reward=4.0,
                done=limit_hit,
                event="max_steps" if limit_hit else "bonus",
            )

        limit_hit = (
            (self.move_limit is not None and p_moves >= self.move_limit)
            or (player == 1 and self.steps_taken >= self.max_steps)
        )
        if limit_hit:
            self.game_over = True
        return StepOutcome(
            next_state=new_pos,
            reward=-0.4,
            done=limit_hit,
            event="max_steps" if limit_hit else "move",
        )


@dataclass
class QLearningMouseAgent:
    """Bellman TD(λ) izleri ve epsilon-greedy keşif kullanan canlı Tabular Q-Learning ajanı.

    seed=None olduğunda işletim sistemi entropisi kullanılır; böylece her sıfırlamada
    ajan ezber/sabit rota yerine farklı rastgele keşif rotaları dener ve Q-tablosunu
    canlı adımlarla günceller.
    """

    rows: int
    cols: int
    alpha: float = 0.50
    gamma: float = 0.95
    epsilon: float = 0.14
    epsilon_min: float = 0.03
    epsilon_decay: float = 0.68
    trace_lambda: float = 0.84
    seed: Optional[int] = None
    q_table: Dict[Tuple[int, int], List[float]] = field(default_factory=dict)
    traces: Dict[Tuple[Tuple[int, int], int], float] = field(default_factory=dict)
    history: List[EpisodeSummary] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self.reset_q_table()

    def reset_q_table(self) -> None:
        if self.seed is None:
            self._rng = random.Random()
        self.q_table = {
            (r, c): [0.0, 0.0, 0.0, 0.0]
            for r in range(self.rows)
            for c in range(self.cols)
        }
        self.traces.clear()
        self.history.clear()

    def clear_traces(self) -> None:
        """Yeni tur (bölüm) başında uygunluk izlerini (eligibility traces) temizler."""
        self.traces.clear()

    def _valid_actions(
        self, state: Tuple[int, int], env: Optional[Maze2DEnvironment]
    ) -> List[int]:
        if env is None:
            return list(ACTIONS)
        non_wall = [
            a
            for a in ACTIONS
            if not env.is_blocked(
                state[0] + ACTION_DELTAS[a][0],
                state[1] + ACTION_DELTAS[a][1],
            )
        ]
        return non_wall if non_wall else list(ACTIONS)

    def choose_action(
        self,
        state: Tuple[int, int],
        greedy_only: bool = False,
        env: Optional[Maze2DEnvironment] = None,
    ) -> int:
        valid_actions = self._valid_actions(state, env)

        if not greedy_only and self._rng.random() < self.epsilon:
            return self._rng.choice(valid_actions)

        q_vals = self.q_table[state]
        max_q = max(q_vals[a] for a in valid_actions)
        best = [a for a in valid_actions if abs(q_vals[a] - max_q) < 1e-9]
        return self._rng.choice(best)

    def update(
        self,
        state: Tuple[int, int],
        action: int,
        reward: float,
        next_state: Tuple[int, int],
        done: bool,
        env: Optional[Maze2DEnvironment] = None,
    ) -> float:
        """Watkins Tabular Q(λ) Bellman güncellemesi:

        δ = r + γ * max_a' Q(s', a') - Q(s, a)
        Q(s, a) <- Q(s, a) + α * δ * e(s, a)
        """
        cur_q = self.q_table[state][action]
        valid_next = self._valid_actions(next_state, env)
        next_max = 0.0 if done else max(self.q_table[next_state][a] for a in valid_next)
        td_error = (reward + self.gamma * next_max) - cur_q

        if self.trace_lambda <= 0.0:
            new_q = cur_q + self.alpha * td_error
            self.q_table[state][action] = new_q
            return new_q

        valid_cur = self._valid_actions(state, env)
        greedy_max = max(self.q_table[state][a] for a in valid_cur)
        if cur_q < greedy_max - 1e-9:
            self.traces.clear()

        self.traces[(state, action)] = 1.0
        to_delete: List[Tuple[Tuple[int, int], int]] = []
        for (st, act), e_val in self.traces.items():
            self.q_table[st][act] += self.alpha * td_error * e_val
            decayed = e_val * self.gamma * self.trace_lambda
            if done or decayed < 0.02:
                to_delete.append((st, act))
            else:
                self.traces[(st, act)] = decayed

        for key in to_delete:
            self.traces.pop(key, None)

        return self.q_table[state][action]

    def decay_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def train_episodes(
        self, env: Maze2DEnvironment, num_episodes: int = 180
    ) -> List[EpisodeSummary]:
        """Belirtilen bölüm sayısı boyunca ajanı eğitir ve sonrasında ortamı başlangıca sıfırlar."""
        saved_limit = env.move_limit
        env.move_limit = None
        added: List[EpisodeSummary] = []
        start_ep = len(self.history) + 1
        try:
            for ep in range(start_ep, start_ep + num_episodes):
                state = env.reset()
                self.clear_traces()
                total_reward = 0.0
                reached = False

                while True:
                    action = self.choose_action(state, env=env)
                    outcome = env.step(action)
                    self.update(
                        state,
                        action,
                        outcome.reward,
                        outcome.next_state,
                        outcome.done,
                        env=env,
                    )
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
        finally:
            env.move_limit = saved_limit
            env.reset()
        return added

    def get_greedy_path(
        self, env: Maze2DEnvironment, max_hops: int = 96
    ) -> List[Tuple[int, int]]:
        """Öğrenilen Q-tablosuna göre başlangıçtan peynire en iyi rotayı çıkarır."""
        saved_state = (
            env.mouse_pos,
            env.mouse_dir,
            env.steps_taken,
            env.move_count,
            env.game_over,
            env.won,
            env.winner,
            env.move_limit,
            set(env.collected_bonuses),
        )
        try:
            env.move_limit = None
            pos = env.reset()
            path = [pos]
            visited: Dict[Tuple[int, int], int] = {pos: 1}
            for _ in range(max_hops):
                act = self.choose_action(pos, greedy_only=True, env=env)
                # Döngü koruması: henüz tam eğitilmemişse daha az ziyaret edilen komşuyu seç
                nr, nc = pos[0] + ACTION_DELTAS[act][0], pos[1] + ACTION_DELTAS[act][1]
                if visited.get((nr, nc), 0) >= 2:
                    alts = [
                        a
                        for a in ACTIONS
                        if not env.is_blocked(
                            pos[0] + ACTION_DELTAS[a][0],
                            pos[1] + ACTION_DELTAS[a][1],
                        )
                    ]
                    if alts:
                        act = min(
                            alts,
                            key=lambda a: (
                                visited.get(
                                    (
                                        pos[0] + ACTION_DELTAS[a][0],
                                        pos[1] + ACTION_DELTAS[a][1],
                                    ),
                                    0,
                                ),
                                -self.q_table[pos][a],
                            ),
                        )
                out = env.step(act)
                path.append(out.next_state)
                pos = out.next_state
                visited[pos] = visited.get(pos, 0) + 1
                if out.done:
                    break
            return path
        finally:
            (
                env.mouse_pos,
                env.mouse_dir,
                env.steps_taken,
                env.move_count,
                env.game_over,
                env.won,
                env.winner,
                env.move_limit,
                bonuses,
            ) = saved_state
            env.collected_bonuses = bonuses

    def max_q_matrix(self) -> List[List[float]]:
        """Canlı ısı haritası (Heatmap) için hücre bazlı maksimum Q değerlerini döner."""
        return [
            [round(max(self.q_table[(r, c)]), 2) for c in range(self.cols)]
            for r in range(self.rows)
        ]

    def policy_arrow_matrix(
        self, env: Optional[Maze2DEnvironment] = None
    ) -> List[List[str]]:
        """Hücre bazlı öğrenilmiş en iyi aksiyon oklarını (↑→↓←) döner."""
        arrows: List[List[str]] = []
        for r in range(self.rows):
            row_arr: List[str] = []
            for c in range(self.cols):
                q_vals = self.q_table[(r, c)]
                if all(abs(v) < 1e-9 for v in q_vals):
                    row_arr.append("·")
                else:
                    valid = self._valid_actions((r, c), env)
                    best_a = max(valid, key=lambda a: q_vals[a])
                    row_arr.append(ACTION_ARROWS[best_a])
            arrows.append(row_arr)
        return arrows
