"""
PolyTrader SPOR/ESPORTS SİMÜLASYONU
=====================================
Polymarket'te spor/esports marketlerinde duygusal kalabalığa karşı oyna.

NEDEN SPOR MARKETLERI?
1. İnsanlar taraftarı oldugu takıma duygusal bahis yapar → fiyat sapar
2. Veri avantajı basit: istatistik, form, sakatlık → edge kolay
3. Resolution hızlı: maç 2 saat, jeopolitik aylar sürer → sermaye dönüşü hızlı
4. Likidite yüksek: Polymarket'te en çok işlem gören kategori
5. Sonuç binary: kazandı/kaybetti → belirsizlik az

SPOR-SPESİFİK EDGE KAYNAKLARI:
- Fan bias: Popüler takım şişirilir (Lakers, NaVi, Chiefs)
- Recency bias: Son maçı kazanan şişirilir
- Star player bias: Yıldız oyuncu = takım şişirilir
- Underdog value: Küçük takım her zaman ucuz kalır
- Live odds vs Polymarket spread: Arbitraj fırsatları

Usage:
    python3 simulate_sports.py
    python3 simulate_sports.py --verbose
"""
import argparse
import math
import random
import statistics
from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# SPOR/ESPORTS MARKET VERİLERİ
# ============================================================

@dataclass
class SportMarket:
    question: str
    start_price: float      # Polymarket baslangic fiyati (crowd price)
    true_prob: float         # Gercek olasilik (istatistik bazli)
    final_outcome: bool      # Gercekte ne oldu
    category: str            # nfl, nba, cs2, valorant, ufc, soccer
    fan_bias: float          # 0-1: ne kadar duygusal/biased (yuksek = daha cok edge)
    volatility: float        # Fiyat dalgalanmasi
    resolution_days: int     # Kac gun icinde sonuclanir
    keywords: list[str] = field(default_factory=list)

# Gercekci spor/esports marketleri - Oca-Mar 2026
# fan_bias = crowd'un gercek olasılıktan ne kadar saptigi
# Yuksek fan_bias = DAHA COK EDGE (duygusal bahis)

