# PolyTrader: Çoklu Sinyal Tabanlı Yapay Zeka Destekli Prediction Market Trading Botu

**Yazar:** Hakki Yusuf Uysal
**Tarih:** 24 Mart 2026
**Versiyon:** 1.0

---

## Özet

Bu doküman, Polymarket gibi prediction market platformlarında profesyonel trader seviyesinde otomatik işlem yapan bir botun tasarımını, mimarisini ve uygulama planını detaylı şekilde açıklamaktadır. Sistem; sosyal medya sentiment analizi (Elon Musk, Donald Trump gibi piyasa üzerinde etkisi kanıtlanmış kişilerin paylaşımları), ABD politikacılarının yasal olarak kamuya açık hisse senedi işlemleri (Capitol Trades), jeopolitik gelişmeler (İran-ABD savaşı, Hürmüz Boğazı krizi, yaptırımlar) ve yapay zeka tabanlı senaryo simülasyonu (MiroFish) gibi birden fazla veri kaynağını birleştirerek yüksek olasılıklı trade sinyalleri üretmektedir.

---

## 1. Giriş

### 1.1 Problem Tanımı

Prediction market'ler (Polymarket, Kalshi gibi) gerçek dünya olaylarının olasılıklarının alınıp satıldığı piyasalardır. Bu piyasaların kullanıcı tabanının büyük çoğunluğu:

- Sezgisel (gut feeling) kararlar almaktadır
- İstatistiksel veya olasılık tabanlı analiz yapmamaktadır
- Haber başlıklarına duygusal tepki vermektedir
- Bilgi asimetrisi farkında olmadan dezavantajlı pozisyon almaktadır

Bu durum, sistematik ve çoklu veri kaynağına dayalı bir yaklaşımın önemli bir bilgi avantajı (edge) sağlayabileceği anlamına gelmektedir.

### 1.2 Tez

Birden fazla bağımsız sinyal kaynağını birleştiren, yapay zeka destekli bir karar motoru ile donatılmış ve disiplinli risk yönetimi uygulayan bir otomatik trading sistemi, ortalama prediction market kullanıcısına kıyasla tutarlı şekilde üstün performans gösterebilir. Akademik çalışmalar ve piyasa verileri, her bir sinyal kaynağının tek başına anlamlı bir edge sağladığını göstermektedir; bu kaynakların birleştirilmesi ise edge'i kurumsal fon seviyesine yaklaştırabilir.

### 1.3 Hedef

Türkiye merkezli bir kullanıcı olarak, minimum sermaye ve altyapı maliyeti ile profesyonel seviyede bir prediction market trading botu geliştirmek ve işletmek.

---

## 2. Teorik Altyapı ve Veri Kaynakları

### 2.1 Sinyal Kaynağı 1: Sosyal Medya Sentiment Analizi

#### 2.1.1 Bilimsel Temel

Akademik araştırmalar, belirli bireylerin sosyal medya paylaşımlarının piyasalar üzerinde ölçülebilir ve tekrarlanabilir etkileri olduğunu kanıtlamaktadır:

- Elon Musk'ın GameStop tweet'i 5 dakika içinde %127.8 kümülatif anormal getiri (CAR) üretmiştir (Ushus Journal, 2023).
- Negatif sentiment, pozitif sentiment'e kıyasla piyasa üzerinde daha güçlü etki yaratmaktadır (asimetrik volatilite).
- Twitter sentiment analizi, piyasa volatilitesini istatistiksel olarak anlamlı şekilde açıklamaktadır.

#### 2.1.2 Takip Edilen Hesaplar ve Etki Ağırlıkları

| Hesap | Etki Alanı | Ağırlık | Gerekçe |
|-------|-----------|---------|---------|
| @elonmusk | Kripto, Tesla, teknoloji, genel piyasa | 0.95 | Tek bir tweet ile milyarlarca dolarlık piyasa hareketi yaratma kapasitesi |
| @realDonaldTrump | Tarifeler, savunma, enerji, tüm piyasa | 1.00 | ABD Başkanı olarak doğrudan politika etkisi |
| Jerome Powell (Fed) | Faiz, enflasyon, tüm piyasa | 0.90 | Para politikası kararları |
| Janet Yellen | Hazine, ekonomi politikası | 0.85 | Maliye politikası |
| SEC Başkanı | Kripto regülasyonu | 0.80 | Düzenleyici kararlar |
| Cathie Wood | Teknoloji/inovasyon | 0.70 | Yatırım trendi belirleyici |
| Michael Saylor | Bitcoin | 0.75 | Kurumsal Bitcoin alımları |

