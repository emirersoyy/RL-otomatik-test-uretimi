"""VB.NET Snake_Game (Form1.vb & Form1.Designer.vb) Birebir Davranış Simülatörü ve 7 Test Case Doğrulayıcısı (K1-5).

Odev-2-Snake_Game-5_Adet_TestCase_3_Adeti_Fail_Olan.zip içindeki Form1.vb (128 satır)
ve Form1.Designer.vb (63 satır) kodlarının satır satır birebir durum makinesi karşılığını
çalıştırarak 4 adet gerçek yazılım hatasını (FAIL) ve 3 adet başarılı (PASS) senaryoyu kanıtlar.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List, Optional, Set


@dataclass
class RectBox:
    """WinForms PictureBox (Left, Top, Width, Height, Visible, Bounds.IntersectsWith) karşılığı."""

    name: str
    left: int = 0
    top: int = 0
    width: int = 10
    height: int = 10
    back_color: str = "White"
    visible: bool = True

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def intersects_with(self, other: "RectBox") -> bool:
        """System.Drawing.Rectangle.IntersectsWith birebir mantığı (strictly overlapping)."""
        return (
            other.left < self.right
            and self.left < other.right
            and other.top < self.bottom
            and self.top < other.bottom
        )


@dataclass
class SnakeForm1VBReplica:
    """Form1.vb ve Form1.Designer.vb sınıflarının satır satır birebir simülasyonu."""

    seed: int = 42
    snake: List[Optional[RectBox]] = field(default_factory=lambda: [None] * 1001)
    lenght_of_Snake: int = -1
    left_right_mover: int = 0
    up_down_mover: int = 0
    timer_enabled: bool = True  # Form1.Designer.vb Satır 44: Me.tm_SnakeMover.Enabled = True
    pb_Field: RectBox = field(
        default_factory=lambda: RectBox(
            name="pb_Field",
            left=12,
            top=16,
            width=620,
            height=454,
            visible=False,  # Form1.Designer.vb Satır 40: Me.pb_Field.Visible = False
        )
    )
    mouse: RectBox = field(default_factory=lambda: RectBox(name="Mouse"))
    controls: Set[int] = field(default_factory=set)  # Me.Controls koleksiyonundaki nesne id'leri
    msgbox_history: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self.controls.add(id(self.pb_Field))

    def form1_load(self, initial_mouse_pos: Optional[tuple[int, int]] = None) -> None:
        """Form1.vb Satır 70-74: Form1_Load."""
        self.create_head()
        self.create_mouse(fixed_pos=initial_mouse_pos)

    def create_head(self) -> None:
        """Form1.vb Satır 12-25: create_head()."""
        self.lenght_of_Snake += 1
        head = RectBox(
            name=f"snake({self.lenght_of_Snake})",
            width=10,
            height=10,
            back_color="White",
            top=int((self.pb_Field.top + self.pb_Field.bottom) / 2),
            left=int((self.pb_Field.left + self.pb_Field.right) / 2),
        )
        self.snake[self.lenght_of_Snake] = head
        self.controls.add(id(head))  # Satır 22: Me.Controls.Add(snake(lenght_of_Snake))
        self.lenght_snake()  # Satır 24

    def lenght_snake(self) -> None:
        """Form1.vb Satır 26-38: lenght_Snake() — Satır 36'daki indeks hatasını birebir içerir."""
        self.lenght_of_Snake += 1
        prev = self.snake[self.lenght_of_Snake - 1]
        assert prev is not None
        seg = RectBox(
            name=f"snake({self.lenght_of_Snake})",
            width=10,
            height=10,
            back_color="White",
            top=prev.top,
            left=prev.left,
        )
        self.snake[self.lenght_of_Snake] = seg
        # BUG (Form1.vb Satır 36): Me.Controls.Add(snake(lenght_of_Snake - 1))
        self.controls.add(id(prev))

    def create_mouse(self, fixed_pos: Optional[tuple[int, int]] = None) -> None:
        """Form1.vb Satır 112-122: Create_mouse()."""
        self.mouse.width = 10
        self.mouse.height = 10
        self.mouse.back_color = "Red"
        if fixed_pos is not None:
            self.mouse.left, self.mouse.top = fixed_pos
        else:
            self.mouse.left = self._rng.randrange(self.pb_Field.left, self.pb_Field.right - 10)
            self.mouse.top = self._rng.randrange(self.pb_Field.top, self.pb_Field.bottom - 10)
        self.controls.add(id(self.mouse))

    def key_press(self, key_char: str) -> None:
        """Form1.vb Satır 39-56: Form1_KeyPress."""
        self.timer_enabled = True  # Satır 40: tm_SnakeMover.Start()
        if key_char == "a":
            self.left_right_mover = -10
            self.up_down_mover = 0
        elif key_char == "d":
            self.left_right_mover = 10
            self.up_down_mover = 0
        elif key_char == "w":
            self.left_right_mover = 0
            self.up_down_mover = -10
        elif key_char == "s":
            self.left_right_mover = 0
            self.up_down_mover = 10

    def timer_tick(self) -> None:
        """Form1.vb Satır 57-68: tm_SnakeMover_Tick."""
        if not self.timer_enabled:
            return
        for i in range(self.lenght_of_Snake, 0, -1):
            cur = self.snake[i]
            prev = self.snake[i - 1]
            assert cur is not None and prev is not None
            cur.top = prev.top
            cur.left = prev.left

        head = self.snake[0]
        assert head is not None
        head.top += self.up_down_mover
        head.left += self.left_right_mover

        self.collide_with_walls()
        self.collide_with_mouse()
        self.collide_with_itself()

    def collide_with_walls(self) -> None:
        """Form1.vb Satır 76-93: collide_With_walls()."""
        head = self.snake[0]
        assert head is not None
        if head.left < self.pb_Field.left:
            self.timer_enabled = False
            self.msgbox_history.append("You Lost")
        if head.right > self.pb_Field.right:
            self.timer_enabled = False
            self.msgbox_history.append("You Lost")
        if head.top < self.pb_Field.top:
            self.timer_enabled = False
            self.msgbox_history.append("You Lost")
        if head.bottom > self.pb_Field.bottom:
            self.timer_enabled = False
            self.msgbox_history.append("You Lost")

    def collide_with_mouse(self) -> None:
        """Form1.vb Satır 94-100: collide_with_mouse()."""
        head = self.snake[0]
        assert head is not None
        if head.intersects_with(self.mouse):
            self.lenght_snake()
            self.mouse.left = self._rng.randrange(self.pb_Field.left, self.pb_Field.right - 10)
            self.mouse.top = self._rng.randrange(self.pb_Field.top, self.pb_Field.bottom - 10)

    def collide_with_itself(self) -> None:
        """Form1.vb Satır 101-109: collide_with_itself() — Satır 102'deki döngü üst sınır hatasını içerir."""
        head = self.snake[0]
        assert head is not None
        # BUG (Form1.vb Satır 102): For i = 1 To lenght_of_Snake - 1 (son kuyruk parçasını atlar!)
        for i in range(1, self.lenght_of_Snake):
            seg = self.snake[i]
            assert seg is not None
            if head.intersects_with(seg):
                self.timer_enabled = False
                self.msgbox_history.append("You Lost Lose")


