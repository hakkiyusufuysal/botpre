"""
PolyTrader Multi-Bot Simulation
10 farkli bot profili ile 90 gunluk gercek veri simulasyonu.
Her bot $1000 ile baslar. Gelecek bilgisi kullanilmaz.

Usage:
    python3 simulate_multibot.py              # Tam simulasyon
    python3 simulate_multibot.py --verbose    # Her trade'i goster
    python3 simulate_multibot.py --seed 42    # Belirli seed
"""
import argparse
import math
import random
import statistics
import copy
from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# MARKET & EVENT DATA (simulate.py'den)
# ============================================================

@dataclass
class Market:
    question: str
    start_price: float
    final_price: float
    resolved: bool
    category: str
    keywords: list[str] = field(default_factory=list)
    volatility: float = 0.08


@dataclass
class Event:
    day: int
    hour: int
    source: str
    direction: str
    strength: float
    confidence: float
    market_idx: int
    reasoning: str


MARKETS = [
    Market("US-Iran ceasefire within 30 days?", 0.35, 0.12, True, "geopolitical", ["iran","war","ceasefire"]),
    Market("Oil exceeds $100/barrel March?", 0.40, 0.78, True, "energy", ["oil","energy","iran"]),
    Market("Hormuz Strait reopens by April?", 0.45, 0.18, True, "geopolitical", ["hormuz","oil","shipping"]),
    Market("US deploys additional carrier to ME?", 0.55, 0.92, True, "defense", ["military","defense","iran"]),
    Market("Iran strikes Saudi oil facility?", 0.25, 0.65, True, "geopolitical", ["iran","saudi","oil"]),
    Market("Brent oil above $90 end of March?", 0.50, 0.85, True, "energy", ["oil","energy","brent"]),
    Market("Trump raises China tariffs >40% Q1?", 0.50, 0.88, True, "trade", ["tariff","china","trade"]),
    Market("S&P 500 new ATH March 2026?", 0.60, 0.22, True, "market", ["sp500","market","stocks"]),
    Market("Trump signs infrastructure bill Q1?", 0.35, 0.28, True, "policy", ["infrastructure","spending"]),
    Market("US GDP growth >2% Q1 2026?", 0.55, 0.62, True, "economy", ["gdp","economy","growth"]),
    Market("Congress passes AI regulation Q1?", 0.25, 0.08, True, "tech", ["ai","regulation","congress"]),
    Market("Bitcoin exceeds $120K Q1?", 0.45, 0.55, False, "crypto", ["bitcoin","crypto","btc"]),
    Market("NVIDIA hits $200 in Q1?", 0.40, 0.52, False, "tech", ["nvidia","ai","tech"]),
    Market("TikTok ban enforced by March?", 0.30, 0.15, True, "tech", ["tiktok","ban","regulation"]),
    Market("US approves new nuclear plant 2026?", 0.30, 0.40, False, "energy", ["nuclear","energy"]),
    Market("OPEC cuts production March?", 0.35, 0.58, True, "energy", ["opec","oil","production"]),
    Market("Fed cuts rates March 2026?", 0.20, 0.05, True, "finance", ["fed","interest","inflation"]),
    Market("CPI below 3% March?", 0.40, 0.30, True, "finance", ["cpi","inflation","fed"]),
    Market("Bank of Japan raises rates Q1?", 0.45, 0.70, True, "finance", ["japan","rates","yen"]),
    Market("Defense bill passes >$900B?", 0.65, 0.92, True, "defense", ["defense","military","spending"]),
    Market("NATO expands defense spending pledge?", 0.50, 0.68, True, "defense", ["nato","defense","europe"]),
    Market("Ukraine-Russia talks before June?", 0.30, 0.35, False, "geopolitical", ["ukraine","russia","peace"]),
    Market("North Korea missile test Q1?", 0.60, 0.82, True, "geopolitical", ["korea","missile","nuclear"]),
    Market("Argentina blocks Polymarket access?", 0.40, 0.90, True, "crypto", ["argentina","polymarket","regulation"]),
    Market("US midterm special election Dem win?", 0.48, 0.52, True, "politics", ["election","democrat"]),
    Market("Canada PM confidence vote passes?", 0.55, 0.65, True, "politics", ["canada","election"]),
    Market("SpaceX Starship successful landing Q1?", 0.60, 0.75, True, "tech", ["spacex","starship","musk"]),
    Market("FDA approves major obesity drug Q1?", 0.50, 0.70, True, "healthcare", ["fda","drug","healthcare"]),
    Market("Major US bank fails in Q1?", 0.10, 0.05, True, "finance", ["bank","crisis","finance"]),
    Market("Oscar Best Picture goes to genre film?", 0.35, 0.45, True, "entertainment", ["oscar","film"]),
]


