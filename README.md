# RL TestCase Studio — Reinforcement Learning ile Otomatik TestCase Hazırlama

Yazılım Sınama dersi **Proje I** kapsamında geliştirilen; **LLM kullanmadan Pekiştirmeli Öğrenme (Tabular Q-Learning)** ile otomatik `pytest` test üretimi, statik kod/graf analizi, satır/dal kapsaması (cover rate), AST mutasyon testi ve 4 veri seti üzerinde toplu deney/raporlama yapan web platformu.

**Ekip:** Mehmet Emir Ersoy, Ahmet Can Yıldız
**Görev Panosu (TaskBoard):** Trello — <https://trello.com/b/RXHO7xtk/rl-otomatik-test-uretimi>

---

## Mimari ve Teknoloji Yığını

Uygulama **N-Katmanlı Mimari** ve **Singleton** tasarım kalıbı ile geliştirilmiştir:

- **Backend:** Python, FastAPI (`lifespan` süreç yönetimi + global hata yakalayıcı), Uvicorn, Pydantic
- **Analiz, RL & Test:** `ast`, `NetworkX`, `Radon`, Tabular Q-Learning, `SandboxRunner` (ayrı alt süreç + zaman aşımı), `openpyxl`
- **Kapsama ölçümü:** Hazır coverage aracı kullanılmaz; `sys.settrace` satır izleme ve AST dal enstrümantasyonuna dayalı özgün `CoverageService`
- **Frontend:** HTML5, CSS3, Vanilla JS, Cytoscape.js (yerel kopya: `static/vendor/`, internet gerektirmez)
- **Klasör Yapısı:**
  - `app/models/` — Pydantic DTO şemaları (`schemas.py`)
  - `app/repositories/` — Singleton veri erişim katmanı (`HumanEvalRepository`, 4 veri setli `DatasetRepository`)
  - `app/services/` — İş mantığı (`GraphService`, `MetricsService`, `SandboxRunner`, `CoverageService`, `RLAgentService`, `MutationService`, `BatchService`)
  - `app/routers/` — FastAPI uç noktaları (`story1`, `story2`, `story3_4`, `story5`, `story6`)
  - `data/` — `humaneval_samples.jsonl` (164), `testgeneval_lite.jsonl` (27), `testgeneval.jsonl` (68); kökte `67_Phython_Code_Small_DataSet.xlsx` (67)
  - `scripts/` — `build_testgeneval_subsets.py` (gerçek TestGenEval verisinden alt küme derleme)
  - `templates/` & `static/` — Web arayüzü (US-1..US-6 sekmeleri)
  - `tests/` — 37 White-Box birim/stres testi (`test_whitebox_unit.py`) ve 6 Selenium uçtan uca testi (`test_selenium_ui.py`)
  - `docs/` — Sözleşme, STD Test Dokümanı, US-6 deney raporları, SonarQube çıktıları
  - `extras/` — Ek uygulamalar (`1_snake_game_tests`, `2_amiral_batti_socket`, `3_labirent_fare_rl`, `4_testbird_rehberi`)

---

## Kullanıcı Hikâyeleri

- **US-1 (HumanEval & Graph):** 164 HumanEval problemi (ve `.jsonl` yükleme) üzerinde `NetworkX` + `Cytoscape.js` ile etkileşimli **CFG**, **AST** ve **Call Graph** gösterimi.
- **US-2 (Kod Metrikleri):** `Radon` + `AST` ile **24 kod metriği** (LOC/LLOC/SLOC, Cyclomatic Complexity, Maintainability Index, Halstead ölçütleri, yapısal AST metrikleri) ve fonksiyon karmaşıklık tablosu.
- **US-3 & US-4 (RL Cover Rate & Test Sayısı):**
  - **RL modu:** Tabular Q-Learning ile otomatik `pytest` üretimi. Entry point boş bırakılırsa koddaki **tüm üst düzey fonksiyonlar ve sınıf metotları** (kurucu argümanlarıyla) test edilir. Oracle türleri: `return`, `capsys` stdout, ikisi birlikte ve `pytest.raises`.
  - **Manuel mod (proje kodu + test kodu):** Kod ve test metin olarak yapıştırılır veya `.py` dosyasından yüklenir. Desteklenen test biçimleri: `test_*` fonksiyonları, `Test*` sınıfları, `unittest.TestCase` (setUp/tearDown/skip), `@pytest.mark.parametrize`, `@pytest.fixture` (yield dahil), `capsys` / `monkeypatch` / `tmp_path`, HumanEval `check(candidate)` ve düz `assert` betikleri. Test dosyasındaki kendi modül import'ları (`from hesap import topla`) otomatik olarak yapıştırılan kaynak koda bağlanır.
  - Emma / ReSharper tarzı satır bazlı kapsama haritası, fonksiyon bazlı özet, RL öğrenme eğrisi, RL ↔ rastgele taban çizgisi farkı, test bazlı geçti/kaldı listesi ve tek tıkla `.py` indirme.
