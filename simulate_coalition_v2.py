"""
PolyTrader KOALISYON v2 — MAKRO SEKTOR ROTASYONU
==================================================
Ekonomist perspektifi: Savas cikarsa petrol/enerji/altina yon,
altın zirve yaparsa hisselere don, kriz biterse tech'e gec.

YENILIKLER (v1'e gore):
1. MAKRO REGIME DETECTOR: Savaş/kriz/ticaret savaşı/normal otomatik tespit
2. SEKTOR ROTASYONU: Macro regime'e gore sektor agirliklarini dinamik degistir
3. MOMENTUM TRACKER: Kazanan sektorlere yuklen, kaybedenleri azalt
4. ANTI-BUBBLE: Bir sektor cok kazandiysa azalt (mean reversion)
5. SECTOR CORRELATION: Ayni sektorde cok pozisyon acmayi engelle
6. HYBRID MODE: Yuksek consensus = agresif, dusuk = konservatif

Usage:
    python3 simulate_coalition_v2.py
    python3 simulate_coalition_v2.py --verbose
"""
import argparse
import math
import random
import statistics
import copy
from dataclasses import dataclass, field
from typing import Optional
from simulate_multibot import (
    Market, Event, MARKETS, generate_events, BotConfig, BOT_CONFIGS,
    Portfolio, bayesian_score, LogicReport,
)


# ============================================================
# MAKRO REGIME DETECTOR
# ============================================================