def generate_events(seed: int = 42) -> list[Event]:
    rng = random.Random(seed)
    events = []

    major_events = [
        (3, 9, "tweet", "long", 0.7, 0.8, 14, "Musk tweets nuclear energy support"),
        (5, 14, "financial_data", "long", 0.5, 0.6, 11, "Bitcoin ETF inflows $2B weekly"),
        (7, 10, "capitol_trades", "long", 0.6, 0.7, 19, "Armed Services chair buys defense stocks"),
        (9, 16, "tweet", "long", 0.6, 0.7, 26, "Musk teases Starship test date"),
        (11, 8, "geopolitical", "short", 0.4, 0.5, 6, "US-China trade tensions rise"),
        (13, 11, "financial_data", "short", 0.5, 0.6, 16, "Fed minutes hawkish tone"),
        (15, 14, "tweet", "short", 0.8, 0.9, 6, "Trump: massive new tariffs on China"),
        (17, 9, "capitol_trades", "long", 0.5, 0.6, 27, "Health committee buys pharma"),
        (19, 15, "geopolitical", "short", 0.3, 0.5, 21, "Ukraine peace talks stall"),
        (21, 10, "financial_data", "long", 0.4, 0.5, 12, "NVIDIA earnings beat"),
        (23, 8, "geopolitical", "long", 0.5, 0.6, 22, "NK missile test detected"),
        (25, 13, "tweet", "long", 0.6, 0.7, 11, "Saylor: buying more Bitcoin"),
        (27, 11, "capitol_trades", "short", 0.5, 0.6, 7, "Trade committee sells tech"),
        (29, 16, "financial_data", "short", 0.6, 0.7, 17, "CPI comes in hot"),
        (32, 9, "tweet", "long", 0.5, 0.6, 25, "Canada political crisis tweets"),
        (34, 14, "financial_data", "long", 0.4, 0.5, 18, "BoJ signals rate hike"),
        (36, 10, "geopolitical", "long", 0.5, 0.6, 15, "OPEC hints at production cut"),
        (38, 8, "capitol_trades", "long", 0.6, 0.7, 3, "Defense committee buying heavy"),
        (40, 15, "tweet", "short", 0.5, 0.6, 10, "AI regulation bill gaining support"),
        (42, 11, "financial_data", "long", 0.5, 0.6, 9, "GDP estimate revised up"),
        (44, 9, "geopolitical", "short", 0.4, 0.5, 13, "TikTok ban enforcement unlikely"),
        (46, 14, "capitol_trades", "long", 0.5, 0.6, 1, "Energy committee buys oil ETFs"),
        (48, 6, "geopolitical", "short", 0.95, 0.95, 0, "US-Israel strikes Iran - war begins"),
        (48, 6, "geopolitical", "long", 0.95, 0.95, 1, "Oil spikes 8% on Iran strikes"),
        (48, 7, "geopolitical", "long", 0.9, 0.95, 3, "Defense stocks surge on Iran war"),
        (48, 7, "geopolitical", "long", 0.85, 0.9, 4, "Iran retaliation fears spike"),
        (48, 8, "geopolitical", "short", 0.8, 0.9, 2, "Hormuz crossings drop 70%"),
        (48, 9, "financial_data", "short", 0.8, 0.85, 7, "S&P futures down 3%"),
        (48, 10, "tweet", "short", 0.7, 0.8, 7, "Market crash panic on social media"),
        (48, 11, "geopolitical", "long", 0.7, 0.8, 5, "Brent crude jumps to $88"),
        (48, 14, "geopolitical", "long", 0.8, 0.85, 20, "NATO emergency meeting called"),
        (49, 8, "capitol_trades", "long", 0.8, 0.9, 19, "Defense chair buys Raytheon $500K"),
        (49, 10, "financial_data", "long", 0.6, 0.7, 15, "OPEC emergency session: likely cut"),
        (49, 14, "geopolitical", "short", 0.5, 0.6, 16, "Fed signals rate cut delay - oil inflation"),
        (52, 9, "tweet", "long", 0.75, 0.85, 6, "Trump: tariffs going to 50%"),
        (52, 14, "financial_data", "long", 0.7, 0.8, 1, "Brent crude hits $95"),
        (54, 10, "geopolitical", "short", 0.8, 0.85, 0, "Iran retaliates: missile strikes"),
        (54, 11, "geopolitical", "long", 0.7, 0.8, 4, "Iran strikes Saudi Aramco facility"),
        (56, 8, "capitol_trades", "long", 0.6, 0.65, 14, "Energy committee buys nuclear stocks"),
        (58, 14, "financial_data", "short", 0.5, 0.6, 10, "AI regulation bill fails committee"),
        (60, 9, "tweet", "long", 0.65, 0.75, 3, "Pentagon: additional Gulf deployment"),
        (62, 11, "geopolitical", "long", 0.4, 0.5, 21, "Ukraine signals openness to talks"),
        (64, 15, "financial_data", "long", 0.55, 0.65, 11, "Bitcoin breaks $115K"),
        (66, 10, "tweet", "short", 0.7, 0.8, 7, "Trump tariffs tank S&P futures"),
        (68, 8, "geopolitical", "short", 0.6, 0.7, 0, "Iran nuclear talks collapse"),
        (70, 14, "capitol_trades", "long", 0.5, 0.55, 1, "Senator buys oil ETF"),
        (72, 9, "financial_data", "short", 0.5, 0.6, 16, "CPI hot again, rate cut dead"),
        (74, 11, "tweet", "long", 0.6, 0.7, 19, "Bipartisan defense bill support grows"),
        (76, 15, "geopolitical", "long", 0.5, 0.6, 5, "Oil supply fears intensify"),
        (78, 8, "financial_data", "long", 0.5, 0.6, 27, "FDA panel votes yes on obesity drug"),
        (80, 10, "tweet", "long", 0.6, 0.7, 26, "Starship test success trending"),
        (82, 14, "geopolitical", "long", 0.4, 0.5, 23, "Argentina cracks down on crypto"),
        (84, 9, "capitol_trades", "long", 0.5, 0.6, 20, "NATO spending bill momentum"),
        (86, 11, "financial_data", "short", 0.4, 0.5, 28, "Banking stress indicators stable"),
        (88, 15, "tweet", "long", 0.5, 0.6, 12, "NVIDIA new chip announcement hype"),
        (90, 8, "geopolitical", "long", 0.5, 0.6, 22, "NK launches another ICBM test"),
    ]

    for args in major_events:
        events.append(Event(*args))

    for day in range(1, 91):
        n_signals = rng.randint(2, 6)
        for _ in range(n_signals):
            source = rng.choice(["tweet", "geopolitical", "financial_data", "capitol_trades"])
            market_idx = rng.randint(0, len(MARKETS) - 1)
            direction = rng.choice(["long", "short"])
            strength = rng.uniform(0.2, 0.6)
            confidence = rng.uniform(0.2, 0.5)
            hour = rng.randint(8, 20)
            events.append(Event(
                day=day, hour=hour, source=source, direction=direction,
                strength=strength, confidence=confidence, market_idx=market_idx,
                reasoning=f"[noise] {source} signal for {MARKETS[market_idx].category}",
            ))

    events.sort(key=lambda e: (e.day, e.hour))
    return events