- **Opsiyonel Tahminleme:** McCabe bağımsız yol sayısı, Halstead B ve RL doygunluk noktasından **tahmini hata sayısı** ve **optimum test sayısı**.
- **US-5 (Mutasyon, Süre & Derlenme):** `AOR`, `ROR` (`in` / `is` dahil), `LCR`, `CRP`, `RVR` operatörleriyle **Mutation Score**, **Test Execution Time**, **Compilation Rate** ve eşdeğer mutant ipucu.
  - *Compilation Rate* = derlenebilen test / toplam test. Sözdizimi hatası, tanımsız isim veya çözülemeyen import içeren test "derlenemedi" sayılır; assertion'ı başarısız olan test derlenmiş sayılır ve ayrıca **test geçme oranında** raporlanır. Mutasyon analizi orijinal kodda geçen testlerle yapılır.
- **US-6 (Toplu Test & Raporlama):** 4 veri seti üzerinde 3 aşamalı protokol, canlı ilerleme çubuğu, veri seti bazlı karşılaştırma tablosu, kalibrasyon tablosu ve **CSV / JSON / yazdırılabilir HTML** rapor.

---

## Veri Setleri ve 3 Aşamalı Data-Leakage-Free Protokol (US-6)

| Aşama | Veri Seti | Problem | Rol |
| :--- | :--- | :---: | :--- |
| **1. Kalibrasyon** | `TestGenEvalLite` | 27 | RL ödül ağırlıkları ve keşif oranının seçimi |
| **2. Ana Deney** | `TestGenEval` | 68 | Coverage, Mutation Score, derlenme oranı ve süre ölçümü |
| **3. Dış Test** | `HumanEval` & `67_Phython_Code_Small` | 164 + 67 | Görülmemiş problem kümelerinde genellenebilirlik |

**Kalibrasyon nasıl çalışır?** `BatchService`, 7 aday yapılandırmayı (kapsama ödülü ağırlığı, dal yaklaşma bonusu ağırlığı, başlangıç ε) **yalnızca TestGenEvalLite** problemlerinde dener; en yüksek ortalama kapsamayı, eşitlikte en büyük öğrenme eğrisi alanını (AUC) veren aday seçilir ve sonraki aşamalar için kilitlenir. Diğer veri setleri bu seçime katılmaz. Deneme tablosu arayüzde ve raporlarda gösterilir.

**TestGenEval verisi nereden geliyor?** `data/testgeneval*.jsonl` dosyaları gerçek veri setlerinden (HuggingFace `kjain14/testgenevallite` ve `kjain14/testgeneval`, test bölümleri) `scripts/build_testgeneval_subsets.py` ile derlenmiştir. Bu veri setleri SWE-bench depolarının (django, sympy, scikit-learn, xarray, matplotlib, astropy, pytest, pylint, sphinx) tam kaynak dosyalarını içerir; dosyaların tamamı yalnızca ilgili deponun Docker ortamında çalışabildiğinden, her dosyadan **kendi başına çalışabilen üst düzey fonksiyonlar** statik ölçütlerle (AST + symtable) ayıklanmıştır. Seçim RL sonuçlarına göre yapılmaz. TestGenEvalLite'ta geçen dosyalar ve fonksiyonlar TestGenEval alt kümesinden çıkarılır. Her kaydın `repo`, `instance_id`, `base_commit` ve `code_file` alanları kaynağını gösterir.

```powershell
# Alt kümeleri yeniden derlemek için (internet gerekir, ~200 MB indirir)
.\venv\Scripts\python.exe scripts/build_testgeneval_subsets.py
```

### Son Tam Koşum Sonuçları (30 Aralık 2026, `fast_batch` profili)