class MacroRegime:
    """
    Makro ekonomik rejim algilayici.
    Gelen sinyallerden otomatik olarak dunyanin durumunu anlar.

    Rejimler:
    - WAR:          Savas/askeri catisma → enerji, savunma, altin yukselir
    - TRADE_WAR:    Ticaret savasi/tarifeler → tech duser, yerli uretim yukselir
    - CRISIS:       Finansal kriz → guvenli limanlar (altin, tahvil)
    - RISK_ON:      Normal/iyimser → tech, crypto, hisse
    - HAWKISH:      Sikici para politikasi → finance, bonds etkilenir
    """

    WAR = "war"
    TRADE_WAR = "trade_war"
    CRISIS = "crisis"
    RISK_ON = "risk_on"
    HAWKISH = "hawkish"

    # Her rejimde hangi sektorler ne kadar agirlik alir
    SECTOR_WEIGHTS = {
        WAR: {
            "energy": 2.5,     # Petrol fiyatlari firladi
            "defense": 2.5,    # Savunma hisseleri yukselir
            "geopolitical": 2.0, # Savasin kendisi trade edilebilir
            "crypto": 1.3,     # Belirsizlikte crypto yukselir
            "finance": 0.5,    # Bankalar risk altinda
            "tech": 0.4,       # Tech duser
            "market": 0.3,     # Borsalar duser
            "economy": 0.5,    # Ekonomi yavaslayabilir
            "policy": 0.7,
            "trade": 0.6,
            "politics": 0.8,
            "healthcare": 0.7,
            "entertainment": 0.3,
        },
        TRADE_WAR: {
            "trade": 2.5,      # Tarife haberleri trade edilir
            "tech": 1.8,       # Tech en cok etkilenen sektor
            "market": 1.5,     # Borsa dalgalenir
            "energy": 1.0,
            "defense": 0.8,
            "geopolitical": 1.3,
            "crypto": 1.2,     # Belirsizlik = crypto ilgisi
            "finance": 0.8,
            "economy": 1.5,
            "policy": 1.2,
            "politics": 1.0,
            "healthcare": 0.6,
            "entertainment": 0.3,
        },
        CRISIS: {
            "finance": 2.0,    # Banka/finans haberleri kritik
            "crypto": 1.8,     # Kriz = crypto pump veya dump
            "market": 1.5,     # Borsa haberleri
            "energy": 0.8,
            "defense": 0.6,
            "geopolitical": 1.0,
            "tech": 0.7,
            "economy": 1.5,
            "policy": 1.2,
            "trade": 0.8,
            "politics": 0.7,
            "healthcare": 0.5,
            "entertainment": 0.2,
        },
        RISK_ON: {
            "tech": 1.8,       # Iyimser zamanda tech parlar
            "crypto": 1.5,     # Risk istahi = crypto
            "market": 1.3,     # Borsa yukselir
            "energy": 1.0,
            "defense": 0.8,
            "geopolitical": 0.7,
            "finance": 1.0,
            "economy": 1.2,
            "policy": 1.0,
            "trade": 1.0,
            "politics": 0.8,
            "healthcare": 1.2,
            "entertainment": 1.0,
        },
        HAWKISH: {
            "finance": 2.0,    # Faiz haberleri
            "market": 1.5,     # Borsa tepki verir
            "economy": 1.8,    # GDP/CPI kritik
            "crypto": 0.8,     # Hawkish = crypto duser
            "tech": 0.7,       # Growth stocks duser
            "energy": 1.0,
            "defense": 0.8,
            "geopolitical": 0.7,
            "policy": 1.3,
            "trade": 0.9,
            "politics": 0.8,
            "healthcare": 0.8,
            "entertainment": 0.5,
        },
    }

    def __init__(self):
        self.current = self.RISK_ON  # Baslangic: normal
        self.regime_history: list[tuple[int, str]] = []
        self.signal_memory: list[dict] = []  # Son sinyallerin ozeti
        self.regime_confidence = 0.5
        self._last_change_day = 0  # HYSTERESIS: son regime degisim gunu
        self.MIN_REGIME_HOLD = 3   # En az 3 gun ayni regime'de kal

        # Keyword -> regime mapping
        self.war_keywords = {"war", "iran", "strike", "military", "deploy", "missile",
                            "nato", "defense", "retaliation", "carrier", "combat",
                            "korea", "nuclear", "invasion", "troops"}
        self.trade_war_keywords = {"tariff", "trade", "china", "sanction", "import",
                                   "export", "customs", "quota", "ban"}
        self.crisis_keywords = {"crash", "crisis", "panic", "fail", "bankruptcy",
                               "collapse", "default", "stress", "recession", "downturn"}
        self.hawkish_keywords = {"fed", "rate", "inflation", "cpi", "hawkish",
                                "tightening", "hike", "interest", "monetary"}

    def update(self, event: Event, day: int):
        """Her yeni sinyal geldiginde rejimi guncelle."""
        keywords_in_signal = set(event.reasoning.lower().split())
        market = MARKETS[event.market_idx]
        market_keywords = set(k.lower() for k in market.keywords)
        all_keywords = keywords_in_signal | market_keywords

        # Her rejim icin skor hesapla
        scores = {
            self.WAR: len(all_keywords & self.war_keywords) * event.strength * event.confidence,
            self.TRADE_WAR: len(all_keywords & self.trade_war_keywords) * event.strength * event.confidence,
            self.CRISIS: len(all_keywords & self.crisis_keywords) * event.strength * event.confidence,
            self.HAWKISH: len(all_keywords & self.hawkish_keywords) * event.strength * event.confidence,
        }

        self.signal_memory.append({
            "day": day, "scores": scores, "strength": event.strength,
            "category": market.category,
        })

        # Son 10 gunu tut
        self.signal_memory = [s for s in self.signal_memory if day - s["day"] <= 10]

        # Biriken skorlari hesapla (recent signals daha agir)
        cumulative = {k: 0.0 for k in scores}
        for mem in self.signal_memory:
            age = day - mem["day"]
            decay = 0.8 ** age  # Her gun %20 azalir
            for k, v in mem["scores"].items():
                cumulative[k] += v * decay

        # En yuksek skoru bul
        max_regime = max(cumulative, key=cumulative.get)
        max_score = cumulative[max_regime]

        # HYSTERESIS: Regime degismesi icin minimum sure ve yeterli skor gerekli
        candidate_regime = self.current
        if max_score > 2.0:
            candidate_regime = max_regime
            self.regime_confidence = min(1.0, max_score / 3.0)
        elif max_score > 1.0:
            candidate_regime = max_regime
            self.regime_confidence = max_score / 3.0
        elif max_score > 0.5:
            # Zayif sinyal - degistirme, sadece confidence dusur
            self.regime_confidence = max(0.3, max_score / 3.0)
            candidate_regime = self.current  # Ayni kal
        else:
            candidate_regime = self.RISK_ON
            self.regime_confidence = 0.5

        # Regime degismesi icin: ya cok guclu sinyal (>2.0) ya da min 3 gun gecmis olmali
        days_since_change = day - self._last_change_day
        if candidate_regime != self.current:
            if max_score > 2.5 or days_since_change >= self.MIN_REGIME_HOLD:
                self.current = candidate_regime
                self._last_change_day = day
                self.regime_history.append((day, self.current))
            # else: regime degismiyor, hysteresis koruma

    def get_sector_weight(self, category: str) -> float:
        """Mevcut rejime gore sektor agirligini dondur."""
        weights = self.SECTOR_WEIGHTS.get(self.current, self.SECTOR_WEIGHTS[self.RISK_ON])
        base = weights.get(category, 1.0)
        # Confidence ile blend: dusuk confidence = 1.0'a yakinsar
        return 1.0 * (1 - self.regime_confidence) + base * self.regime_confidence


# ============================================================
# SEKTOR MOMENTUM TRACKER
# ============================================================

