# Ek Uygulama 3: Amiral Battı (TCP Socket Client–Server Masaüstü Oyunu)

TCP Socket mimarisi (`AF_INET`, `SOCK_STREAM`) ile çalışan, **2 oyunculu** istemci–sunucu (Client–Server) Amiral Battı masaüstü oyunu, ağ protokolü dokümantasyonu ve birim/entegrasyon testleri.

---

## Dosya Yapısı

- `game_logic.py` — 10×10 tahta, 5'li gemi filosu (`5, 4, 3, 3, 2`), çakışma/sınır kontrolü, rastgele yerleşim ve atış/batırma kuralları
- `protocol.py` — Satır sonlu JSON (`NDJSON`) çerçeveleme yardımcıları (`send_message`, `SocketLineReader`)
- `server.py` — Çok iş parçacıklı (`threading`) TCP Socket sunucusu (`BattleshipServer`)
- `client_gui.py` — `Tkinter` tabanlı gemi yerleştirme ve rakip tahtası atış arayüzü
- `test_amiral_batti.py` — Oyun mantığı ve gerçek TCP soket haberleşmesi için `pytest` birim/entegrasyon testleri

---

## Ağ Protokol Şeması (TCP / NDJSON)

Her mesaj `\n` ile sonlandırılmış UTF-8 JSON nesnesidir:

```text
Oyuncu 1 (Client)                  TCP Sunucu (server.py)                 Oyuncu 2 (Client)
       |                                     |                                    |
       |--- TCP Connect -------------------->|                                    |
       |<-- WELCOME (player_id=1, fleet) ----|                                    |
       |--- JOIN (name) -------------------->|                                    |
       |                                     |<-- TCP Connect --------------------|
       |                                     |--- WELCOME (player_id=2, fleet) -->|
       |                                     |<-- JOIN (name) --------------------|
       |<-- BOTH_CONNECTED ------------------|--- BOTH_CONNECTED ---------------->|
       |--- PLACE_FLEET (5 gemi) ----------->|                                    |
       |<-- FLEET_ACCEPTED ------------------|                                    |
       |                                     |<-- PLACE_FLEET (5 gemi) -----------|
       |                                     |--- FLEET_ACCEPTED ---------------->|
       |<-- GAME_START (turn=1) -------------|--- GAME_START (turn=1) ----------->|
       |                                     |                                    |
       |--- FIRE (row, col) ---------------->|                                    |
       |<-- FIRE_RESULT (hit/miss/sunk) -----|--- FIRE_RESULT (hit/miss/sunk) -->|
       |                                     |                                    |
       |   ... tüm gemiler batınca ...       |                                    |
       |<-- GAME_OVER (winner_id) -----------|--- GAME_OVER (winner_id) --------->|
```

### Mesaj Tipleri

| Yön | `type` | Açıklama |
| :--- | :--- | :--- |
| İstemci → Sunucu | `JOIN` | Oyuncu adını bildirir (`{"type": "JOIN", "name": "Kaptan"}`) |
| İstemci → Sunucu | `PLACE_FLEET` | 5 geminin başlangıç `(row, col, horizontal)` bilgilerini gönderir |
| İstemci → Sunucu | `FIRE` | Rakip tahtasına atış yapar (`{"type": "FIRE", "row": 3, "col": 4}`) |
| Sunucu → İstemci | `WELCOME` | Atanan `player_id` (1 veya 2) ve filo tanımını döndürür |
| Sunucu → İstemci | `BOTH_CONNECTED` | İki oyuncu da bağlandığında gönderilir |
| Sunucu → İstemci | `GAME_START` | İki filo da onaylandığında `turn=1` ile oyunu başlatır |
| Sunucu → İstemci | `FIRE_RESULT` | Atış sonucunu (`miss`, `hit`, `sunk`), batırılan gemiyi ve `next_turn` bilgisini yayınlar |
| Sunucu → İstemci | `GAME_OVER` | Kazanan oyuncuyu ilan eder |

---

## Kurulum ve Çalıştırma Kılavuzu

Harici kütüphane gerekmez (Python standart kütüphanesindeki `socket`, `threading`, `json`, `tkinter` kullanılır).

1. **1. Terminal — Sunucuyu Başlatın:**
   ```powershell
   .\venv\Scripts\python.exe extras/2_amiral_batti_socket/server.py --host 127.0.0.1 --port 5050
   ```
2. **2. Terminal — 1. Oyuncu İstemcisini Başlatın:**
   ```powershell
   .\venv\Scripts\python.exe extras/2_amiral_batti_socket/client_gui.py
   ```
3. **3. Terminal — 2. Oyuncu İstemcisini Başlatın:**
   ```powershell
   .\venv\Scripts\python.exe extras/2_amiral_batti_socket/client_gui.py
   ```
4. İki pencerede de **Sunucuya Bağlan**'a basın, gemilerinizi yerleştirip (veya **Rastgele Yerleştir**'e tıklayıp) **Hazırım (Filoyu Gönder)** butonuna basın. Sıra size geldiğinde sağdaki **Rakip Tahtası**na tıklayarak ateş edin.

---

## Birim Testlerini Çalıştırma

```powershell
.\venv\Scripts\python.exe -m pytest extras/2_amiral_batti_socket/test_amiral_batti.py -v
```
