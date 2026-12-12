# Ek Uygulama 2: VB.NET Snake Game Hata Analizi ve 7 Adet Test Senaryosu (4 FAIL, 3 PASS)

## 1. İncelenen Yazılım Özeti
- **Kaynak Paket:** `Odev-2-Snake_Game-5_Adet_TestCase_3_Adeti_Fail_Olan.zip`
- **Ana Kod Dosyaları:** `1-Odev-Snake_Game/Snake_Game/Form1.vb` (128 satır) ve `Form1.Designer.vb` (63 satır)
- **Platform:** Visual Basic .NET (Windows Forms, `.NET Framework`, `Timer` + `PictureBox` dizisi)
- **Doğrulama Betiği:** `snake_vb_simulator_and_tests.py`

> **Ödev Kriteri:** En az **6 adet Test Case** hazırlanması ve bunlardan **en az 3 tanesinin koddaki gerçek kusurlar nedeniyle FAIL** olması gerekmektedir. Bu raporda **7 adet resmi Test Case (4 FAIL + 3 PASS)** hem statik kod kanıtıyla hem de çalıştırılabilir davranış simülasyonuyla belgelenmiştir.

---

## 2. Özet Test Koşum Tablosu

| Test ID | Test Başlığı | İlgili Kod Satırı | Beklenen Sonuç | Gerçekleşen Sonuç | Durum |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-01** | 180° Ters Yöne Anlık Dönüş Koruması (`'d'` → `'a'`) | `Form1.vb` Satır 41-54 | Ters yön komutu engellenmeli, oyun sürmeli | Hız anında `-10` oluyor, yılan kendi içine girip `"You Lost Lose"` veriyor | **FAIL** |
| **TC-02** | Yeni Kuyruk Parçasının Forma (`Me.Controls`) Eklenmesi | `Form1.vb` Satır 36 | `snake(lenght_of_Snake)` forma eklenip görünmeli | `Controls.Add(snake(lenght_of_Snake - 1))` yüzünden son segment forma hiç eklenmiyor | **FAIL** |
| **TC-03** | `CapsLock` Açıkken (`'W','A','S','D'`) ve `(0,0)` Hızda Timer Güvenliği | `Form1.vb` Satır 40-54, `Designer.vb` Satır 44 | Büyük harf yön tuşları algılanmalı, `(0,0)` hızda sahte çarpışma olmamalı | Büyük harfler yoksayılıyor, hız `(0,0)` iken timer çalışıp segmentleri üst üste bindiriyor | **FAIL** |
| **TC-04** | Son Kuyruk Segmentine (`snake(lenght_of_Snake)`) Çarpışma Tespiti | `Form1.vb` Satır 102 | Baş son kuyruk parçasına çarptığında oyun durmalı | `For i = 1 To lenght_of_Snake - 1` döngüsü son kuyruk parçasını tamamen atlıyor | **FAIL** |
| **TC-05** | Küçük Harf `'d'` ve `'s'` ile 90° Normal Yön Değişimi ve Hareket | `Form1.vb` Satır 41-64 | Her tick'te 10px sağa/aşağı ilerlemeli | `(322, 243)` → `(332, 253)` olarak hatasız güncellendi | **PASS** |
| **TC-06** | Sol Duvar Sınırına (`pb_Field.Left < 12`) Çarpışma Algılama | `Form1.vb` Satır 76-80 | Saha dışına çıkınca timer durmalı ve `"You Lost"` vermeli | `snake(0).Left < 12` olduğunda timer durdu ve `"You Lost"` üretildi | **PASS** |
| **TC-07** | Yem (`Mouse`) Yeme, Uzunluk Artışı ve Yemin Yeniden Konumlanması | `Form1.vb` Satır 94-100 | `lenght_of_Snake` 1 artmalı ve `Mouse` saha içinde yeni konuma geçmeli | Uzunluk 1 arttı ve `Mouse` `pb_Field` sınırları içinde yeniden üretildi | **PASS** |

---

## 3. Detaylı Test Senaryoları (IEEE 829 Formatı)

### TC-01 — 180 Derece Ters Yöne Anlık Dönüş Koruması (FAIL)
- **Ön Koşul:** Oyun başlatılmış, yılan en az 2 yem yemiş (`lenght_of_Snake >= 3`) ve `'d'` tuşuyla sağa doğru (`left_right_mover = 10, up_down_mover = 0`) hareket etmektedir.
- **Test Adımları:**
  1. Yılan sağa doğru 4 tick ilerletilir.
  2. Klavyeden ters yön tuşu olan `'a'` (sol) tuşuna basılır.
  3. Bir sonraki `tm_SnakeMover_Tick` adımı gözlemlenir.
