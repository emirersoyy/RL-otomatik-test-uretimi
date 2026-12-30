# SonarQube Cloud Kod Kalitesi Analiz Raporu (`[ORT-2]`)

- **Proje Anahtarı:** `emirersoyy_RL-otomatik-test-uretimi`
- **Organizasyon:** `emirersoyy`
- **Canlı Pano URL:** `https://sonarcloud.io/summary/overall?id=emirersoyy_RL-otomatik-test-uretimi`
- **Quality Gate Durumu:** **PASSED (OK)**

---

## 1. Kalite Metrikleri Özeti

| Metrik | Değer | Durum |
| :--- | :---: | :---: |
| **Quality Gate (`alert_status`)** | `OK` | **Passed** |
| **Kod Kapsama (`coverage`)** | Genel `%93.9`, yeni kod `%93.75` (eşik `≥ %80`); 37 White-Box testi | Doğrulandı (`coverage.xml`) |
| **Güvenlik Açığı (`vulnerabilities`)** | `0` | Rating A |
| **Güvenlik İnceleme Noktası (`security_hotspots`)** | `0` (`%100` incelendi) | Rating A |
| **Kod Tekrarı (`duplicated_lines_density`)** | `%0.0` | Eşik `< %3.0` |
| **Giderilen Son Bulgular** | `python:S9152` & `python:S1244` | Kodda temizlendi |

---

## 2. Temizlenen Son SonarQube Bulguları (22 Aralık 2026)

1. **`python:S9152` (`app/main.py` — `lifespan`):** `yield` sonrasında erken çıkış durumunda `SandboxRunner.get_shared().close()` çağrısının atlanmaması için `try / finally` bloğuna alındı.
2. **`python:S1244` (`app/services/mutation_service.py` — `CRP` float mutasyonu):** Kayan noktalı (`float`) `node.value == 0.0` doğrudan eşitlik karşılaştırması `math.isclose(node.value, 0.0, abs_tol=1e-12)` ile güvenli hale getirildi.

---

## 3. Ekran Görüntülerinin Durumu

Görüntüler `7c3adc3` commit'inin 30 Aralık 2026 tarihli analizine aittir (Kalite kapısı: **Başarılı**).

- `docs/sonarqube/sonarqube_quality_gate_passed.png` — Kalite kapısı "Geçti" + Genel Kod özeti: 0 açık sorun, Güvenlik / Güvenilirlik / Bakım Kolaylığı **A**, kapsam %93,9, çoğaltma %0
- `docs/sonarqube/sonarqube_new_code_overview.png` — Kalite kapısı "Geçti" + Yeni Kod özeti: 0 yeni sorun, kapsam %93,75 (gerekli ≥ %80), çoğaltma %0 (gerekli ≤ %3)