SPORT_MARKETS = [
    # === NFL (Super Bowl sezonu) ===
    SportMarket("Chiefs win Super Bowl LX?", 0.38, 0.30, True, "nfl",
                fan_bias=0.25, volatility=0.10, resolution_days=45,
                keywords=["chiefs", "nfl", "superbowl", "mahomes"]),
    SportMarket("Lions make Super Bowl LX?", 0.22, 0.15, False, "nfl",
                fan_bias=0.35, volatility=0.12, resolution_days=30,
                keywords=["lions", "nfl", "detroit"]),
    SportMarket("Super Bowl LX total points over 48.5?", 0.52, 0.55, True, "nfl",
                fan_bias=0.10, volatility=0.08, resolution_days=45,
                keywords=["superbowl", "nfl", "over", "points"]),
    SportMarket("MVP award goes to QB?", 0.72, 0.75, True, "nfl",
                fan_bias=0.08, volatility=0.06, resolution_days=45,
                keywords=["mvp", "nfl", "qb"]),

    # === NBA ===
    SportMarket("Celtics repeat as NBA champions?", 0.28, 0.18, False, "nba",
                fan_bias=0.40, volatility=0.10, resolution_days=90,
                keywords=["celtics", "nba", "champions"]),
    SportMarket("Thunder finish #1 seed West?", 0.35, 0.40, True, "nba",
                fan_bias=0.15, volatility=0.08, resolution_days=60,
                keywords=["thunder", "nba", "okc"]),
    SportMarket("Wembanyama wins DPOY?", 0.30, 0.22, False, "nba",
                fan_bias=0.35, volatility=0.09, resolution_days=75,
                keywords=["wembanyama", "nba", "dpoy", "spurs"]),
    SportMarket("Lakers make playoffs?", 0.45, 0.35, False, "nba",
                fan_bias=0.45, volatility=0.11, resolution_days=60,
                keywords=["lakers", "nba", "lebron", "playoffs"]),
    SportMarket("Luka Doncic averages 30+ PPG?", 0.40, 0.32, False, "nba",
                fan_bias=0.30, volatility=0.07, resolution_days=80,
                keywords=["doncic", "nba", "mavs", "scoring"]),

    # === CS2 ESPORTS ===
    SportMarket("NaVi win IEM Katowice 2026?", 0.32, 0.20, False, "cs2",
                fan_bias=0.50, volatility=0.15, resolution_days=14,
                keywords=["navi", "cs2", "katowice", "iem"]),
    SportMarket("FaZe Clan top 4 at Major?", 0.40, 0.35, True, "cs2",
                fan_bias=0.30, volatility=0.14, resolution_days=14,
                keywords=["faze", "cs2", "major"]),
    SportMarket("s1mple returns to competitive CS2?", 0.25, 0.10, False, "cs2",
                fan_bias=0.60, volatility=0.12, resolution_days=60,
                keywords=["s1mple", "cs2", "comeback"]),
    SportMarket("G2 win any S-tier CS2 event Q1?", 0.35, 0.28, True, "cs2",
                fan_bias=0.35, volatility=0.13, resolution_days=30,
                keywords=["g2", "cs2", "esports"]),
    SportMarket("Vitality #1 HLTV ranking end of March?", 0.45, 0.38, True, "cs2",
                fan_bias=0.25, volatility=0.10, resolution_days=60,
                keywords=["vitality", "cs2", "hltv", "ranking"]),

    # === VALORANT ===
    SportMarket("Sentinels win VCT Americas?", 0.28, 0.15, False, "valorant",
                fan_bias=0.55, volatility=0.14, resolution_days=21,
                keywords=["sentinels", "valorant", "vct"]),
    SportMarket("TenZ MVP of VCT stage?", 0.22, 0.12, False, "valorant",
                fan_bias=0.50, volatility=0.12, resolution_days=21,
                keywords=["tenz", "valorant", "mvp"]),

    # === UFC/MMA ===
    SportMarket("Jon Jones defends title Q1?", 0.55, 0.60, True, "ufc",
                fan_bias=0.20, volatility=0.12, resolution_days=30,
                keywords=["jones", "ufc", "heavyweight"]),
    SportMarket("Islam Makhachev remains undefeated?", 0.70, 0.75, True, "ufc",
                fan_bias=0.15, volatility=0.08, resolution_days=45,
                keywords=["makhachev", "ufc", "lightweight"]),
    SportMarket("Upset in UFC 300+ main event?", 0.30, 0.38, True, "ufc",
                fan_bias=0.25, volatility=0.15, resolution_days=14,
                keywords=["ufc", "upset", "main event"]),

    # === FUTBOL/SOCCER ===
    SportMarket("Man City win Champions League?", 0.22, 0.15, False, "soccer",
                fan_bias=0.35, volatility=0.10, resolution_days=90,
                keywords=["mancity", "ucl", "champions league"]),
    SportMarket("Real Madrid win La Liga?", 0.42, 0.45, True, "soccer",
                fan_bias=0.15, volatility=0.08, resolution_days=80,
                keywords=["realmadrid", "laliga"]),
    SportMarket("Haaland top scorer Premier League?", 0.35, 0.28, True, "soccer",
                fan_bias=0.30, volatility=0.09, resolution_days=75,
                keywords=["haaland", "epl", "golden boot"]),
    SportMarket("Liverpool unbeaten run reaches 30 games?", 0.30, 0.20, False, "soccer",
                fan_bias=0.40, volatility=0.11, resolution_days=40,
                keywords=["liverpool", "epl", "unbeaten"]),
]


# ============================================================
# SPOR SİNYAL ÜRETECİ
# ============================================================

@dataclass
class SportSignal:
    day: int
    hour: int
    source: str          # "stats", "crowd_sentiment", "injury", "form", "expert", "social"
    direction: str       # "long" (gercege yakin), "short" (gercekten uzak)
    strength: float
    confidence: float
    market_idx: int
    reasoning: str


