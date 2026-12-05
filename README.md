# RL TestCase Studio — Reinforcement Learning ile Otomatik TestCase Hazırlama

Yazılım Sınama dersi **Proje I** kapsamında geliştirilen, **Reinforcement Learning (RL)** tabanlı otomatik test üretimi, kod analizi, kapsama (coverage) ve mutasyon testi web platformu.

---

## Mimari ve Teknoloji Yığını

Uygulama **N-Katmanlı Mimari (N-Layered Architecture)** ve **Singleton** tasarım kalıbı kullanılarak geliştirilmiştir:

- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **Analiz & Test:** `ast`, `NetworkX`, `Radon`, `Coverage.py`, `Pytest`
- **Frontend:** HTML5, CSS3, Vanilla JS, Cytoscape.js
- **Klasör Yapısı:**
  - `app/models/` — Pydantic veri modelleri (DTO şemaları)
  - `app/repositories/` — Veri erişim katmanı (Singleton `HumanEvalRepository`)
  - `app/services/` — İş mantığı katmanı (`GraphService`, `MetricsService`, RL & test servisleri)
  - `app/routers/` — FastAPI API uç noktaları
  - `data/` — HumanEval ve deney veri setleri
  - `templates/` & `static/` — Web arayüzü

---

## Kullanıcı Hikayeleri (User Stories) İlerleme Durumu

- [x] **User Story 1:** HumanEval veri setinden alınan kodun **CFG / AST Graph** olarak interaktif gösterimi (`NetworkX` + `Cytoscape.js`)
- [x] **User Story 2:** Koddan en az 10 adet (16 adet) metrik üretimi (`Radon` + `AST`: LOC, LLOC, SLOC, Cyclomatic Complexity, Maintainability Index, Halstead metrikleri, yapısal AST metrikleri)
- [ ] **User Story 3:** Reinforcement Learning (RL) ajanı ile Cover Rate hesabı ve satır bazlı coverage vurgulama
- [ ] **User Story 4:** Cover Rate ve Test Sayısının modül üzerinden gösterimi
- [ ] **User Story 5:** Mutation Score, Test Execution Time ve Compilation Rate metriklerinin eklenmesi
- [ ] **User Story 6:** Toplu test modülü (`TestGenEvalLite`, `TestGenEval`, `HumanEval`, `67_Phython_Code_Small_DataSet`) ve veri seti bazlı raporlama

---

## Kurulum ve Çalıştırma

### 1. Sanal Ortam ve Bağımlılıklar

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Çalıştırma

**Terminal üzerinden:**
```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**VS Code üzerinden:**
Proje klasörünü VS Code'da açıp **F5** tuşuna basarak `FastAPI: Uvicorn Çalıştır` yapılandırmasıyla başlatabilirsiniz.

Tarayıcıdan `http://127.0.0.1:8000` adresini açın.
