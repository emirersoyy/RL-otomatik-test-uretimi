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
| **Pytest Kod Kapsama (`coverage`)** | `%77.1` (analiz anı; 30.12.2026 yerel koşum: `%76`, 27 White-Box testi) | Doğrulandı (`coverage.xml`) |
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

> **Dikkat:** Aşağıdaki ekran görüntüleri `56ce31a` commit'inin analizine aittir ve bu analizde
> **Reliability notu C (2 açık bulgu)** görünmektedir. Bölüm 2'deki iki bulgu bu görüntüden *sonra*
> kodda düzeltilmiştir. Teslimden önce son commit `main` dalına gönderilip SonarQube Cloud analizi
> tamamlandıktan sonra görüntüler yenilenmeli (çerez bandı kapatılarak) ve Reliability notunun A
> olduğu doğrulanmalıdır.

- `docs/sonarqube/sonarqube_quality_gate_passed.png` — SonarQube Cloud Overall Summary & Quality Gate (**Passed**) ekran görüntüsü
- `docs/sonarqube/sonarqube_new_code_overview.png` — SonarQube Cloud New Code Overview ekran görüntüsü