def generate_sport_signals(seed: int = 42) -> list[SportSignal]:
    """
    Spor sinyalleri uret.

    EDGE KAYNAKLARI:
    1. STATS: Istatistik bazli analiz → gercek olasılıga yakin sinyal
    2. CROWD: Crowd sentiment → ters sinyal (crowd yanılıyor)
    3. INJURY: Sakatlık haberleri → yuksek impact
    4. FORM: Son performans → orta impact
    5. EXPERT: Uzman analizi → dusuk ama tutarlı
    6. SOCIAL: Sosyal medya hype → contrarian sinyal
    """
    rng = random.Random(seed)
    signals = []

    for day in range(1, 91):
        for midx, market in enumerate(SPORT_MARKETS):
            # Market resolution'dan sonra sinyal uretme
            if day > market.resolution_days:
                continue

            # Her gun her market icin 0-3 sinyal
            n_signals = rng.randint(0, 3)

            # Resolution yaklastikca daha fazla sinyal (daha cok bilgi)
            days_to_resolution = market.resolution_days - day
            if days_to_resolution < 7:
                n_signals = rng.randint(1, 4)

            for _ in range(n_signals):
                source = rng.choice(["stats", "crowd_sentiment", "injury",
                                    "form", "expert", "social"])

                # Gercek olasılıga gore sinyal yonu
                # start_price = crowd fiyati, true_prob = gercek
                price_gap = market.true_prob - market.start_price

                if source == "stats":
                    # Istatistik: gercege YAKIN sinyal
                    # Yuksek fan_bias = istatistik crowd'dan daha cok sapıyor
                    if price_gap > 0.05:
                        direction = "long"  # Crowd ucuz biçmiş, al
                    elif price_gap < -0.05:
                        direction = "short"  # Crowd pahalı biçmiş, sat
                    else:
                        direction = rng.choice(["long", "short"])

                    strength = min(0.9, abs(price_gap) * 3 + rng.uniform(0, 0.2))
                    confidence = 0.6 + rng.uniform(0, 0.3)
                    reasoning = f"Stats analysis: true_prob gap {price_gap:+.2f}"

                elif source == "crowd_sentiment":
                    # Crowd sentiment: CONTRARIAN sinyal
                    # Crowd hep yanlis yone gider (fan bias)
                    if market.fan_bias > 0.3:
                        # Yuksek fan bias = crowd'un tersi
                        direction = "short" if market.start_price > market.true_prob else "long"
                        strength = market.fan_bias * rng.uniform(0.5, 1.0)
                        confidence = 0.5 + market.fan_bias * 0.3
                        reasoning = f"Contrarian: fan_bias={market.fan_bias:.2f}, crowd overpriced"
                    else:
                        direction = rng.choice(["long", "short"])
                        strength = rng.uniform(0.2, 0.5)
                        confidence = rng.uniform(0.3, 0.5)
                        reasoning = "Crowd sentiment neutral"

                elif source == "injury":
                    # Sakatlık: yuksek impact, random timing
                    if rng.random() < 0.15:  # %15 ihtimal sakatlik haberi
                        direction = rng.choice(["long", "short"])
                        strength = rng.uniform(0.6, 0.9)
                        confidence = rng.uniform(0.6, 0.85)
                        reasoning = "Injury report: key player status change"
                    else:
                        continue

                elif source == "form":
                    # Son form: gercege yakin ama gecikmelii
                    # Resolution yaklastikca daha dogru
                    accuracy = min(0.8, 0.3 + (day / market.resolution_days) * 0.5)
                    if rng.random() < accuracy:
                        direction = "long" if market.final_outcome else "short"
                    else:
                        direction = "short" if market.final_outcome else "long"
                    strength = rng.uniform(0.3, 0.6)
                    confidence = accuracy * rng.uniform(0.5, 0.8)
                    reasoning = f"Recent form analysis (accuracy ~{accuracy:.0%})"

                elif source == "expert":
                    # Uzman analizi: tutarlı ama yavaş
                    if rng.random() < 0.65:  # %65 dogru
                        direction = "long" if price_gap > 0 else "short"
                    else:
                        direction = rng.choice(["long", "short"])
                    strength = rng.uniform(0.3, 0.5)
                    confidence = rng.uniform(0.5, 0.7)
                    reasoning = "Expert panel consensus"

                elif source == "social":
                    # Sosyal medya hype: contrarian
                    # Hype = fiyat sisirilmis = short
                    if market.fan_bias > 0.25 and rng.random() < 0.6:
                        direction = "short" if market.start_price > market.true_prob else "long"
                        strength = rng.uniform(0.4, 0.7)
                        confidence = rng.uniform(0.4, 0.6)
                        reasoning = f"Social media hype contrarian ({market.keywords[0]})"
                    else:
                        direction = rng.choice(["long", "short"])
                        strength = rng.uniform(0.2, 0.4)
                        confidence = rng.uniform(0.2, 0.4)
                        reasoning = "Social media noise"
                else:
                    continue

                hour = rng.randint(8, 22)
                signals.append(SportSignal(
                    day=day, hour=hour, source=source, direction=direction,
                    strength=strength, confidence=confidence, market_idx=midx,
                    reasoning=reasoning,
                ))

    # Major events (turnuva baslangıcları, buyuk maclar)
    major_sport_events = [
        (7, 14, "stats", "long", 0.7, 0.8, 0, "Chiefs playoff stats dominant"),
        (10, 18, "crowd_sentiment", "short", 0.8, 0.7, 4, "Celtics overhyped by Boston fans"),
        (12, 20, "stats", "short", 0.75, 0.85, 10, "NaVi HLTV stats declining"),
        (14, 15, "crowd_sentiment", "short", 0.85, 0.8, 15, "Sentinels mega-hyped, stats dont support"),
        (18, 12, "injury", "short", 0.8, 0.9, 7, "Lakers key player injured"),
        (21, 16, "stats", "long", 0.7, 0.75, 11, "FaZe scrim results leaked, looking strong"),
        (25, 10, "crowd_sentiment", "short", 0.7, 0.7, 11, "s1mple return rumors = crowd pump"),
        (30, 14, "expert", "long", 0.6, 0.7, 5, "Thunder analytics support #1 seed"),
        (35, 20, "social", "short", 0.75, 0.7, 22, "Haaland social media hype bubble"),
        (40, 18, "stats", "long", 0.8, 0.85, 18, "UFC upset statistics favor challenger"),
        (42, 14, "crowd_sentiment", "short", 0.7, 0.7, 6, "Wembanyama fan hype > actual DPOY stats"),
        (45, 12, "form", "long", 0.65, 0.75, 2, "Super Bowl scoring trends support over"),
        (48, 16, "stats", "long", 0.7, 0.8, 13, "G2 recent tournament form excellent"),
        (50, 10, "crowd_sentiment", "short", 0.8, 0.75, 20, "Man City UCL hype overblown"),
        (55, 14, "injury", "long", 0.7, 0.8, 17, "Makhachev opponent has injury concerns"),
        (60, 18, "stats", "short", 0.65, 0.7, 8, "Doncic usage rate declining"),
        (65, 12, "expert", "long", 0.6, 0.7, 14, "Vitality roster analysis supports #1"),
        (70, 16, "crowd_sentiment", "short", 0.75, 0.7, 23, "Liverpool unbeaten hype unsustainable"),
        (75, 10, "form", "long", 0.7, 0.8, 21, "Real Madrid consistent La Liga form"),
        (80, 14, "stats", "long", 0.65, 0.7, 0, "Chiefs advanced metrics still elite"),
    ]

    for args in major_sport_events:
        signals.append(SportSignal(*args))

    signals.sort(key=lambda s: (s.day, s.hour))
    return signals


