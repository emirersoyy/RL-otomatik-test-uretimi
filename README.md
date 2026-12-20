# RL TestCase Studio — Reinforcement Learning ile Otomatik TestCase Hazırlama

Yazılım Sınama dersi **Proje I** kapsamında geliştirilen; **LLM kullanmadan saf Pekiştirmeli Öğrenme (Tabular Q-Learning)** tabanlı otomatik `pytest` test üretimi, statik kod/graf analizi, satır/dal kapsaması (coverage), AST mutasyon testi ve 4 veri seti üzerinde **Data-Leakage-Free** toplu deney/raporlama web platformu.

---

## Mimari ve Teknoloji Yığını

Uygulama **N-Katmanlı Mimari (N-Layered Architecture)** ve **Singleton** tasarım kalıbı kullanılarak geliştirilmiştir:

- **Backend:** Python, FastAPI (`lifespan` süreç yönetimi + global hata kalkanı), Uvicorn, Pydantic
- **Analiz, RL & Test:** `ast`, `NetworkX`, `Radon`, `Tabular Q-Learning`, izole `SandboxRunner`, `Pytest`, `pytest-cov`, `openpyxl`
- **Frontend:** HTML5, CSS3, Vanilla JS, Cytoscape.js
- **Klasör Yapısı:**
  - `app/models/` — Pydantic DTO veri şemaları (`schemas.py`)
  - `app/repositories/` — Singleton veri erişim katmanı (`HumanEvalRepository`, 4 veri setli `DatasetRepository`)
  - `app/services/` — İş mantığı katmanı (`GraphService`, `MetricsService`, `SandboxRunner`, `CoverageService`, `RLAgentService`, `MutationService`, `BatchService`)
  - `app/routers/` — FastAPI API uç noktaları (`story1`, `story2`, `story3_4`, `story5`, `story6`)
  - `data/` — `humaneval_samples.jsonl` (164 problem), `testgeneval_lite.jsonl`, `testgeneval.jsonl` (+ kökte `67_Phython_Code_Small_DataSet.xlsx`)
  - `templates/` & `static/` — Web arayüzü (US-1..US-6 sekmeleri)
  - `tests/` — White-Box birim ve kabul stres testleri (`test_whitebox_unit.py`)
  - `extras/` — Ek uygulamalar (`1_snake_game_tests`, `2_amiral_batti_socket`, `3_labirent_fare_rl`)

---

## Tamamlanan Özellikler (User Stories 1–6)

- [x] **User Story 1 (HumanEval & Graph):** Resmi 164 HumanEval problemi (ve `.jsonl` yükleme) üzerinde `NetworkX` + `Cytoscape.js` ile interaktif **CFG (Kontrol Akış)**, **AST (Sözdizimi Ağacı)** ve **Call Graph (Çağrı Grafiği)** gösterimi
- [x] **User Story 2 (Kod Metrikleri):** `Radon` + `AST` ile **24 adet kod metriği** (LOC/LLOC/SLOC, Cyclomatic Complexity, Maintainability Index, Halstead `V, D, E, B, n1, n2, N1, N2, Vocabulary, Length, Calculated Length, Time` ve yapısal AST metrikleri) + fonksiyon karmaşıklık tablosu
- [x] **User Story 3 & 4 (RL Cover Rate & Test Sayısı):** LLM kullanmadan **Tabular Q-Learning** ile çift kanallı (`return` + `capsys stdout`) otomatik `pytest` üretimi, manuel test değerlendirme, **Emma / ReSharper tarzı satır bazlı Coverage Haritası**, **SVG RL Öğrenme Eğrisi**, RL vs Random Lift, Test Sayısı gösterimi ve tek tıkla `.py` indirme
- [x] **Opsiyonel Tahminleme Modülü:** McCabe bağımsız yol sayısı, Halstead $B$ ve RL doygunluk noktasından **Tahmini Hata Sayısı** ve **Optimum Test Sayısı** hesaplama
- [x] **User Story 5 (Mutasyon, Süre & Derlenme):** `AOR`, `ROR`, `LCR`, `CRP` operatörleriyle **Mutation Score (%)**, **Test Execution Time (ms)**, **Compilation Rate (%)**, olası **Eşdeğer Mutant** ipucu ve US-3'ten tek tıkla test aktarma köprüsü
- [x] **User Story 6 (Data-Leakage-Free Toplu Test & Raporlama):** 4 veri seti üzerinde 3 aşamalı protokol, `fast_batch` (20 episode / 12 mutant) performans profili, canlı ilerleme çubuğu, veri seti bazlı karşılaştırma tablosu ve **CSV / JSON / yazdırılabilir HTML** rapor dışa aktarma

---

## 3 Aşamalı Data-Leakage-Free Deney Protokolü (US-6)

| Aşama | Veri Seti | Rol |
| :--- | :--- | :--- |
| **1. Kalibrasyon** | `TestGenEvalLite` | RL ödül ağırlıkları ve hiperparametre kalibrasyonu |
| **2. Ana Deney** | `TestGenEval` | Coverage, Mutation Score, Derlenme Oranı ve Süre ölçümleri |
| **3. Dış Test** | `HumanEval` (164) & `67_Phython_Code_Small` (67) | Görülmemiş problem kümelerinde genellenebilirlik testi (`Small67/<satır>` tekil anahtarlarıyla) |

---

## API Uç Noktaları Özeti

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

**Terminal üzerinden:**
```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**VS Code üzerinden:**
Proje klasörünü VS Code'da açıp **F5** tuşuna basarak `FastAPI: Uvicorn Çalıştır` yapılandırmasıyla başlatabilirsiniz.

Tarayıcıdan `http://127.0.0.1:8000` (Swagger API dokümanı için `http://127.0.0.1:8000/docs`) adresini açın.

### 3. Otomatik Testler ve Kod Kapsama Raporu (`coverage.xml`)

```powershell
# White-Box birim/stres testleri + SonarQube uyumlu coverage.xml üretimi
.\venv\Scripts\python.exe -m pytest tests/test_whitebox_unit.py -v --cov=app --cov-report=term-missing --cov-report=xml:coverage.xml

# Ek Uygulama 2: VB.NET Snake Game 7 Test Case (4 FAIL, 3 PASS) doğrulaması
.\venv\Scripts\python.exe extras/1_snake_game_tests/snake_vb_simulator_and_tests.py

# Ek Uygulama 4: Labirent ve Fare 2D Q-Learning masaüstü oyunu ve testleri
.\venv\Scripts\python.exe extras/3_labirent_fare_rl/maze_gui_tk.py
.\venv\Scripts\python.exe -m pytest extras/3_labirent_fare_rl/test_maze_rl.py -v
```