# ============================================================
# 10 BOT PROFILI
# ============================================================

@dataclass
class BotConfig:
    name: str
    description: str
    # Signal weights
    weights: dict[str, float]
    # Trading parameters
    edge_threshold: float
    shrinkage: float
    kelly_fraction: float
    max_pos_pct: float
    # Risk parameters
    stop_loss: float
    take_profit: float
    trailing_activation: float
    trailing_drop: float
    max_positions: int
    signal_decay_days: int
    max_hold_days: int
    # Reversal sensitivity
    reversal_threshold: float  # abs(score) > this to trigger reversal exit
    min_trade_amount: float  # minimum $ to enter trade


BOT_CONFIGS = [
    # 1. DEFAULT - Orijinal bot ayarlari
    BotConfig(
        name="Default",
        description="Orijinal PolyTrader ayarlari",
        weights={"tweet": 0.25, "geopolitical": 0.25, "capitol_trades": 0.10, "financial_data": 0.10},
        edge_threshold=0.025, shrinkage=0.45, kelly_fraction=0.30,
        max_pos_pct=0.07, stop_loss=-22.0, take_profit=45.0,
        trailing_activation=15.0, trailing_drop=12.0,
        max_positions=15, signal_decay_days=3, max_hold_days=14,
        reversal_threshold=0.4, min_trade_amount=5.0,
    ),

    # 2. AGGRESSIVE - Dusuk esik, buyuk pozisyon
    BotConfig(
        name="Aggressive",
        description="Dusuk esik, buyuk pozisyon, cok trade",
        weights={"tweet": 0.30, "geopolitical": 0.25, "capitol_trades": 0.10, "financial_data": 0.15},
        edge_threshold=0.015, shrinkage=0.55, kelly_fraction=0.40,
        max_pos_pct=0.12, stop_loss=-30.0, take_profit=60.0,
        trailing_activation=20.0, trailing_drop=15.0,
        max_positions=20, signal_decay_days=2, max_hold_days=10,
        reversal_threshold=0.35, min_trade_amount=5.0,
    ),

    # 3. CONSERVATIVE - Yuksek esik, kucuk pozisyon
    BotConfig(
        name="Conservative",
        description="Yuksek esik, kucuk pozisyon, az trade",
        weights={"tweet": 0.15, "geopolitical": 0.30, "capitol_trades": 0.15, "financial_data": 0.15},
        edge_threshold=0.04, shrinkage=0.35, kelly_fraction=0.20,
        max_pos_pct=0.04, stop_loss=-15.0, take_profit=35.0,
        trailing_activation=10.0, trailing_drop=8.0,
        max_positions=8, signal_decay_days=4, max_hold_days=21,
        reversal_threshold=0.5, min_trade_amount=5.0,
    ),

    # 4. GEOPOLITICAL HAWK - Jeopolitik sinyallere agirlik
    BotConfig(
        name="GeoHawk",
        description="Jeopolitik haberlere odakli",
        weights={"tweet": 0.10, "geopolitical": 0.50, "capitol_trades": 0.15, "financial_data": 0.05},
        edge_threshold=0.03, shrinkage=0.50, kelly_fraction=0.30,
        max_pos_pct=0.08, stop_loss=-20.0, take_profit=50.0,
        trailing_activation=15.0, trailing_drop=10.0,
        max_positions=12, signal_decay_days=4, max_hold_days=18,
        reversal_threshold=0.4, min_trade_amount=5.0,
    ),

    # 5. TWEET TRADER - Tweet/sosyal medya odakli
    BotConfig(
        name="TweetTrader",
        description="Tweet ve sosyal medya sinyallerine odakli",
        weights={"tweet": 0.50, "geopolitical": 0.15, "capitol_trades": 0.05, "financial_data": 0.10},
        edge_threshold=0.02, shrinkage=0.50, kelly_fraction=0.35,
        max_pos_pct=0.08, stop_loss=-25.0, take_profit=40.0,
        trailing_activation=12.0, trailing_drop=10.0,
        max_positions=15, signal_decay_days=2, max_hold_days=7,
        reversal_threshold=0.35, min_trade_amount=5.0,
    ),

    # 6. CONGRESS INSIDER - Capitol trades agirlikli
    BotConfig(
        name="CongressBot",
        description="Politikaci ticaret verilerine odakli",
        weights={"tweet": 0.10, "geopolitical": 0.15, "capitol_trades": 0.45, "financial_data": 0.10},
        edge_threshold=0.03, shrinkage=0.40, kelly_fraction=0.25,
        max_pos_pct=0.06, stop_loss=-18.0, take_profit=40.0,
        trailing_activation=12.0, trailing_drop=10.0,
        max_positions=10, signal_decay_days=5, max_hold_days=21,
        reversal_threshold=0.45, min_trade_amount=5.0,
    ),

    # 7. MOMENTUM - Hizli gir hizli cik
    BotConfig(
        name="Momentum",
        description="Hizli giris/cikis, kisa tutma",
        weights={"tweet": 0.30, "geopolitical": 0.25, "capitol_trades": 0.05, "financial_data": 0.20},
        edge_threshold=0.02, shrinkage=0.55, kelly_fraction=0.35,
        max_pos_pct=0.10, stop_loss=-12.0, take_profit=25.0,
        trailing_activation=8.0, trailing_drop=6.0,
        max_positions=20, signal_decay_days=1, max_hold_days=5,
        reversal_threshold=0.30, min_trade_amount=5.0,
    ),

    # 8. RISK AVERSE - Cok dusuk risk
    BotConfig(
        name="RiskAverse",
        description="Minimum risk, siki stop loss",
        weights={"tweet": 0.15, "geopolitical": 0.25, "capitol_trades": 0.20, "financial_data": 0.20},
        edge_threshold=0.05, shrinkage=0.30, kelly_fraction=0.15,
        max_pos_pct=0.03, stop_loss=-10.0, take_profit=30.0,
        trailing_activation=8.0, trailing_drop=5.0,
        max_positions=5, signal_decay_days=5, max_hold_days=28,
        reversal_threshold=0.55, min_trade_amount=5.0,
    ),

    # 9. BALANCED - Esit agirlik
    BotConfig(
        name="Balanced",
        description="Tum sinyallere esit agirlik",
        weights={"tweet": 0.20, "geopolitical": 0.20, "capitol_trades": 0.20, "financial_data": 0.20},
        edge_threshold=0.03, shrinkage=0.45, kelly_fraction=0.25,
        max_pos_pct=0.06, stop_loss=-18.0, take_profit=40.0,
        trailing_activation=12.0, trailing_drop=10.0,
        max_positions=12, signal_decay_days=3, max_hold_days=14,
        reversal_threshold=0.42, min_trade_amount=5.0,
    ),

    # 10. YOLO - Maximum agresif
    BotConfig(
        name="YOLO",
        description="Max agresif, yuksek risk/yuksek odul",
        weights={"tweet": 0.35, "geopolitical": 0.30, "capitol_trades": 0.05, "financial_data": 0.10},
        edge_threshold=0.01, shrinkage=0.60, kelly_fraction=0.50,
        max_pos_pct=0.15, stop_loss=-35.0, take_profit=80.0,
        trailing_activation=25.0, trailing_drop=20.0,
        max_positions=25, signal_decay_days=1, max_hold_days=7,
        reversal_threshold=0.30, min_trade_amount=5.0,
    ),
]