def evaluate_all_7_test_cases() -> List[dict]:
    """7 resmi Test Case'i çalıştırır; beklenen vs gerçekleşen çıktıları karşılaştırıp FAIL/PASS döner."""
    results = []

    # TC-01 (FAIL): Sağa giderken anında ters yöne ('a' sola) basılması
    game1 = SnakeForm1VBReplica()
    game1.form1_load(initial_mouse_pos=(500, 400))
    game1.lenght_snake()  # Uzunluk 2
    game1.lenght_snake()  # Uzunluk 3 (4 segment)
    game1.key_press("d")
    for _ in range(4):
        game1.timer_tick()
    game1.key_press("a")  # 180 derece ters yön!
    game1.timer_tick()
    tc1_passed = len(game1.msgbox_history) == 0 and game1.left_right_mover == 10
    results.append(
        {
            "id": "TC-01",
            "title": "180 Derece Ters Yöne Anlık Dönüş Koruması (Sağa Giderken 'a' Tuşu)",
            "expected": "Ters yön tuşu ('a') yoksayılmalı, yılan sağa (+10) gitmeye devam etmeli ve oyun bitmemeli.",
            "actual": f"Hız left_right_mover={game1.left_right_mover} olarak ters çevrildi ve '{game1.msgbox_history[-1]}' hatasıyla oyun sonlandı.",
            "verdict": "PASS" if tc1_passed else "FAIL",
            "code_ref": "Form1.vb Satır 41-54 (Form1_KeyPress)",
        }
    )

    # TC-02 (FAIL): lenght_Snake() içinde yeni kuyruk parçasının Me.Controls koleksiyonuna eklenmemesi
    game2 = SnakeForm1VBReplica()
    game2.form1_load(initial_mouse_pos=(500, 400))
    last_seg = game2.snake[game2.lenght_of_Snake]
    assert last_seg is not None
    in_controls = id(last_seg) in game2.controls
    results.append(
        {
            "id": "TC-02",
            "title": "Yeni Kuyruk Parçasının Forma (Me.Controls) Eklenmesi ve Görünürlüğü",
            "expected": "Oluşturulan son kuyruk segmenti snake(lenght_of_Snake) Me.Controls içinde yer almalı (True).",
            "actual": f"Controls.Add(snake(lenght_of_Snake - 1)) çağrıldığı için son segment Me.Controls içinde yok (Contains={in_controls}).",
            "verdict": "PASS" if in_controls else "FAIL",
            "code_ref": "Form1.vb Satır 36 (lenght_Snake)",
        }
    )

    # TC-03 (FAIL): CapsLock açıkken ('D', 'W') basıldığında yılanın hareket etmemesi ve (0,0) hızda çarpışma
    game3 = SnakeForm1VBReplica()
    game3.form1_load(initial_mouse_pos=(322, 243))  # Yem başlangıçta veya büyüme sonrası (0,0) hız
    game3.key_press("D")  # Büyük harf 'D' (CapsLock açık)
    game3.timer_tick()
    game3.timer_tick()
    tc3_passed = (game3.left_right_mover == 10) and (len(game3.msgbox_history) == 0)
    results.append(
        {
            "id": "TC-03",
            "title": "CapsLock Açıkken ('D'/'W'/'A'/'S') Tuş Algılama ve Hız=(0,0) Başlangıç Güvenliği",
            "expected": "Büyük harf 'D' sağa hareket başlatmalı (left_right_mover=10) ve durağan (0,0) çarpışması olmamalı.",
            "actual": f"Büyük harf 'D' algılanmadı (hız=({game3.left_right_mover},{game3.up_down_mover})), timer çalıştı ve durum: {game3.msgbox_history}.",
            "verdict": "PASS" if tc3_passed else "FAIL",
            "code_ref": "Form1.vb Satır 40-54 & Form1.Designer.vb Satır 44",
        }
    )

    # TC-04 (FAIL): collide_with_itself() döngüsünün son kuyruk segmentini (snake(lenght_of_Snake)) atlaması
    game4 = SnakeForm1VBReplica()
    game4.form1_load(initial_mouse_pos=(500, 400))
    for _ in range(3):
        game4.lenght_snake()  # lenght_of_Snake = 4 (indeks 0..4)
    # Yılan başı snake(0) doğrudan son kuyruk parçası snake(4) ile aynı koordinata gelsin, ara parçalar farklı yerde olsun
    assert game4.snake[0] and game4.snake[4]
    for idx in range(1, 4):
        assert game4.snake[idx] is not None
        game4.snake[idx].left = 100 + idx * 20
        game4.snake[idx].top = 100
    game4.snake[4].left = 250
    game4.snake[4].top = 250
    game4.snake[0].left = 250
    game4.snake[0].top = 250
    game4.collide_with_itself()
    tc4_passed = "You Lost Lose" in game4.msgbox_history and not game4.timer_enabled
    results.append(
        {
            "id": "TC-04",
            "title": "Kendi Kuyruğunun Son Parçasına (snake(lenght_of_Snake)) Çarpışma Tespiti",
            "expected": "Baş (snake(0)) son kuyruk parçasıyla (snake(4)) çakıştığında çarpışma algılanmalı ve timer durmalı.",
            "actual": f"Döngü '1 To lenght_of_Snake - 1' olduğu için son parça atlandı; çarpışma algılanmadı (msgbox={game4.msgbox_history}).",
            "verdict": "PASS" if tc4_passed else "FAIL",
            "code_ref": "Form1.vb Satır 102 (collide_with_itself)",
        }
    )

    # TC-05 (PASS): Küçük harf 'w','a','s','d' ile normal yön değişimi ve 10px adım hareketi
    game5 = SnakeForm1VBReplica()
    game5.form1_load(initial_mouse_pos=(550, 420))
    assert game5.snake[0] is not None
    x0, y0 = game5.snake[0].left, game5.snake[0].top
    game5.key_press("d")
    game5.timer_tick()
    game5.key_press("s")
    game5.timer_tick()
    tc5_passed = (
        game5.snake[0].left == x0 + 10
        and game5.snake[0].top == y0 + 10
        and len(game5.msgbox_history) == 0
    )
    results.append(
        {
            "id": "TC-05",
            "title": "Geçerli Küçük Harf ('d' ve 's') Tuşlarıyla 90 Derece Normal Hareket",
            "expected": f"Baş koordinatı ({x0},{y0}) konumundan ({x0 + 10},{y0 + 10}) konumuna sorunsuz ilerlemeli.",
            "actual": f"Baş koordinatı ({game5.snake[0].left},{game5.snake[0].top}) olarak güncellendi, hata yok.",
            "verdict": "PASS" if tc5_passed else "FAIL",
            "code_ref": "Form1.vb Satır 41-64",
        }
    )

    # TC-06 (PASS): Saha sınır (pb_Field) dışına çıkıldığında duvar çarpışmasının algılanması
    game6 = SnakeForm1VBReplica()
    game6.form1_load(initial_mouse_pos=(550, 420))
    game6.key_press("a")  # Sol duvara (pb_Field.Left = 12) doğru ilerle
    for _ in range(40):
        if not game6.timer_enabled:
            break
        game6.timer_tick()
    tc6_passed = (not game6.timer_enabled) and ("You Lost" in game6.msgbox_history)
    results.append(
        {
            "id": "TC-06",
            "title": "Oyun Alanı Sol Duvar Sınırına (pb_Field.Left < 12) Çarpışma ve Oyunun Durması",
            "expected": "snake(0).Left < 12 olduğunda tm_SnakeMover durmalı ve 'You Lost' mesajı üretilmeli.",
            "actual": f"Timer durdu (enabled={game6.timer_enabled}) ve '{game6.msgbox_history[0]}' mesajı gösterildi.",
            "verdict": "PASS" if tc6_passed else "FAIL",
            "code_ref": "Form1.vb Satır 76-80 (collide_With_walls)",
        }
    )

    # TC-07 (PASS): Yem (Mouse) ile kesişildiğinde yılan uzunluğunun artması ve yemin yeniden konumlanması
    game7 = SnakeForm1VBReplica()
    game7.form1_load(initial_mouse_pos=(332, 243))  # Başın (322,243) tam 10px sağına yem koy
    prev_len = game7.lenght_of_Snake
    game7.key_press("d")
    game7.timer_tick()
    tc7_passed = (game7.lenght_of_Snake == prev_len + 1) and (
        game7.pb_Field.left <= game7.mouse.left < game7.pb_Field.right
    )
    results.append(
        {
            "id": "TC-07",
            "title": "Yem (Mouse) Yeme, Uzunluk Artışı ve Yemin Saha İçinde Yeniden Üretilmesi",
            "expected": f"lenght_of_Snake {prev_len} -> {prev_len + 1} olmalı ve Mouse saha sınırları içinde yeni konuma taşınmalı.",
            "actual": f"lenght_of_Snake={game7.lenght_of_Snake}, yeni Mouse konumu=({game7.mouse.left},{game7.mouse.top}).",
            "verdict": "PASS" if tc7_passed else "FAIL",
            "code_ref": "Form1.vb Satır 94-100 (collide_with_mouse)",
        }
    )

    return results