# ============================================================
# PORTFOLIO & SCORING
# ============================================================

class SportPortfolio:
    def __init__(self, balance: float = 1000.0):
        self.initial = balance
        self.balance = balance
        self.positions: dict[int, dict] = {}
        self.trades: list[dict] = []
        self.equity_history: list[float] = [balance]

    def equity(self):
        return self.balance + sum(p["shares"] * p["price"] for p in self.positions.values())

    def open(self, idx, market, side, amount, price, reason, day, source):
        if idx in self.positions or amount < 3.0 or amount > self.balance:
            return False
        if price <= 0.02 or price >= 0.98:
            return False
        self.balance -= amount
        self.positions[idx] = {
            "market": market, "side": side, "entry": price, "price": price,
            "shares": amount / price, "amount": amount, "reason": reason,
            "day": day, "peak_pnl_pct": 0.0, "source": source,
        }
        return True

    def close(self, idx, price, reason, day):
        if idx not in self.positions:
            return None
        p = self.positions.pop(idx)
        proceeds = price * p["shares"]
        pnl = proceeds - p["amount"]
        pnl_pct = (pnl / p["amount"]) * 100 if p["amount"] > 0 else 0
        self.balance += proceeds
        trade = {
            "market": p["market"].question, "side": p["side"],
            "entry": p["entry"], "exit": price, "pnl": pnl, "pnl_pct": pnl_pct,
            "reason": reason, "days_held": day - p["day"],
            "category": p["market"].category, "source": p["source"],
            "fan_bias": p["market"].fan_bias,
        }
        self.trades.append(trade)
        return trade


def sport_bayesian_score(signals, weights):
    log_odds = 0.0
    for s in signals:
        w = weights.get(s.source, 0.1)
        if s.direction == "long":
            p = 0.5 + s.strength * 0.4
        else:
            p = 0.5 - s.strength * 0.4
        p = 0.5 * (1 - s.confidence) + p * s.confidence
        p = max(0.05, min(0.95, p))
        log_odds += w * math.log(p / (1 - p))
    combined = 1.0 / (1.0 + math.exp(-max(-20, min(20, log_odds))))
    return (combined - 0.5) * 2.0


