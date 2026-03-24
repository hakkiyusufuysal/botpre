# PolyTrader — Yapılanlar ve Yapılacaklar

Son güncelleme: 24 Mart 2026

---

## TAMAMLANAN (Yapıldı)

### Faz 1: Temel Altyapı
- [x] Proje yapısı oluşturuldu (19 dosya, 2790 satır kod)
- [x] TradingAgents (40K star) ve Polymarket Agents (2.6K star) repoları incelendi
- [x] Konfigürasyon sistemi (`config/settings.py`)
- [x] `.env` tabanlı API key yönetimi

### Faz 2: Veri Kaynakları
- [x] **Tweet Scraping** — Nitter RSS ile Musk/Trump/Powell gibi hesapları takip
- [x] **Tweet Sentiment Analizi** — GPT-4o-mini ile LLM analiz + keyword fallback
- [x] **Capitol Trades** — Politikacı hisse senedi işlemleri takibi
- [x] **Komite-Sektör Eşleşmesi** — Armed Services→savunma, Energy→enerji gibi
- [x] **Jeopolitik Haber Monitörü** — 5 RSS kaynağı (Reuters, AP, BBC, Al Jazeera)
- [x] **Jeopolitik Etki Skoru** — Keyword + bölge çarpanı ile scoring
- [x] **Polymarket Client** — Gamma API (market data) + CLOB API (order execution)

### Faz 3: Sinyal ve Karar Motoru
- [x] **Sinyal Birleştirici** — 4 kaynağı ağırlıklı skorla birleştirme
- [x] **LONG/SHORT Sinyalleri** — YES/NO share alım kararı
- [x] **EXIT Sinyalleri** — Ters sinyal geldiğinde pozisyon kapatma
- [x] **Kâr Kilitleme** — Tez zayıfladığında otomatik çıkış
- [x] **Kelly Criterion** — Binary market formülü ile pozisyon boyutu

### Faz 4: Execution ve Paper Trading
- [x] **Paper Trading Motoru** — $10K demo bakiye, SQLite persistence
- [x] **Portfolio Dashboard** — Bakiye, P&L, win rate, Sharpe, drawdown
- [x] **Stop-Loss** — Dinamik: ucuz kontrat geniş, pahalı dar
- [x] **Take-Profit** — Dinamik: ucuz kontrat %200, pahalı %20
- [x] **Trailing Stop** — P&L bazlı: peak P&L'den %15 düşüşte tetiklenir
- [x] **Market Resolution** — Fiyat 0.98/0.02'ye yaklaştığında otomatik settle
- [x] **Günlük Kayıp Devre Kesici** — Current equity'nin %10'unda trading durur

### Faz 5: Profesyonel Audit ve Düzeltmeler
- [x] **27 bug/eksiklik tespit edildi** (profesyonel quant trader gözüyle)
- [x] **5 CRITICAL bug düzeltildi:**
  - Kelly Criterion gerçek market fiyatı kullanıyor
  - Sinyal ağırlıkları artık gerçekten uygulanıyor (key mismatch düzeltildi)
  - Slippage modeli: orderbook walk + paper trading simülasyonu
  - Market cache: 5 dk TTL + keyword index (API spam önlendi)
  - Günlük kayıp limiti current equity kullanıyor
- [x] **4 HIGH bug düzeltildi:**
  - LLM response validation (clamp + enum check)
  - Trailing stop P&L bazlı (price bazlı değil)
  - Jeopolitik skor max-based (sum-based değil)
  - API retry + exponential backoff
- [x] **2 MEDIUM bug düzeltildi:**
  - Dinamik SL/TP entry price'a göre
  - Sharpe ratio yüzde getiri + equity bazlı drawdown
- [x] **Performance Attribution modülü** — Sinyal kaynağı bazında P&L takibi
- [x] **Adaptive Weight Suggestion** — Gerçek performansa göre ağırlık önerisi
- [x] **Slippage Protection** — Max %3 slippage aşılırsa order reject

---

## YAPILACAKLAR

### Öncelik 1: Kritik Eksikler (Canlıya Geçmeden Önce)

