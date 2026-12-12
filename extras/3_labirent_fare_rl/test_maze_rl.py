"""2D Labirent ve Fare Q-Learning Birim Testleri (K1-6)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from maze_rl_core import (
    CELL_GOAL,
    CELL_TRAP,
    CELL_WALL,
    Maze2DEnvironment,
    QLearningMouseAgent,
)


def test_environment_wall_and_step_penalties() -> None:
    """Duvara çarpmanın -2.0 ceza verdiğini ve farenin konumunu değiştirmediğini doğrular."""
    env = Maze2DEnvironment(layout=["S#", ".G"])
    pos = env.reset()
    assert pos == (0, 0)

    wall_out = env.step(1)  # Sağda duvar (#) var
    assert wall_out.next_state == (0, 0)
    assert wall_out.reward == -2.0
    assert wall_out.done is False
    assert wall_out.event == "wall"


def test_environment_trap_and_goal_termination() -> None:
    """Tuzak (-25) ve Peynir (+50) hücrelerinin bölümü doğru ödülle sonlandırdığını doğrular."""
    env = Maze2DEnvironment(layout=["ST", ".G"])
    env.reset()
    trap_out = env.step(1)
    assert trap_out.reward == -25.0
    assert trap_out.done is True
    assert trap_out.event == "trap"

    env.reset()
    move_out = env.step(2)  # Aşağı (1,0)
    assert move_out.done is False
    goal_out = env.step(1)  # Sağa (1,1) -> G
    assert goal_out.reward == 50.0
    assert goal_out.done is True
    assert goal_out.event == "goal"


def test_bellman_q_update_and_convergence_to_cheese() -> None:
    """Q-Learning ajanının tuzaklardan kaçıp peynire ulaşan optimal rotayı öğrendiğini doğrular."""
    env = Maze2DEnvironment()
    agent = QLearningMouseAgent(rows=env.rows, cols=env.cols, seed=42)

    summaries = agent.train_episodes(env, num_episodes=180)
    assert len(summaries) == 180

    # Son 30 bölümde başarı oranı en az %85 olmalıdır
    recent_wins = sum(1 for s in summaries[-30:] if s.reached_goal)
    assert recent_wins >= 25

    greedy_path = agent.get_greedy_path(env)
    assert greedy_path[0] == env.start_pos
    assert greedy_path[-1] == env.goal_pos
    # Optimal politikada hiçbir tuzak (T) veya duvar (#) hücresine girilmemelidir
    for r, c in greedy_path:
        assert env.grid[r][c] not in (CELL_TRAP, CELL_WALL)
    assert env.grid[greedy_path[-1][0]][greedy_path[-1][1]] == CELL_GOAL


def test_map_editor_toggle_and_heatmap_matrices() -> None:
    """Harita düzenleme ve ısı haritası / politika ok matrislerinin boyutlarını doğrular."""
    env = Maze2DEnvironment()
    agent = QLearningMouseAgent(rows=env.rows, cols=env.cols)

    assert env.toggle_cell(0, 1) == CELL_WALL
    assert env.toggle_cell(0, 1) == CELL_TRAP
    # Başlangıç ve hedef hücreleri değiştirilemez
    assert env.toggle_cell(*env.start_pos) == "S"

    q_mat = agent.max_q_matrix()
    arr_mat = agent.policy_arrow_matrix()
    assert len(q_mat) == env.rows and len(q_mat[0]) == env.cols
    assert len(arr_mat) == env.rows and len(arr_mat[0]) == env.cols