def test_snake_game_has_at_least_6_cases_and_3_fails() -> None:
    """Pytest doğrulaması: En az 6 Test Case ve en az 3 FAIL (gerçek bug kanıtı) bulunmalıdır."""
    cases = evaluate_all_7_test_cases()
    fail_cases = [c for c in cases if c["verdict"] == "FAIL"]
    pass_cases = [c for c in cases if c["verdict"] == "PASS"]
    assert len(cases) == 7
    assert len(fail_cases) == 4
    assert len(pass_cases) == 3


if __name__ == "__main__":
    all_cases = evaluate_all_7_test_cases()
    print("=" * 88)
    print("VB.NET SNAKE_GAME (Form1.vb) — 7 RESMİ TEST SENARYOSU KOŞUM RAPORU")
    print("=" * 88)
    for c in all_cases:
        print(f"[{c['verdict']}] {c['id']} - {c['title']} ({c['code_ref']})")
        print(f"   Beklenen   : {c['expected']}")
        print(f"   Gerçekleşen: {c['actual']}\n")
    fails = sum(1 for c in all_cases if c["verdict"] == "FAIL")
    passes = sum(1 for c in all_cases if c["verdict"] == "PASS")
    print(f"ÖZET: Toplam {len(all_cases)} Test Case -> {fails} FAIL (Gerçek Yazılım Hatası), {passes} PASS")