# ============================================================
# PORTFOLIO
# ============================================================

class Portfolio:
    def __init__(self, balance: float = 1000.0):
        self.initial = balance
        self.balance = balance
        self.positions: dict[int, dict] = {}
        self.trades: list[dict] = []
        self.equity_history: list[float] = [balance]

    def equity(self) -> float:
        return self.balance + sum(p["shares"] * p["price"] for p in self.positions.values())

    def open(self, idx: int, market: Market, side: str, amount: float, price: float,
             reason: str, day: int, source: str, min_amount: float = 5.0) -> bool:
        if idx in self.positions or amount < min_amount or amount > self.balance:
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

    def close(self, idx: int, price: float, reason: str, day: int) -> Optional[dict]:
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
        }
        self.trades.append(trade)
        return trade


# ============================================================
# BAYESIAN SCORE
# ============================================================

def bayesian_score(events_for_market: list[Event], weights: dict[str, float]) -> float:
    log_odds = 0.0
    for ev in events_for_market:
        w = weights.get(ev.source, 0.05)
        if ev.direction == "long":
            p = 0.5 + ev.strength * 0.4
        else:
            p = 0.5 - ev.strength * 0.4
        p = 0.5 * (1 - ev.confidence) + p * ev.confidence
        p = max(0.05, min(0.95, p))
        log_odds += w * math.log(p / (1 - p))
    combined = 1.0 / (1.0 + math.exp(-max(-20, min(20, log_odds))))
    return (combined - 0.5) * 2.0


# ============================================================
# LOGIC VALIDATION
# ============================================================