#### 2.1.3 Teknik Uygulama

Sistem, X (Twitter) API'sine para ödemek yerine Nitter RSS feed'leri üzerinden tweet'leri çekmektedir. Bu yaklaşım:

- Maliyet: $0 (X API Basic: $100/ay tasarruf)
- Gecikme: Yaklaşık 30-60 saniye (prediction market'ler için kabul edilebilir)
- Güvenilirlik: Birden fazla Nitter instance'ı ile yedeklilik

Tweet tespit edildiğinde iki aşamalı analiz uygulanmaktadır:

1. Hızlı filtre: Anahtar kelime eşleşmesi ile piyasa ilgisi kontrolü
2. Derin analiz: GPT-4o-mini ile sentiment skoru, etkilenen sektörler, aciliyet ve Polymarket market eşleşmesi

### 2.2 Sinyal Kaynağı 2: ABD Politikacı Hisse Senedi İşlemleri

#### 2.2.1 Bilimsel Temel

ABD'de 2012 STOCK Act gereği kongre üyeleri $1,000 üzerindeki hisse senedi işlemlerini 45 gün içinde kamuya açıklamak zorundadır. Bu veri üzerinde yapılan araştırmalar çarpıcı sonuçlar ortaya koymaktadır:

- Kongre liderleri (Meclis Başkanı, Whip'ler gibi) piyasayı yılda %40-50 oranında geçmektedir (NBER Working Paper, Wei & Zhou, Columbia University).
- Liderlik pozisyonuna geçmeden önce bu performans farkı bulunmamakta; geçişten sonra performans keskin şekilde ayrışmaktadır.
- İki hipotez ileri sürülmektedir: (i) yasal ve düzenleyici ajandaya ilişkin önceden bilgi, (ii) kamuya açık olmayan kurumsal bilgiye erişim.
- 2025 yılında bazı kongre üyeleri %67-71 getiri elde etmiştir (aynı dönemde S&P 500 yaklaşık %25).

#### 2.2.2 Sinyal Üretme Mantığı

Sistem her yeni politikacı işlemi için şu faktörleri değerlendirmektedir:

| Faktör | Ağırlık | Açıklama |
|--------|---------|----------|
| İşlem büyüklüğü | 0.1 - 0.3 | >$500K işlemler en güçlü sinyal |
| Komite ilgisi | 0.3 | Politikacının komitesi ile işlem sektörü örtüşmesi |
| Meclis (Senato vs Temsilciler) | 0.1 | Senatörler genellikle daha fazla içeriden bilgiye sahip |
| Zamanlama | Değişken | Yasa tasarısı oylamasına yakın işlemler daha güçlü sinyal |

#### 2.2.3 Komite-Sektör Eşleşme Matrisi

| Komite | İlgili Sektörler |
|--------|-----------------|
| Armed Services | Savunma, havacılık, askeri teknoloji |
| Energy and Commerce | Enerji, petrol, gaz, nükleer |
| Financial Services | Bankacılık, finans, kripto |
| Intelligence | Savunma, siber güvenlik |
| Foreign Affairs | Savunma, jeopolitik, ticaret |
| Commerce, Science | Teknoloji, yapay zeka, telekomünikasyon |
| Health, Education | Sağlık, ilaç, biyoteknoloji |

Bir Enerji Komitesi üyesinin nükleer enerji hissesi alması, rastgele bir kongre üyesinin aynı işlemi yapmasına kıyasla çok daha güçlü bir sinyal taşımaktadır.

### 2.3 Sinyal Kaynağı 3: Jeopolitik Gelişmeler

#### 2.3.1 Güncel Bağlam (Mart 2026)

ABD ve İsrail, 28 Şubat 2026'da İran'a ortak hava saldırıları düzenlemiştir. Bu gelişmelerin piyasa etkisi:

- Petrol fiyatları %8 ani yükseliş
- Hürmüz Boğazı geçişleri %70'den fazla düşüş
- Avrupa gaz fiyatları %20 artış
- Savunma sektörü hisseleri yükseliş

#### 2.3.2 Senaryo Analizi (Allianz Research)

| Senaryo | Brent Petrol Tahmini | Olasılık |
|---------|---------------------|----------|
| 4 hafta içinde anlaşma | Geçici $85, yıl sonu $70 | Baz senaryo |
| Uzun süreli çatışma | $100 | Orta risk |
| İran bölgesel enerji altyapısı vurulursa | $130+ | Kuyruk riski |

#### 2.3.3 Haber İzleme Sistemi

Sistem 5 farklı RSS kaynağından (Reuters, AP, BBC, Al Jazeera) jeopolitik haberleri çekmekte ve anahtar kelime eşleşmesi + LLM analizi ile etki skoru üretmektedir. Bölge çarpanları (İran: 1.2x, Hürmüz: 1.5x, Tayvan: 1.4x gibi) ile etki skoru ağırlıklandırılmaktadır.

### 2.4 Sinyal Kaynağı 4: MiroFish Yapay Zeka Simülasyonu

#### 2.4.1 MiroFish Nedir

MiroFish, çoklu ajan teknolojisi üzerine kurulu bir yapay zeka tahmin motorudur. Gerçek dünya verilerini (haberler, politikalar, finansal sinyaller) çekerek binlerce otonom ajanın (her birinin kendi kişiliği ve hafızası olan) etkileştiği bir dijital simülasyon ortamı oluşturmaktadır.

#### 2.4.2 Prediction Market'e Uygulaması

MiroFish'in asıl gücü şu tarz senaryolarda ortaya çıkmaktadır:

- "İran savaşı 2 ay daha sürerse petrol piyasasına etkisi ne olur?"
- "Bu nükleer enerji yasa tasarısı geçerse hangi sektörler etkilenir?"
- "Trump'ın tarife artışı Çin-ABD ilişkilerine nasıl yansır?"

Simülasyon saatler sürdüğü için anlık trade'ler yerine orta-uzun vadeli prediction market pozisyonları için kullanılmaktadır.

#### 2.4.3 Maliyet

- Backend: Qwen-Plus API ($0.40/M input token, $1.20/M output token)
- Ajan hafızası: Zep Cloud (ücretsiz tier: 1,000 kredi/ay)
- Tahmini aylık: $20-50

---

## 3. Sistem Mimarisi

### 3.1 Genel Akış

```
┌─────────────────────────────────────────────────────────┐
│                    VERİ SENSÖRLERİ                      │
│                                                         │
│  [Tweet Monitor]  [Capitol Trades]  [Haber RSS]  [MiroFish]
│       │                │                │            │   │
│       ▼                ▼                ▼            ▼   │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐  ┌────────┐│
│  │ Sentiment│   │  Trade   │   │Jeopolitik│  │Simülas.││
│  │ Analizi  │   │ Analizi  │   │ Analizi  │  │Raporu  ││
│  └────┬─────┘   └────┬─────┘   └────┬─────┘  └───┬────┘│
│       │              │              │             │     │
│       ▼              ▼              ▼             ▼     │
│  ┌─────────────────────────────────────────────────┐    │
│  │           SİNYAL BİRLEŞTİRİCİ                  │    │
│  │  Tweet: %25 | Capitol: %30 | Geo: %25 | AI: %20│    │
│  └─────────────────────┬───────────────────────────┘    │
│                        │                                │
│                        ▼                                │
│  ┌─────────────────────────────────────────────────┐    │
│  │              KARAR MOTORU                        │    │
│  │  Kombine skor > 0.6 → LONG (YES share al)      │    │
│  │  Kombine skor < -0.6 → SHORT (NO share al)     │    │
│  │  Arada → BEKLE                                  │    │
│  └─────────────────────┬───────────────────────────┘    │
│                        │                                │
│                        ▼                                │
│  ┌─────────────────────────────────────────────────┐    │
│  │         KELLY CRITERION POZİSYON BOYUTU         │    │
│  │  Quarter Kelly: agresif ama kontrollü            │    │
│  │  Max %5 sermaye per trade                       │    │
│  └─────────────────────┬───────────────────────────┘    │
│                        │                                │
│                        ▼                                │
│  ┌─────────────────────────────────────────────────┐    │
│  │     POLYMARKET CLOB API / PAPER TRADING         │    │
│  │  Paper: SQLite tabanlı simülasyon               │    │
│  │  Live: Polygon blockchain üzerinde gerçek trade  │    │
│  └─────────────────────────────────────────────────┘    │
│                                                         │
│  ┌─────────────────────────────────────────────────┐    │
│  │            RİSK YÖNETİMİ (7/24)                │    │
│  │  Stop-loss: %15 | Take-profit: %40             │    │
│  │  Günlük kayıp limiti: %10 | Max 10 pozisyon    │    │
│  └─────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

### 3.2 Sinyal Birleştirme Algoritması

Her sinyal kaynağı standart bir formata dönüştürülmektedir:

```
Signal {
    source:              "tweet" | "capitol_trades" | "geopolitical" | "mirofish"
    direction:           "long" | "short" | "neutral"
    strength:            0.0 - 1.0
    confidence:          0.0 - 1.0
    polymarket_keywords: ["iran", "war", "oil", ...]
    affected_sectors:    ["defense", "energy", ...]
    reasoning:           "Açıklama metni"
    urgency:             "immediate" | "hours" | "days"
}
```

Sinyaller anahtar kelime örtüşmesine göre gruplanmakta ve her grup için ağırlıklı kombine skor hesaplanmaktadır:

```
kombine_skor = Σ(yön × güç × güven × ağırlık) / Σ(ağırlık)
```

Burada yön, long için +1, short için -1 değerini almaktadır.

Birden fazla bağımsız kaynağın aynı yönde sinyal vermesi (agreement bonus) güven skorunu artırmaktadır.

### 3.3 Pozisyon Boyutlandırma

Sistem, değiştirilmiş Kelly Criterion kullanmaktadır:

```
kelly = (kazanma_olasılığı × oran - kayıp_olasılığı) / oran
pozisyon = min(kelly × 0.25, sermaye × %5)
```

Quarter Kelly (Kelly'nin dörtte biri) kullanılmasının nedeni, tahmin hatalarına karşı güvenlik marjı sağlamaktır. Tam Kelly matematiksel olarak optimal olsa da pratikte agresif ve tehlikeli kabul edilmektedir.

---

## 4. Somut Senaryo Örnekleri

### Senaryo 1: Musk Tweet + Politikacı İşlemi Örtüşmesi (LONG)

```
Saat 14:00 — Enerji Komitesi Başkanı $500K nükleer enerji hissesi aldı
             Capitol Trades sinyali: strength=0.7, direction=long

Saat 16:30 — Elon Musk tweeti: "Nuclear energy is the future"
             Tweet sinyali: strength=0.8, direction=long

Polymarket'te "ABD yeni nükleer santral onaylar mı?" marketi: %52'de

Kombine skor = (0.8×0.95×0.25 + 0.7×0.7×0.30) / (0.25+0.30) = 0.61

Karar: LONG → YES share al @ $0.52
Kelly pozisyon: $10,000 × %3.2 = $320

Hedef: MiroFish simülasyonu %72 olasılık gösteriyorsa → $0.72'de sat
Potansiyel kâr: $320 × (0.72/0.52 - 1) = $123 (%38.5)
```

### Senaryo 2: İran Eskalasyonu (SHORT + LONG)

```
Saat 08:00 — Reuters: "İran Hürmüz Boğazı'nda tanker vurdu"
             Jeopolitik sinyal: impact=-0.8, urgency=immediate

Capitol Trades: Savunma komitesi üyeleri geçen hafta Raytheon almış
             Capitol sinyal: strength=0.6, direction=long (savunma)

Polymarket marketleri:
  "ABD-İran ateşkes 30 gün içinde olur mu?" → %45
  "Petrol $100'ü geçer mi?" → %55

Karar 1: "Ateşkes" marketinde SHORT → NO share al
Karar 2: "Petrol $100" marketinde LONG → YES share al
```

### Senaryo 3: Trump Tarife Açıklaması (SHORT)

```
Saat 09:15 — Trump tweeti: "Tarifeleri %50'ye çıkarıyoruz"
             Tweet sinyali: strength=0.85, direction=short

Tarihsel veri: Benzer açıklamalar sonrası piyasa %3-5 düşüş

Capitol Trades: Ticaret komitesi üyeleri son hafta tech satmış
             Capitol sinyal: strength=0.5, direction=short

Polymarket: "S&P 500 bu ay rekor kırar mı?" → %60

Kombine skor = -0.68

Karar: SHORT → NO share al @ $0.40
```

---

## 5. Risk Yönetimi

### 5.1 Pozisyon Limitleri

| Parametre | Değer | Gerekçe |
|-----------|-------|---------|
| Tek trade max | Sermayenin %5'i | Herhangi bir trade'in toplam portföyü ciddi etkilemesini önler |
| Günlük kayıp limiti | Sermayenin %10'u | Kötü günlerde kayıp spiralini durdurur |
| Max açık pozisyon | 10 | Aşırı yayılmayı önler |
| Sektör konsantrasyon limiti | %20 | Aynı sektöre aşırı yüklenmeyi engeller |
| Stop-loss | %15 | Kontrolsüz kayıpları sınırlar |
| Take-profit | %40 | Kârı realize eder |

### 5.2 Korelasyon Kontrolü

Aynı temel olaydan kaynaklanan birden fazla pozisyon (örneğin İran savaşı ile ilgili 3 farklı market) toplam sektör limiti dahilinde tutulmaktadır.

### 5.3 Otomatik Devre Kesici

Günlük kayıp %10'u aştığında sistem otomatik olarak yeni pozisyon açmayı durdurmakta ve mevcut pozisyonları koruma moduna geçmektedir.

---

## 6. Tahmini Performans

### 6.1 Edge Tahmini

| Strateji | Win Rate | Edge |
|----------|----------|------|
| Rastgele / sezgisel (ortalama kullanıcı) | %45-50 | ~%0 |
| Temel istatistik + haber takibi | %52-55 | %2-5 |
| Tek sinyal: sadece tweet sentiment | %53-57 | %3-7 |
| Tek sinyal: sadece politikacı takibi | %55-60 | %5-10 |
| Tek sinyal: sadece jeopolitik analiz | %52-56 | %2-6 |
| Tüm sinyaller kombine | %58-65 | %8-15 |
| Tüm sinyaller + MiroFish simülasyonu | %60-67 | %10-17 |
| Kurumsal quant fund referansı | %60-70 | %10-20 |

### 6.2 Kâr Projeksiyonu (Compound ile)

$5,000 başlangıç sermayesi, aylık ortalama %15 getiri varsayımı:

| Ay | Sermaye | Kümülatif Kâr |
|----|---------|---------------|
| 1 | $5,750 | $750 |
| 3 | $7,604 | $2,604 |
| 6 | $11,563 | $6,563 |
| 9 | $17,586 | $12,586 |
| 12 | $26,742 | $21,742 |

Bu projeksiyonlar agresif ancak imkansız değildir. Gerçek performans piyasa koşullarına, sinyal kalitesine ve risk yönetimi disiplinine bağlıdır. Kötü aylar ve drawdown dönemleri kaçınılmazdır.

### 6.3 Önemli Uyarı

Bu projeksiyonlar garanti değildir. Prediction market'ler sıfır toplamlı oyunlardır; her kazananın karşısında bir kaybeden vardır. Asla kaybetmeyi göze alamayacağınız parayla işlem yapmayın.

---

## 7. Teknik Uygulama Detayları

### 7.1 Teknoloji Yığını

| Bileşen | Teknoloji | Gerekçe |
|---------|-----------|---------|
| Programlama dili | Python 3.11+ | Zengin ekosistem, hızlı prototipleme |
| LLM | OpenAI GPT-4o-mini | Hız/maliyet dengesi, JSON mode desteği |
| Tweet çekme | Nitter RSS | Ücretsiz, API gerekmiyor |
| Politikacı verisi | Capitol Trades BFF API | En güncel ve kapsamlı kaynak |
| Haber izleme | RSS (Reuters, AP, BBC, Al Jazeera) | Ücretsiz, güvenilir |
| Prediction market | Polymarket CLOB + Gamma API | En büyük ve en likit platform |
| Blockchain | Polygon (MATIC) | Polymarket'in çalıştığı zincir |
| Veritabanı | SQLite | Paper trading kaydı, sıfır kurulum |
| Simülasyon | MiroFish (Qwen-Plus + Zep Cloud) | Derin senaryo analizi |
| Çerçeve referansı | TradingAgents (40K+ GitHub yıldızı) | Multi-agent mimari |

### 7.2 Dosya Yapısı

```
polytrader/
├── main.py                          # Ana giriş noktası, orchestrator
├── requirements.txt                 # Python bağımlılıkları
├── .env.example                     # API anahtarları şablonu
│
├── config/
│   └── settings.py                  # Tüm konfigürasyon (ağırlıklar, limitler, API URL'leri)
│
├── dataflows/
│   ├── twitter/
│   │   ├── scraper.py               # Nitter RSS ile tweet çekme
│   │   └── sentiment.py             # LLM + fallback sentiment analizi
│   ├── capitol_trades/
│   │   └── tracker.py               # Politikacı trade takibi
│   ├── news/
│   │   └── geopolitical.py          # Jeopolitik haber monitörü
│   └── polymarket/
│       └── client.py                # Polymarket API wrapper
│
├── signals/
│   └── combiner.py                  # Çoklu sinyal birleştirme + Kelly
│
└── paper_trading/
    └── engine.py                    # SQLite tabanlı paper trading motoru
```

### 7.3 Bağımlılıklar ve API Gereksinimleri

| Servis | Gerekli mi? | Maliyet |
|--------|------------|---------|
| OpenAI API | Evet (sentiment analizi) | ~$5-20/ay |
| Polygon Wallet | Sadece live mode | Ücretsiz oluşturma, USDC gerekir |
| MiroFish (Qwen API) | Opsiyonel (Faz 2) | ~$20-50/ay |
| Zep Cloud | Opsiyonel (Faz 2) | Ücretsiz tier |
| VPS | Önerilir (7/24 çalışma) | ~$5-20/ay |
| NewsAPI | Opsiyonel (RSS yeterli) | Ücretsiz tier var |

---

## 8. Uygulama Planı

### Faz 1: MVP ve Paper Trading (Hafta 1-2)

**Hedef:** Temel sistemi çalıştır, paper trading ile doğrula.

| Gün | Görev | Durum |
|-----|-------|-------|
| 1-2 | Proje yapısı oluşturma, temel modüller | Tamamlandı |
| 3-4 | Tweet scraping + sentiment analizi | Tamamlandı |
| 5-6 | Capitol Trades entegrasyonu | Tamamlandı |
| 7-8 | Jeopolitik haber monitörü | Tamamlandı |
| 9-10 | Sinyal birleştirici + karar motoru | Tamamlandı |
| 11-12 | Paper trading motoru + dashboard | Tamamlandı |
| 13-14 | Entegrasyon testi, hata düzeltme | Bekliyor |

**Çıktı:** $10,000 demo bakiye ile 7/24 çalışan paper trading botu.

### Faz 2: MiroFish Entegrasyonu (Hafta 3-4)

**Hedef:** Derin simülasyon katmanını ekle.

- MiroFish'i kur ve yapılandır
- Simülasyon çıktısını parse eden modül yaz
- Sinyal birleştiricide "mirofish" kaynağını aktifleştir
- Orta-uzun vadeli marketlerde simülasyon tabanlı trade sinyalleri üret

### Faz 3: TradingAgents Entegrasyonu (Hafta 5-6)

**Hedef:** Multi-agent debate mekanizmasını ekle.

- TradingAgents'tan Bull/Bear Researcher ve Risk Debater ajanlarını entegre et
- Her trade kararı öncesinde yapay zeka ajanları arasında lehte/aleyhte tartışma yaptır
- Agresif/Muhafazakar/Nötr risk perspektiflerini karar sürecine dahil et

### Faz 4: Optimizasyon ve Canlıya Geçiş (Hafta 7-8)

**Hedef:** Paper trading sonuçlarını değerlendir, canlıya geç.

- Paper trading win rate analizi (hedef: >%55)
- Sinyal ağırlıklarını gerçek performans verisine göre ayarla
- Kârsız sinyal kaynaklarını deaktive et
- $100-200 ile mikro canlı test
- Performans tutarlıysa sermaye artır

---

## 9. Maliyet Analizi

### 9.1 Aylık İşletme Maliyetleri

| Kalem | Minimum | Önerilen |
|-------|---------|----------|
| OpenAI API (sentiment) | $5 | $20 |
| MiroFish (Qwen API) | $0 (opsiyonel) | $30 |
| Zep Cloud | $0 (ücretsiz tier) | $0 |
| VPS | $0 (lokal) | $20 |
| Haber API'leri | $0 (RSS) | $0 |
| Tweet takibi | $0 (Nitter) | $0 |
| Polymarket gas fee | $1-5 | $5 |
| **Toplam** | **$6** | **$75** |

### 9.2 Başlangıç Sermayesi

| Seviye | Sermaye | Beklenen Aylık Kâr (%15 edge) |
|--------|---------|-------------------------------|
| Test | $100-500 | $15-75 |
| Başlangıç | $1,000-2,000 | $150-300 |
| Orta | $5,000-10,000 | $750-1,500 |
| Ciddi | $20,000+ | $3,000+ |

---

## 10. Riskler ve Sınırlamalar

### 10.1 Teknik Riskler

- Nitter instance'ları kapanabilir (azaltma: birden fazla yedek)
- Capitol Trades API değişebilir (azaltma: fallback scraper)
- Polymarket API limitleri (100 req/dk public, 60 order/dk trading)
- LLM hallüsinasyonu yanlış sentiment skoru üretebilir (azaltma: fallback keyword analizi)

### 10.2 Piyasa Riskleri

- Prediction market'lerde likidite düşük olabilir
- Polymarket insider trading kuralları güncellendi (Mart 2026), uyumluluk gerekli
- Black swan olayları tüm modelleri geçersiz kılabilir
- Survivorship bias: Başarı hikayeleri (örn. $1K'dan $256K) istisnai durumlardır

### 10.3 Regülasyon Riskleri

- Türkiye'de prediction market'lerin yasal statüsü belirsiz (gri alan)
- Polymarket'in Türkiye'den erişilebilirliği değişebilir
- USDC ve kripto cüzdan kullanımı Türk mevzuatına tabi

### 10.4 Operasyonel Riskler

- Bot yazılım hatası kayba neden olabilir (azaltma: paper trading ile kapsamlı test)
- API key sızıntısı fonların çalınmasına yol açabilir (azaltma: .env, hiçbir zaman repo'ya commit etme)
- İnternet kesintisi pozisyonları yönetimsiz bırakabilir (azaltma: VPS + stop-loss)

---

## 11. Referans Kaynaklar ve Repolar

### 11.1 Kullanılan / Referans Alınan GitHub Repoları

| Repo | Yıldız | Kullanım |
|------|--------|----------|
| TauricResearch/TradingAgents | 40,337 | Multi-agent mimari referansı |
| Polymarket/agents | 2,623 | Polymarket API entegrasyonu |
| maxbbraun/trump2cash | 6,473 | Tweet-to-trade konsepti |
| 666ghj/MiroFish | 41,500 | AI simülasyon motoru |
| skadri1601/TradeSignal | Yeni | Congress trade + SEC analizi |
| aulekator/Polymarket-BTC-15-Minute-Bot | 100 | Multi-signal bot referansı |

### 11.2 Akademik Referanslar

- Wei, S. & Zhou, Y. — "Political Power and Profitable Trades in the US Congress" (NBER Working Paper)
- "Power of 280: Measuring the Impact of Elon Musk's Tweets on the Stock Market" (Ushus Journal, 2023)
- "Do Senators and House Members Beat the Stock Market?" (Journal of Public Economics, 2022)
- Morgan Stanley — "Iran War: Oil Price Impacts and Inflation" (Mart 2026)
- Allianz Research — "Iran Scenarios" (Mart 2026)

### 11.3 Veri Kaynakları

- Capitol Trades: https://www.capitoltrades.com
- Polymarket: https://polymarket.com
- Polymarket Docs: https://docs.polymarket.com
- Quiver Quantitative: https://www.quiverquant.com/congresstrading/
- PolySimulator (paper trading): https://polysimulator.com
- Termo Paper Trader: https://termo.ai/skills/polymarket-paper-trader

---

## 12. Sonuç

PolyTrader, bireysel bir yatırımcının sınırlı sermaye ve altyapı ile kurumsal fon seviyesine yakın bir prediction market trading sistemi kurmasını mümkün kılmaktadır. Sistemin gücü tek bir sinyal kaynağında değil, birden fazla bağımsız ve birbirini doğrulayan kaynağın sistematik birleştirilmesindedir.

Önemli olan, bu sistemin bir "para basma makinesi" olmadığıdır. Kötü aylar olacak, tahminler yanlış çıkacak ve kayıplar yaşanacaktır. Fark, disiplinli risk yönetimi ve istatistiksel edge ile uzun vadede toplam sonucun pozitif olmasıdır.

Sonraki adım: Paper trading ile sistemi canlı piyasa verileri üzerinde test etmek ve gerçek performans verisi toplamaktır.

---

*Bu doküman, PolyTrader projesinin tasarım ve uygulama kılavuzu olarak hazırlanmıştır.*