class SectorMomentum:
    """
    Her sektorun son N trade'deki performansini takip eder.
    Kazanan sektorlere daha fazla sermaye ayir.
    """

    def __init__(self, lookback: int = 15):
        self.sector_trades: dict[str, list[float]] = {}
        self.lookback = lookback

    def record_trade(self, category: str, pnl: float):
        if category not in self.sector_trades:
            self.sector_trades[category] = []
        self.sector_trades[category].append(pnl)
        # Son lookback trade'i tut
        if len(self.sector_trades[category]) > self.lookback:
            self.sector_trades[category] = self.sector_trades[category][-self.lookback:]

    def get_momentum_multiplier(self, category: str) -> float:
        """
        Kazanan sektor: 1.0 - 1.5x
        Kaybeden sektor: 0.5 - 1.0x
        Veri yetersiz: 1.0x
        """
        trades = self.sector_trades.get(category, [])
        if len(trades) < 3:
            return 1.0

        win_rate = len([t for t in trades if t > 0]) / len(trades)
        avg_pnl = statistics.mean(trades)

        # Win rate bazli - AGRESIF versiyon
        if win_rate >= 0.65:
            momentum = 1.0 + (win_rate - 0.50) * 1.5  # max ~1.75
        elif win_rate >= 0.55:
            momentum = 1.0 + (win_rate - 0.50) * 1.0
        elif win_rate <= 0.25:
            momentum = max(0.3, 1.0 - (0.50 - win_rate) * 2.0)  # min 0.3 - sert kes
        elif win_rate <= 0.40:
            momentum = max(0.5, 1.0 - (0.50 - win_rate) * 1.5)
        else:
            momentum = 1.0

        # Avg PnL bazli ince ayar - daha agresif
        if avg_pnl > 3.0:
            momentum *= 1.15
        elif avg_pnl > 1.0:
            momentum *= 1.05
        elif avg_pnl < -3.0:
            momentum *= 0.80  # Cok kayipli sektoru sert kes
        elif avg_pnl < -1.0:
            momentum *= 0.90

        return max(0.25, min(1.8, momentum))

    def get_anti_bubble_multiplier(self, category: str) -> float:
        """
        Bir sektor ust uste cok kazandiysa, mean reversion riski artar.
        Son 5 trade hep kazanc ise pozisyon kucult.
        """
        trades = self.sector_trades.get(category, [])
        if len(trades) < 5:
            return 1.0

        recent = trades[-5:]
        consecutive_wins = all(t > 0 for t in recent)
        if consecutive_wins:
            return 0.7  # %30 kucult - asiri iyimserlik tehlikeli
        return 1.0


# ============================================================
# KOALISYON v2 - MAKRO DRIVEN
# ============================================================

COALITION_BOTS = [
    BOT_CONFIGS[3],  # GeoHawk
    BOT_CONFIGS[1],  # Aggressive
    BOT_CONFIGS[4],  # TweetTrader
    BOT_CONFIGS[0],  # Default
    BOT_CONFIGS[6],  # Momentum
    BOT_CONFIGS[5],  # CongressBot
    BOT_CONFIGS[7],  # RiskAverse
]


@dataclass
class BotVote:
    bot_name: str
    action: str
    edge: float
    confidence: float
    size_pct: float
    weight: float