- **Girdi:** `e.KeyChar = "a"` (mevcut hız `+10` iken).
- **Beklenen Çıktı:** Standart Snake oyun kuralları gereği sağa giden yılan anında 180° sola dönememeli; `'a'` girdisi yoksayılmalı ve yılan sağa hareketine devam etmelidir.
- **Gerçekleşen Çıktı:** `Form1_KeyPress` içinde mevcut yön kontrolü bulunmadığından `left_right_mover = -10` atanmakta; bir sonraki tick'te `snake(0)` doğrudan arkadan gelen `snake(2)` segmentinin koordinatına geri adım atarak `MsgBox("You Lost Lose")` ile oyunu anında kaybettirmektedir.
- **Kök Neden (`Form1.vb` Satır 42-44):**
  ```vb
  Case "a"
      ' HATA: If left_right_mover <> 10 Then kontrolü yok!
      left_right_mover = -10
      up_down_mover = 0
  ```
- **Sonuç:** **FAIL**

---

### TC-02 — Yeni Kuyruk Parçasının Forma (`Me.Controls`) Eklenmemesi (FAIL)
- **Ön Koşul:** `Form1_Load` çalışmış (`create_head()` → `lenght_Snake()`) veya yılan bir yem (`Mouse`) yemiştir.
- **Test Adımları:**
  1. Oyun başlatılır (`lenght_of_Snake = 1`, yani `snake(0)` ve `snake(1)` oluşturulur).
  2. Formun `Me.Controls` koleksiyonunda `snake(lenght_of_Snake)` nesnesinin bulunup bulunmadığı kontrol edilir.
- **Girdi:** `Form1_Load()` / `lenght_Snake()` çağrısı.
- **Beklenen Çıktı:** Yeni oluşturulan kuyruk segmenti `snake(lenght_of_Snake)`, `Me.Controls` koleksiyonuna eklenmeli ve ekranda görünür olmalıdır.
- **Gerçekleşen Çıktı:** `Form1.vb` Satır 36'da `Me.Controls.Add(snake(lenght_of_Snake - 1))` yazıldığı için bir önceki segment tekrar eklenmekte, en son oluşturulan kuyruk segmenti (`snake(lenght_of_Snake)`) bir sonraki yem yenene kadar **hiçbir zaman forma eklenmemekte ve ekranda görünmemektedir** (hayalet kuyruk hatası).
- **Kök Neden (`Form1.vb` Satır 27-37):**
  ```vb
  lenght_of_Snake += 1
  snake(lenght_of_Snake) = New PictureBox
  ...
  Me.Controls.Add(snake(lenght_of_Snake - 1)) ' HATA: lenght_of_Snake olmalıydı!
  ```
- **Sonuç:** **FAIL**

---

### TC-03 — `CapsLock` Açıkken (`'W','A','S','D'`) Algılamama ve `(0,0)` Hızda Çarpışma (FAIL)
- **Ön Koşul:** Kullanıcının klavyesinde `CapsLock` açıktır (veya yön için ok tuşlarına basılmaktadır) ve `tm_SnakeMover.Enabled = True` durumdadır.
- **Test Adımları:**
  1. Oyun açılır ve klavyeden büyük harf `'D'` veya `'W'` tuşuna basılır.
  2. Başlangıçta veya büyüme sonrasında hız `(0, 0)` iken `tm_SnakeMover_Tick` çalışması izlenir.
- **Girdi:** `e.KeyChar = "D"` (ASCII 68).
- **Beklenen Çıktı:** `Char.ToLower(e.KeyChar)` ile büyük/küçük harf duyarsız olarak sağa hareket başlamalı; henüz geçerli bir yön seçilmeden (`left_right_mover = 0, up_down_mover = 0`) timer çarpışma kontrolü çalıştırmamalıdır.
- **Gerçekleşen Çıktı:** `Select Case e.KeyChar` yalnızca küçük `"a","d","w","s"` kabul ettiği için büyük harfler hiçbir yön atamaz; ancak Satır 40'taki `tm_SnakeMover.Start()` (ve `Form1.Designer.vb` Satır 44'teki `Enabled = True`) timer'ı çalıştırır. Hız `(0,0)` iken tüm segmentler kafa koordinatında (`322, 243`) üst üste yığılır ve `lenght_of_Snake >= 2` olduğu anda hiç hareket etmeden `"You Lost Lose"` hatası verir. *(Ek kusur: `Form1.Designer.vb` Satır 40'ta `Me.pb_Field.Visible = False` bırakıldığı için saha çerçevesi de oyuncuya görünmemektedir.)*
- **Sonuç:** **FAIL**