| Veri Seti | Problem | Kaynak Derlenme | Ort. Line % | Ort. Branch % | Ort. Test | Test Derlenme % | Ort. Mutation % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| TestGenEvalLite | 27 | %100 | 74,83 | 67,96 | 2,63 | 96,30 | 51,35 |
| TestGenEval | 68 | %100 | 69,46 | 60,54 | 2,35 | 100 | 41,33 |
| HumanEval | 164 | %100 | 92,37 | 88,81 | 2,91 | 99,39 | 70,59 |
| 67_Phython_Code_Small | 67 | %98,51 | 100 | 99,75 | 3,70 | 100 | 84,64 |

Ayrıntılı çıktı: `docs/raporlar/us6_4_veriseti_deney_raporu.{html,csv,json}`. TestGenEval fonksiyonlarında kapsamanın düşük olmasının başlıca nedeni, gerçek depo fonksiyonlarının iç içe veri yapısı veya özel nesne gibi RL girdi sentezleyicisinin üretemediği parametreler beklemesidir.

---

## API Uç Noktaları

| Modül | Uç Noktalar |
| :--- | :--- |
| **US-1** | `GET /api/story1/humaneval`, `POST /api/story1/humaneval/upload`, `POST /api/story1/graph`, `GET /api/story1/datasets`, `GET /api/story1/datasets/{dataset_name}` |
| **US-2** | `POST /api/story2/metrics` |
| **US-3/4** | `POST /api/story3/generate-rl`, `POST /api/story3/evaluate-manual`, `POST /api/story3/export-pytest` |
| **US-5** | `POST /api/story5/analyze` |
| **US-6** | `GET /api/story6/datasets`, `POST /api/story6/upload`, `POST /api/story6/run-batch`, `POST /api/story6/run-batch-async`, `GET /api/story6/jobs/{job_id}`, `GET /api/story6/export/{batch_id}?format=csv\|json\|html` |

---

## Kurulum, Çalıştırma ve Testler

### 1. Sanal Ortam ve Bağımlılıklar

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Web Sunucusunu Çalıştırma

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

VS Code'da **F5** (`FastAPI: Uvicorn Çalıştır`) ile de başlatılabilir. Arayüz: `http://127.0.0.1:8000`, Swagger: `http://127.0.0.1:8000/docs`.

### 3. Otomatik Testler

```powershell
# 37 White-Box birim/stres testi + SonarQube uyumlu coverage.xml
.\venv\Scripts\python.exe -m pytest tests/test_whitebox_unit.py -v --cov=app --cov-report=term-missing --cov-report=xml:coverage.xml

# 6 Selenium uçtan uca testi (headless Edge veya Chrome gerekir)
.\venv\Scripts\python.exe -m pytest tests/test_selenium_ui.py -v

# Ek uygulama testleri: Amiral Battı (5) ve Labirent-Fare (6)
.\venv\Scripts\python.exe -m pytest extras/2_amiral_batti_socket extras/3_labirent_fare_rl/test_maze_rl.py -v

# Snake Game: 7 test case (4 FAIL, 3 PASS)
.\venv\Scripts\python.exe extras/1_snake_game_tests/snake_vb_simulator_and_tests.py
```

### 4. Ek Uygulamalar

```powershell
.\venv\Scripts\python.exe extras/2_amiral_batti_socket/main.py       # Amiral Battı (PvE + TCP soket PvP, port 9090)
.\venv\Scripts\python.exe extras/3_labirent_fare_rl/maze_gui_tk.py   # Labirent ve Fare (Q-Learning)
```

---

## Bilinen Sınırlar

- **Güvenlik:** `SandboxRunner` kullanıcı kodunu ayrı bir alt süreçte, zaman aşımı ve çıktı sınırıyla, geçici bir çalışma klasöründe çalıştırır. Bu bir güvenlik korumalı alanı değildir; kod işletim sistemi kaynaklarına erişebilir. Uygulama yalnızca yerel/güvenilir ortamda çalıştırılmalıdır.
- **Proje girdisi:** Proje kodu tek bir kaynak dosya (ya da tek kutuya yapıştırılmış birden çok modülün içeriği) olarak alınır; çok dosyalı paket yapısı yüklenemez.
- **RL girdi sentezi:** Ajan sayı, metin, mantıksal değer, liste ve basit sözlük türünde argüman üretir. Özel nesne, iç içe yapı veya dosya bekleyen fonksiyonlarda ve özel bir metin sabitine bağlı dallarda kapsama düşük kalabilir. Durum biriktiren sınıflarda her test tek bir metot çağrısı yapar.
- **Pytest uyumluluğu:** Manuel moddaki çalıştırıcı pytest'in yaygın özelliklerini taklit eder; `conftest.py`, `autouse` fixture'lar ve eklentiler desteklenmez.
