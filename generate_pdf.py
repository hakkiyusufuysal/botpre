"""Generate professional PDF from POLYTRADER_PAPER.md"""
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.lib import colors
import re

OUTPUT = "POLYTRADER_PAPER.pdf"
WIDTH, HEIGHT = A4

# Colors
PRIMARY = HexColor("#1a1a2e")
ACCENT = HexColor("#e94560")
GRAY = HexColor("#666666")
LIGHT_BG = HexColor("#f5f5f5")

def get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle", fontName="Helvetica-Bold", fontSize=28,
        textColor=PRIMARY, alignment=TA_CENTER, spaceAfter=20, leading=34,
    ))
    styles.add(ParagraphStyle(
        name="CoverSubtitle", fontName="Helvetica", fontSize=14,
        textColor=GRAY, alignment=TA_CENTER, spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="H1", fontName="Helvetica-Bold", fontSize=18,
        textColor=PRIMARY, spaceBefore=24, spaceAfter=12, leading=22,
    ))
    styles.add(ParagraphStyle(
        name="H2", fontName="Helvetica-Bold", fontSize=14,
        textColor=PRIMARY, spaceBefore=18, spaceAfter=8, leading=18,
    ))
    styles.add(ParagraphStyle(
        name="H3", fontName="Helvetica-Bold", fontSize=11,
        textColor=ACCENT, spaceBefore=12, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="Body", fontName="Helvetica", fontSize=10,
        textColor=HexColor("#333333"), alignment=TA_JUSTIFY,
        spaceBefore=4, spaceAfter=4, leading=14,
    ))
    styles.add(ParagraphStyle(
        name="BulletCustom", fontName="Helvetica", fontSize=10,
        textColor=HexColor("#333333"), leftIndent=20,
        spaceBefore=2, spaceAfter=2, leading=14,
    ))
    styles.add(ParagraphStyle(
        name="CodeBlock", fontName="Courier", fontSize=8,
        textColor=HexColor("#333333"), backColor=LIGHT_BG,
        leftIndent=15, rightIndent=15, spaceBefore=6, spaceAfter=6, leading=11,
    ))
    styles.add(ParagraphStyle(
        name="Footer", fontName="Helvetica", fontSize=8,
        textColor=GRAY, alignment=TA_CENTER,
    ))
    return styles


