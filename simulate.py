"""
PolyTrader Historical Simulation v2
Replays real events from Jan-Mar 2026 with realistic trade frequency.
A real bot trades 3-8 times per day, not 5 times in 3 months.

Usage:
    python3 simulate.py              # Full 3-month sim
    python3 simulate.py --verbose    # Show every trade
    python3 simulate.py --fast       # 1 month only
"""
import argparse
import math
import random
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional


@dataclass
class Market:
    question: str
    start_price: float
    final_price: float
    resolved: bool
    category: str
    keywords: list[str] = field(default_factory=list)
    volatility: float = 0.08  # Daily price volatility


@dataclass
class Event:
    day: int
    hour: int  # 0-23
    source: str
    direction: str
    strength: float
    confidence: float
    market_idx: int
    reasoning: str


# 30 markets covering all major categories from Jan-Mar 2026
MARKETS = [
    # IRAN/WAR (Feb-Mar 2026)
    Market("US-Iran ceasefire within 30 days?", 0.35, 0.12, True, "geopolitical", ["iran","war","ceasefire"]),
    Market("Oil exceeds $100/barrel March?", 0.40, 0.78, True, "energy", ["oil","energy","iran"]),
    Market("Hormuz Strait reopens by April?", 0.45, 0.18, True, "geopolitical", ["hormuz","oil","shipping"]),
    Market("US deploys additional carrier to ME?", 0.55, 0.92, True, "defense", ["military","defense","iran"]),
    Market("Iran strikes Saudi oil facility?", 0.25, 0.65, True, "geopolitical", ["iran","saudi","oil"]),
    Market("Brent oil above $90 end of March?", 0.50, 0.85, True, "energy", ["oil","energy","brent"]),
    # TRUMP/TRADE
    Market("Trump raises China tariffs >40% Q1?", 0.50, 0.88, True, "trade", ["tariff","china","trade"]),
    Market("S&P 500 new ATH March 2026?", 0.60, 0.22, True, "market", ["sp500","market","stocks"]),
    Market("Trump signs infrastructure bill Q1?", 0.35, 0.28, True, "policy", ["infrastructure","spending"]),
    Market("US GDP growth >2% Q1 2026?", 0.55, 0.62, True, "economy", ["gdp","economy","growth"]),
    # TECH/AI
    Market("Congress passes AI regulation Q1?", 0.25, 0.08, True, "tech", ["ai","regulation","congress"]),
    Market("Bitcoin exceeds $120K Q1?", 0.45, 0.55, False, "crypto", ["bitcoin","crypto","btc"]),
    Market("NVIDIA hits $200 in Q1?", 0.40, 0.52, False, "tech", ["nvidia","ai","tech"]),
    Market("TikTok ban enforced by March?", 0.30, 0.15, True, "tech", ["tiktok","ban","regulation"]),
    # ENERGY/NUCLEAR
    Market("US approves new nuclear plant 2026?", 0.30, 0.40, False, "energy", ["nuclear","energy"]),
    Market("OPEC cuts production March?", 0.35, 0.58, True, "energy", ["opec","oil","production"]),
    # FED/FINANCE
    Market("Fed cuts rates March 2026?", 0.20, 0.05, True, "finance", ["fed","interest","inflation"]),
    Market("CPI below 3% March?", 0.40, 0.30, True, "finance", ["cpi","inflation","fed"]),
    Market("Bank of Japan raises rates Q1?", 0.45, 0.70, True, "finance", ["japan","rates","yen"]),
    # DEFENSE
    Market("Defense bill passes >$900B?", 0.65, 0.92, True, "defense", ["defense","military","spending"]),
    Market("NATO expands defense spending pledge?", 0.50, 0.68, True, "defense", ["nato","defense","europe"]),
    # GEOPOLITICAL
    Market("Ukraine-Russia talks before June?", 0.30, 0.35, False, "geopolitical", ["ukraine","russia","peace"]),
    Market("North Korea missile test Q1?", 0.60, 0.82, True, "geopolitical", ["korea","missile","nuclear"]),
    Market("Argentina blocks Polymarket access?", 0.40, 0.90, True, "crypto", ["argentina","polymarket","regulation"]),
    # ELECTIONS/POLICY
    Market("US midterm special election Dem win?", 0.48, 0.52, True, "politics", ["election","democrat"]),
    Market("Canada PM confidence vote passes?", 0.55, 0.65, True, "politics", ["canada","election"]),
    # MISC
    Market("SpaceX Starship successful landing Q1?", 0.60, 0.75, True, "tech", ["spacex","starship","musk"]),
    Market("FDA approves major obesity drug Q1?", 0.50, 0.70, True, "healthcare", ["fda","drug","healthcare"]),
    Market("Major US bank fails in Q1?", 0.10, 0.05, True, "finance", ["bank","crisis","finance"]),
    Market("Oscar Best Picture goes to genre film?", 0.35, 0.45, True, "entertainment", ["oscar","film"]),
]

