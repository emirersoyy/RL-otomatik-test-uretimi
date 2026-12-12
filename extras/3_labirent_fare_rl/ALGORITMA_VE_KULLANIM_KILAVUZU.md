# Ek Uygulama 4: Labirent ve Fare — Q-Learning Tabanlı 2D Oyun Tasarım Dokümanı ve Kullanım Kılavuzu

## 1. Amaç ve Kapsam
Bu uygulama, ana projedeki otomatik test üretim motorunun da temelini oluşturan **Tabular Q-Learning (Pekiştirmeli Öğrenme)** algoritmasını görsel bir **2D Labirent ve Fare** problemi üzerinde gerçek zamanlı olarak simüle eder. Fare (ajan), başlangıçta hiçbir harita bilgisine sahip değilken deneme-yanılma yoluyla kedi/tuzak hücrelerinden kaçınmayı ve en kısa güvenli rotadan peynire ulaşmayı öğrenir.

---

## 2. Matematiksel MDP (Markov Karar Süreci) Tasarımı

- **Durum Uzayı ($S$):** $8 \times 8$ boyutundaki 2D ızgara koordinatları $s_t = (r, c) \in \{0..7\} \times \{0..7\}$.
- **Aksiyon Uzayı ($A$):** $a_t \in \{0: \text{Yukarı } (\uparrow),\; 1: \text{Sağ } (\rightarrow),\; 2: \text{Aşağı } (\downarrow),\; 3: \text{Sol } (\leftarrow)\}$.
- **Ödül Fonksiyonu ($R(s_t, a_t, s_{t+1})$):**
  - **Peynir (`G`):** $+50.0$ *(Bölüm başarıyla biter)*
  - **Tuzak (`T`):** $-25.0$ *(Bölüm başarısızlıkla biter)*
  - **Peynir Kırıntısı (`B`):** $+4.0$ *(Bölüm başına tek seferlik ara ödül)*
  - **Duvar / Sınır Çarpışması (`#`):** $-2.0$ *(Konum değişmez)*
  - **Normal Hareket (`.`):** $-0.4$ *(Gereksiz dolaşmayı önleyen adım maliyeti)*
- **Bellman Güncelleme Kuralı:**
  $$Q(s_t, a_t) \leftarrow Q(s_t, a_t) + \alpha \left[ R_{t+1} + \gamma \max_{a'} Q(s_{t+1}, a') - Q(s_t, a_t) \right]$$
- **Keşif / Sömürü Dengesi ($\epsilon$-Greedy):** Her bölüm sonunda $\epsilon \leftarrow \max(0.05,\; 0.96 \cdot \epsilon)$ kuralıyla rastgele keşif oranı azaltılarak öğrenilen optimal politikaya yakınsanır.

---

## 3. Dosya Yapısı

| Dosya | Açıklama |
| :--- | :--- |
| `maze_rl_core.py` | `Maze2DEnvironment` ve `QLearningMouseAgent` çekirdek sınıfları |
| `maze_gui_tk.py` | Python `tkinter` masaüstü 2D görsel oyun arayüzü (Canlı Q ısı haritası + ödül grafiği) |
| `labirent_fare_interaktif.html` | Kurulumsuz tarayıcıda çalışan HTML5 Canvas 2D Q-Learning simülasyonu |
| `test_maze_rl.py` | Ortam geçişleri, Bellman güncellemesi ve yakınsama doğrulama `pytest` birim testleri |

---

## 4. Kurulum ve Çalıştırma Kılavuzu

### A) Masaüstü 2D Görsel Oyunu Çalıştırma (Tkinter)
```powershell
python extras/3_labirent_fare_rl/maze_gui_tk.py
```
- **▶ Başlat / ⏸ Duraklat:** Farenin adım adım öğrenmesini ve hücrelerin Q-değer ısı haritasının (kırmızıdan yeşile) güncellenmesini canlı izletin.
- **⚡ +100 Bölüm Eğit:** Arka planda hızlıca 100 bölüm eğitip öğrenilen optimal yön oklarını (`↑ → ↓ ←`) ve ödül eğrisini anında görün.
- **Canlı Harita Düzenleme:** Labirent üzerindeki herhangi bir hücreye fareyle tıklayarak hücreyi `Boş → Duvar → Tuzak` arasında değiştirin ve ajanın yeni engellere adaptasyonunu gözlemleyin.

### B) Tarayıcı Üzerinden Çalıştırma (HTML5)
`extras/3_labirent_fare_rl/labirent_fare_interaktif.html` dosyasına çift tıklayarak herhangi bir modern web tarayıcısında çalıştırabilirsiniz.

### C) Birim Testlerini Çalıştırma
```powershell
python -m pytest extras/3_labirent_fare_rl/test_maze_rl.py -v
```
