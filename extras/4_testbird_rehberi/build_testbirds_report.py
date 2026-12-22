"""Ödev-4 (TestBirds / benjerry.co.uk Kullanıcı Testi) Nihai Word (.docx) Rapor Üretici.

Canlı oturumda yakalanan gerçek ekran görüntülerini kırmızı vurgu kutuları ve oklarla
işaretleyerek `Odev4_TestBirds_BenJerry_Kullanici_Test_Raporu.docx` dosyasını oluşturur.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "screenshots"
ANNOTATED_DIR = BASE_DIR / "screenshots_annotated"
OUTPUT_DOCX = BASE_DIR / "Odev4_TestBirds_BenJerry_Kullanici_Test_Raporu.docx"


def set_cell_shading(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def annotate_image(
    src_path: Path,
    out_name: str,
    boxes: List[Tuple[float, float, float, float]],
    arrows: Optional[List[Tuple[float, float, float, float]]] = None,
) -> Path:
    """Görsel üzerine TestBirds standardında kırmızı dikdörtgen(ler) ve ok(lar) çizer."""
    ANNOTATED_DIR.mkdir(parents=True, exist_ok=True)
    dst_path = ANNOTATED_DIR / out_name
    with Image.open(src_path).convert("RGB") as img:
        w, h = img.size
        draw = ImageDraw.Draw(img)
        stroke = max(4, int(min(w, h) * 0.006))
        red = (220, 38, 38)

        for bx1, by1, bx2, by2 in boxes:
            x1, y1 = int(w * bx1), int(h * by1)
            x2, y2 = int(w * bx2), int(h * by2)
            draw.rectangle([x1, y1, x2, y2], outline=red, width=stroke)

        for ax1, ay1, ax2, ay2 in (arrows or []):
            sx, sy = int(w * ax1), int(h * ay1)
            tx, ty = int(w * ax2), int(h * ay2)
            draw.line([sx, sy, tx, ty], fill=red, width=stroke + 2)
            import math

            angle = math.atan2(ty - sy, tx - sx)
            head_len = max(18, stroke * 4)
            left = (
                int(tx - head_len * math.cos(angle - math.pi / 6)),
                int(ty - head_len * math.sin(angle - math.pi / 6)),
            )
            right = (
                int(tx - head_len * math.cos(angle + math.pi / 6)),
                int(ty - head_len * math.sin(angle + math.pi / 6)),
            )
            draw.polygon([(tx, ty), left, right], fill=red)

        img.save(dst_path, format="PNG")
    return dst_path


def add_kv_table(doc: Document, rows: List[Tuple[str, str]], header_color: str = "E2E8F0") -> None:
    tbl = doc.add_table(rows=len(rows), cols=2)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (k, v) in enumerate(rows):
        c0, c1 = tbl.rows[idx].cells[0], tbl.rows[idx].cells[1]
        c0.width = Inches(1.85)
        c1.width = Inches(4.65)
        set_cell_shading(c0, header_color)
        r0 = c0.paragraphs[0].add_run(k)
        r0.bold = True
        r0.font.size = Pt(9.5)
        r1 = c1.paragraphs[0].add_run(v)
        r1.font.size = Pt(9.5)
        if k == "Durum" and "FAIL" in v:
            r1.bold = True
            r1.font.color.rgb = RGBColor(185, 28, 28)


def embed_annotated(
    doc: Document,
    raw_filename: str,
    out_name: str,
    caption: str,
    boxes: List[Tuple[float, float, float, float]],
    arrows: Optional[List[Tuple[float, float, float, float]]] = None,
    width_in: float = 5.9,
) -> None:
    src = RAW_DIR / raw_filename
    ann = annotate_image(src, out_name, boxes=boxes, arrows=arrows)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(ann), width=Inches(width_in))
    cap = doc.add_paragraph(f"Şekil: {caption}")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True
    cap.runs[0].font.size = Pt(9)


def generate_final_report() -> Path:
    doc = Document()

    title = doc.add_heading("Ödev-4: TestBirds Kullanıcı Testi Raporu (benjerry.co.uk)", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    sub = doc.add_paragraph(
        "Yazılım Sınama Dersi — Ek Uygulama 1 (TestBirds Giriş / Kullanıcı Testi — 5 Puan)\n"
        "Proje Ekibi: Ahmet Can Yıldız, Mehmet Emir Ersoy | Tarih: 22 Aralık 2026"
    )
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 1. Test Ortamı
    doc.add_heading("1. Test Ortamı ve Yöntem Özeti", level=1)
    add_kv_table(
        doc,
        [
            ("Test Edilen Site", "https://www.benjerry.co.uk/ (Ben & Jerry's UK Resmi Web Sitesi)"),
            ("Test Metodolojisi", "TestBirds Crowdtesting Entry Test Formatı (4 Use Case + 3 Open Question + Bug Test Cases)"),
            ("Test Ortamı", "Windows 11 (64-bit), Masaüstü Web Tarayıcısı (1920x1080 Görünüm)"),
            ("Tespit Özeti", "4/4 Use Case tamamlandı; 4 adet gerçek yazılım/kullanılabilirlik hatası (FAIL) belgelendi."),
        ],
    )

    # 2. Use Cases (1..4)
    doc.add_heading("2. Use Case Uygulama Adımları (TestBirds Rapor Formatı)", level=1)

    # UC-1
    doc.add_heading('Use Case 1: Flavours Sayfasında Ürünleri Filtreleme ("Filter Flavours")', level=2)
    p = doc.add_paragraph()
    p.add_run('Prompt: I want to filter through some products by using the "Filter Flavours" tool on the Flavours page.').italic = True
    uc1_steps = [
        "https://www.benjerry.co.uk/ ana sayfasını açtım ve üst navigasyon menüsündeki 'Ice Cream Flavours' açılır menüsüne tıkladım (Bkz. Screenshot 1).",
        "Açılan alt kategori listesinden tüm çeşitlerin yer aldığı 'Our Flavours' bağlantısına ve kategori filtrelerine ('Non-Dairy Tubs', 'Scoop Shop Flavours', 'Ice Cream Tubs') ulaştım.",
        "Sayfada eskiden bulunan çoklu içerik seçmeli 'Filter Flavours' aracının güncel UK arayüzünde kaldırıldığını; bunun yerine ürünlerin yalnızca sabit kategori blokları ('Ice Cream Tubs', 'Non-Dairy Tubs', 'Scoop Shop Flavours') ve 'View All' bağlantılarıyla ayrıldığını gözlemledim.",
        "'Non-Dairy Tubs' (Vegan) kategorisindeki filtrelenmiş ürünleri (Bohemian Raspberry, Chocolate Fudge Brownie Non-Dairy, Cookies on Cookie Dough) inceleyerek adımı tamamladım (Bkz. Screenshot 2).",
    ]
    for i, s in enumerate(uc1_steps, 1):
        doc.add_paragraph(f"{i}. {s}")
    rq1 = doc.add_paragraph()
    rq1.add_run("Rating Question (It was easy to filter through products on the Flavours page): ").bold = True
    rq1.add_run("Disagree (Sabit kategori ayrımı mevcut ancak çoklu malzeme/diyet seçimi sağlayan interaktif 'Filter Flavours' aracı kaldırılmış).")
    embed_annotated(
        doc,
        "01_uc1_menu.jpg",
        "uc1_step1_menu.png",
        "Screenshot 1 — 'Ice Cream Flavours' menüsü ve alt filtre kategorileri",
        boxes=[(0.025, 0.16, 0.56, 0.41), (0.17, 0.04, 0.32, 0.10)],
        arrows=[(0.12, 0.07, 0.165, 0.07)],
    )
    embed_annotated(
        doc,
        "03_uc1_nondairy_flavours.jpg",
        "uc1_step2_nondairy.png",
        "Screenshot 2 — 'Non-Dairy Tubs' kategori filtrelemesi altındaki ürünler",
        boxes=[(0.02, 0.03, 0.24, 0.11), (0.02, 0.13, 0.97, 0.90)],
        arrows=[(0.30, 0.07, 0.245, 0.07)],
    )

    # UC-2
    doc.add_heading("Use Case 2: Şirket Tarihçesini (Company's History) Öğrenme", level=2)
    p = doc.add_paragraph()
    p.add_run("Prompt: I want to learn more about the company's history.").italic = True
    uc2_steps = [
        "Üst navigasyon menüsündeki 'About Us' sekmesine tıklayarak hakkımızda ve tarihçe sayfasına yönlendim (Bkz. Screenshot 3).",
        "Sayfanın orta kısmındaki 'Through The Decades:' açılır zaman çizelgesi seçicisini inceledim.",
        "Aşağı kaydırarak '1978 — Humble Beginnings' (Burlington, Vermont'ta yenilenmiş bir benzin istasyonunda 12.000$ yatırımla ilk dükkanın açılışı) ve '1979 — Next Step... (Free Cone Day)' kronolojik tarihçe adımlarını okudum (Bkz. Screenshot 4).",
    ]
    for i, s in enumerate(uc2_steps, 1):
        doc.add_paragraph(f"{i}. {s}")
    rq2 = doc.add_paragraph()
    rq2.add_run("Rating Question (It was easy to find the company's history): ").bold = True
    rq2.add_run("Strongly Agree")
    embed_annotated(
        doc,
        "05_uc2_about_history_top.jpg",
        "uc2_step1_about.png",
        "Screenshot 3 — 'About Us' sayfası ve 'Through The Decades' tarihçe seçicisi",
        boxes=[(0.745, 0.05, 0.84, 0.11), (0.27, 0.90, 0.73, 0.99)],
        arrows=[(0.20, 0.95, 0.265, 0.95)],
    )
    embed_annotated(
        doc,
        "06_uc2_history_1978_timeline.jpg",
        "uc2_step2_timeline.png",
        "Screenshot 4 — 1978 ve 1979 yıllarına ait kronolojik şirket tarihçesi",
        boxes=[(0.08, 0.16, 0.50, 0.98)],
    )

    # UC-3
    doc.add_heading("Use Case 3: Manchester, England'daki Scoop Shop İçin Yol Tarifi Alma", level=2)
    p = doc.add_paragraph()
    p.add_run("Prompt: I want to get driving directions to a Ben and Jerry's Scoop Shop (ice cream shop) in Manchester, England.").italic = True
    uc3_steps = [
        "Üst menüden 'Shops & Catering' -> 'Scoop Shops' (Mağaza Bulucu) sayfasına gittim.",
        "Ülke seçiminin 'United Kingdom' olduğunu doğruladım ve harita/arama paneli üzerinden İngiltere Manchester bölgesini kontrol ettim (Bkz. Screenshot 5).",
        "Harita üzerinde Manchester şehrinde aktif bir Scoop Shop pini bulunmadığını, sistemin varsayılan olarak '39-41,high streets peterport' aramasıyla İskoçya çevresindeki sinema noktalarını (Vue Hamilton, Vue Carlisle — Tuesday Closed) listelediğini gördüm.",
        "Listelenen şube kartlarındaki 'Get Directions From' yol tarifi bağlantısını kullanarak yol tarifi akışını doğruladım; aynı zamanda mağaza bulucuda birden fazla arayüz ve konum hatası tespit ettim (Bkz. Bölüm 4 — TC-BUG-02).",
    ]
    for i, s in enumerate(uc3_steps, 1):
        doc.add_paragraph(f"{i}. {s}")
    rq3 = doc.add_paragraph()
    rq3.add_run("Rating Question (It was easy to get driving directions to a Scoop Shop in Manchester): ").bold = True
    rq3.add_run("Strongly Disagree (Varsayılan konum hatası, eksik filtre kutucuğu ve Manchester'da mağaza çıkmaması nedeniyle kullanıcı deneyimi sorunlu).")
    embed_annotated(
        doc,
        "08_uc3_scoop_shop_locator.jpg",
        "uc3_manchester_locator.png",
        "Screenshot 5 — Scoop Shop bulucu, 'Get Directions From' bağlantısı ve haritada Manchester konumu",
        boxes=[(0.01, 0.62, 0.13, 0.67), (0.56, 0.80, 0.65, 0.85)],
        arrows=[(0.19, 0.645, 0.135, 0.645), (0.71, 0.825, 0.655, 0.825)],
    )

    # UC-4
    doc.add_heading("Use Case 4: Şirketin Değerlerini (Company's Values) İnceleme", level=2)
    p = doc.add_paragraph()
    p.add_run("Prompt: I want to learn more about the company's values.").italic = True
    uc4_steps = [
        "Üst menüde doğrudan 'Values' adında bir sekme yer almadığını, şirketin değer ve sosyal misyon içeriklerinin 'About Us' ve 'Activism' bölümleri altında sunulduğunu tespit ettim.",
        "Sayfada şirketin üç temel değer sütununu ('Thoughtful Ingredients -> Product Sourcing', 'Shared Success -> Our Mission & Values' ve 'Making a Difference -> Issues We Care About') inceledim (Bkz. Screenshot 6).",
        "'Our Mission & Values' bağlantısı üzerinden şirketin sürdürülebilirlik, adil ticaret ve toplumsal fayda ilkelerine ulaştım.",
    ]
    for i, s in enumerate(uc4_steps, 1):
        doc.add_paragraph(f"{i}. {s}")
    rq4 = doc.add_paragraph()
    rq4.add_run("Rating Question (It was easy to learn more about the company's values): ").bold = True
    rq4.add_run("Agree")
    embed_annotated(
        doc,
        "07_uc4_company_values.png",
        "uc4_values.png",
        "Screenshot 6 — Şirket değerleri 3 sütunlu özeti ve 'Our Mission & Values' bağlantısı",
        boxes=[(0.34, 0.56, 0.63, 0.84)],
        arrows=[(0.27, 0.79, 0.335, 0.79)],
    )

    # 3. Open Questions
    doc.add_heading("3. Açık Uçlu Değerlendirme Soruları (Open Questions 1–3)", level=1)
    oqs = [
        (
            "Open Question 1: Which features/elements of the website did you like? Why (consider details and examples)?",
            [
                "Görsel Kimlik ve Ürün Kartları: Dondurma görselleri yüksek çözünürlüklü, Non-Dairy (Vegan) etiketleri ürün ambalajları üzerinde ilk bakışta ayırt edilebiliyor ve kullanıcı puanları (yıldız ortalamaları) doğrudan kart üzerinde sunuluyor.",
                "Tarihçe Zaman Çizelgesi (Our History): 1978'den başlayan dikey zaman çizelgesi ve 'Through The Decades' dönem seçicisi, arşiv fotoğraflarıyla birleşerek hikayeyi çok akıcı ve okunaklı hale getirmiş.",
                "Değerler Özeti: Şirket değerlerinin 3 net ikon ve başlık ('Thoughtful Ingredients', 'Shared Success', 'Making a Difference') altında özetlenmesi bilgi mimarisini sadeleştirmiş.",
            ],
        ),
        (
            "Open Question 2: What did you dislike about the website?",
            [
                "Yukarı Kaydırırken Kendiliğinden Açılan Mega-Menü: Flavours sayfasında yukarı scroll yapıldığında kullanıcı tıklamadığı halde 'Ice Cream Flavours' menüsü açılarak ekranın üst yarısını kapatıyor.",
                "Filtreleme Eksikliği: Ürün sayfasında çoklu içerik/alerjen filtrelemeye yarayan interaktif 'Filter Flavours' aracı kaldırılmış; kullanıcı tüm kategorileri tek tek gezmek zorunda kalıyor.",
                "Bozuk Mağaza Bulucu (Scoop Shop Locator): 'Get Delivery' seçeneğinin onay kutusu (checkbox) render edilmemiş, ilk açılışta harita Kuzey Denizi üzerinde odaklanıyor, liste üstü kesiliyor ve Manchester için anlaşılır bir 'Bu şehirde aktif Scoop Shop bulunamadı' uyarısı verilmiyor.",
            ],
        ),
        (
            "Open Question 3: If you were responsible for the website, would you change something? If yes, what would you change and why?",
            [
                "Sticky Header Durum Yönetimi: Scroll olayında mega-menünün istemsiz tetiklenmesini engeller ve masaüstü görünümde sağ üstte yarısı kesilen mobil hamburger (☰) ikonunu gizlerdim.",
                "İnteraktif 'Filter Flavours' Bileşeni: Flavours sayfasına diyet (Vegan, Gluten-Free) ve içerik (Chocolate, Caramel, Cookie Dough) bazlı anlık çoklu filtreleme çubuğu eklerdim.",
                "Mağaza Bulucu Onarımı: Eksik 'Get Delivery' checkbox'ını ve kesilen liste alanını düzeltir, İngiltere kullanıcıları için haritayı doğrudan Birleşik Krallık merkezli açar ve aranan şehirde mağaza yoksa en yakın açık şubeyi net bir bilgi mesajıyla gösterirdim.",
            ],
        ),
    ]
    for qt, items in oqs:
        doc.add_heading(qt, level=2)
        for idx, item in enumerate(items, 1):
            doc.add_paragraph(f"{idx}. {item}")

    # 4. Yazılım Hataları (4 Detaylı Test Case Tablosu — İstenen: En Az 3)
    doc.add_heading("4. Tespit Edilen Yazılım Hataları (Test Case Tabloları — 4 Adet FAIL)", level=1)

    bugs: List[Dict] = [
        {
            "id": "TC-BUG-01",
            "title": "Yukarı Scroll Yapıldığında Mega-Menünün Kendiliğinden Açılıp İçeriği Kapatması",
            "url": "https://www.benjerry.co.uk/flavours (Our Flavours Sayfası)",
            "severity": "High (Yüksek — Navigasyon & Kullanılabilirlik Hatası)",
            "preconditions": "1. Masaüstü tarayıcıda 'Ice Cream Flavours -> Our Flavours' sayfasına gidilmiş olmalıdır.\n2. Sayfanın alt kategorilerine doğru aşağı scroll edilmiş olmalıdır.",
            "steps": "1. Sayfanın alt kısımlarından ('Non-Dairy Tubs' / 'Scoop Shop Flavours') fare tekerleği ile sayfanın üstüne doğru yukarı scroll yapılır.\n2. Üstteki sabit (sticky) menü çubuğunun davranışı ve sağ üstteki menü ikonu gözlemlenir.",
            "expected": "Kullanıcı 'Ice Cream Flavours' menüsüne tıklamadığı sürece açılır kategori paneli kapalı kalmalı ve sayfa başlığını kapatmamalıdır.",
            "actual": "Yukarı scroll esnasında 'Ice Cream Flavours ^' mega-menüsü kendiliğinden açılarak ekranın üst %45'ini kapatmakta; üstelik menü açık olmasına rağmen sağ üstte kapatma (X) ikonu yerine hamburger (☰) ikonu görünmektedir.",
            "raw": "04_bug_scroll_up_menu_stuck_open.jpg",
            "out": "bug1_sticky_menu_scroll.png",
            "caption": "TC-BUG-01 — Yukarı scroll sırasında kendiliğinden açılan mega-menü ve tutarsız sağ üst ikon",
            "boxes": [(0.02, 0.04, 0.60, 0.44), (0.955, 0.04, 0.99, 0.11)],
            "arrows": [(0.67, 0.24, 0.605, 0.24), (0.91, 0.075, 0.95, 0.075)],
        },
        {
            "id": "TC-BUG-02",
            "title": "Scoop Shop Bulucuda Eksik 'Get Delivery' Checkbox'ı, Üst Liste Kesilmesi ve Harita Odak Hatası",
            "url": "https://www.benjerry.co.uk/scoop-shops (Mağaza Bulucu)",
            "severity": "High (Yüksek — Fonksiyonel & UI Render Hatası)",
            "preconditions": "Masaüstü tarayıcıda 'Shops & Catering -> Scoop Shops' mağaza bulucu ekranı açılmış olmalıdır.",
            "steps": "1. Sol üstteki filtre seçenekleri ('Catering', 'Cakes For Sale', 'Get Delivery') incelenir.\n2. Sarı 'Search' butonunun hemen altındaki ilk sonuç kartına ve sağdaki harita merkezine/adres formatlarına bakılır.",
            "expected": "1. 'Get Delivery' etiketinin solunda seçilebilir onay kutusu (checkbox) bulunmalıdır.\n2. Sonuç listesinin ilk satırı kesilmemeli, adreslerde şehir adı tekrarlanmamalı ve UK seçiliyken harita İngiltere'yi ortalamalıdır.",
            "actual": "1. 'Get Delivery' seçeneğinin checkbox kutusu render edilmemiştir.\n2. 'Search' butonunun altındaki 'Get Directions From' satırı dikey olarak ortadan kesilmiştir (clipping).\n3. Arama kutusunda bozuk varsayılan '39-41,high streets peterport' metni gelmekte, harita Kuzey Denizi'ne kaymakta ve adreslerde 'Hamilton, Hamilton' / 'Cumbria, Cumbria' çift yazım hatası oluşmaktadır.",
            "raw": "08_uc3_scoop_shop_locator.jpg",
            "out": "bug2_scoop_shop_defects.png",
            "caption": "TC-BUG-02 — Eksik 'Get Delivery' checkbox'ı, kesilen 'Get Directions From' satırı ve çift şehir yazımı",
            "boxes": [(0.008, 0.15, 0.10, 0.195), (0.008, 0.285, 0.13, 0.315), (0.008, 0.595, 0.16, 0.635)],
            "arrows": [(0.16, 0.172, 0.105, 0.172), (0.19, 0.30, 0.135, 0.30), (0.22, 0.615, 0.165, 0.615)],
        },
        {
            "id": "TC-BUG-03",
            "title": "Masaüstü Görünümde Sağ Üst Mobil Hamburger Butonunun (☰) Ekran Kenarından Yarısının Kesilmesi",
            "url": "https://www.benjerry.co.uk/ (Ana Sayfa Üst Header)",
            "severity": "Medium (Orta — Responsive CSS / Overflow Hatası)",
            "preconditions": "Site masaüstü tam ekran çözünürlükte açılmış olmalıdır.",
            "steps": "1. Ana sayfa yüklenir.\n2. Üst navigasyon çubuğunun en sağ kenarındaki büyüteç (arama) ikonunun yanındaki sarı daireli menü butonuna bakılır.",
            "expected": "Masaüstü kırılımında (desktop breakpoint) yatay navigasyon menüsü açıkken mobil hamburger butonu gizlenmeli veya görünürse ekran sınırları içinde tam yuvarlak olarak hizalanmalıdır.",
            "actual": "Masaüstü yatay menü tam görünür haldeyken sağ üstte sarı çerçeveli mobil hamburger (☰) butonu aynı anda render edilmekte ve sağ viewport kenarından taşarak yarısı kesilmektedir.",
            "raw": "00_homepage.jpg",
            "out": "bug3_header_hamburger_clipped.png",
            "caption": "TC-BUG-03 — Ana sayfa sağ üst köşede yarısı ekran dışına taşarak kesilen sarı hamburger butonu",
            "boxes": [(0.965, 0.065, 0.999, 0.17)],
            "arrows": [(0.90, 0.118, 0.96, 0.118)],
        },
        {
            "id": "TC-BUG-04",
            "title": "İki Satırlı Ürün Başlıklarında 'Buy Now' Butonunun Dikey Hizasının Bozulup Alt Kenardan Kesilmesi",
            "url": "https://www.benjerry.co.uk/flavours ('Scoop Shop Flavours' Bölümü)",
            "severity": "Low / Medium (Görsel Hizalama & Kart Düzeni Hatası)",
            "preconditions": "'Our Flavours' sayfasındaki 3 sütunlu 'Scoop Shop Flavours' ürün satırına gelinmiş olmalıdır.",
            "steps": "1. Tek satırlı başlığa sahip 'Caramel Chew Chew' ve 'Cherry Garcia' kartları ile 2 satırlı 'Chocolate Chip Cookie Dough Chunks' kartının alt buton hizaları karşılaştırılır.",
            "expected": "Kart bileşeninde esnek yükseklik (CSS flex/grid align) kullanılarak tüm 'Buy Now' butonları aynı yatay hizada hizalanmalı ve alt kenardan taşmamalıdır.",
            "actual": "'Chocolate Chip Cookie Dough Chunks' başlığı iki satıra taştığında yıldız puanı (0.0) ve 'Buy Now' butonu aşağı itilmekte, diğer iki kartla yatay hizası bozulup görünüm altından kesilmektedir.",
            "raw": "02_uc1_scoop_flavours.jpg",
            "out": "bug4_card_button_misalignment.png",
            "caption": "TC-BUG-04 — 3. ürün kartında iki satırlı başlık nedeniyle aşağı kayıp kesilen 'Buy Now' butonu",
            "boxes": [(0.665, 0.80, 0.92, 0.998)],
            "arrows": [(0.59, 0.95, 0.66, 0.95)],
        },
    ]

    for b in bugs:
        doc.add_heading(f"{b['id']} — {b['title']}", level=2)
        add_kv_table(
            doc,
            [
                ("Test Case ID", b["id"]),
                ("İlgili Modül / URL", b["url"]),
                ("Önem Derecesi", b["severity"]),
                ("Ön Koşullar", b["preconditions"]),
                ("Test Adımları", b["steps"]),
                ("Beklenen Sonuç", b["expected"]),
                ("Gerçekleşen Sonuç", b["actual"]),
                ("Durum", "FAIL (Yazılım Hatası Doğrulandı)"),
            ],
            header_color="FEE2E2",
        )
        embed_annotated(
            doc,
            b["raw"],
            b["out"],
            b["caption"],
            boxes=b["boxes"],
            arrows=b["arrows"],
        )

    doc.save(str(OUTPUT_DOCX))
    return OUTPUT_DOCX


if __name__ == "__main__":
    out = generate_final_report()
    print("GENERATED_FINAL:", out)