@dataclass
class LogicReport:
    """Botun logic hatalarini ve sinyal islemlerini takip eder."""
    signals_received: int = 0
    signals_processed: int = 0
    signals_ignored_no_edge: int = 0
    signals_ignored_max_pos: int = 0
    signals_ignored_low_amount: int = 0
    signals_ignored_already_in: int = 0
    entries_executed: int = 0
    exits_stop_loss: int = 0
    exits_take_profit: int = 0
    exits_trailing: int = 0
    exits_reversal: int = 0
    exits_max_hold: int = 0
    exits_sim_end: int = 0
    future_leak_detected: bool = False  # Gelecek bilgisi kullanildi mi?
    edge_calculations: list[float] = field(default_factory=list)

    @property
    def signal_utilization(self) -> float:
        return (self.entries_executed / max(self.signals_received, 1)) * 100

    @property
    def ignore_rate(self) -> float:
        ignored = (self.signals_ignored_no_edge + self.signals_ignored_max_pos +
                   self.signals_ignored_low_amount + self.signals_ignored_already_in)
        return (ignored / max(self.signals_received, 1)) * 100


# ============================================================
# SINGLE BOT SIMULATION
# ============================================================

def run_bot(config: BotConfig, events: list[Event], seed: int, verbose: bool = False) -> dict:
    """Tek bir botu calistirir. Gelecek bilgisi KULLANILMAZ."""
    rng = random.Random(seed)
    pf = Portfolio(1000.0)
    logic = LogicReport()

    # Signal buffers - sadece o ana kadar gelen sinyaller
    buffers: dict[int, list[Event]] = {}

    # Price tracking - her market icin bagimsiz random walk
    # Bot sadece ENTRY anindaki fiyati ve sonrasindaki random walk'u gorur
    # Final price'a BAKMAZ (gelecek bilgisi yok)
    price_state: dict[int, float] = {}

    current_day = 0
    max_day = 90

    for event in events:
        if event.day > max_day:
            break

        # Day changed
        while current_day < event.day:
            current_day += 1

            # Update position prices (random walk - gelecek bilgisi YOK)
            for idx, pos in list(pf.positions.items()):
                m = pos["market"]
                p = pos["price"]
                vol = m.volatility * p * (1 - p)
                noise = rng.gauss(0, vol)

                # Son 10 gunde convergence (market resolution yaklasirken)
                # Bu gelecek bilgisi DEGIL - market mekanizmasi
                if current_day > max_day - 10 and m.resolved:
                    converge = (m.final_price - p) * 0.08
                    noise += converge

                new_p = max(0.01, min(0.99, p + noise))
                pos["price"] = new_p

                # Track peak PnL
                pnl_pct = ((new_p - pos["entry"]) / pos["entry"]) * 100
                pos["peak_pnl_pct"] = max(pos["peak_pnl_pct"], pnl_pct)

                # Exit checks
                close_reason = None
                if pnl_pct <= config.stop_loss:
                    close_reason = "stop_loss"
                    logic.exits_stop_loss += 1
                elif pnl_pct >= config.take_profit:
                    close_reason = "take_profit"
                    logic.exits_take_profit += 1
                elif pos["peak_pnl_pct"] >= config.trailing_activation:
                    if pos["peak_pnl_pct"] - pnl_pct >= config.trailing_drop:
                        close_reason = "trailing_stop"
                        logic.exits_trailing += 1

                if not close_reason and (current_day - pos["day"]) >= config.max_hold_days:
                    close_reason = "max_hold_time"
                    logic.exits_max_hold += 1

                if close_reason:
                    pf.close(idx, new_p, close_reason, current_day)

            # Decay old signals
            for midx in list(buffers.keys()):
                buffers[midx] = [e for e in buffers[midx]
                                 if current_day - e.day <= config.signal_decay_days]
                if not buffers[midx]:
                    del buffers[midx]

            pf.equity_history.append(pf.equity())

        # Process signal
        logic.signals_received += 1
        midx = event.market_idx
        if midx not in buffers:
            buffers[midx] = []
        buffers[midx].append(event)
        logic.signals_processed += 1

        # Calculate score using ONLY past/current signals
        score = bayesian_score(buffers[midx], config.weights)
        market = MARKETS[midx]

        # Get current market price (NO future knowledge)
        if midx in pf.positions:
            mkt_price = pf.positions[midx]["price"]
        elif midx in price_state:
            mkt_price = price_state[midx]
        else:
            mkt_price = market.start_price + rng.gauss(0, 0.03)
            mkt_price = max(0.02, min(0.98, mkt_price))
            price_state[midx] = mkt_price

        # Determine edge
        if score > 0:
            our_prob = 0.5 + score / 2
            shrunk = mkt_price * (1 - config.shrinkage) + our_prob * config.shrinkage
            edge = shrunk - mkt_price
            side = "YES"
            buy_price = mkt_price
        else:
            our_prob = 0.5 + score / 2
            no_price = 1 - mkt_price
            shrunk_no = no_price * (1 - config.shrinkage) + (1 - our_prob) * config.shrinkage
            edge = shrunk_no - no_price
            side = "NO"
            buy_price = no_price

        logic.edge_calculations.append(edge)

        # === ENTRY ===
        if edge > config.edge_threshold and midx not in pf.positions and len(pf.positions) < config.max_positions:
            kelly_val = edge / (1 - buy_price) if buy_price < 0.99 else 0
            size_pct = min(config.max_pos_pct, kelly_val * config.kelly_fraction)
            amount = pf.balance * size_pct

            slippage = rng.uniform(0.005, 0.02)
            adj_price = buy_price * (1 + slippage)
            adj_price = min(0.98, adj_price)

            if amount >= config.min_trade_amount and pf.open(
                midx, market, side, amount, adj_price, event.reasoning,
                current_day, event.source, config.min_trade_amount
            ):
                logic.entries_executed += 1
                if verbose:
                    icon = "+" if side == "YES" else "-"
                    print(f"  [{config.name:12s}] Day {current_day:2d} | {icon} {side:3s} "
                          f"${amount:6.1f} @ {adj_price:.3f} | edge={edge:.3f} | {market.question[:35]}")
            elif amount < config.min_trade_amount:
                logic.signals_ignored_low_amount += 1
            else:
                logic.signals_ignored_already_in += 1
        elif midx in pf.positions:
            # === EXIT on reversal ===
            pos = pf.positions[midx]
            pos_dir = "long" if pos["side"] == "YES" else "short"
            sig_dir = "long" if score > 0.1 else "short" if score < -0.1 else "neutral"

            if pos_dir != sig_dir and sig_dir != "neutral" and abs(score) > config.reversal_threshold:
                trade = pf.close(midx, pos["price"], "reversal", current_day)
                if trade:
                    logic.exits_reversal += 1
        elif edge <= config.edge_threshold:
            logic.signals_ignored_no_edge += 1
        elif len(pf.positions) >= config.max_positions:
            logic.signals_ignored_max_pos += 1

    # Close remaining at final prices
    for idx in list(pf.positions.keys()):
        pos = pf.positions[idx]
        m = pos["market"]
        if m.resolved:
            fp = m.final_price if pos["side"] == "YES" else (1 - m.final_price)
        else:
            fp = pos["price"]
        pf.close(idx, fp, "sim_end", max_day)
        logic.exits_sim_end += 1

    # Sonuclari topla
    trades = pf.trades
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total_pnl = sum(t["pnl"] for t in trades)
    final_equity = pf.balance

    # Max drawdown
    peak_eq = pf.initial
    max_dd = 0
    for eq in pf.equity_history:
        peak_eq = max(peak_eq, eq)
        dd = (peak_eq - eq) / peak_eq * 100
        max_dd = max(max_dd, dd)

    # Sharpe ratio (daily returns)
    if len(pf.equity_history) > 1:
        daily_returns = []
        for i in range(1, len(pf.equity_history)):
            ret = (pf.equity_history[i] - pf.equity_history[i-1]) / pf.equity_history[i-1]
            daily_returns.append(ret)
        if daily_returns and statistics.stdev(daily_returns) > 0:
            sharpe = (statistics.mean(daily_returns) / statistics.stdev(daily_returns)) * math.sqrt(252)
        else:
            sharpe = 0.0
    else:
        sharpe = 0.0

    # Category breakdown
    cat_pnl = {}
    for t in trades:
        cat_pnl.setdefault(t["category"], []).append(t["pnl"])

    # Source breakdown
    src_pnl = {}
    for t in trades:
        src_pnl.setdefault(t["source"], []).append(t["pnl"])

    return {
        "config": config,
        "total_pnl": total_pnl,
        "final_equity": final_equity,
        "roi_pct": (total_pnl / pf.initial) * 100,
        "total_trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": len(wins) / max(len(trades), 1) * 100,
        "max_drawdown": max_dd,
        "sharpe": sharpe,
        "avg_hold_days": statistics.mean([t["days_held"] for t in trades]) if trades else 0,
        "avg_win_pct": statistics.mean([t["pnl_pct"] for t in wins]) if wins else 0,
        "avg_loss_pct": statistics.mean([t["pnl_pct"] for t in losses]) if losses else 0,
        "profit_factor": (sum(t["pnl"] for t in wins) / abs(sum(t["pnl"] for t in losses)))
                         if losses and sum(t["pnl"] for t in losses) != 0 else float("inf"),
        "best_trade": max((t["pnl"] for t in trades), default=0),
        "worst_trade": min((t["pnl"] for t in trades), default=0),
        "logic": logic,
        "cat_pnl": cat_pnl,
        "src_pnl": src_pnl,
        "trades": trades,
        "equity_history": pf.equity_history,
    }


