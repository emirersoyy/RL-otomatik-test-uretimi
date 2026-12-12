# RL TestCase Studio — Reinforcement Learning ile Otomatik TestCase Hazırlama

Yazılım Sınama dersi **Proje I** kapsamında geliştirilen, **LLM kullanmadan saf Pekiştirmeli Öğrenme (Tabular Q-Learning)** tabanlı otomatik `pytest` test üretimi, kod analizi, satır/dal kapsaması (coverage) ve AST mutasyon testi platformu.

---

## Mimari ve Teknoloji Yığını

Uygulama **N-Katmanlı Mimari (N-Layered Architecture)** ve **Singleton** tasarım kalıbı kullanılarak geliştirilmiştir:

- **Backend:** Python, FastAPI (`lifespan` süreç yönetimi + global hata kalkanı), Uvicorn, Pydantic
- **Analiz, RL & Test:** `ast`, `NetworkX`, `Radon`, `Tabular Q-Learning`, izole `SandboxRunner`, `Pytest`, `pytest-cov`
- **Frontend:** HTML5, CSS3, Vanilla JS, Cytoscape.js
- **Klasör Yapısı:**
  - `app/models/` — Pydantic DTO veri şemaları (`schemas.py`)
  - `app/repositories/` — Veri erişim katmanı (Singleton repository)
  - `app/services/` — İş mantığı katmanı (`GraphService`, `MetricsService`, `SandboxRunner`, `CoverageService`, `RLAgentService`, `MutationService`)
  - `app/routers/` — FastAPI API uç noktaları (`story1`, `story2`, `story3_4`, `story5`)
  - `tests/` — White-Box birim ve kabul stres testleri (`test_whitebox_unit.py`)
  - `extras/` — Ek uygulamalar (`1_snake_game_tests`, `3_labirent_fare_rl`)

---

## Kullanıcı Hikayeleri ve Modül İlerleme Durumu

- [x] **User Story 1:** HumanEval veri setinden alınan kodun **CFG / AST Graph** olarak interaktif gösterimi (`NetworkX` + `Cytoscape.js`)
- [x] **User Story 2:** Koddan `Radon` + `AST` ile boyut, karmaşıklık, Halstead ve yapısal metriklerin üretimi
- [x] **User Story 3 & 4 (Backend & RL Motoru):** LLM'siz **Tabular Q-Learning** ile çift kanallı (`return` + `capsys stdout`) otomatik `pytest` üretimi, satır/dal/fonksiyon **Cover Rate (%)**, RL vs Random Lift, bağımsız `.py` dışa aktarma (`/api/story3/generate-rl`, `/api/story3/evaluate-manual`, `/api/story3/export-pytest`)
- [x] **Opsiyonel Tahminleme Modülü:** McCabe bağımsız yol sayısı, Halstead $B$ ve RL doygunluk noktasından **Tahmini Hata Sayısı** ve **Optimum Test Sayısı** hesaplama
- [x] **User Story 5 (Backend & AST Mutasyon):** `AOR`, `ROR`, `LCR`, `CRP` operatörleriyle **Mutation Score (%)**, **Test Execution Time (ms)**, **Compilation Rate (%)** ve olası **Eşdeğer (Equivalent) Mutant** ipucu (`/api/story5/analyze`)
- [ ] **User Story 3/4/5 Web Sekmeleri & User Story 6 Toplu Test Modülü:** *(Ekip entegrasyonu aşamasında)*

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
