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

### ~~Öncelik 1: Kritik Eksikler~~ (TAMAMLANDI)

- [x] **Backtesting Modülü** — CSV import, full pipeline simulation, attribution raporu
- [x] **Tweet Güvenilirliği** — Multi-source: Nitter → Apify → RSS-Bridge + health monitoring
- [x] **Capitol Trades Tarih Parsing** — Gerçek tarih parse, 7 gün staleness filtresi
- [x] **Graceful Shutdown** — SIGINT/SIGTERM handler, state flush, clean exit
- [x] **Input Validation** — price 0-1, side YES/NO, amount > 0

### ~~Öncelik 2: Profesyonel Özellikler~~ (TAMAMLANDI)

- [x] **Cross-Platform Sentiment** — Reddit, HN, r/Polymarket aggregation + volume weighting
- [x] **Market Regime Detection** — Volatile/calm/trending, otomatik pozisyon boyutu ayarı
- [x] **Order Book Derinlik Kontrolü** — Trade öncesi likidite check, yetersizse boyut düşür
- [x] **Position Scaling (Pyramid)** — %10/%20 kâr eşiklerinde kazanan pozisyona ekleme
- [x] **Volatilite Bazlı Pozisyon Boyutu** — Per-market volatilite takibi, yüksek vol → küçük boy
- [x] **Drawdown Recovery Modu** — %15'te yarı boy, %25'te çeyrek boy, ATH'ye dönüşte normal

### ~~Öncelik 2B~~ → Finansal veri entegrasyonu (TAMAMLANDI)

- [x] **Finansal Veri Aggregator** — Yahoo Finance, FMP API, Alpha Vantage
- [x] **Sektör ETF İzleme** — XLE, XLF, XLV, ITA, QQQ, GLD, USO, TLT + volume anomaly
- [x] **Fear & Greed Index** — CNN endeksi, market sentiment context
- [x] **Insider Trading** — FMP API ile kurumsal insider al/sat takibi
- [x] **Ekonomik Takvim** — Fed faiz, CPI, GDP, istihdam

### ~~Öncelik 3~~ (TAMAMLANDI — MiroFish hariç)

- [x] **TradingAgents Debate Mekanizması** — 3 turlu bull/bear/judge tartışma
- [x] **Multi-Timeframe Sinyal Analizi** — Kısa/orta/uzun vade uyum kontrolü
- [x] **Arbitraj Motoru** — İç parity + Polymarket↔Kalshi cross-platform
- [x] **LLM Ensemble** — GPT-4o-mini + GPT-4o ortalaması (MiroFish yerine)
- [ ] **MiroFish Entegrasyonu** — $10K+ sermayede mantıklı, şimdilik gerek yok

### ~~Öncelik 4~~ — Operasyonel (TAMAMLANDI)

- [x] **Telegram Bildirim Sistemi** — Trade, halt, drawdown, 6 saatlik özet
- [x] **Bounded Dedup Sets** — LRU + SQLite persistent
- [x] **Dinamik World State** — Hardcoded context kaldırıldı, haberlerden otomatik
- [x] **Audit Log** — JSON-lines, her kararın tam gerekçesi
- [x] **VPS Deployment** — Dockerfile, docker-compose, systemd, setup script

### Öncelik 5: İleride Yapılabilecekler (Opsiyonel)

- [ ] **Claude Skills Entegrasyonu**
  - [agiprolabs/claude-trading-skills](https://github.com/agiprolabs/claude-trading-skills) — 62 trading skill
  - [tradermonty/claude-trading-skills](https://github.com/tradermonty/claude-trading-skills) — Teknik analiz
  - [nobrainer-tech/nobrainer-claude-skills](https://github.com/nobrainer-tech/nobrainer-claude-skills) — Polymarket CLI

- [ ] **MiroFish Entegrasyonu** — $10K+ sermayeye ulaşınca ekle (~$90-150/ay maliyet)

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
polytrader/ (38 dosya, 5,656+ satır)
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