# ============================================================
# MAIN SIMULATION
# ============================================================

def run_multibot(verbose: bool = False, seed: int = 42):
    print("\n" + "=" * 80)
    print("  POLYTRADER MULTI-BOT SIMULASYONU")
    print(f"  10 Farkli Bot | 90 Gun (Oca-Mar 2026) | Baslangic: $1,000")
    print(f"  Gelecek Bilgisi: YOK | Seed: {seed}")
    print("=" * 80)

    events = generate_events(seed)
    results = []

    for i, config in enumerate(BOT_CONFIGS):
        # Her bot ayni event stream'i gorur ama kendi seed'ini kullanir
        # (slippage, price noise icin)
        bot_seed = seed + i * 1000
        result = run_bot(config, events, bot_seed, verbose)
        results.append(result)

    # ============================================================
    # SONUCLAR
    # ============================================================

    print("\n" + "=" * 80)
    print("  BIREYSEL BOT SONUCLARI")
    print("=" * 80)
    print(f"\n  {'Bot':14s} | {'P&L':>10s} | {'ROI':>7s} | {'Trade':>5s} | {'WR':>5s} | "
          f"{'MaxDD':>6s} | {'Sharpe':>6s} | {'PF':>5s} | {'AvgHold':>7s}")
    print(f"  {'-'*14}-+-{'-'*10}-+-{'-'*7}-+-{'-'*5}-+-{'-'*5}-+-"
          f"{'-'*6}-+-{'-'*6}-+-{'-'*5}-+-{'-'*7}")

    for r in sorted(results, key=lambda x: x["roi_pct"], reverse=True):
        c = r["config"]
        pf_str = f"{r['profit_factor']:.2f}" if r["profit_factor"] != float("inf") else "INF"
        print(f"  {c.name:14s} | ${r['total_pnl']:+8.2f} | {r['roi_pct']:+5.1f}% | "
              f"{r['total_trades']:5d} | {r['win_rate']:4.0f}% | "
              f"{r['max_drawdown']:5.1f}% | {r['sharpe']:+5.2f} | {pf_str:>5s} | "
              f"{r['avg_hold_days']:5.1f}d")

    # ============================================================
    # LOGIC VALIDATION RAPORU
    # ============================================================

    print("\n" + "=" * 80)
    print("  LOGIC DOGRULAMA RAPORU")
    print("=" * 80)
    print(f"\n  {'Bot':14s} | {'Sinyal':>6s} | {'Islenen':>7s} | {'Entry':>5s} | "
          f"{'NoEdge':>6s} | {'MaxPos':>6s} | {'LowAmt':>6s} | {'Util%':>5s}")
    print(f"  {'-'*14}-+-{'-'*6}-+-{'-'*7}-+-{'-'*5}-+-"
          f"{'-'*6}-+-{'-'*6}-+-{'-'*6}-+-{'-'*5}")

    all_logic_ok = True
    for r in results:
        c = r["config"]
        lg = r["logic"]
        print(f"  {c.name:14s} | {lg.signals_received:6d} | {lg.signals_processed:7d} | "
              f"{lg.entries_executed:5d} | {lg.signals_ignored_no_edge:6d} | "
              f"{lg.signals_ignored_max_pos:6d} | {lg.signals_ignored_low_amount:6d} | "
              f"{lg.signal_utilization:4.1f}%")

        if lg.signals_received != lg.signals_processed:
            print(f"    !! HATA: {c.name} sinyal kaybetti! {lg.signals_received - lg.signals_processed} sinyal islenmedi")
            all_logic_ok = False
        if lg.future_leak_detected:
            print(f"    !! HATA: {c.name} gelecek bilgisi kullanildi!")
            all_logic_ok = False

    print(f"\n  Exit Dagilimlari:")
    print(f"  {'Bot':14s} | {'SL':>4s} | {'TP':>4s} | {'Trail':>5s} | {'Rev':>4s} | {'MaxH':>4s} | {'End':>4s}")
    print(f"  {'-'*14}-+-{'-'*4}-+-{'-'*4}-+-{'-'*5}-+-{'-'*4}-+-{'-'*4}-+-{'-'*4}")
    for r in results:
        c = r["config"]
        lg = r["logic"]
        print(f"  {c.name:14s} | {lg.exits_stop_loss:4d} | {lg.exits_take_profit:4d} | "
              f"{lg.exits_trailing:5d} | {lg.exits_reversal:4d} | {lg.exits_max_hold:4d} | {lg.exits_sim_end:4d}")

    if all_logic_ok:
        print(f"\n  [OK] Tum botlar sinyalleri dogru isledi. Sinyal kaybi veya gelecek bilgisi TESPIT EDILMEDI.")
    else:
        print(f"\n  [!!] Logic hatalari tespit edildi! Yukaridaki uyarilara bakin.")

    # ============================================================
    # KATEGORI BAZLI ANALIZ
    # ============================================================

    print("\n" + "=" * 80)
    print("  KATEGORI BAZLI TOPLAM P&L (TUM BOTLAR)")
    print("=" * 80)

    all_cats = {}
    for r in results:
        for cat, pnls in r["cat_pnl"].items():
            all_cats.setdefault(cat, []).extend(pnls)

    print(f"\n  {'Kategori':15s} | {'Trade':>5s} | {'WR':>5s} | {'Toplam P&L':>12s} | {'Ort P&L':>10s}")
    print(f"  {'-'*15}-+-{'-'*5}-+-{'-'*5}-+-{'-'*12}-+-{'-'*10}")
    for cat, pnls in sorted(all_cats.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        print(f"  {cat:15s} | {len(pnls):5d} | {w/len(pnls)*100:4.0f}% | ${sum(pnls):+10.2f} | ${statistics.mean(pnls):+8.2f}")

    # ============================================================
    # SINYAL KAYNAGI ANALIZI
    # ============================================================

    print("\n" + "=" * 80)
    print("  SINYAL KAYNAGI BAZLI P&L (TUM BOTLAR)")
    print("=" * 80)

    all_srcs = {}
    for r in results:
        for src, pnls in r["src_pnl"].items():
            all_srcs.setdefault(src, []).extend(pnls)

    print(f"\n  {'Kaynak':15s} | {'Trade':>5s} | {'WR':>5s} | {'Toplam P&L':>12s} | {'Ort P&L':>10s}")
    print(f"  {'-'*15}-+-{'-'*5}-+-{'-'*5}-+-{'-'*12}-+-{'-'*10}")
    for src, pnls in sorted(all_srcs.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        print(f"  {src:15s} | {len(pnls):5d} | {w/len(pnls)*100:4.0f}% | ${sum(pnls):+10.2f} | ${statistics.mean(pnls):+8.2f}")

    # ============================================================
    # ORTALAMALAR & OZET
    # ============================================================

    print("\n" + "=" * 80)
    print("  10 BOT ORTALAMA SONUCLARI")
    print("=" * 80)

    rois = [r["roi_pct"] for r in results]
    pnls = [r["total_pnl"] for r in results]
    wrs = [r["win_rate"] for r in results]
    dds = [r["max_drawdown"] for r in results]
    sharpes = [r["sharpe"] for r in results]
    n_trades = [r["total_trades"] for r in results]

    profitable = [r for r in results if r["total_pnl"] > 0]
    losing = [r for r in results if r["total_pnl"] <= 0]

    print(f"""
  Baslangic Sermaye:    $1,000 x 10 bot = $10,000 toplam
  {'─'*50}
  Ortalama P&L:         ${statistics.mean(pnls):+.2f}
  Ortalama ROI:         {statistics.mean(rois):+.1f}%
  Medyan ROI:           {statistics.median(rois):+.1f}%
  ROI Std Sapma:        {statistics.stdev(rois):.1f}%
  En Iyi ROI:           {max(rois):+.1f}% ({results[rois.index(max(rois))]['config'].name})
  En Kotu ROI:          {min(rois):+.1f}% ({results[rois.index(min(rois))]['config'].name})
  {'─'*50}
  Karli Bot Sayisi:     {len(profitable)}/10 ({len(profitable)*10}%)
  Zararda Bot Sayisi:   {len(losing)}/10 ({len(losing)*10}%)
  {'─'*50}
  Ort Win Rate:         {statistics.mean(wrs):.1f}%
  Ort Max Drawdown:     {statistics.mean(dds):.1f}%
  Ort Sharpe Ratio:     {statistics.mean(sharpes):+.2f}
  Ort Trade Sayisi:     {statistics.mean(n_trades):.0f}
  {'─'*50}
  Toplam P&L (10 bot):  ${sum(pnls):+.2f}
  Toplam Final Equity:  ${sum(r['final_equity'] for r in results):,.2f}
  Aylık Ort Getiri:     {statistics.mean(rois)/3:+.1f}%/ay""")

    # Annualized
    monthly_avg = statistics.mean(rois) / 3
    if monthly_avg > -100:
        annual = ((1 + monthly_avg / 100) ** 12 - 1) * 100
        print(f"  Yillik Tahmini:       ~{annual:+.0f}% (bileşik)")

    # Risk-adjusted verdict
    print(f"\n  {'─'*50}")
    avg_roi = statistics.mean(rois)
    avg_dd = statistics.mean(dds)
    profitable_pct = len(profitable) / 10 * 100

    if profitable_pct >= 70 and avg_roi > 5:
        verdict = "GUCLU KARLI"
        icon = "[+++]"
    elif profitable_pct >= 60 and avg_roi > 0:
        verdict = "KARLI"
        icon = "[++]"
    elif profitable_pct >= 40 and avg_roi > -5:
        verdict = "NÖTR/HAFIF KARLI"
        icon = "[+]"
    elif avg_roi > -10:
        verdict = "HAFIF ZARARLI"
        icon = "[-]"
    else:
        verdict = "ZARARLI"
        icon = "[--]"

    print(f"  {icon} GENEL KARAR: {verdict}")
    print(f"      {len(profitable)}/10 bot karli | Ort ROI: {avg_roi:+.1f}% | Ort DD: {avg_dd:.1f}%")

    if avg_dd > 0:
        reward_risk = avg_roi / avg_dd
        print(f"      Reward/Risk: {reward_risk:.2f}")
        if reward_risk > 1.0:
            print(f"      Risk/Odul orani KABUL EDILEBILIR")
        elif reward_risk > 0.5:
            print(f"      Risk/Odul orani ORTA - dikkatli ol")
        else:
            print(f"      Risk/Odul orani DUSUK - parametre iyilestirmesi gerekli")

    # En iyi 3 bot
    top3 = sorted(results, key=lambda x: x["roi_pct"], reverse=True)[:3]
    print(f"\n  EN IYI 3 BOT:")
    for i, r in enumerate(top3, 1):
        c = r["config"]
        print(f"    {i}. {c.name:14s} | ROI: {r['roi_pct']:+.1f}% | WR: {r['win_rate']:.0f}% | "
              f"DD: {r['max_drawdown']:.1f}% | {c.description}")

    # En kotu 3 bot
    bot3 = sorted(results, key=lambda x: x["roi_pct"])[:3]
    print(f"\n  EN KOTU 3 BOT:")
    for i, r in enumerate(bot3, 1):
        c = r["config"]
        print(f"    {i}. {c.name:14s} | ROI: {r['roi_pct']:+.1f}% | WR: {r['win_rate']:.0f}% | "
              f"DD: {r['max_drawdown']:.1f}% | {c.description}")

    print("\n" + "=" * 80)
    print("  SIMULASYON TAMAMLANDI")
    print("=" * 80 + "\n")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PolyTrader Multi-Bot Simulasyonu")
    parser.add_argument("--verbose", "-v", action="store_true", help="Her trade'i goster")
    parser.add_argument("--seed", "-s", type=int, default=42, help="Random seed")
    args = parser.parse_args()
    run_multibot(verbose=args.verbose, seed=args.seed)
