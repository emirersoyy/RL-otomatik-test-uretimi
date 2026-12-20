"""Sınıf Çalışması (Labirent) - 4: Fare ve Peynir Oyunu Birim Testleri."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from maze_network import MazeSocketPeer
from maze_rl_core import (
    CELL_GATE,
    CELL_GOAL,
    CELL_TRAP,
    CELL_WALL,
    MAZE_PRESETS,
    Maze2DEnvironment,
    QLearningMouseAgent,
    generate_random_maze,
)


def test_case_1_wall_collision_and_hamle_mode_counter() -> None:
    """Test Case 1: Duvar çarpışmasında hamle artmaz; geçerli koridor adımlarında hamle tutulur ve sınırda biter."""
    env = Maze2DEnvironment(layout=["S.#", "..G"], move_limit=2)
    pos = env.reset()
    assert pos == (0, 0)
    assert env.move_count == 0

    # Yukarı (sınır dışı / duvar) çarpışması konum ve geçerli hamle sayısını değiştirmez
    wall_out = env.step(0)
    assert wall_out.event == "wall"
    assert wall_out.next_state == (0, 0)
    assert env.move_count == 0
    assert env.game_over is False

    # 1. geçerli hamle: Sağa (0,1)
    m1 = env.step(1)
    assert m1.event == "move"
    assert env.move_count == 1
    assert env.game_over is False

    # 2. geçerli hamle: Aşağı (1,1) -> move_limit=2 dolduğu için oyun sona erer
    m2 = env.step(2)
    assert m2.done is True
    assert m2.event == "max_steps"
    assert env.move_count == 2
    assert env.game_over is True
    assert env.won is False


def test_case_2_game_terminates_strictly_when_mouse_reaches_cheese() -> None:
    """Test Case 2: Fare peynire (G) vardığı anda oyun kesin olarak biter ve sonraki hamleleri kilitler."""
    env = Maze2DEnvironment(layout=["S.", ".G"])
    env.reset()

    step1 = env.step(2)  # Aşağı -> (1, 0)
    assert step1.done is False
    assert env.game_over is False

    goal_step = env.step(1)  # Sağa -> (1, 1) Peynir!
    assert goal_step.event == "goal"
    assert goal_step.reward == 50.0
    assert goal_step.done is True
    assert env.game_over is True
    assert env.won is True
    assert env.move_count == 2

    # Oyun bittikten sonra yeni hamle gönderilse bile fare peynirin üzerinden hareket etmez
    locked_step = env.step(3)
    assert locked_step.event == "game_over"
    assert locked_step.done is True
    assert env.mouse_pos == (1, 1)
    assert env.move_count == 2


def test_case_3_computer_qlearning_solves_classic_brick_maze_and_stops_at_cheese() -> None:
    """Test Case 3: Bilgisayar (Q-Learning) 11x16 klasik tuğla labirentte peyniri bulur ve peynirde durur."""
    env = Maze2DEnvironment()
    agent = QLearningMouseAgent(rows=env.rows, cols=env.cols, seed=42)

    summaries = agent.train_episodes(env, num_episodes=320)
    assert len(summaries) == 320

    # Eğitim sonrasında gerçek oyun simülasyonu: başlangıçtan peynire yürü ve peynirde bitir
    env.reset()
    for _ in range(80):
        act = agent.choose_action(env.mouse_pos, greedy_only=True, env=env)
        out = env.step(act)
        assert env.grid[env.mouse_pos[0]][env.mouse_pos[1]] not in (
            CELL_WALL,
            CELL_GATE,
            CELL_TRAP,
        )
        if out.done:
            break

    assert env.game_over is True
    assert env.won is True
    assert env.mouse_pos == env.goal_pos
    assert env.grid[env.mouse_pos[0]][env.mouse_pos[1]] == CELL_GOAL
    assert env.move_count > 0


def test_case_4_multiplayer_tcp_socket_two_mice_sync_and_winner() -> None:
    """Test Case 4: TCP soket üzerinden 2 kullanıcı (fare) karşılıklı oynar; peynire varan oyunu bitirir."""
    host_peer = MazeSocketPeer()
    client_peer = MazeSocketPeer()
    env_host = Maze2DEnvironment(layout=["S..", "..G"])
    env_client = Maze2DEnvironment(layout=["S..", "..G"])

    try:
        port = host_peer.start_host("127.0.0.1", 0)
        client_peer.connect_to_host("127.0.0.1", port)

        # Bağlantının kurulmasını bekle
        deadline = time.time() + 2.0
        while not host_peer.connected and time.time() < deadline:
            time.sleep(0.02)
        assert host_peer.connected is True
        assert client_peer.connected is True

        # 2. Fare (Client) hamle yapar ve Host'a soket üzerinden iletir
        for act in (1, 1, 2):  # (0,0) -> (0,1) -> (0,2) -> (1,2)=G
            env_client.step(act, player=2)
            assert client_peer.send({"type": "move", "player": 2, "action": act})

        received_moves = []
        deadline = time.time() + 2.0
        while len(received_moves) < 3 and time.time() < deadline:
            for msg in host_peer.poll_messages():
                if msg.get("type") == "move":
                    received_moves.append(msg)
            time.sleep(0.02)

        assert len(received_moves) == 3
        for msg in received_moves:
            env_host.step(int(msg["action"]), player=int(msg["player"]))

        assert env_host.game_over is True
        assert env_host.won is True
        assert env_host.winner == "Oyuncu 2"
        assert env_host.move2_count == 3
    finally:
        client_peer.close()
        host_peer.close()


def test_case_5_live_unseeded_qlearning_explores_distinct_routes_and_improves_over_rounds() -> None:
    """Test Case 5: Ön-eğitimsiz canlı Q-Learning sabit ezber rota izlemez ve turlar ilerledikçe gelişir."""
    round1_trajectories = set()
    final_round_moves = []
    first_round_moves = []

    for _ in range(5):
        env = Maze2DEnvironment()
        agent = QLearningMouseAgent(rows=env.rows, cols=env.cols)  # seed=None -> gerçek rastgelelik

        moves_per_round = []
        for r_idx in range(5):
            env.reset()
            agent.clear_traces()
            path = [env.mouse_pos]
            while not env.game_over:
                st = env.mouse_pos
                act = agent.choose_action(st, greedy_only=False, env=env)
                out = env.step(act)
                agent.update(st, act, out.reward, out.next_state, out.done, env=env)
                path.append(out.next_state)
            if r_idx == 0:
                round1_trajectories.add(tuple(path[:12]))
            moves_per_round.append(env.move_count)
            agent.decay_epsilon()

        first_round_moves.append(moves_per_round[0])
        final_round_moves.append(moves_per_round[-1])
        assert env.game_over is True
        assert env.mouse_pos == env.goal_pos

    # Farklı sıfır-hafıza koşularında sabit ezber bir rota izlenmediğini doğrular
    assert len(round1_trajectories) >= 3
    # 5. tur ortalama hamle sayısı, 1. tur keşif hamle sayısından belirgin şekilde düşüktür
    assert sum(final_round_moves) < sum(first_round_moves)


def test_case_6_all_five_preset_mazes_and_random_generator_are_solvable() -> None:
    """Test Case 6: Tüm 5 hazır labirent haritası ve rastgele üretilen labirentler geçerli ve çözülebilirdir."""
    assert len(MAZE_PRESETS) == 5

    layouts_to_verify = [
        (key, list(meta["layout"]))  # type: ignore[arg-type]
        for key, meta in MAZE_PRESETS.items()
    ]
    layouts_to_verify.append(("random_1", generate_random_maze(seed=101)))
    layouts_to_verify.append(("random_2", generate_random_maze(seed=202)))

    for name, layout in layouts_to_verify:
        assert len(layout) == 11, f"{name} satır sayısı 11 olmalı"
        assert all(len(r) == 16 for r in layout), f"{name} sütun sayısı 16 olmalı"

        env = Maze2DEnvironment(layout=layout)
        agent = QLearningMouseAgent(rows=env.rows, cols=env.cols, seed=7)
        agent.train_episodes(env, num_episodes=260)

        env.reset()
        for _ in range(90):
            act = agent.choose_action(env.mouse_pos, greedy_only=True, env=env)
            out = env.step(act)
            if out.done:
                break

        assert env.game_over is True, f"{name} peynirde bitmedi"
        assert env.won is True, f"{name} çözülemedi"
        assert env.mouse_pos == env.goal_pos, f"{name} hedefe ulaşmadı"