---

### TC-04 — `collide_with_itself` Döngüsünün Son Kuyruk Parçasını Atlaması (FAIL)
- **Ön Koşul:** Yılan uzunluğu `lenght_of_Snake = 4` (5 parça: `snake(0)`..`snake(4)`).
- **Test Adımları:**
  1. Yılan manevra yaparak kafa segmenti `snake(0)`'ı tam olarak son kuyruk segmenti `snake(4)` ile aynı `(250, 250)` koordinatına getirir.
  2. `collide_with_itself()` metodu çalıştırılır.
- **Girdi:** `snake(0).Bounds == snake(lenght_of_Snake).Bounds`.
- **Beklenen Çıktı:** Yılan kendi kuyruğunun son parçasına çarptığı için `tm_SnakeMover.Stop()` çalışmalı ve oyun bitmelidir.
- **Gerçekleşen Çıktı:** Döngü üst sınırı `lenght_of_Snake - 1` olarak kodlandığı için `snake(lenght_of_Snake)` hiç kontrol edilmez; yılanın başı son kuyruk parçasının içinden çarpışma algılanmadan geçer (Off-by-One hatası).
- **Kök Neden (`Form1.vb` Satır 101-108):**
  ```vb
  Private Sub collide_with_itself()
      For i = 1 To lenght_of_Snake - 1 ' HATA: lenght_of_Snake olmalıydı!
          If snake(0).Bounds.IntersectsWith(snake(i).Bounds) Then
  ```
- **Sonuç:** **FAIL**

---

### TC-05 — Geçerli Küçük Harf (`'d'` ve `'s'`) Tuşlarıyla 90° Normal Hareket (PASS)
- **Ön Koşul:** Oyun yeni başlatılmış, baş `(322, 243)` merkez noktasındadır.
- **Test Adımları:** `'d'` tuşuna basılıp 1 tick, ardından `'s'` tuşuna basılıp 1 tick ilerletilir.
- **Beklenen Çıktı:** Baş koordinatı `(332, 253)` olmalı ve çarpışma mesajı çıkmamalıdır.
- **Gerçekleşen Çıktı:** Baş `(332, 253)` konumuna ilerledi, hata oluşmadı.
- **Sonuç:** **PASS**

---

### TC-06 — Sol Duvar Sınırına (`pb_Field.Left < 12`) Çarpışma ve Oyunun Durması (PASS)
- **Ön Koşul:** Baş `(322, 243)` noktasındadır, `pb_Field.Left = 12`.
- **Test Adımları:** `'a'` tuşuna basılıp sol sınıra ulaşana kadar (32 tick) ilerletilir.
- **Beklenen Çıktı:** `snake(0).Left = 2 < 12` olduğunda `tm_SnakeMover.Stop()` çağrılmalı ve `"You Lost"` mesajı gösterilmelidir.
- **Gerçekleşen Çıktı:** 32. tick sonunda `tm_SnakeMover` durdu ve `"You Lost"` üretildi.
- **Sonuç:** **PASS**

---

### TC-07 — Yem (`Mouse`) Yeme, Uzunluk Artışı ve Yemin Yeniden Konumlanması (PASS)
- **Ön Koşul:** `Mouse` nesnesi `(332, 243)` koordinatındadır (`snake(0)`'ın 10px sağında), `lenght_of_Snake = 1`.
- **Test Adımları:** `'d'` tuşuna basılıp 1 tick çalıştırılır.
- **Beklenen Çıktı:** `snake(0).Bounds.IntersectsWith(Mouse.Bounds)` `True` dönmeli, `lenght_of_Snake` `2` olmalı ve `Mouse` `pb_Field` sınırları içinde yeni rastgele koordinata taşınmalıdır.
- **Gerçekleşen Çıktı:** `lenght_of_Snake = 2` oldu ve `Mouse` saha içinde yeni konuma taşındı.
- **Sonuç:** **PASS**

---

## 4. Çalıştırma ve Otomatik Doğrulama
```powershell
python extras/1_snake_game_tests/snake_vb_simulator_and_tests.py
python -m pytest extras/1_snake_game_tests/snake_vb_simulator_and_tests.py -v
```