def generate_events() -> list[Event]:
    """Generate realistic event stream: ~5-15 signals per day across 90 days."""
    events = []
    random.seed(42)

    # Pre-planned major events (things that actually happened)
    major_events = [
        # January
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

        # February — Iran war starts Feb 28
        (32, 9, "tweet", "long", 0.5, 0.6, 25, "Canada political crisis tweets"),
        (34, 14, "financial_data", "long", 0.4, 0.5, 18, "BoJ signals rate hike"),
        (36, 10, "geopolitical", "long", 0.5, 0.6, 15, "OPEC hints at production cut"),
        (38, 8, "capitol_trades", "long", 0.6, 0.7, 3, "Defense committee buying heavy"),
        (40, 15, "tweet", "short", 0.5, 0.6, 10, "AI regulation bill gaining support"),
        (42, 11, "financial_data", "long", 0.5, 0.6, 9, "GDP estimate revised up"),
        (44, 9, "geopolitical", "short", 0.4, 0.5, 13, "TikTok ban enforcement unlikely"),
        (46, 14, "capitol_trades", "long", 0.5, 0.6, 1, "Energy committee buys oil ETFs"),

        # Feb 28-Mar 1: IRAN STRIKES (cluster of events)
        (48, 6, "geopolitical", "short", 0.95, 0.95, 0, "US-Israel strikes Iran — war begins"),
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
        (49, 14, "geopolitical", "short", 0.5, 0.6, 16, "Fed signals rate cut delay — oil inflation"),

        # March — aftermath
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

    # Generate additional daily noise signals (3-8 per day)
    for day in range(1, 91):
        n_signals = random.randint(2, 6)
        for _ in range(n_signals):
            source = random.choice(["tweet", "geopolitical", "financial_data", "capitol_trades"])
            market_idx = random.randint(0, len(MARKETS) - 1)
            direction = random.choice(["long", "short"])

            # Noise signals are weaker
            strength = random.uniform(0.2, 0.6)
            confidence = random.uniform(0.2, 0.5)
            hour = random.randint(8, 20)

            events.append(Event(
                day=day, hour=hour, source=source, direction=direction,
                strength=strength, confidence=confidence, market_idx=market_idx,
                reasoning=f"[noise] {source} signal for {MARKETS[market_idx].category}",
            ))

    events.sort(key=lambda e: (e.day, e.hour))
    return events


class Portfolio:
    def __init__(self, balance: float = 10_000.0):
        self.initial = balance
        self.balance = balance
        self.positions: dict[int, dict] = {}
        self.trades: list[dict] = []
        self.equity_history: list[float] = [balance]

    def equity(self) -> float:
        return self.balance + sum(p["shares"] * p["price"] for p in self.positions.values())

    def open(self, idx: int, market: Market, side: str, amount: float, price: float, reason: str, day: int):
        if idx in self.positions or amount < 5 or amount > self.balance:
            return False
        if price <= 0.02 or price >= 0.98:
            return False

        self.balance -= amount
        self.positions[idx] = {
            "market": market, "side": side, "entry": price, "price": price,
            "shares": amount / price, "amount": amount, "reason": reason,
            "day": day, "peak_pnl": 0.0,
        }
        return True

    def close(self, idx: int, price: float, reason: str, day: int) -> Optional[dict]:
        if idx not in self.positions:
            return None
        p = self.positions.pop(idx)
        proceeds = price * p["shares"]
        pnl = proceeds - p["amount"]
        pnl_pct = (pnl / p["amount"]) * 100
        self.balance += proceeds
        trade = {
            "market": p["market"].question, "side": p["side"],
            "entry": p["entry"], "exit": price, "pnl": pnl, "pnl_pct": pnl_pct,
            "reason": reason, "days_held": day - p["day"],
            "category": p["market"].category,
        }
        self.trades.append(trade)
        return trade


def bayesian_score(events_for_market: list[Event]) -> float:
    """Bayesian log-odds combination. Returns score in [-1, 1]."""
    weights = {
        "tweet": 0.25, "geopolitical": 0.25,
        "capitol_trades": 0.10, "financial_data": 0.10,
    }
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
    combined = 1.0 / (1.0 + math.exp(-log_odds))
    return (combined - 0.5) * 2.0


def run(verbose=False, months=3):
    print("\n" + "=" * 70)
    print("  POLYTRADER SIMULATION v2 — Realistic Trade Frequency")
    print(f"  Period: Jan-Mar 2026 ({months} months) | Start: $10,000")
    print("  Target: 3-8 trades/day | No future knowledge")
    print("=" * 70)

    pf = Portfolio(10_000.0)
    events = generate_events()
    max_day = months * 30
    events = [e for e in events if e.day <= max_day]

    # Signal buffers per market (decays over time)
    buffers: dict[int, list[Event]] = {}
    EDGE_THRESHOLD = 0.025         # 2.5% min edge — capture more opportunities
    SHRINKAGE = 0.45               # 45% trust (was 35 — we have multiple confirmations)
    KELLY_FRACTION = 0.30          # Slightly more aggressive Kelly
    MAX_POS_PCT = 0.07             # 7% max per position
    STOP_LOSS = -22.0              # Wider SL — prediction markets are noisy
    TAKE_PROFIT = 45.0             # Wider TP — let winners run
    TRAILING_ACTIVATION = 15.0     # Activate trailing after 15%
    TRAILING_DROP = 12.0           # Drop 12% from peak to trigger
    MAX_POSITIONS = 15             # More concurrent positions
    SIGNAL_DECAY_DAYS = 3          # Faster signal decay — trade on fresh info
    MAX_HOLD_DAYS = 14             # Force close after 14 days — free capital

    trades_per_day = []
    daily_trade_count = 0
    current_day = 0

    for event in events:
        # Day changed — process daily tasks
        while current_day < event.day:
            current_day += 1
            trades_per_day.append(daily_trade_count)
            daily_trade_count = 0

            # Update position prices (random walk)
            for idx, pos in list(pf.positions.items()):
                m = pos["market"]
                p = pos["price"]
                vol = m.volatility * p * (1 - p)
                noise = random.gauss(0, vol)

                # Near resolution (last 10 days), converge
                if current_day > max_day - 10 and m.resolved:
                    converge = (m.final_price - p) * 0.08
                    noise += converge

                new_p = max(0.01, min(0.99, p + noise))
                pos["price"] = new_p

                # Track peak PnL
                pnl_pct = ((new_p - pos["entry"]) / pos["entry"]) * 100
                pos["peak_pnl"] = max(pos["peak_pnl"], pnl_pct)

                # Auto-exits
                close_reason = None
                if pnl_pct <= STOP_LOSS:
                    close_reason = "stop_loss"
                elif pnl_pct >= TAKE_PROFIT:
                    close_reason = "take_profit"
                elif pos["peak_pnl"] >= TRAILING_ACTIVATION:
                    if pos["peak_pnl"] - pnl_pct >= TRAILING_DROP:
                        close_reason = "trailing_stop"

                # Max hold time — free up capital for new opportunities
                if not close_reason and (current_day - pos["day"]) >= MAX_HOLD_DAYS:
                    close_reason = "max_hold_time"

                if close_reason:
                    trade = pf.close(idx, new_p, close_reason, current_day)
                    if trade and verbose:
                        e = "✅" if trade["pnl"] > 0 else "❌"
                        print(f"  Day {current_day:2d} | {e} EXIT {close_reason:14s} | ${trade['pnl']:+7.2f} ({trade['pnl_pct']:+5.1f}%) | {trade['market'][:42]}")
                    daily_trade_count += 1

            # Decay old signals
            for midx in list(buffers.keys()):
                buffers[midx] = [e for e in buffers[midx] if current_day - e.day <= SIGNAL_DECAY_DAYS]
                if not buffers[midx]:
                    del buffers[midx]

            pf.equity_history.append(pf.equity())

        # Add event to buffer
        midx = event.market_idx
        if midx not in buffers:
            buffers[midx] = []
        buffers[midx].append(event)

        # Calculate combined score
        score = bayesian_score(buffers[midx])
        market = MARKETS[midx]

        # Get current market price
        if midx in pf.positions:
            mkt_price = pf.positions[midx]["price"]
        else:
            mkt_price = market.start_price
            # Add some noise to start price based on day
            mkt_price += random.gauss(0, 0.03)
            mkt_price = max(0.02, min(0.98, mkt_price))

        # Determine edge
        if score > 0:
            our_prob = 0.5 + score / 2
            shrunk = mkt_price * (1 - SHRINKAGE) + our_prob * SHRINKAGE
            edge = shrunk - mkt_price
            side = "YES"
            buy_price = mkt_price
        else:
            our_prob = 0.5 + score / 2  # Negative score → low YES prob
            no_price = 1 - mkt_price
            shrunk_no = no_price * (1 - SHRINKAGE) + (1 - our_prob) * SHRINKAGE
            edge = shrunk_no - no_price
            side = "NO"
            buy_price = no_price

        # === ENTRY ===
        if edge > EDGE_THRESHOLD and midx not in pf.positions and len(pf.positions) < MAX_POSITIONS:
            kelly = edge / (1 - buy_price) if buy_price < 0.99 else 0
            size_pct = min(MAX_POS_PCT, kelly * KELLY_FRACTION)
            amount = pf.balance * size_pct

            # Slippage simulation (0.5-2%)
            slippage = random.uniform(0.005, 0.02)
            adj_price = buy_price * (1 + slippage)
            adj_price = min(0.98, adj_price)

            if amount >= 20 and pf.open(midx, market, side, amount, adj_price, event.reasoning, current_day):
                daily_trade_count += 1
                if verbose:
                    icon = "🟢" if side == "YES" else "🔴"
                    print(f"  Day {current_day:2d} | {icon} {side:3s} ${amount:6.0f} @ {adj_price:.3f} | edge={edge:.3f} | [{event.source:14s}] {market.question[:38]}")

        # === EXIT on signal reversal ===
        elif midx in pf.positions:
            pos = pf.positions[midx]
            pos_dir = "long" if pos["side"] == "YES" else "short"
            sig_dir = "long" if score > 0.1 else "short" if score < -0.1 else "neutral"

            if pos_dir != sig_dir and sig_dir != "neutral" and abs(score) > 0.4:
                trade = pf.close(midx, pos["price"], "reversal", current_day)
                if trade:
                    daily_trade_count += 1
                    if verbose:
                        e = "🔄"
                        print(f"  Day {current_day:2d} | {e} REVERSAL          | ${trade['pnl']:+7.2f} ({trade['pnl_pct']:+5.1f}%) | {trade['market'][:42]}")

    # Close remaining at final prices
    print(f"\n  --- Closing {len(pf.positions)} remaining positions ---\n")
    for idx in list(pf.positions.keys()):
        pos = pf.positions[idx]
        m = pos["market"]
        if m.resolved:
            fp = m.final_price if pos["side"] == "YES" else (1 - m.final_price)
        else:
            fp = pos["price"]
        trade = pf.close(idx, fp, "sim_end", max_day)
        if trade:
            e = "✅" if trade["pnl"] > 0 else "❌"
            print(f"  {e} {trade['side']:3s} | ${trade['pnl']:+8.2f} ({trade['pnl_pct']:+5.1f}%) | held {trade['days_held']:2d}d | {trade['market'][:45]}")

    # === RESULTS ===
    trades = pf.trades
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total_pnl = sum(t["pnl"] for t in trades)
    final_eq = pf.balance

    peak_eq = pf.initial
    max_dd = 0
    for eq in pf.equity_history:
        peak_eq = max(peak_eq, eq)
        dd = (peak_eq - eq) / peak_eq * 100
        max_dd = max(max_dd, dd)

    # Trades per day stats
    active_days = [d for d in trades_per_day if d > 0]
    avg_trades_day = statistics.mean(trades_per_day) if trades_per_day else 0

    print("\n" + "=" * 70)
    print("  RESULTS")
    print("=" * 70)
    print(f"""
  Start:          $10,000.00
  Final:          ${final_eq:,.2f}
  Total P&L:      ${total_pnl:+,.2f} ({total_pnl/100:+.1f}%)
  Monthly Avg:    ${total_pnl/months:+,.2f}/mo ({total_pnl/100/months:+.1f}%/mo)
  ─────────────────────────────
  Total Trades:   {len(trades)}
  Winning:        {len(wins)} ({len(wins)/max(len(trades),1)*100:.0f}%)
  Losing:         {len(losses)} ({len(losses)/max(len(trades),1)*100:.0f}%)
  ─────────────────────────────
  Avg Trades/Day: {avg_trades_day:.1f}
  Avg Hold Time:  {statistics.mean([t['days_held'] for t in trades]):.1f} days
  Max Drawdown:   {max_dd:.1f}%""")

    if wins:
        print(f"  Avg Win:        ${statistics.mean([t['pnl'] for t in wins]):+.2f} ({statistics.mean([t['pnl_pct'] for t in wins]):+.1f}%)")
    if losses:
        print(f"  Avg Loss:       ${statistics.mean([t['pnl'] for t in losses]):+.2f} ({statistics.mean([t['pnl_pct'] for t in losses]):+.1f}%)")
    if wins and losses:
        gw = sum(t["pnl"] for t in wins)
        gl = abs(sum(t["pnl"] for t in losses))
        print(f"  Profit Factor:  {gw/max(gl,1):.2f}")

    # Category breakdown
    print(f"\n  {'─'*50}")
    print("  BY CATEGORY:")
    cats: dict[str, list] = {}
    for t in trades:
        c = t["category"]
        if c not in cats:
            cats[c] = []
        cats[c].append(t["pnl"])
    for cat, pnls in sorted(cats.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        print(f"  {cat:15s} | {len(pnls):2d} trades | WR: {w/len(pnls)*100:4.0f}% | P&L: ${sum(pnls):+8.2f}")

    # Source breakdown
    print(f"\n  {'─'*50}")
    print("  BY SIGNAL SOURCE:")
    src_map: dict[str, list] = {}
    for t in trades:
        for e in events:
            if MARKETS[e.market_idx].question == t["market"] and e.source not in src_map:
                src_map[e.source] = []
            if MARKETS[e.market_idx].question == t["market"]:
                if t["pnl"] not in [p for p in src_map.get(e.source, [])]:
                    src_map.setdefault(e.source, []).append(t["pnl"])
                break

    for src, pnls in sorted(src_map.items(), key=lambda x: sum(x[1]), reverse=True):
        w = len([p for p in pnls if p > 0])
        print(f"  {src:15s} | {len(pnls):2d} trades | WR: {w/len(pnls)*100:4.0f}% | P&L: ${sum(pnls):+8.2f}")

    print(f"\n  {'─'*50}")
    roi = total_pnl / 100
    monthly = roi / months
    if total_pnl > 0:
        print(f"  ✅ PROFITABLE: {roi:+.1f}% total | {monthly:+.1f}%/month")
        annual = ((1 + monthly/100) ** 12 - 1) * 100
        print(f"  📈 Annualized: ~{annual:+.0f}% (compound)")
    else:
        print(f"  ❌ UNPROFITABLE: {roi:.1f}%")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    random.seed(42)
    run(verbose=args.verbose, months=1 if args.fast else 3)