- [ ] **Backtesting Modülü**
  - Tarihsel Polymarket verileri üzerinde strateji testi
  - Referans: [Trade-With-Claude/cbt-framework](https://github.com/Trade-With-Claude/cbt-framework)
  - Win rate, Sharpe, max drawdown doğrulaması
  - Paper trading'den önce strateji validasyonu

- [ ] **Nitter Alternatifi / Tweet Güvenilirliği**
  - Nitter instance'ları sık kapanıyor
  - Seçenek A: X API Basic ($100/ay)
  - Seçenek B: Apify scraper servisi (~$10/ay)
  - Seçenek C: [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) cross-platform
  - Data source health check: N ardışık boş sonuçta alarm

- [ ] **Capitol Trades Tarih Parsing**
  - `filed_date` ve `trade_date` API'den parse edilmeli (şu an `datetime.now()`)
  - 7 günden eski filing'leri filtrele (fiyat zaten yansımış olabilir)

- [ ] **Graceful Shutdown**
  - SIGINT/SIGTERM handler
  - Pending write'ları flush et
  - SQLite bağlantısını temiz kapat

- [ ] **Input Validation**
  - `open_position`: price > 0, price <= 1.0, amount > 0, side in ("YES", "NO")
  - Tüm API response'larında null/empty check

### Öncelik 2: Profesyonel Özellikler (Kârlılığı Artırmak İçin)

- [ ] **MCP Server Entegrasyonları**
  - [financial-datasets/mcp-server](https://github.com/financial-datasets/mcp-server) — SEC filings, bilanço
  - [PRISM MCP Server](https://github.com/Strykr-Prism/PRISM-MCP-Server) — 218 endpoint
  - [Alpha Vantage MCP](https://mcp.alphavantage.co/) — Gerçek zamanlı hisse verisi
  - Capitol Trades verisi + hisse fiyatı korelasyonu

- [ ] **Cross-Platform Sentiment**
  - Reddit, YouTube, Hacker News, Telegram sentiment
  - [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) entegrasyonu
  - Polymarket kendi market sentiment'ı (volume/price momentum)

- [ ] **Market Regime Detection**
  - Volatil piyasa vs sakin piyasa tespiti
  - Volatil dönemde daha küçük pozisyon, sakin dönemde daha agresif
  - VIX benzeri prediction market volatilite endeksi

- [ ] **Order Book Derinlik Kontrolü**
  - Trade öncesinde likidite yeterliliği kontrolü
  - Minimum $500 likidite olmayan marketlere girmeme
  - Büyük order'ları parçalara bölerek execution

- [ ] **Position Scaling**
  - Kazanan pozisyonlara ekleme (pyramid)
  - Kaybeden pozisyonlarda boyut küçültme
  - Sector bazlı rebalancing

- [ ] **Volatilite Bazlı Pozisyon Boyutu**
  - Market'in tarihsel fiyat değişkenliğine göre boyut ayarla
  - Düşük volatilite → büyük pozisyon, yüksek volatilite → küçük pozisyon

- [ ] **Drawdown Recovery Modu**
  - %20+ drawdown sonrası pozisyon boyutunu yarıya indir
  - Yeni ATH yapana kadar muhafazakar mod
  - Kademeli normal moda dönüş

### Öncelik 3: MiroFish ve İleri Düzey (Hafta 3-6)

- [ ] **MiroFish Entegrasyonu**
  - MiroFish kurulumu ve yapılandırması
  - Simülasyon çıktısı → sinyal dönüşümü
  - Orta/uzun vadeli market'ler için derin analiz
  - Maliyet: ~$20-50/ay (Qwen API)

- [ ] **TradingAgents Debate Mekanizması**
  - Bull/Bear Researcher ajanları
  - Agresif/Muhafazakar/Nötr risk debater'ları
  - Her trade öncesi AI tartışma → daha iyi kararlar

- [ ] **Multi-Timeframe Sinyal Analizi**
  - Kısa vade (tweet): dakikalar
  - Orta vade (haber, politikacı): günler
  - Uzun vade (MiroFish): haftalar
  - Timeframe uyumluluğu kontrolü

- [ ] **Arbitraj Motoru**
  - Polymarket ↔ Kalshi cross-platform arbitraj
  - Aynı olayın farklı market'lerdeki fiyat farkı
  - Referans: [PredictionXBT/PredictOS](https://github.com/PredictionXBT/PredictOS)

### Öncelik 4: Operasyonel (Sürekli Çalışma İçin)

- [ ] **Alert/Bildirim Sistemi**
  - Telegram bot: büyük trade, halt, kayıp bildirimi
  - Günlük özet rapor
  - Critical event: API failure, data source down

- [ ] **Bounded Dedup Sets**
  - `_seen_urls`, `_seen_trades`, `seen_tweets` → LRU cache (max 10K)
  - SQLite'a persist et (restart sonrası tekrar işleme önle)

- [ ] **Hardcoded Context Kaldırma**
  - Jeopolitik LLM prompt'taki "İran-US conflict" statik metni
  - Dinamik world state summary: son 24 saat haberlerden üret

- [ ] **Audit Log**
  - Her trade kararının tam gerekçesi (hangi sinyaller, skorlar, ağırlıklar)
  - Sonradan "bu trade neden açıldı?" sorusuna cevap verebilme
  - JSON lines formatında log dosyası

- [ ] **VPS Deployment**
  - Docker container
  - Systemd service (auto-restart)
  - Log rotation
  - Health check endpoint

### Öncelik 5: Claude Skills Entegrasyonu

- [ ] **[agiprolabs/claude-trading-skills](https://github.com/agiprolabs/claude-trading-skills)**
  - 62 trading skill: backtesting, risk yönetimi, pozisyon boyutu
  - Wash-sale detection, tax reporting

- [ ] **[tradermonty/claude-trading-skills](https://github.com/tradermonty/claude-trading-skills)**
  - Teknik analiz, sektör rotasyonu, ekonomik takvim
  - Post-earnings drift pattern detection

- [ ] **[nobrainer-tech/nobrainer-claude-skills](https://github.com/nobrainer-tech/nobrainer-claude-skills)**
  - Polymarket CLI skill: market browse, order, pozisyon yönetimi

- [ ] **[BexTuychiev/firecrawl-claude-code-skill](https://github.com/BexTuychiev/firecrawl-claude-code-skill)**
  - Web scraping: sayfa içeriği, structured data, screenshot

---

## METRIKLER (Paper Trading Başladıktan Sonra Takip Edilecek)

| Metrik | Hedef | Minimum |
|--------|-------|---------|
| Win Rate | >%60 | >%55 |
| Sharpe Ratio | >2.0 | >1.5 |
| Max Drawdown | <%10 | <%20 |
| Aylık Getiri | >%15 | >%8 |
| Kârlı Sinyal Kaynağı | 4/4 | 3/4 |
| Ortalama Trade Süresi | 2-7 gün | — |
| Günlük Trade Sayısı | 3-8 | — |

---

## DOSYA YAPISI

```
polytrader/ (19 dosya, 2790+ satır)
├── main.py                          # Ana orchestrator, tam otonom döngü
├── requirements.txt                 # Bağımlılıklar
├── .env.example                     # API key şablonu
├── .gitignore
├── POLYTRADER_PAPER.md              # Detaylı teknik paper
├── TODO.md                          # Bu dosya
│
├── config/
│   └── settings.py                  # Tüm konfigürasyon
│
├── dataflows/
│   ├── twitter/
│   │   ├── scraper.py               # Nitter RSS tweet çekme
│   │   └── sentiment.py             # LLM sentiment + validation
│   ├── capitol_trades/
│   │   └── tracker.py               # Politikacı trade + komite analizi
│   ├── news/
│   │   └── geopolitical.py          # RSS haber + etki analizi
│   └── polymarket/
│       └── client.py                # Market cache + slippage + retry
│
├── signals/
│   ├── combiner.py                  # Multi-sinyal entry + exit kararları
│   └── attribution.py               # Sinyal kaynağı P&L takibi
│
└── paper_trading/
    └── engine.py                    # SQLite paper trading + dinamik SL/TP
```

---

## TAHMİNİ ZAMAN ÇİZELGESİ

| Hafta | Hedef |
|-------|-------|
| 1-2 (Tamamlandı) | MVP: temel bot + paper trading + audit düzeltmeleri |
| 3 | Backtesting + Nitter alternatifi + input validation |
| 4 | MCP server entegrasyonu + cross-platform sentiment |
| 5 | MiroFish entegrasyonu + debate mekanizması |
| 6 | VPS deployment + alert sistemi + Docker |
| 7+ | Canlı test ($100-200) + optimizasyon |