class CoalitionV2:
    """
    Koalisyon v2 — Makro Sektor Rotasyonu ile.

    v1'den farklar:
    1. MacroRegime sinyallerden otomatik rejim algilar
    2. Rejime gore sektor agirliklari degisir
    3. SectorMomentum kazanan sektorlere yukler
    4. Anti-bubble mekanizmasi
    5. Sector concentration limiti
    6. Hybrid sizing: yuksek consensus = agresif
    """

    def __init__(self, configs: list[BotConfig], seed: int = 42):
        self.configs = configs
        self.n_bots = len(configs)
        self.buffers: dict[str, dict[int, list[Event]]] = {c.name: {} for c in configs}
        self.bot_pnl_history: dict[str, list[float]] = {c.name: [] for c in configs}
        self.bot_trade_count: dict[str, int] = {c.name: 0 for c in configs}
        self.bot_weights: dict[str, float] = {}
        self._init_weights()

        # === YENI: Makro sistemler ===
        self.macro = MacroRegime()
        self.sector_momentum = SectorMomentum(lookback=15)

        # Sektor pozisyon tracker
        self.sector_positions: dict[str, int] = {}  # category -> acik pozisyon sayisi
        self.MAX_SECTOR_CONCENTRATION = 4  # Bir sektorde max 4 pozisyon

        # Koalisyon voting
        self.recent_votes: list[dict] = []

        # Config
        self.MIN_CONSENSUS = 0.50       # v2: biraz daha liberal
        self.VETO_THRESHOLD = 0.25

    def _init_weights(self):
        weight_map = {
            "GeoHawk": 1.5, "Aggressive": 1.3, "TweetTrader": 1.2,
            "Default": 1.0, "Momentum": 1.0, "CongressBot": 0.8, "RiskAverse": 0.7,
        }
        total = sum(weight_map.get(c.name, 1.0) for c in self.configs)
        for c in self.configs:
            self.bot_weights[c.name] = weight_map.get(c.name, 1.0) / total

    def update_weights_from_performance(self):
        total_trades = sum(self.bot_trade_count.values())
        if total_trades < 10 or total_trades % 10 != 0:
            return
        scores = {}
        for name in self.bot_pnl_history:
            pnls = self.bot_pnl_history[name]
            if len(pnls) >= 3:
                recent = pnls[-20:]
                avg_pnl = statistics.mean(recent)
                win_rate = len([p for p in recent if p > 0]) / len(recent)
                scores[name] = avg_pnl * win_rate
            else:
                scores[name] = 0
        if not scores or max(scores.values()) == min(scores.values()):
            return
        min_s, max_s = min(scores.values()), max(scores.values())
        sr = max_s - min_s
        if sr == 0:
            return
        for name in scores:
            norm = (scores[name] - min_s) / sr
            new_w = 0.5 + norm * 1.5
            old_w = self.bot_weights.get(name, 1.0)
            self.bot_weights[name] = old_w * 0.3 + new_w * 0.7
        total = sum(self.bot_weights.values())
        for name in self.bot_weights:
            self.bot_weights[name] /= total

    def get_decision(self, market_idx: int, market: Market,
                     mkt_price: float, rng: random.Random, day: int) -> dict:
        """
        Koalisyon karari + makro sektor rotasyonu.
        """
        votes = []
        category = market.category

        for config in self.configs:
            buf = self.buffers[config.name].get(market_idx, [])
            if not buf:
                continue
            score = bayesian_score(buf, config.weights)
            if score > 0:
                our_prob = 0.5 + score / 2
                shrunk = mkt_price * (1 - config.shrinkage) + our_prob * config.shrinkage
                edge = shrunk - mkt_price
                action = "buy_yes"
                buy_price = mkt_price
            else:
                our_prob = 0.5 + score / 2
                no_price = 1 - mkt_price
                shrunk_no = no_price * (1 - config.shrinkage) + (1 - our_prob) * config.shrinkage
                edge = shrunk_no - no_price
                action = "buy_no"
                buy_price = no_price
            if edge > config.edge_threshold:
                kelly_val = edge / (1 - buy_price) if buy_price < 0.99 else 0
                size_pct = min(config.max_pos_pct, kelly_val * config.kelly_fraction)
                confidence = min(1.0, edge / config.edge_threshold)
            else:
                action = "hold"
                size_pct = 0
                confidence = 0
                edge = 0
            votes.append(BotVote(
                bot_name=config.name, action=action, edge=edge,
                confidence=confidence, size_pct=size_pct,
                weight=self.bot_weights.get(config.name, 1.0 / self.n_bots),
            ))

        if not votes:
            return {"action": "hold", "consensus": 0, "edge": 0, "size": 0,
                    "reason": "sinyal yok", "vetoed": False}

        # === OYLAMA ===
        yes_votes = [v for v in votes if v.action == "buy_yes"]
        no_votes = [v for v in votes if v.action == "buy_no"]
        yes_w = sum(v.weight for v in yes_votes)
        no_w = sum(v.weight for v in no_votes)
        total_w = sum(v.weight for v in votes)

        if total_w == 0:
            return {"action": "hold", "consensus": 0, "edge": 0, "size": 0,
                    "reason": "agirlik 0", "vetoed": False}

        if yes_w > no_w:
            consensus = yes_w / total_w
            action = "buy_yes"
            action_votes = yes_votes
        elif no_w > yes_w:
            consensus = no_w / total_w
            action = "buy_no"
            action_votes = no_votes
        else:
            return {"action": "hold", "consensus": 0, "edge": 0, "size": 0,
                    "reason": "beraberlik", "vetoed": False}

        # === REJIM-BAZLI CONSENSUS ===
        regime = self.macro.current
        if regime in (MacroRegime.WAR, MacroRegime.CRISIS):
            min_consensus = 0.55
        else:
            min_consensus = self.MIN_CONSENSUS

        if consensus < min_consensus:
            return {"action": "hold", "consensus": consensus, "edge": 0, "size": 0,
                    "reason": f"consensus {consensus:.0%} < {min_consensus:.0%}", "vetoed": False}

        # === VETO ===
        risk_vote = next((v for v in votes if v.bot_name == "RiskAverse"), None)
        if risk_vote and risk_vote.action != action and risk_vote.action != "hold":
            risk_pnls = self.bot_pnl_history.get("RiskAverse", [])
            if len(risk_pnls) >= 3 and sum(risk_pnls[-5:]) < 0:
                return {"action": "hold", "consensus": consensus, "edge": 0, "size": 0,
                        "reason": "VETO by RiskAverse", "vetoed": True}

        # === SECTOR CONCENTRATION LIMIT ===
        current_sector_count = self.sector_positions.get(category, 0)
        if current_sector_count >= self.MAX_SECTOR_CONCENTRATION:
            return {"action": "hold", "consensus": consensus, "edge": 0, "size": 0,
                    "reason": f"sector limit: {category} ({current_sector_count}/{self.MAX_SECTOR_CONCENTRATION})",
                    "vetoed": False}

        # === EDGE HESAPLAMA ===
        avg_edge = sum(v.edge * v.weight for v in action_votes) / sum(v.weight for v in action_votes)
        avg_size = sum(v.size_pct * v.weight for v in action_votes) / sum(v.weight for v in action_votes)

        # === MAKRO SEKTOR ROTASYONU ===
        # 1. Regime-based sector weight
        sector_regime_mult = self.macro.get_sector_weight(category)

        # 2. Momentum multiplier
        momentum_mult = self.sector_momentum.get_momentum_multiplier(category)

        # 3. Anti-bubble
        anti_bubble = self.sector_momentum.get_anti_bubble_multiplier(category)

        # === CONSENSUS BONUS (HYBRID MODE) ===
        if consensus >= 0.85:
            consensus_bonus = 1.40  # v2: daha agresif yuksek consensus'ta
        elif consensus >= 0.75:
            consensus_bonus = 1.25
        elif consensus >= 0.65:
            consensus_bonus = 1.10
        else:
            consensus_bonus = 1.00

        # === ANTI-KORELASYON ===
        correlation_penalty = 1.0
        if len(self.recent_votes) >= 5:
            recent_actions = [rv.get("action") for rv in self.recent_votes[-5:]]
            if recent_actions.count(action) >= 4:
                correlation_penalty = 0.70

        # === FINAL SIZE ===
        final_size = (avg_size
                      * sector_regime_mult
                      * momentum_mult
                      * anti_bubble
                      * consensus_bonus
                      * correlation_penalty)

        # Hard limits
        final_size = max(0.01, min(0.12, final_size))

        reason_parts = [
            f"consensus={consensus:.0%}",
            f"regime={regime}",
            f"sector_w={sector_regime_mult:.2f}",
            f"momentum={momentum_mult:.2f}",
        ]
        if anti_bubble < 1.0:
            reason_parts.append(f"anti_bubble={anti_bubble:.2f}")
        if consensus_bonus > 1.0:
            reason_parts.append(f"cons_bonus={consensus_bonus:.2f}")
        if correlation_penalty < 1.0:
            reason_parts.append(f"corr_pen={correlation_penalty:.2f}")

        return {
            "action": action, "consensus": consensus, "edge": avg_edge,
            "size": final_size, "reason": " | ".join(reason_parts),
            "vetoed": False, "votes": votes,
            "sector_regime_mult": sector_regime_mult,
            "momentum_mult": momentum_mult,
        }


