"""Generate TODO.md as PDF"""
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, HRFlowable

PRIMARY = HexColor("#1a1a2e")
ACCENT = HexColor("#e94560")
GREEN = HexColor("#27ae60")
GRAY = HexColor("#666666")

def build():
    doc = SimpleDocTemplate("TODO.pdf", pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(name="Title2", fontName="Helvetica-Bold", fontSize=22, textColor=PRIMARY, alignment=TA_CENTER, spaceAfter=10))
    styles.add(ParagraphStyle(name="Sub", fontName="Helvetica", fontSize=11, textColor=GRAY, alignment=TA_CENTER, spaceAfter=8))
    styles.add(ParagraphStyle(name="H1x", fontName="Helvetica-Bold", fontSize=16, textColor=PRIMARY, spaceBefore=20, spaceAfter=10))
    styles.add(ParagraphStyle(name="H2x", fontName="Helvetica-Bold", fontSize=12, textColor=ACCENT, spaceBefore=14, spaceAfter=6))
    styles.add(ParagraphStyle(name="Done", fontName="Helvetica", fontSize=9, textColor=GREEN, leftIndent=15, spaceBefore=2, spaceAfter=2, leading=13))
    styles.add(ParagraphStyle(name="Todo", fontName="Helvetica", fontSize=9, textColor=GRAY, leftIndent=15, spaceBefore=2, spaceAfter=2, leading=13))
    styles.add(ParagraphStyle(name="Bodyx", fontName="Helvetica", fontSize=10, textColor=HexColor("#333"), spaceBefore=4, spaceAfter=4, leading=14))

    story = []

    # Cover
    story.append(Spacer(1, 4*cm))
    story.append(Paragraph("POLYTRADER", styles["Title2"]))
    story.append(Paragraph("Yapilanlar ve Yapilacaklar Listesi", styles["Sub"]))
    story.append(Spacer(1, 0.5*cm))
    story.append(HRFlowable(width="40%", color=ACCENT, thickness=2))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("24 Mart 2026 | 51 tamamlandi, 3 opsiyonel kaldi", styles["Sub"]))
    story.append(PageBreak())

    # TAMAMLANAN
    story.append(Paragraph("TAMAMLANAN (51 Madde)", styles["H1x"]))

    story.append(Paragraph("Faz 1: Temel Altyapi", styles["H2x"]))
    for item in [
        "Proje yapisi olusturuldu (38 dosya, 5,656 satir kod)",
        "TradingAgents (40K star) ve Polymarket Agents incelendi",
        "Konfigurasyon sistemi + .env tabanli API key yonetimi",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(Paragraph("Faz 2: Veri Kaynaklari", styles["H2x"]))
    for item in [
        "Tweet Scraping — Nitter RSS + Apify + RSS-Bridge fallback",
        "Tweet Sentiment Analizi — GPT-4o-mini + keyword fallback + validation",
        "Capitol Trades — Politikaci islemleri + komite-sektor eslesmesi",
        "Jeopolitik Haber Monitoru — 5 RSS kaynagi + etki skoru",
        "Polymarket Client — Gamma API + CLOB API + cache + retry",
        "Cross-Platform Sentiment — Reddit, HN, r/Polymarket",
        "Finansal Veri — 8 sektor ETF, Fear&Greed, insider trading",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(Paragraph("Faz 3: Sinyal ve Karar Motoru", styles["H2x"]))
    for item in [
        "Bayesian Log-Odds sinyal birlestirme (weighted average degil)",
        "LONG/SHORT + EXIT sinyalleri",
        "LLM Ensemble — GPT-4o-mini + GPT-4o (anchoring onlemli)",
        "Bull/Bear Debate — 3 turlu AI tartisma + judge",
        "Multi-Timeframe analiz — kisa/orta/uzun vade uyumu",
        "Kelly Criterion — %80 edge shrinkage, %8 cap",
        "Performance Attribution — sinyal kaynagi bazinda P&L takibi",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(Paragraph("Faz 4: Execution ve Paper Trading", styles["H2x"]))
    for item in [
        "Paper Trading Motoru — $10K demo, SQLite persistent",
        "Dinamik Stop-Loss/Take-Profit (entry price bazli)",
        "Trailing Stop — P&L bazli, peak'ten dususte tetiklenir",
        "Market Resolution — fiyat 0.98/0.02'de otomatik settle",
        "Gunluk Kayip Devre Kesici — current equity %10",
        "Slippage modeli — orderbook walk + simule slippage",
        "Order book depth check — yetersiz likidite = reject",
        "Input validation — price, side, amount kontrolleri",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(PageBreak())
    story.append(Paragraph("Faz 5: Profesyonel Audit (2 tur)", styles["H2x"]))
    for item in [
        "Quant Trader Audit: 27 bug bulundu, 15 duzeltildi",
        "Ekonomist Audit: 25 bulgu, 14 duzeltildi",
        "Bayesian combiner (weighted avg yerine)",
        "Kelly edge shrinkage (%80 gurultu varsayimi)",
        "Capitol trades agirlik %30 -> %10, trade_date filtresi",
        "Pozisyon korelasyon yonetimi (keyword overlap %15 max)",
        "Arbitraj -> convergence trading olarak etiketlendi",
        "token_id bug fix, debate safe default, graduated drawdown",
        "Pyramiding kaldirildi (binary markette yanlis strateji)",
        "Time-to-expiry 48h check, backtest random walk",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(Paragraph("Faz 6: Operasyonel", styles["H2x"]))
    for item in [
        "Telegram Bildirim Sistemi — trade, halt, drawdown, 6 saatlik ozet",
        "Audit Log — JSON-lines, her kararin tam gerekcesi",
        "Bounded Dedup Sets — LRU + SQLite persistent",
        "Dinamik World State — hardcoded context kaldirildi",
        "Arbitraj Motoru — ic parity + cross-platform tespit",
        "Backtesting Engine — CSV import, pipeline simulasyonu",
        "VPS Deployment — Dockerfile, docker-compose, systemd, setup.sh",
        "Kurulum rehberi (KURULUM.txt + HIZLI_KURULUM.txt)",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    story.append(Paragraph("Faz 7: Simulasyon ve Backtest", styles["H2x"]))
    for item in [
        "Sentetik simulasyon — 89 trade, %55 WR, +7.1%",
        "Gercek veri backtest — 16 trade, %100 WR, +125.4%",
        "Robustness testi — 10/10 seed profitable",
    ]:
        story.append(Paragraph(f"[TAMAM] {item}", styles["Done"]))

    # KALAN
    story.append(PageBreak())
    story.append(Paragraph("KALAN (Opsiyonel)", styles["H1x"]))
    for item in [
        "MiroFish Entegrasyonu — $10K+ sermayeye ulasinca ekle (~$90-150/ay)",
        "Claude Skills — agiprolabs (62 skill), tradermonty (teknik analiz)",
        "Polymarket CLI skill — nobrainer-tech",
    ]:
        story.append(Paragraph(f"[BEKLIYOR] {item}", styles["Todo"]))

    # Metrics
    story.append(Spacer(1, 1*cm))
    story.append(Paragraph("HEDEF METRIKLER", styles["H1x"]))
    story.append(Paragraph("Win Rate: >%55 (hedef >%60)", styles["Bodyx"]))
    story.append(Paragraph("Sharpe Ratio: >1.5 (hedef >2.0)", styles["Bodyx"]))
    story.append(Paragraph("Max Drawdown: <%20 (hedef <%10)", styles["Bodyx"]))
    story.append(Paragraph("Aylik Getiri: >%8 (hedef >%15)", styles["Bodyx"]))

    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", color=GRAY, thickness=0.5))
    story.append(Paragraph("PolyTrader | github.com/hakkiyusufuysal/botpre", ParagraphStyle(
        name="Foot", fontName="Helvetica", fontSize=8, textColor=GRAY, alignment=TA_CENTER,
    )))

    doc.build(story)
    print("PDF olusturuldu: TODO.pdf")

if __name__ == "__main__":
    build()