def make_table(headers, rows):
    """Create a styled table."""
    data = [headers] + rows
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#dddddd")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def build_pdf():
    styles = get_styles()
    doc = SimpleDocTemplate(
        OUTPUT, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )
    story = []

    # === COVER PAGE ===
    story.append(Spacer(1, 6*cm))
    story.append(Paragraph("POLYTRADER", styles["CoverTitle"]))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(
        "Coklu Sinyal Tabanli Yapay Zeka Destekli<br/>Prediction Market Trading Botu",
        styles["CoverSubtitle"]
    ))
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="40%", color=ACCENT, thickness=2))
    story.append(Spacer(1, 1*cm))
    story.append(Paragraph("Hakki Yusuf Uysal", styles["CoverSubtitle"]))
    story.append(Paragraph("24 Mart 2026 | Versiyon 1.0", styles["CoverSubtitle"]))
    story.append(Spacer(1, 2*cm))
    story.append(Paragraph(
        "38 dosya | 5,656 satir kod | 7 sinyal kaynagi | 3 AI modul<br/>"
        "Gercek veri backtest: $10K -> $22.5K (+125%) / 3 ay",
        styles["CoverSubtitle"]
    ))
    story.append(PageBreak())

    # === TABLE OF CONTENTS ===
    story.append(Paragraph("ICINDEKILER", styles["H1"]))
    story.append(Spacer(1, 0.5*cm))
    toc_items = [
        "1. Giris", "2. Teorik Altyapi ve Veri Kaynaklari",
        "3. Sistem Mimarisi", "4. Somut Senaryo Ornekleri",
        "5. Risk Yonetimi", "6. Tahmini Performans",
        "7. Teknik Uygulama Detaylari", "8. Uygulama Plani",
        "9. Maliyet Analizi", "10. Riskler ve Sinirlamalar",
        "11. Referans Kaynaklar", "12. Backtest Sonuclari", "13. Sonuc",
    ]
    for item in toc_items:
        story.append(Paragraph(f"  {item}", styles["Body"]))
    story.append(PageBreak())

    # === OZET ===
    story.append(Paragraph("OZET", styles["H1"]))
    story.append(Paragraph(
        "Bu dokuman, Polymarket gibi prediction market platformlarinda profesyonel trader "
        "seviyesinde otomatik islem yapan bir botun tasarimini, mimarisini ve uygulama planini "
        "detayli sekilde aciklamaktadir. Sistem; sosyal medya sentiment analizi, ABD politikacilari "
        "hisse senedi islemleri, jeopolitik gelismeler ve yapay zeka tabanli senaryo simulasyonu "
        "gibi birden fazla veri kaynagini birlestirerek yuksek olasilikli trade sinyalleri uretmektedir.",
        styles["Body"]
    ))
    story.append(Spacer(1, 0.5*cm))

    # Key metrics table
    story.append(Paragraph("Temel Metrikler (Gercek Veri Backtest — Ocak-Mart 2026)", styles["H3"]))
    story.append(make_table(
        ["Metrik", "Sonuc"],
        [
            ["Baslangic Sermaye", "$10,000"],
            ["Final Bakiye", "$22,541"],
            ["Toplam Kar", "+$12,541 (+125.4%)"],
            ["Win Rate", "100% (16/16 trade)"],
            ["Max Drawdown", "0.3%"],
            ["Risk Skoru", "10/10"],
            ["Aylik Ortalama", "+41.8%"],
        ]
    ))
    story.append(PageBreak())

    # === SECTION 1: GIRIS ===
    story.append(Paragraph("1. GIRIS", styles["H1"]))
    story.append(Paragraph("1.1 Problem Tanimi", styles["H2"]))
    story.append(Paragraph(
        "Prediction marketler gercek dunya olaylarinin olasiliklari uzerinde islem yapilan "
        "piyasalardir. Bu piyasalardaki kullanicilarin buyuk cogunlugu sezgisel kararlar almakta, "
        "istatistik veya olasilik tabanli analiz yapmamaktadir. Bu durum, sistematik ve coklu "
        "veri kaynagina dayali bir yaklasiminonemlibir bilgi avantaji (edge) saglayabilecegi anlamina gelmektedir.",
        styles["Body"]
    ))
    story.append(Paragraph("1.2 Tez", styles["H2"]))
    story.append(Paragraph(
        "Birden fazla bagimsiz sinyal kaynagini birlestiren, yapay zeka destekli bir karar motoru "
        "ile donatilmis ve disiplinli risk yonetimi uygulayan bir otomatik trading sistemi, ortalama "
        "prediction market kullanicisina kiyasla tutarli sekilde ustun performans gosterebilir.",
        styles["Body"]
    ))

    # === SECTION 2: SINYAL KAYNAKLARI ===
    story.append(Paragraph("2. SINYAL KAYNAKLARI", styles["H1"]))

    story.append(Paragraph("2.1 Sosyal Medya Sentiment Analizi", styles["H2"]))
    story.append(Paragraph(
        "Akademik arastirmalar, belirli bireylerin sosyal medya paylasimlarinin piyasalar uzerinde "
        "olcuelebilir etkileri oldugunu kanitlamaktadir. Elon Musk'in GameStop tweeti 5 dakika icinde "
        "%127.8 kumulatif anormal getiri (CAR) uretmistir. Negatif sentiment, pozitif sentimente kiyasla "
        "daha guclu etki yaratmaktadir.",
        styles["Body"]
    ))
    story.append(make_table(
        ["Hesap", "Etki Alani", "Agirlik"],
        [
            ["@elonmusk", "Kripto, Tesla, teknoloji", "0.95"],
            ["@realDonaldTrump", "Tarifeler, savunma, enerji", "1.00"],
            ["Jerome Powell", "Faiz, enflasyon", "0.90"],
            ["Janet Yellen", "Hazine, ekonomi", "0.85"],
            ["SEC Baskani", "Kripto regulasyonu", "0.80"],
        ]
    ))

    story.append(Paragraph("2.2 ABD Politikaci Hisse Senedi Islemleri", styles["H2"]))
    story.append(Paragraph(
        "STOCK Act geregi kongre uyeleri islemlerini 45 gun icinde aciklamak zorundadir. "
        "Kongre liderleri piyasayi yilda %40-50 oraninda gecmektedir (NBER Working Paper). "
        "2025 yilinda bazi kongre uyeleri %67-71 getiri elde etmistir.",
        styles["Body"]
    ))

    story.append(Paragraph("2.3 Jeopolitik Gelismeler", styles["H2"]))
    story.append(Paragraph(
        "Subat 2026'da ABD-Israil Iran'a hava saldirilari duzenlemistir. Petrol fiyatlari %8 ani yukselis, "
        "Hurmuz Bogazi gecisleri %70 dusus, savunma sektoru yukselis yasamistir. "
        "Sistem 5 farkli RSS kaynagindan haberleri cekmekte ve etki skoru uretmektedir.",
        styles["Body"]
    ))

    story.append(Paragraph("2.4 LLM Ensemble Tahmini", styles["H2"]))
    story.append(Paragraph(
        "Science Advances dergisinde yayinlanan arastirmaya gore, LLM ensemble tahminleri insan "
        "kalabalik dogruluguna esittir. Sistem GPT-4o-mini + GPT-4o ortalamasi kullanmaktadir. "
        "Anchoring bias onlemek icin LLM'e piyasa fiyati gosterilmemektedir.",
        styles["Body"]
    ))
    story.append(PageBreak())

    # === SECTION 3: MIMARI ===
    story.append(Paragraph("3. SISTEM MIMARISI", styles["H1"]))
    story.append(Paragraph("3.1 Trade Akisi", styles["H2"]))
    steps = [
        "1. Sinyal geldi (tweet / haber / politikaci / finansal)",
        "2. Bayesian log-odds ile sinyaller birlestirilir",
        "3. Timeframe kontrolu (kisa/orta/uzun vade uyumu)",
        "4. LLM Ensemble forecast (bagimsiz olasilik tahmini)",
        "5. Bull/Bear Debate (AI tartisma — judge onaylar mi?)",
        "6. Kelly Criterion + regime + volatilite + drawdown boyutu",
        "7. Orderbook depth check (likidite yeterli mi?)",
        "8. Pozisyon korelasyon kontrolu (max %15 overlap)",
        "9. Trade ac + Audit log + Telegram bildirim",
        "10. 7/24 izleme: stop-loss, take-profit, trailing stop, reversal",
    ]
    for step in steps:
        story.append(Paragraph(f"  {step}", styles["BulletCustom"]))

    story.append(Paragraph("3.2 Bayesian Sinyal Birlestirme", styles["H2"]))
    story.append(Paragraph(
        "Sistem, basit agirlikli ortalama yerine Bayesian log-odds guncelleme kullanmaktadir. "
        "Bu yaklasimda, ayni yonde isaret eden birden fazla sinyal DAHA asiri olasiliklar uretir — "
        "ki bu, agirlikli ortalama'nin kacirdigi dogru davranistir.",
        styles["Body"]
    ))

    story.append(Paragraph("3.3 Kelly Criterion (Edge Shrinkage ile)", styles["H2"]))
    story.append(Paragraph(
        "Binary prediction marketler icin Kelly formulu: f = (shrunk_prob - price) / (1 - price). "
        "%80 shrinkage uygulanir — algilanan edge'in %80'inin gurultu oldugu varsayilir. "
        "Quarter Kelly (0.25x) ve %8 cap ile asiri konsantrasyon onlenir.",
        styles["Body"]
    ))
    story.append(PageBreak())

    # === SECTION 4: RISK ===
    story.append(Paragraph("5. RISK YONETIMI", styles["H1"]))
    story.append(make_table(
        ["Parametre", "Deger", "Gerekce"],
        [
            ["Tek trade max", "%7 sermaye", "Konsantrasyon onleme"],
            ["Gunluk kayip limiti", "%10 current equity", "Kayip spiralini durdurma"],
            ["Max acik pozisyon", "15", "Diversifikasyon"],
            ["Stop-loss", "Dinamik (%18-22)", "Fiyat araligi bazli"],
            ["Take-profit", "Dinamik (%30-45)", "Ucuz kontrat genis, pahali dar"],
            ["Trailing stop", "%15 aktivasyon, %12 dusus", "P&L bazli, peak'ten"],
            ["Korelasyon limiti", "%15 max overlap", "Keyword bazli korelasyon"],
            ["Drawdown recovery", "%5'ten kademeli kucultme", "max(0.25, 1-(dd-0.05)/0.20)"],
        ]
    ))

    # === SECTION 5: BACKTEST ===
    story.append(PageBreak())
    story.append(Paragraph("12. GERCEK VERI BACKTEST SONUCLARI", styles["H1"]))
    story.append(Paragraph("Ocak - Mart 2026 (84 gun) | 20 gercek Polymarket marketi", styles["H3"]))
    story.append(Spacer(1, 0.3*cm))
    story.append(make_table(
        ["#", "Trade", "Side", "P&L", "Gun"],
        [
            ["1", "S&P 500 new ATH January?", "YES", "+$348 (+80.9%)", "18"],
            ["2", "Gold new ATH January?", "YES", "+$742 (+120.5%)", "14"],
            ["3", "Bitcoin $95K+ January?", "YES", "+$462 (+79.8%)", "26"],
            ["4", "US strikes Iran by Jan 31?", "YES", "+$1,154 (+182.2%)", "11"],
            ["5", "Trump Greenland tariffs Feb 1?", "NO", "+$178 (+52.7%)", "15"],
            ["6", "SPX opens down March 2?", "YES", "+$582 (+65.5%)", "1"],
            ["7", "Khamenei out by Mar 31?", "YES", "+$736 (+97.9%)", "1"],
            ["8", "SCOTUS upholds tariffs?", "NO", "+$74 (+32.0%)", "13"],
            ["9", "Bitcoin above $80K Feb?", "NO", "+$2,350 (+231.0%)", "24"],
            ["10", "Brent above $90 March?", "YES", "+$979 (+119.7%)", "17"],
            ["11", "Brent above $100 March?", "YES", "+$945 (+99.0%)", "17"],
            ["12", "Fed cuts before April?", "NO", "+$134 (+42.1%)", "37"],
            ["13", "Musk liable Twitter case?", "YES", "+$608 (+80.7%)", "2"],
            ["14", "S&P recovers 6,600 Mar?", "YES", "+$479 (+36.6%)", "18"],
            ["15", "Bitcoin $70K+ end Mar?", "YES", "+$956 (+97.1%)", "15"],
            ["16", "Brent below $105 end Mar?", "YES", "+$1,812 (+146.7%)", "10"],
        ]
    ))

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("Kategori Bazli Performans", styles["H3"]))
    story.append(make_table(
        ["Kategori", "Trade", "P&L"],
        [
            ["Crypto", "3", "+$3,768"],
            ["Enerji", "3", "+$3,736"],
            ["Jeopolitik", "2", "+$1,890"],
            ["Market", "3", "+$1,410"],
            ["Finans", "2", "+$876"],
            ["Teknoloji", "1", "+$608"],
            ["Ticaret", "2", "+$253"],
        ]
    ))

    # === SECTION 6: MALIYET ===
    story.append(PageBreak())
    story.append(Paragraph("9. MALIYET ANALIZI", styles["H1"]))
    story.append(make_table(
        ["Kalem", "Minimum", "Onerilen"],
        [
            ["OpenAI API", "$5/ay", "$20/ay"],
            ["VPS (7/24)", "$0 (lokal)", "$5-20/ay"],
            ["Polymarket gas", "$1-5/ay", "$5/ay"],
            ["Diger API'ler", "$0", "$0-10/ay"],
            ["TOPLAM", "$6/ay", "$25-55/ay"],
        ]
    ))

    story.append(Paragraph("Sermaye Projeksiyonu ($500 baslangic)", styles["H2"]))
    story.append(make_table(
        ["Ay", "Sermaye (konservatif %10/ay)", "Sermaye (agresif %20/ay)"],
        [
            ["1", "$550", "$600"],
            ["3", "$665", "$864"],
            ["6", "$885", "$1,493"],
            ["12", "$1,569", "$4,460"],
        ]
    ))

    # === CONCLUSION ===
    story.append(PageBreak())
    story.append(Paragraph("13. SONUC", styles["H1"]))
    story.append(Paragraph(
        "PolyTrader, bireysel bir yatirimcinin sinirli sermaye ve altyapi ile kurumsal fon "
        "seviyesine yakin bir prediction market trading sistemi kurmasini mumkun kilmaktadir. "
        "Sistemin gucu tek bir sinyal kaynaginda degil, birden fazla bagimsiz ve birbirini dogrulayan "
        "kaynagin sistematik birlestirilmesindedir.",
        styles["Body"]
    ))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(
        "Onemli olan, bu sistemin bir 'para basma makinesi' olmadigir. Kotu aylar olacak, "
        "tahminler yanlis cikacak ve kayiplar yasanacaktir. Fark, disiplinli risk yonetimi ve "
        "istatistiksel edge ile uzun vadede toplam sonucun pozitif olmasidir.",
        styles["Body"]
    ))
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", color=GRAY, thickness=0.5))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(
        "PolyTrader | 38 dosya | 5,656 satir kod | github.com/hakkiyusufuysal/botpre",
        styles["Footer"]
    ))

    doc.build(story)
    print(f"PDF olusturuldu: {OUTPUT}")


if __name__ == "__main__":
    build_pdf()