# ============================================================
# ANA SIMULASYON
# ============================================================

def run_v2(verbose: bool = False, seed: int = 42):
    print("\n" + "=" * 90)
    print("  POLYTRADER KOALISYON v2 — MAKRO SEKTOR ROTASYONU")
    print("  7 Bot | Oylama + Makro Regime + Sector Rotation + Momentum + Anti-Bubble")
    print(f"  90 Gun (Oca-Mar 2026) | Baslangic: $1,000 | Seed: {seed}")
    print("=" * 90)

    rng = random.Random(seed)
    events = generate_events(seed)
    pf = Portfolio(1000.0)
    coalition = CoalitionV2(COALITION_BOTS, seed)
    logic = LogicReport()

    price_state: dict[int, float] = {}
    current_day = 0
    max_day = 90

    # Tracking
    vetoed_count = 0
    low_consensus_count = 0
    sector_limited_count = 0
    regime_changes: list[tuple[int, str]] = []
    trades_by_regime: dict[str, list[float]] = {}
    sector_size_mults: dict[str, list[float]] = {}

    for event in events:
        if event.day > max_day:
            break

        while current_day < event.day:
            current_day += 1

            for idx, pos in list(pf.positions.items()):
                m = pos["market"]
                p = pos["price"]
                vol = m.volatility * p * (1 - p)
                noise = rng.gauss(0, vol)
                if current_day > max_day - 10 and m.resolved:
                    noise += (m.final_price - p) * 0.08
                new_p = max(0.01, min(0.99, p + noise))
                pos["price"] = new_p
                pnl_pct = ((new_p - pos["entry"]) / pos["entry"]) * 100
                pos["peak_pnl_pct"] = max(pos.get("peak_pnl_pct", 0), pnl_pct)

                # Rejime gore dinamik exit
                regime = coalition.macro.current
                if regime in (MacroRegime.WAR, MacroRegime.CRISIS):
                    sl, tp, ta, td = -15.0, 35.0, 10.0, 8.0
                elif regime == MacroRegime.TRADE_WAR:
                    sl, tp, ta, td = -18.0, 40.0, 12.0, 10.0
                else:
                    sl, tp, ta, td = -22.0, 45.0, 15.0, 12.0

                close_reason = None
                if pnl_pct <= sl:
                    close_reason = "stop_loss"
                    logic.exits_stop_loss += 1
                elif pnl_pct >= tp:
                    close_reason = "take_profit"
                    logic.exits_take_profit += 1
                elif pos.get("peak_pnl_pct", 0) >= ta:
                    if pos["peak_pnl_pct"] - pnl_pct >= td:
                        close_reason = "trailing_stop"
                        logic.exits_trailing += 1

                max_hold = 10 if regime in (MacroRegime.WAR, MacroRegime.CRISIS) else 14
                if not close_reason and (current_day - pos["day"]) >= max_hold:
                    close_reason = "max_hold_time"
                    logic.exits_max_hold += 1

                if close_reason:
                    trade = pf.close(idx, new_p, close_reason, current_day)
                    if trade:
                        cat = trade["category"]
                        coalition.sector_positions[cat] = max(0, coalition.sector_positions.get(cat, 0) - 1)
                        coalition.sector_momentum.record_trade(cat, trade["pnl"])
                        for name in coalition.bot_pnl_history:
                            coalition.bot_pnl_history[name].append(trade["pnl"])
                            coalition.bot_trade_count[name] += 1
                        coalition.update_weights_from_performance()
                        # Regime bazli trade tracking
                        reg = coalition.macro.current
                        trades_by_regime.setdefault(reg, []).append(trade["pnl"])

            # Signal decay
            for bot_name in coalition.buffers:
                config = next(c for c in COALITION_BOTS if c.name == bot_name)
                for midx in list(coalition.buffers[bot_name].keys()):
                    coalition.buffers[bot_name][midx] = [
                        e for e in coalition.buffers[bot_name][midx]
                        if current_day - e.day <= config.signal_decay_days
                    ]
                    if not coalition.buffers[bot_name][midx]:
                        del coalition.buffers[bot_name][midx]

            pf.equity_history.append(pf.equity())

        # === SINYAL ISLEME ===
        logic.signals_received += 1
        logic.signals_processed += 1
        midx = event.market_idx
        market = MARKETS[midx]

        # MAKRO REGIME GUNCELLE
        old_regime = coalition.macro.current
        coalition.macro.update(event, current_day)
        new_regime = coalition.macro.current
        if old_regime != new_regime:
            regime_changes.append((current_day, new_regime))
            if verbose:
                print(f"  Day {current_day:2d} | *** REGIME CHANGE: {old_regime} -> {new_regime} ***")

        # Sinyali tum botlara dagit
        for config in COALITION_BOTS:
            if midx not in coalition.buffers[config.name]:
                coalition.buffers[config.name][midx] = []
            coalition.buffers[config.name][midx].append(event)

        # Market fiyati
        if midx in pf.positions:
            mkt_price = pf.positions[midx]["price"]
        elif midx in price_state:
            mkt_price = price_state[midx]
        else:
            mkt_price = market.start_price + rng.gauss(0, 0.03)
            mkt_price = max(0.02, min(0.98, mkt_price))
            price_state[midx] = mkt_price

        # KOALISYON KARARI
        decision = coalition.get_decision(midx, market, mkt_price, rng, current_day)

        # Track sector size multipliers
        if decision.get("sector_regime_mult"):
            sector_size_mults.setdefault(market.category, []).append(
                decision["sector_regime_mult"])

        # === ENTRY ===
        if decision["action"] != "hold" and midx not in pf.positions and len(pf.positions) < 12:
            if decision["vetoed"]:
                vetoed_count += 1
                continue

            side = "YES" if decision["action"] == "buy_yes" else "NO"
            buy_price = mkt_price if side == "YES" else (1 - mkt_price)
            amount = pf.balance * decision["size"]
            slippage = rng.uniform(0.005, 0.02)
            adj_price = min(0.98, buy_price * (1 + slippage))

            if amount >= 5.0 and pf.open(
                midx, market, side, amount, adj_price, decision["reason"],
                current_day, event.source, 5.0
            ):
                logic.entries_executed += 1
                coalition.sector_positions[market.category] = coalition.sector_positions.get(market.category, 0) + 1
                coalition.recent_votes.append({"action": decision["action"], "day": current_day})

                if verbose:
                    icon = "+" if side == "YES" else "-"
                    print(f"  Day {current_day:2d} | {icon} {side:3s} ${amount:6.1f} @ {adj_price:.3f} | "
                          f"edge={decision['edge']:.4f} | {decision['reason'][:50]} | "
                          f"{market.question[:30]}")

        elif decision["action"] == "hold":
            reason = decision.get("reason", "")
            if "consensus" in reason:
                low_consensus_count += 1
            elif "sector limit" in reason:
                sector_limited_count += 1

        # === EXIT on reversal ===
        elif midx in pf.positions and decision["action"] != "hold":
            pos = pf.positions[midx]
            pos_dir = "buy_yes" if pos["side"] == "YES" else "buy_no"
            if decision["action"] != pos_dir and decision["consensus"] >= 0.60:
                trade = pf.close(midx, pos["price"], "coalition_reversal", current_day)
                if trade:
                    logic.exits_reversal += 1
                    cat = trade["category"]
                    coalition.sector_positions[cat] = max(0, coalition.sector_positions.get(cat, 0) - 1)
                    coalition.sector_momentum.record_trade(cat, trade["pnl"])
                    for name in coalition.bot_pnl_history:
                        coalition.bot_pnl_history[name].append(trade["pnl"])
                    trades_by_regime.setdefault(coalition.macro.current, []).append(trade["pnl"])

    # Kalan pozisyonlari kapat
    for idx in list(pf.positions.keys()):
        pos = pf.positions[idx]
        m = pos["market"]
        if m.resolved:
            fp = m.final_price if pos["side"] == "YES" else (1 - m.final_price)
        else:
            fp = pos["price"]
        trade = pf.close(idx, fp, "sim_end", max_day)
        if trade:
            coalition.sector_momentum.record_trade(trade["category"], trade["pnl"])
            trades_by_regime.setdefault(coalition.macro.current, []).append(trade["pnl"])
        logic.exits_sim_end += 1

    # ============================================================
    # SONUCLAR
    # ============================================================

    trades = pf.trades
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total_pnl = sum(t["pnl"] for t in trades)
    final_eq = pf.balance
    roi = (total_pnl / pf.initial) * 100

    peak_eq = pf.initial
    max_dd = 0
    for eq in pf.equity_history:
        peak_eq = max(peak_eq, eq)
        dd = (peak_eq - eq) / peak_eq * 100
        max_dd = max(max_dd, dd)

    if len(pf.equity_history) > 1:
        daily_returns = []
        for i in range(1, len(pf.equity_history)):
            ret = (pf.equity_history[i] - pf.equity_history[i-1]) / pf.equity_history[i-1]
            daily_returns.append(ret)
        sharpe = (statistics.mean(daily_returns) / statistics.stdev(daily_returns)) * math.sqrt(252) if statistics.stdev(daily_returns) > 0 else 0
    else:
        sharpe = 0

    cat_pnl = {}
    for t in trades:
        cat_pnl.setdefault(t["category"], []).append(t["pnl"])

    print("\n" + "=" * 90)
    print("  KOALISYON v2 SONUCLARI")
    print("=" * 90)

    print(f"""
  Baslangic:          $1,000.00
  Final:              ${final_eq:,.2f}
  Total P&L:          ${total_pnl:+,.2f} ({roi:+.1f}%)
  Aylik Getiri:       {roi/3:+.1f}%/ay
  Yillik (bilesik):   ~{((1+roi/100/3)**12-1)*100:+.0f}%
  {'─'*60}
  Total Trades:       {len(trades)}
  Winning:            {len(wins)} ({len(wins)/max(len(trades),1)*100:.0f}%)
  Losing:             {len(losses)} ({len(losses)/max(len(trades),1)*100:.0f}%)
  {'─'*60}
  Max Drawdown:       {max_dd:.1f}%
  Sharpe Ratio:       {sharpe:+.2f}
  Avg Hold Time:      {statistics.mean([t['days_held'] for t in trades]):.1f} days""")

    if wins:
        gw = sum(t["pnl"] for t in wins)
        gl = abs(sum(t["pnl"] for t in losses)) if losses else 1
        print(f"  Profit Factor:      {gw/gl:.2f}")
        print(f"  Avg Win:            ${statistics.mean([t['pnl'] for t in wins]):+.2f} ({statistics.mean([t['pnl_pct'] for t in wins]):+.1f}%)")
    if losses:
        print(f"  Avg Loss:           ${statistics.mean([t['pnl'] for t in losses]):+.2f} ({statistics.mean([t['pnl_pct'] for t in losses]):+.1f}%)")
    if trades:
        print(f"  Best Trade:         ${max(t['pnl'] for t in trades):+.2f}")
        print(f"  Worst Trade:        ${min(t['pnl'] for t in trades):+.2f}")

    # === MAKRO REGIME ANALIZI ===
    print(f"\n  {'─'*60}")
    print("  MAKRO REGIME GECMISI:")
    for day, regime in coalition.macro.regime_history:
        emoji = {"war": "⚔️", "trade_war": "📦", "crisis": "🔥",
                 "risk_on": "📈", "hawkish": "🦅"}.get(regime, "❓")
        print(f"    Day {day:3d} | {emoji} {regime.upper()}")

    print(f"\n  REGIME BAZLI TRADE PERFORMANSI:")
    for regime, pnls in sorted(trades_by_regime.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        wr = w / len(pnls) * 100 if pnls else 0
        print(f"    {regime:12s} | {len(pnls):2d} trades | WR: {wr:4.0f}% | ${sum(pnls):+8.2f}")

    # === SEKTOR ROTASYONU ETKILERI ===
    print(f"\n  {'─'*60}")
    print("  SEKTOR ROTASYONU AGIRLIKLARI (regime'e gore):")
    for cat, mults in sorted(sector_size_mults.items(), key=lambda x: statistics.mean(x[1]), reverse=True):
        avg_mult = statistics.mean(mults)
        bar = "#" * int(avg_mult * 10)
        cat_result = sum(cat_pnl.get(cat, [0]))
        print(f"    {cat:15s} | avg_weight: {avg_mult:.2f} | {bar} | P&L: ${cat_result:+.2f}")

    # === SEKTOR MOMENTUM ===
    print(f"\n  SEKTOR MOMENTUM DURUMU (final):")
    for cat in sorted(coalition.sector_momentum.sector_trades.keys()):
        mult = coalition.sector_momentum.get_momentum_multiplier(cat)
        ab = coalition.sector_momentum.get_anti_bubble_multiplier(cat)
        trades_cat = coalition.sector_momentum.sector_trades[cat]
        wr = len([t for t in trades_cat if t > 0]) / len(trades_cat) * 100 if trades_cat else 0
        print(f"    {cat:15s} | momentum: {mult:.2f} | anti_bubble: {ab:.2f} | WR: {wr:.0f}%")

    # === KATEGORI BAZLI PNL ===
    print(f"\n  {'─'*60}")
    print("  KATEGORI BAZLI P&L:")
    for cat, pnls in sorted(cat_pnl.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        wr = w / len(pnls) * 100 if pnls else 0
        print(f"    {cat:15s} | {len(pnls):2d} trades | WR: {wr:4.0f}% | ${sum(pnls):+8.2f}")

    # === MEKANIZMA ISTATISTIKLERI ===
    print(f"\n  {'─'*60}")
    print("  MEKANIZMA ISTATISTIKLERI:")
    print(f"    Toplam Sinyal:        {logic.signals_received}")
    print(f"    Giris Yapilan:        {logic.entries_executed}")
    print(f"    Vetolanmis:           {vetoed_count}")
    print(f"    Dusuk Consensus:      {low_consensus_count}")
    print(f"    Sektor Limiti:        {sector_limited_count}")
    print(f"    Regime Degisimi:      {len(regime_changes)}")

    print(f"\n  Exit Dagilimlari:")
    print(f"    Stop Loss:    {logic.exits_stop_loss:3d}  |  Take Profit:   {logic.exits_take_profit:3d}")
    print(f"    Trailing:     {logic.exits_trailing:3d}  |  Reversal:      {logic.exits_reversal:3d}")
    print(f"    Max Hold:     {logic.exits_max_hold:3d}  |  Sim End:       {logic.exits_sim_end:3d}")

    # === v1 vs v2 KARSILASTIRMA (v1'i tekrar calistir) ===
    print("\n" + "=" * 90)
    print("  v1 vs v2 KARSILASTIRMA")
    print("=" * 90)

    # Import v1 and run
    try:
        from simulate_coalition import run_coalition
        import io, sys
        old_stdout = sys.stdout
        sys.stdout = io.StringIO()
        v1_result = run_coalition(verbose=False, seed=seed)
        sys.stdout = old_stdout

        print(f"\n  {'Metrik':18s} | {'v1 (Temel)':>12s} | {'v2 (Makro)':>12s} | {'Fark':>12s}")
        print(f"  {'-'*18}-+-{'-'*12}-+-{'-'*12}-+-{'-'*12}")
        print(f"  {'ROI':18s} | {v1_result['roi']:+10.1f}% | {roi:+10.1f}% | {roi - v1_result['roi']:+10.1f}%")
        print(f"  {'Max Drawdown':18s} | {v1_result['dd']:10.1f}% | {max_dd:10.1f}% | {max_dd - v1_result['dd']:+10.1f}%")
        print(f"  {'Win Rate':18s} | {v1_result['wr']:10.0f}% | {len(wins)/max(len(trades),1)*100:10.0f}% | {len(wins)/max(len(trades),1)*100 - v1_result['wr']:+10.0f}%")
        print(f"  {'Sharpe':18s} | {v1_result['sharpe']:+10.2f} | {sharpe:+10.2f} | {sharpe - v1_result['sharpe']:+10.2f}")
        print(f"  {'Trades':18s} | {v1_result['trades']:10d} | {len(trades):10d} | {len(trades) - v1_result['trades']:+10d}")
        print(f"  {'Tek Bot Ort ROI':18s} | {v1_result['solo_avg_roi']:+10.1f}% | {v1_result['solo_avg_roi']:+10.1f}% | {'(ayni)':>12s}")

        if roi > v1_result["roi"]:
            diff = roi - v1_result["roi"]
            print(f"\n  ✅ v2 MAKRO ROTASYONU v1'i {diff:+.1f}% gecti!")
        else:
            diff = v1_result["roi"] - roi
            print(f"\n  ⚠️  v1 hala v2'den {diff:.1f}% daha iyi")

        if max_dd < v1_result["dd"]:
            print(f"  ✅ v2 Max Drawdown {v1_result['dd'] - max_dd:.1f}% daha dusuk (daha guvenli)")
        else:
            print(f"  ⚠️  v2 Drawdown {max_dd - v1_result['dd']:.1f}% daha yuksek")

        # Risk-adjusted
        if max_dd > 0 and v1_result["dd"] > 0:
            v2_rr = roi / max_dd
            v1_rr = v1_result["roi"] / v1_result["dd"]
            print(f"\n  Risk/Odul v1: {v1_rr:.2f} | v2: {v2_rr:.2f}")
            if v2_rr > v1_rr:
                print(f"  ✅ v2 risk-ayarli getiri {v2_rr/v1_rr:.1f}x daha iyi")
        elif max_dd == 0:
            print(f"\n  ✅ v2 SIFIR DRAWDOWN!")

    except Exception as e:
        print(f"  v1 karsilastirma yapilamadi: {e}")

    print("\n" + "=" * 90)
    print("  SIMULASYON TAMAMLANDI")
    print("=" * 90 + "\n")

    return {
        "roi": roi, "pnl": total_pnl, "dd": max_dd, "sharpe": sharpe,
        "trades": len(trades), "wr": len(wins)/max(len(trades),1)*100,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PolyTrader Koalisyon v2")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--seed", "-s", type=int, default=42)
    args = parser.parse_args()
    run_v2(verbose=args.verbose, seed=args.seed)
