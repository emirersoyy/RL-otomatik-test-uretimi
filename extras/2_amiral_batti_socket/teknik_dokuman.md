# Amiral Battı (Battleship) Projesi - Teknik Dokümantasyon

## 1. Proje Özeti
Bu proje, klasik "Amiral Battı" oyununun masaüstü versiyonudur. Öğrenci/Ödev projesi kapsamında geliştirilecek olan bu oyunda, hem bilgisayara karşı oynama (PvE) hem de yerel ağ üzerinden (Soket Programlama) başka bir oyuncuyla oynama (PvP) özellikleri bulunacaktır. Ayrıca oyuna "Radar" ve "Torpido" gibi özel yetenekler eklenecektir.

## 2. Teknoloji Seçimi ve Tavsiyeler

Görsellerdeki arayüz tasarımı ve "Soket Programlama + UI" gereksinimleri göz önüne alındığında, bu projeyi geliştirmek için en uygun 3 dil ve kütüphane şunlardır:

1. **C# (Windows Forms veya WPF) - [ÖNERİLEN]**
   - **Neden?** Görseldeki arayüz (UI) standart bir Windows masaüstü uygulamasına (WinForms) çok benzemektedir. C#'ın `System.Net.Sockets` kütüphanesi ile ağ işlemleri ve Visual Studio'nun sürükle-bırak UI tasarımcısı ile arayüz çok hızlı bir şekilde geliştirilebilir.
2. **Python (PyQt5 / PySide6 veya Tkinter)**
   - **Neden?** Python'un `socket` kütüphanesi çok kullanımı kolaydır. PyQt5 kullanılarak görseldeki modern ve sekmeli arayüz rahatlıkla kodlanabilir. Öğrenme eğrisi düşüktür.
3. **Java (Swing veya JavaFX)**
   - **Neden?** Soket programlama konusunda çok köklü bir dildir. Nesne tabanlı yapısı sayesinde gemi ve tahta mantığı kolayca oturtulabilir.

**Karar:** Eğer okulda/kursta belirli bir dil zorunluluğu yoksa, arayüzü en hızlı geliştirebileceğimiz **Python (PyQt5)** veya **C# (WinForms)** tercih edilmelidir. Kodlamaya başlamadan önce hangisini tercih ettiğinizi belirtebilirsiniz.

## 3. Proje Mimarisi ve Altyapısı

Proje karmaşasını önlemek için kodlar 3 ana katmana (Layer) ayrılmalıdır:

### 3.1. Oyun Mantığı Katmanı (Game Engine)
- **Board (Tahta):** 10x10'luk matris yapısı. Gemilerin, vurulan/ıskalanan yerlerin tutulduğu sınıf.
- **Ship (Gemi):** Gemi tipleri, boyutları ve canlı/batan durumlarını tutan sınıf.
- **Player (Oyuncu):** Oyuncunun tahtası, kalan radar/torpido hakları (3 Radar, 2 Torpido) ve istatistikleri.
- **AI (Yapay Zeka):** Bilgisayara karşı oynarken hamle üreten algoritma. Başlangıçta rastgele atış yapacak, vurduğunda etrafını tarayacak basit bir mantık.

### 3.2. Ağ ve Haberleşme Katmanı (Network Layer)
- **Server (Sunucu):** Belirtilen IP ve Port'ta dinleme yapar. Gelen bağlantıları kabul eder.
- **Client (İstemci):** Sunucunun IP ve Port'una bağlanır.
- **Protokol:** Taraflar arası haberleşme için basit bir JSON veya metin protokolü kurulmalıdır.
  - *Örnek Atış Mesajı:* `ACTION|ATTACK|F5`
  - *Örnek Radar Mesajı:* `ACTION|RADAR|A1`
  - *Örnek Sohbet Mesajı:* `CHAT|Merhaba nasılsın?`

### 3.3. Arayüz Katmanı (UI Layer)
- **Grid Çizimi:** 10x10 iki adet tablo (Bizim tahtamız ve rakibin tahtası).
- **Kontrol Paneli:** Gemi yerleştirme (Manuel/Otomatik), Sunucu Başlat/Bağlan butonları.
- **Log ve Chat:** Sağ altta sohbet penceresi, sol altta oyun geçmişi (Output) penceresi.

## 4. Özel Yeteneklerin Analizi

İsterler belgesinde belirtilen özel yeteneklerin çalışma mantığı:
*   **Radar (3 Adet):** Seçilen koordinat merkez alınarak 4x4'lük bir alanı tarar. Bu alan içinde rakip gemisi varsa oyuncuya bildirilir, ancak gemiler doğrudan vurulmuş sayılmaz, sadece yeri ifşa olur.
*   **Torpido (2 Adet):** Seçilen koordinat merkez alınarak 3x3'lük bir alana toplu hasar verir. O alandaki tüm gemi parçaları vurulmuş sayılır.

## 5. Test Senaryoları (Test Cases) Önizlemesi

Proje bitiminde hazırlanacak 3 adet test case dokümanı için konular şunlar olacaktır:
1.  **Test Case 1 (Bağlantı Testi):** Server başlatma, Client ile bağlanma ve mesajlaşma testleri.
2.  **Test Case 2 (Oyun Mekaniği):** Gemi yerleştirme, atış yapma, gemi batırma ve oyun bitiş koşulunun test edilmesi.
3.  **Test Case 3 (Özel Yetenekler):** Radar ve Torpido haklarının kullanımı, 4x4 ve 3x3 alan etkilerinin doğrulanması ve hakların tükenme testleri.

---
**Sonraki Adım:** Altyapıyı ve dokümantasyonu inceledikten sonra, projeyi hangi dilde (Python mu, C# mı?) yazmak istediğinizi belirtirseniz hemen kodlamaya (önce altyapı sınıfları, sonra arayüz, sonra network) başlayabiliriz.