# ============================================================
# SPOR BOT PROFİLLERİ
# ============================================================

SPORT_BOT_WEIGHTS = {
    "StatsBot": {
        "stats": 0.40, "crowd_sentiment": 0.20, "injury": 0.15,
        "form": 0.10, "expert": 0.10, "social": 0.05,
    },
    "ContrarianBot": {
        "stats": 0.15, "crowd_sentiment": 0.40, "injury": 0.10,
        "form": 0.10, "expert": 0.10, "social": 0.15,
    },
    "FormBot": {
        "stats": 0.20, "crowd_sentiment": 0.10, "injury": 0.20,
        "form": 0.35, "expert": 0.10, "social": 0.05,
    },
    "ExpertBot": {
        "stats": 0.20, "crowd_sentiment": 0.10, "injury": 0.15,
        "form": 0.15, "expert": 0.35, "social": 0.05,
    },
    "SocialHunter": {
        "stats": 0.10, "crowd_sentiment": 0.30, "injury": 0.10,
        "form": 0.10, "expert": 0.05, "social": 0.35,
    },
}


def run_sport_sim(seed: int = 42, verbose: bool = False):
    """Spor/esports simulasyonu."""
    rng = random.Random(seed)
    signals = generate_sport_signals(seed)
    pf = SportPortfolio(1000.0)

    # Koalisyon: 5 bot oylama
    buffers: dict[str, dict[int, list[SportSignal]]] = {name: {} for name in SPORT_BOT_WEIGHTS}
    bot_pnl: dict[str, list[float]] = {name: [] for name in SPORT_BOT_WEIGHTS}

    price_state: dict[int, float] = {}
    current_day = 0
    max_day = 90
    entries = 0
    filtered = 0

    for signal in signals:
        if signal.day > max_day:
            break

        while current_day < signal.day:
            current_day += 1

            for idx, pos in list(pf.positions.items()):
                m = pos["market"]
                p = pos["price"]
                vol = m.volatility * p * (1 - p)
                noise = rng.gauss(0, vol)

                # Resolution yaklasirken convergence
                days_left = m.resolution_days - current_day
                if days_left <= 0:
                    # RESOLVED
                    final_p = 0.95 if m.final_outcome else 0.05
                    if pos["side"] == "NO":
                        final_p = 1 - final_p
                    trade = pf.close(idx, final_p, "resolved", current_day)
                    if trade:
                        for name in bot_pnl:
                            bot_pnl[name].append(trade["pnl"])
                    continue
                elif days_left <= 5:
                    target = m.true_prob + (0.1 if m.final_outcome else -0.1) * rng.uniform(0.5, 1)
                    noise += (target - p) * 0.15

                new_p = max(0.01, min(0.99, p + noise))
                pos["price"] = new_p
                pnl_pct = ((new_p - pos["entry"]) / pos["entry"]) * 100
                pos["peak_pnl_pct"] = max(pos.get("peak_pnl_pct", 0), pnl_pct)

                # Exit rules
                close_reason = None
                if pnl_pct <= -25.0:
                    close_reason = "stop_loss"
                elif pnl_pct >= 50.0:
                    close_reason = "take_profit"
                elif pos.get("peak_pnl_pct", 0) >= 15.0:
                    if pos["peak_pnl_pct"] - pnl_pct >= 10.0:
                        close_reason = "trailing"
                # Spor: max hold = resolution'a kadar (hızlı çözülür)
                if not close_reason and (current_day - pos["day"]) >= min(m.resolution_days, 21):
                    close_reason = "max_hold"

                if close_reason:
                    trade = pf.close(idx, new_p, close_reason, current_day)
                    if trade:
                        for name in bot_pnl:
                            bot_pnl[name].append(trade["pnl"])

            # Signal decay (spor: 5 gun)
            for bot_name in buffers:
                for midx in list(buffers[bot_name].keys()):
                    buffers[bot_name][midx] = [
                        s for s in buffers[bot_name][midx]
                        if current_day - s.day <= 5
                    ]
                    if not buffers[bot_name][midx]:
                        del buffers[bot_name][midx]

            pf.equity_history.append(pf.equity())

        # Sinyali tum botlara dagit
        midx = signal.market_idx
        if midx >= len(SPORT_MARKETS):
            continue
        market = SPORT_MARKETS[midx]

        for bot_name in SPORT_BOT_WEIGHTS:
            if midx not in buffers[bot_name]:
                buffers[bot_name][midx] = []
            buffers[bot_name][midx].append(signal)

        # Market fiyati
        if midx in pf.positions:
            mkt_price = pf.positions[midx]["price"]
        elif midx in price_state:
            mkt_price = price_state[midx]
        else:
            mkt_price = market.start_price + rng.gauss(0, 0.02)
            mkt_price = max(0.02, min(0.98, mkt_price))
            price_state[midx] = mkt_price

        # === 5 BOT OYLAMA ===
        votes_yes = 0
        votes_no = 0
        votes_hold = 0
        total_edge = 0
        total_size = 0
        n_voters = 0

        for bot_name, weights in SPORT_BOT_WEIGHTS.items():
            buf = buffers[bot_name].get(midx, [])
            if not buf:
                continue

            score = sport_bayesian_score(buf, weights)
            if score > 0:
                our_prob = 0.5 + score / 2
                shrunk = mkt_price * 0.55 + our_prob * 0.45
                edge = shrunk - mkt_price
                side = "YES"
                bp = mkt_price
            else:
                our_prob = 0.5 + score / 2
                np_ = 1 - mkt_price
                shrunk = np_ * 0.55 + (1 - our_prob) * 0.45
                edge = shrunk - np_
                side = "NO"
                bp = np_

            # Fan bias bonusu: yuksek fan_bias = daha fazla edge
            edge_with_bias = edge * (1 + market.fan_bias * 0.5)

            if edge_with_bias > 0.02:
                if side == "YES":
                    votes_yes += 1
                else:
                    votes_no += 1
                total_edge += edge_with_bias
                kelly = edge_with_bias / (1 - bp) if bp < 0.99 else 0
                total_size += min(0.08, kelly * 0.3)
                n_voters += 1
            else:
                votes_hold += 1

        total_votes = votes_yes + votes_no + votes_hold
        if total_votes == 0:
            continue

        # Consensus
        if votes_yes > votes_no:
            consensus = votes_yes / total_votes
            action = "YES"
        elif votes_no > votes_yes:
            consensus = votes_no / total_votes
            action = "NO"
        else:
            continue

        if consensus < 0.50 or n_voters < 2:
            filtered += 1
            continue

        # === ENTRY ===
        if midx not in pf.positions and len(pf.positions) < 15:
            buy_price = mkt_price if action == "YES" else (1 - mkt_price)
            avg_edge = total_edge / n_voters
            avg_size = total_size / n_voters

            # Fan bias bonusu pozisyon boyutuna
            bias_mult = 1 + market.fan_bias * 0.5
            # Consensus bonusu
            cons_mult = 1 + max(0, consensus - 0.6) * 2
            final_size = avg_size * bias_mult * cons_mult
            final_size = max(0.02, min(0.12, final_size))

            amount = pf.balance * final_size
            slippage = rng.uniform(0.005, 0.015)
            adj_price = min(0.98, buy_price * (1 + slippage))

            if amount >= 3.0 and pf.open(midx, market, action, amount, adj_price,
                                          signal.reasoning, current_day, signal.source):
                entries += 1
                if verbose:
                    icon = "+" if action == "YES" else "-"
                    print(f"  Day {current_day:2d} | {icon} {action:3s} ${amount:6.1f} @ {adj_price:.3f} | "
                          f"edge={avg_edge:.4f} bias={market.fan_bias:.2f} cons={consensus:.0%} | "
                          f"[{market.category:8s}] {market.question[:35]}")

    # Kalan pozisyonlari kapat
    for idx in list(pf.positions.keys()):
        pos = pf.positions[idx]
        m = pos["market"]
        if current_day >= m.resolution_days:
            fp = 0.95 if m.final_outcome else 0.05
            if pos["side"] == "NO": fp = 1 - fp
        else:
            fp = pos["price"]
        pf.close(idx, fp, "sim_end", max_day)

    # ============================================================
    # SONUCLAR
    # ============================================================

    trades = pf.trades
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total_pnl = sum(t["pnl"] for t in trades)
    roi = (total_pnl / 1000) * 100

    peak = 1000; dd = 0
    for eq in pf.equity_history:
        peak = max(peak, eq); d = (peak - eq) / peak * 100; dd = max(dd, d)

    if len(pf.equity_history) > 1:
        dr = [(pf.equity_history[i] - pf.equity_history[i-1]) / pf.equity_history[i-1]
              for i in range(1, len(pf.equity_history))]
        sharpe = (statistics.mean(dr) / statistics.stdev(dr)) * math.sqrt(252) if dr and statistics.stdev(dr) > 0 else 0
    else:
        sharpe = 0

    cat_pnl = {}
    for t in trades:
        cat_pnl.setdefault(t["category"], []).append(t)

    # Fan bias analysis
    high_bias = [t for t in trades if t.get("fan_bias", 0) >= 0.3]
    low_bias = [t for t in trades if t.get("fan_bias", 0) < 0.3]

    return {
        "roi": roi, "pnl": total_pnl, "dd": dd, "sharpe": sharpe,
        "trades": len(trades), "wr": len(wins)/max(len(trades),1)*100,
        "cat_pnl": cat_pnl, "high_bias": high_bias, "low_bias": low_bias,
        "entries": entries, "filtered": filtered,
        "wins": len(wins), "losses": len(losses),
        "all_trades": trades,
    }


