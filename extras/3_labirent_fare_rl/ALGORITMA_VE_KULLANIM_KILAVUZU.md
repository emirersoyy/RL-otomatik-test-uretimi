# Sınıf Çalışması (Labirent) - 4: Fare ve Peynir Oyunu Tasarım Dokümanı

## 1. Amaç ve Kapsam
Bu uygulama, **Sınıf Çalışması (Labirent) - 4** isterlerine birebir uygun olarak kiremit tuğla duvarlı, gri koridorlu, yeşil bloklu klasik 2D **Labirent ve Fare** oyununu hem masaüstü (**Python Tkinter**) hem de web tarayıcısı (**HTML5 Canvas**) üzerinde sunar. Oyun, hangi modda oynanırsa oynansın **fare peynire ulaştığı anda kesin olarak sona erer (`game_over = True`)** ve toplam hamle sayısıyla zafer ekranını gösterir.

---

## 2. Oyun Modları ve Özellikler

0. **Çoklu Labirent Haritaları + Rastgele Labirent Üretici (`MAZE_PRESETS` & `generate_random_maze`):**
   - **5 Hazır Harita:** *1. Klasik Slayt Labirenti*, *2. Sarmal İç Kale*, *3. Dört Oda ve Köprüler*, *4. Simetrik İkiz Yarış Pisti*, *5. Zikzak Slalom Kulesi*.
   - **🎲 Rastgele Labirent Üretici:** DFS Recursive Backtracker + döngü kısayolları ve BFS en uzak peynir yerleşimi ile her tıklamada garantili çözülebilir yepyeni bir `11x16` tuğla labirent üretir; yeni harita yüklendiğinde Q-tablosu sıfırlanır ve 2 oyunculu ağ modunda karşı ekrana otomatik senkronize edilir.
1. **Bilgisayar Peyniri Bulsun (Canlı Ezbersiz Q-Learning Modu):**
   - Ajan ön-eğitimsiz (`Q = 0.0` sıfır hafıza ve gerçek rastgelelik `seed=None`) başlar; her adımda canlı $\epsilon$-greedy keşif ve **Watkins Tabular $Q(\lambda)$** Bellman güncellemesi ($Q(s,a) \leftarrow Q(s,a) + \alpha \, \delta \, e(s,a)$) uygular.
   - **1. Turda** çıkmaz sokakları deneyip öğrenerek peyniri keşfeder ve **peynire ulaştığı anda oyun biter**. **🔄 Yeni Tur** ile önceki öğrendiklerini kullanarak çok daha az hamlede peyniri bulur; **🧠 Sıfırla** ile tüm hafızası silinir.
2. **Kullanıcı Peyniri Bulsun (Klavye / Ekran Tuşları Modu):**
   - Kullanıcı klavyedeki **Yön Tuşları (`↑ ↓ ← →`)**, **W-A-S-D** veya sağ paneldeki yön butonları ile siyah fareyi kontrol eder.
   - Tuğla duvarlardan (`#`) ve yeşil bloktan (`D`) geçilemez; peynire varıldığında oyun tamamlanır.
3. **Çoklu Kullanıcı Modu (2 Adet Fare — LAN TCP Soket & Yerel Yarış):**
   - **Ağ Üzerinden (TCP Soket — `maze_network.py`):** Aynı ağdaki bir oyuncu **Oda Kur (Host)** ile sunucuyu başlatır, diğer oyuncu IP/Port girerek **Bağlan (Client)** ile 2. Fare olarak katılır.
   - **Aynı Bilgisayar / Sekmeler Arası:** 1. Fare **Yön Tuşları**, 2. Fare **W-A-S-D** ile (tarayıcı sürümünde açık iki sekme arasında `BroadcastChannel` ile canlı senkronize) yarışır. Peynire ilk ulaşan fare oyunu kazanır ve her iki ekranda oyun biter.
4. **Hamle Modu ve Parçalı Mavi-Kırmızı Çubuk:**
   - Tüm modlarda yapılan geçerli hamle sayısı canlı tutulur.
   - Labirentin altındaki **10 parçalı Mavi–Beyaz Sürgü–Kırmızı çubuk** hamle ilerlemesini gösterir; çubuğa tıklanarak veya kutudan değer girilerek maksimum hamle sınırı ayarlanabilir.

---

## 3. Dosya Yapısı

| Dosya | Açıklama |
| :--- | :--- |
| `maze_rl_core.py` | 11x16 tuğla labirent haritası, `Maze2DEnvironment` (hamle modu + peynirde bitiş kuralı) ve `QLearningMouseAgent` |
| `maze_network.py` | 2 oyunculu mod için yerel ağ (LAN) TCP soket sunucu/istemci (`MazeSocketPeer`) modülü |
| `maze_gui_tk.py` | Klasik tuğla duvar, siyah fare, İsviçre peyniri ve parçalı mavi-kırmızı çubuk tasarımlı Tkinter masaüstü oyunu |
| `labirent_fare_interaktif.html` | Kurulumsuz tarayıcıda çalışan aynı görsel tasarıma sahip HTML5 Canvas 2D labirent oyunu |
| `test_maze_rl.py` | Duvar/hamle modu, peynirde oyun bitişi, Q-Learning çözümü ve TCP soket 2-fare senkronizasyonu için 4 adet `pytest` test senaryosu |

---

## 4. Çalıştırma ve Test Komutları

### Masaüstü Oyunu Çalıştırma (Tkinter)
```powershell
.\venv\Scripts\python.exe extras/3_labirent_fare_rl/maze_gui_tk.py
```

### Tarayıcıda Çalıştırma (HTML5)
`extras/3_labirent_fare_rl/labirent_fare_interaktif.html` dosyasını herhangi bir modern web tarayıcısında açın.

### Test Case'leri Çalıştırma (Pytest)
```powershell
.\venv\Scripts\python.exe -m pytest extras/3_labirent_fare_rl/test_maze_rl.py -v
```