# ============================================================
# ANA
# ============================================================

def main(verbose=False, seed=42):
    print("\n" + "=" * 90)
    print("  🎮 SPOR/ESPORTS SİMÜLASYONU")
    print("  5 Bot Koalisyon | CS2, NFL, NBA, UFC, Valorant, Futbol")
    print(f"  90 Gün | $1,000 | Seed: {seed}")
    print("=" * 90)

    # === TEK SEED DETAYLI ===
    r = run_sport_sim(seed=seed, verbose=verbose)

    print(f"""
  Baslangic:          $1,000.00
  Final:              ${1000 + r['pnl']:,.2f}
  Total P&L:          ${r['pnl']:+,.2f} ({r['roi']:+.1f}%)
  Aylik Getiri:       {r['roi']/3:+.1f}%/ay
  Yillik (bilesik):   ~{((1+r['roi']/100/3)**12-1)*100:+.0f}%
  {'─'*60}
  Total Trades:       {r['trades']}
  Winning:            {r['wins']} ({r['wr']:.0f}%)
  Losing:             {r['losses']}
  Max Drawdown:       {r['dd']:.1f}%
  Sharpe Ratio:       {r['sharpe']:+.2f}
  Filtrelenen:        {r['filtered']} sinyal (dusuk consensus)""")

    if r["all_trades"]:
        wt = [t for t in r["all_trades"] if t["pnl"] > 0]
        lt = [t for t in r["all_trades"] if t["pnl"] <= 0]
        if wt:
            gw = sum(t["pnl"] for t in wt)
            gl = abs(sum(t["pnl"] for t in lt)) if lt else 1
            print(f"  Profit Factor:      {gw/gl:.2f}")
            print(f"  Avg Win:            ${statistics.mean([t['pnl'] for t in wt]):+.2f}")
        if lt:
            print(f"  Avg Loss:           ${statistics.mean([t['pnl'] for t in lt]):+.2f}")
        print(f"  Best Trade:         ${max(t['pnl'] for t in r['all_trades']):+.2f}")
        print(f"  Worst Trade:        ${min(t['pnl'] for t in r['all_trades']):+.2f}")

    # Kategori bazli
    print(f"\n  {'─'*60}")
    print(f"  KATEGORI BAZLI P&L:")
    for cat, trades in sorted(r["cat_pnl"].items(), key=lambda x: sum(t["pnl"] for t in x[1]), reverse=True):
        pnl = sum(t["pnl"] for t in trades)
        w = len([t for t in trades if t["pnl"] > 0])
        wr = w / len(trades) * 100
        avg_bias = statistics.mean([t.get("fan_bias", 0) for t in trades])
        print(f"    {cat:12s} | {len(trades):2d} trades | WR: {wr:4.0f}% | ${pnl:+8.2f} | fan_bias: {avg_bias:.2f}")

    # Fan bias analizi
    print(f"\n  {'─'*60}")
    print(f"  FAN BIAS ANALIZI (duygusal crowd = daha cok edge?):")
    if r["high_bias"]:
        hb_pnl = sum(t["pnl"] for t in r["high_bias"])
        hb_wr = len([t for t in r["high_bias"] if t["pnl"] > 0]) / len(r["high_bias"]) * 100
        print(f"    Yuksek Bias (>0.30): {len(r['high_bias'])} trade | WR: {hb_wr:.0f}% | ${hb_pnl:+.2f}")
    if r["low_bias"]:
        lb_pnl = sum(t["pnl"] for t in r["low_bias"])
        lb_wr = len([t for t in r["low_bias"] if t["pnl"] > 0]) / len(r["low_bias"]) * 100
        print(f"    Dusuk Bias (<0.30):  {len(r['low_bias'])} trade | WR: {lb_wr:.0f}% | ${lb_pnl:+.2f}")

    # === 10 SEED KARSILASTIRMA: SPOR vs JEOPOLITIK ===
    print("\n" + "=" * 90)
    print("  🏆 SPOR vs JEOPOLİTİK: 10 SEED KARSILASTIRMA")
    print("=" * 90)

    seeds = [42, 123, 777, 1337, 2024, 3141, 5555, 8888, 9999, 31415]
    sport_results = []
    geo_results = []

    for s in seeds:
        sr = run_sport_sim(seed=s)
        sport_results.append(sr)

        import io, sys
        old = sys.stdout; sys.stdout = io.StringIO()
        from simulate_coalition_v2 import run_v2
        gr = run_v2(verbose=False, seed=s)
        sys.stdout = old
        geo_results.append(gr)

    print(f"\n  {'Seed':>8s} | {'Spor ROI':>9s} | {'Spor DD':>7s} | {'Geo ROI':>9s} | {'Geo DD':>7s} | {'Fark':>8s}")
    print(f"  {'-'*8}-+-{'-'*9}-+-{'-'*7}-+-{'-'*9}-+-{'-'*7}-+-{'-'*8}")
    for i, s in enumerate(seeds):
        sr = sport_results[i]
        gr = geo_results[i]
        fark = sr["roi"] - gr["roi"]
        print(f"  {s:8d} | {sr['roi']:+7.1f}% | {sr['dd']:5.1f}% | {gr['roi']:+7.1f}% | {gr['dd']:5.1f}% | {fark:+6.1f}%")

    s_rois = [r["roi"] for r in sport_results]
    g_rois = [r["roi"] for r in geo_results]
    s_dds = [r["dd"] for r in sport_results]
    g_dds = [r["dd"] for r in geo_results]

    print(f"  {'─'*60}")
    print(f"  {'ORT':>8s} | {statistics.mean(s_rois):+7.1f}% | {statistics.mean(s_dds):5.1f}% | "
          f"{statistics.mean(g_rois):+7.1f}% | {statistics.mean(g_dds):5.1f}% | "
          f"{statistics.mean(s_rois)-statistics.mean(g_rois):+6.1f}%")

    s_wins = sum(1 for i in range(10) if sport_results[i]["roi"] > geo_results[i]["roi"])
    s_profitable = sum(1 for r in sport_results if r["roi"] > 0)
    g_profitable = sum(1 for r in geo_results if r["roi"] > 0)

    # === KARMA (SPOR + GEO BIRLIKTE) ===
    # $500 spor + $500 geo
    print(f"\n  {'─'*60}")
    print(f"  KARMA STRATEJI: $500 Spor + $500 Jeopolitik")
    karma_rois = []
    for i in range(10):
        # Her biri $500 ile yarı yarıya
        karma_pnl = sport_results[i]["pnl"] * 0.5 + geo_results[i]["pnl"] * 0.5
        karma_roi = (karma_pnl / 1000) * 100
        karma_rois.append(karma_roi)

    print(f"  Karma Ort ROI:   {statistics.mean(karma_rois):+.1f}%")
    print(f"  Spor Ort ROI:    {statistics.mean(s_rois):+.1f}%")
    print(f"  Geo Ort ROI:     {statistics.mean(g_rois):+.1f}%")

    print(f"""
  {'─'*60}
  VERDIKT:

  Spor: {statistics.mean(s_rois):+.1f}% ort ROI | {s_profitable}/10 karli | DD: {statistics.mean(s_dds):.1f}%
  Geo:  {statistics.mean(g_rois):+.1f}% ort ROI | {g_profitable}/10 karli | DD: {statistics.mean(g_dds):.1f}%

  Spor {s_wins}/10 seed'de jeopolitigi gecti

  Karma ($500+$500): {statistics.mean(karma_rois):+.1f}% → iki dunyadan da faydalanir
""")

    print("=" * 90)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--seed", "-s", type=int, default=42)
    args = parser.parse_args()
    main(verbose=args.verbose, seed=args.seed)
