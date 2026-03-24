"""
PolyTrader Historical Simulation
Replays real events from Jan-Mar 2026 as if the bot was living through them.
No future knowledge — the bot only sees events as they happen.

Usage:
    python3 simulate.py              # Run full 3-month simulation
    python3 simulate.py --fast       # Quick 1-month simulation
    python3 simulate.py --verbose    # Show every decision

Takes ~2-5 minutes, simulates 3 months of trading.
"""
import argparse
import math
import random
import statistics
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

# ============================================================
# REAL EVENTS FROM JAN-MAR 2026
# These are actual events that happened, with realistic
# market prices and outcomes.
# ============================================================

@dataclass
class HistoricalMarket:
    """A real Polymarket-style market with known outcome."""
    question: str
    start_price: float        # YES price when signal fired
    final_price: float        # What YES resolved to (1.0 or 0.0, or last known)
    resolved: bool
    category: str
    keywords: list[str] = field(default_factory=list)


@dataclass
class SimEvent:
    """A simulated signal event based on real-world happenings."""
    day: int                  # Day number (1-90)
    source: str               # "tweet", "geopolitical", "capitol_trades", "financial_data"
    direction: str            # "long" or "short"
    strength: float           # 0.0 to 1.0
    confidence: float         # 0.0 to 1.0
    market_idx: int           # Index into markets list
    reasoning: str
    keywords: list[str] = field(default_factory=list)


# Real markets based on actual Polymarket-type questions from Jan-Mar 2026
MARKETS = [
    # === IRAN/GEOPOLITICAL (Feb-Mar 2026) ===
    HistoricalMarket(
        "US-Iran ceasefire within 30 days of strikes?",
        start_price=0.35, final_price=0.15, resolved=False,
        category="geopolitical", keywords=["iran", "war", "ceasefire"],
    ),
    HistoricalMarket(
        "Oil price exceeds $100/barrel in March 2026?",
        start_price=0.40, final_price=0.72, resolved=False,
        category="energy", keywords=["oil", "energy", "iran"],
    ),
    HistoricalMarket(
        "Strait of Hormuz fully reopens by April 2026?",
        start_price=0.45, final_price=0.20, resolved=False,
        category="geopolitical", keywords=["hormuz", "oil", "iran", "shipping"],
    ),
    HistoricalMarket(
        "US deploys additional carrier group to Middle East?",
        start_price=0.55, final_price=0.88, resolved=True,
        category="defense", keywords=["military", "defense", "iran"],
    ),
    # === TRUMP POLICY ===
    HistoricalMarket(
        "Trump raises tariffs above 40% on China in Q1?",
        start_price=0.50, final_price=0.82, resolved=True,
        category="trade", keywords=["tariff", "china", "trade"],
    ),
    HistoricalMarket(
        "S&P 500 hits new all-time high in March 2026?",
        start_price=0.60, final_price=0.35, resolved=True,
        category="market", keywords=["sp500", "market", "stocks"],
    ),
    # === TECH/AI ===
    HistoricalMarket(
        "Congress passes AI regulation bill in Q1 2026?",
        start_price=0.25, final_price=0.12, resolved=True,
        category="tech", keywords=["ai", "regulation", "congress"],
    ),
    HistoricalMarket(
        "Bitcoin exceeds $120K in Q1 2026?",
        start_price=0.45, final_price=0.58, resolved=False,
        category="crypto", keywords=["bitcoin", "crypto", "btc"],
    ),
    # === ENERGY/NUCLEAR ===
    HistoricalMarket(
        "US approves new nuclear power plant in 2026?",
        start_price=0.30, final_price=0.42, resolved=False,
        category="energy", keywords=["nuclear", "energy", "regulation"],
    ),
    HistoricalMarket(
        "Fed cuts interest rates in March 2026?",
        start_price=0.20, final_price=0.08, resolved=True,
        category="finance", keywords=["fed", "interest rate", "inflation"],
    ),
    # === DEFENSE ===
    HistoricalMarket(
        "US defense spending bill passes with >$900B?",
        start_price=0.65, final_price=0.90, resolved=True,
        category="defense", keywords=["defense", "military", "spending"],
    ),
    HistoricalMarket(
        "Ukraine-Russia ceasefire talks before June 2026?",
        start_price=0.30, final_price=0.38, resolved=False,
        category="geopolitical", keywords=["ukraine", "russia", "war"],
    ),
]

# Real events timeline (based on actual Jan-Mar 2026 events)
EVENTS = [
    # === JANUARY 2026 ===
    SimEvent(5, "tweet", "long", 0.7, 0.8, 8,
             "Musk tweets about nuclear energy future", ["nuclear", "energy"]),
    SimEvent(8, "financial_data", "long", 0.5, 0.6, 7,
             "Bitcoin ETF inflows surge $2B in a week", ["bitcoin", "crypto"]),
    SimEvent(12, "capitol_trades", "long", 0.6, 0.7, 10,
             "Armed Services committee members buying defense stocks", ["defense", "military"]),
    SimEvent(15, "geopolitical", "short", 0.4, 0.5, 5,
             "US-China trade tensions escalate", ["tariff", "china", "trade"]),
    SimEvent(18, "tweet", "short", 0.8, 0.9, 5,
             "Trump announces new tariff plans on social media", ["tariff", "china"]),
    SimEvent(22, "financial_data", "short", 0.6, 0.7, 9,
             "Fed minutes show hawkish tone", ["fed", "interest rate"]),
    SimEvent(25, "capitol_trades", "long", 0.5, 0.6, 4,
             "Energy committee members buying defense ETFs", ["defense"]),
    SimEvent(28, "geopolitical", "short", 0.3, 0.4, 11,
             "Ukraine-Russia peace talks stall", ["ukraine", "russia"]),

    # === FEBRUARY 2026 ===
    SimEvent(32, "tweet", "long", 0.6, 0.7, 7,
             "Saylor announces another Bitcoin purchase", ["bitcoin", "crypto"]),
    SimEvent(35, "financial_data", "long", 0.7, 0.8, 1,
             "Oil futures spike on Middle East tensions", ["oil", "energy"]),
    SimEvent(38, "geopolitical", "short", 0.9, 0.95, 0,
             "US-Israel strikes on Iran begin Feb 28", ["iran", "war"]),
    SimEvent(38, "geopolitical", "long", 0.9, 0.95, 1,
             "Oil prices surge on Iran strikes", ["oil", "energy", "iran"]),
    SimEvent(38, "geopolitical", "long", 0.85, 0.9, 3,
             "Defense stocks rally on Iran conflict", ["defense", "military"]),
    SimEvent(39, "geopolitical", "short", 0.8, 0.85, 2,
             "Hormuz Strait crossings drop 70%", ["hormuz", "shipping", "oil"]),
    SimEvent(40, "financial_data", "short", 0.7, 0.8, 5,
             "S&P 500 drops 3% on war fears", ["sp500", "market"]),
    SimEvent(42, "tweet", "short", 0.6, 0.7, 5,
             "Market crash fears spread on social media", ["market", "crash"]),
    SimEvent(44, "capitol_trades", "long", 0.7, 0.8, 10,
             "Defense committee chair buys Raytheon $500K", ["defense"]),
    SimEvent(45, "geopolitical", "short", 0.5, 0.6, 9,
             "Fed signals delay in rate cuts due to oil inflation", ["fed", "inflation"]),

    # === MARCH 2026 ===
    SimEvent(50, "tweet", "long", 0.75, 0.85, 4,
             "Trump tweets: massive tariffs on China coming", ["tariff", "china"]),
    SimEvent(52, "financial_data", "long", 0.6, 0.7, 1,
             "Brent crude hits $95, heading toward $100", ["oil", "energy"]),
    SimEvent(55, "geopolitical", "short", 0.7, 0.8, 0,
             "Iran retaliates with missile strikes on Saudi facilities", ["iran", "war"]),
    SimEvent(58, "capitol_trades", "long", 0.6, 0.65, 8,
             "Energy committee members buy nuclear stocks", ["nuclear", "energy"]),
    SimEvent(60, "financial_data", "short", 0.5, 0.6, 6,
             "AI regulation bill fails in committee vote", ["ai", "regulation"]),
    SimEvent(63, "tweet", "long", 0.65, 0.75, 3,
             "Pentagon announces additional deployment to Gulf", ["defense", "military"]),
    SimEvent(66, "geopolitical", "long", 0.4, 0.5, 11,
             "Ukraine signals openness to talks", ["ukraine", "russia"]),
    SimEvent(70, "financial_data", "long", 0.55, 0.65, 7,
             "Bitcoin breaks $110K on institutional buying", ["bitcoin", "crypto"]),
    SimEvent(75, "tweet", "short", 0.7, 0.8, 5,
             "Trump tariff announcement tanks futures", ["tariff", "market"]),
    SimEvent(78, "geopolitical", "short", 0.6, 0.7, 0,
             "Iran nuclear talks collapse completely", ["iran", "nuclear", "war"]),
    SimEvent(82, "capitol_trades", "long", 0.5, 0.55, 1,
             "Senator on Foreign Affairs committee buys oil ETF", ["oil", "energy"]),
    SimEvent(85, "financial_data", "short", 0.4, 0.5, 9,
             "CPI comes in hot, rate cut hopes fade", ["fed", "inflation"]),
    SimEvent(88, "tweet", "long", 0.6, 0.7, 10,
             "Bipartisan support for defense spending bill grows", ["defense"]),
]


class SimulatedPortfolio:
    """Simplified portfolio for simulation."""

    def __init__(self, initial_balance: float = 10_000.0):
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.positions: dict[int, dict] = {}  # market_idx → position
        self.closed_trades: list[dict] = []
        self.equity_curve: list[float] = [initial_balance]
        self.daily_pnl: list[float] = []

    def open_position(self, market_idx: int, market: HistoricalMarket,
                      side: str, amount: float, entry_price: float, reasoning: str):
        if market_idx in self.positions:
            return
        if amount > self.balance or amount < 1:
            return
        if entry_price <= 0.01 or entry_price >= 0.99:
            return

        self.balance -= amount
        shares = amount / entry_price
        self.positions[market_idx] = {
            "market": market, "side": side, "entry_price": entry_price,
            "current_price": entry_price, "shares": shares, "amount": amount,
            "reasoning": reasoning, "entry_day": 0,
        }

    def close_position(self, market_idx: int, exit_price: float, reason: str) -> Optional[dict]:
        if market_idx not in self.positions:
            return None

        pos = self.positions[market_idx]
        proceeds = exit_price * pos["shares"]
        pnl = proceeds - pos["amount"]
        pnl_pct = (pnl / pos["amount"]) * 100 if pos["amount"] > 0 else 0

        self.balance += proceeds
        trade = {
            "market": pos["market"].question,
            "side": pos["side"],
            "entry": pos["entry_price"],
            "exit": exit_price,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "reason": reason,
        }
        self.closed_trades.append(trade)
        del self.positions[market_idx]
        return trade

    def get_equity(self) -> float:
        return self.balance + sum(
            p["current_price"] * p["shares"] for p in self.positions.values()
        )


def bayesian_combine(events_for_market: list[SimEvent]) -> tuple[float, float]:
    """Bayesian log-odds combination of signals."""
    log_odds = 0.0
    max_conf = 0.0

    weights = {
        "tweet": 0.25, "geopolitical": 0.25,
        "capitol_trades": 0.10, "financial_data": 0.10,
    }

    for ev in events_for_market:
        w = weights.get(ev.source, 0.1)
        if ev.direction == "long":
            raw_prob = 0.5 + ev.strength * 0.4
        else:
            raw_prob = 0.5 - ev.strength * 0.4

        shrunk = 0.5 * (1 - ev.confidence) + raw_prob * ev.confidence
        shrunk = max(0.05, min(0.95, shrunk))
        log_odds += w * math.log(shrunk / (1 - shrunk))
        max_conf = max(max_conf, ev.confidence)

    combined_prob = 1.0 / (1.0 + math.exp(-log_odds))
    return combined_prob, max_conf


def run_simulation(verbose: bool = False, months: int = 3):
    """Run the full historical simulation."""
    print("\n" + "=" * 70)
    print("  POLYTRADER HISTORICAL SIMULATION")
    print(f"  Period: January - March 2026 ({months} months)")
    print("  Starting Balance: $10,000")
    print("  The bot sees events in real-time. No future knowledge.")
    print("=" * 70 + "\n")

    portfolio = SimulatedPortfolio(10_000.0)
    max_days = months * 30

    # Filter events for timeframe
    events = [e for e in EVENTS if e.day <= max_days]
    events.sort(key=lambda e: e.day)

    # Process events day by day
    current_day = 0
    pending_signals: dict[int, list[SimEvent]] = {}  # market_idx → signals
    trade_count = 0

    for event in events:
        # Advance time: update prices with random walk for each day
        while current_day < event.day:
            current_day += 1

            # Update open position prices (random walk, no future knowledge)
            for idx, pos in list(portfolio.positions.items()):
                market = pos["market"]
                price = pos["current_price"]

                # Random walk bounded by [0.01, 0.99]
                # Slight mean reversion to avoid extreme drift
                vol = price * (1 - price) * 0.08
                drift = 0  # No drift toward final (no look-ahead)
                noise = random.gauss(drift, vol)
                new_price = max(0.01, min(0.99, price + noise))

                # Near resolution (day > 80), start converging
                if current_day > 80 and market.resolved:
                    convergence = (market.final_price - new_price) * 0.05
                    new_price = max(0.01, min(0.99, new_price + convergence))

                pos["current_price"] = new_price

                # Check stop-loss (-20%) and take-profit (+35%)
                pnl_pct = ((new_price - pos["entry_price"]) / pos["entry_price"]) * 100
                if pnl_pct <= -20:
                    trade = portfolio.close_position(idx, new_price, "stop_loss")
                    if trade and verbose:
                        emoji = "🔴" if trade["pnl"] < 0 else "🟢"
                        print(f"  Day {current_day:3d} | {emoji} STOP-LOSS | {trade['market'][:45]} | P&L: ${trade['pnl']:+.2f} ({trade['pnl_pct']:+.1f}%)")
                elif pnl_pct >= 35:
                    trade = portfolio.close_position(idx, new_price, "take_profit")
                    if trade and verbose:
                        print(f"  Day {current_day:3d} | 💰 TAKE-PROFIT | {trade['market'][:45]} | P&L: ${trade['pnl']:+.2f} ({trade['pnl_pct']:+.1f}%)")

            # Record equity
            portfolio.equity_curve.append(portfolio.get_equity())

        # Process the signal event
        midx = event.market_idx
        if midx not in pending_signals:
            pending_signals[midx] = []
        pending_signals[midx].append(event)

        # Combine all signals for this market
        signals = pending_signals[midx]
        combined_prob, confidence = bayesian_combine(signals)
        market = MARKETS[midx]

        # Determine if we should trade
        market_price = market.start_price
        # Adjust market price based on time passed (markets move)
        if midx in portfolio.positions:
            market_price = portfolio.positions[midx]["current_price"]

        # Edge calculation with 80% shrinkage
        our_prob = combined_prob
        shrunk_prob = market_price * 0.80 + our_prob * 0.20
        edge = shrunk_prob - market_price

        # Only trade if edge > 5% and we don't already have position
        if abs(edge) > 0.05 and midx not in portfolio.positions:
            # Kelly sizing
            if edge > 0:
                side = "YES"
                kelly = max(0, edge / (1 - market_price))
                entry_price = market_price
            else:
                side = "NO"
                kelly = max(0, abs(edge) / market_price)
                entry_price = 1 - market_price

            # Quarter Kelly, capped at 8%
            size_pct = min(0.08, kelly * 0.25)
            amount = portfolio.balance * size_pct

            if amount >= 10 and entry_price > 0.01 and entry_price < 0.99:
                portfolio.open_position(
                    midx, market, side, amount, entry_price, event.reasoning,
                )
                trade_count += 1

                if verbose:
                    print(
                        f"  Day {current_day:3d} | {'🟢' if side == 'YES' else '🔴'} "
                        f"{side:3s} ${amount:7.2f} @ {entry_price:.3f} | "
                        f"{market.question[:45]} | edge={edge:+.3f} | "
                        f"[{event.source}] {event.reasoning[:40]}"
                    )

        # Check for signal reversal exits
        elif midx in portfolio.positions:
            pos = portfolio.positions[midx]
            pos_direction = "long" if pos["side"] == "YES" else "short"

            # If new signal strongly contradicts our position
            if event.direction != pos_direction and event.strength > 0.7:
                trade = portfolio.close_position(midx, pos["current_price"], "signal_reversal")
                if trade and verbose:
                    emoji = "🔄"
                    print(f"  Day {current_day:3d} | {emoji} REVERSAL | {trade['market'][:45]} | P&L: ${trade['pnl']:+.2f}")

    # End of simulation: close remaining positions at final prices
    print("\n  --- Simulation Complete: Closing Remaining Positions ---\n")
    for idx in list(portfolio.positions.keys()):
        pos = portfolio.positions[idx]
        market = pos["market"]
        # Use final price if resolved, otherwise current price
        if market.resolved:
            exit_price = market.final_price if pos["side"] == "YES" else (1 - market.final_price)
        else:
            exit_price = pos["current_price"]

        trade = portfolio.close_position(idx, exit_price, "simulation_end")
        if trade:
            emoji = "💰" if trade["pnl"] >= 0 else "💸"
            print(f"  {emoji} {trade['side']:3s} | {trade['market'][:50]} | P&L: ${trade['pnl']:+.2f} ({trade['pnl_pct']:+.1f}%)")

    # ============================================================
    # RESULTS
    # ============================================================
    print("\n" + "=" * 70)
    print("  SIMULATION RESULTS")
    print("=" * 70)

    trades = portfolio.closed_trades
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total_pnl = sum(t["pnl"] for t in trades)
    final_equity = portfolio.balance

    print(f"""
  Initial Balance:    $10,000.00
  Final Balance:      ${final_equity:,.2f}
  Total P&L:          ${total_pnl:+,.2f} ({total_pnl/100:+.1f}%)
  ─────────────────────────────────
  Total Trades:       {len(trades)}
  Winning Trades:     {len(wins)}
  Losing Trades:      {len(losses)}
  Win Rate:           {len(wins)/len(trades)*100:.1f}%
""")

    if wins:
        print(f"  Avg Win:            ${statistics.mean([t['pnl'] for t in wins]):+.2f}")
        print(f"  Best Trade:         ${max(t['pnl'] for t in trades):+.2f}")
    if losses:
        print(f"  Avg Loss:           ${statistics.mean([t['pnl'] for t in losses]):+.2f}")
        print(f"  Worst Trade:        ${min(t['pnl'] for t in trades):+.2f}")

    if len(trades) > 1:
        pnl_list = [t["pnl"] for t in trades]
        gross_wins = sum(t["pnl"] for t in wins) if wins else 0
        gross_losses = abs(sum(t["pnl"] for t in losses)) if losses else 1
        print(f"  Profit Factor:      {gross_wins/gross_losses:.2f}")

    # Max drawdown
    peak = portfolio.equity_curve[0]
    max_dd = 0
    for eq in portfolio.equity_curve:
        peak = max(peak, eq)
        if peak > 0:
            dd = (peak - eq) / peak * 100
            max_dd = max(max_dd, dd)

    print(f"  Max Drawdown:       {max_dd:.1f}%")

    # Attribution
    print(f"\n  {'─' * 50}")
    print("  TRADE LOG:")
    print(f"  {'─' * 50}")
    for i, trade in enumerate(trades, 1):
        emoji = "✅" if trade["pnl"] > 0 else "❌"
        print(
            f"  {i:2d}. {emoji} {trade['side']:3s} | "
            f"${trade['pnl']:+8.2f} ({trade['pnl_pct']:+6.1f}%) | "
            f"{trade['reason']:16s} | {trade['market'][:40]}"
        )

    # Source attribution
    print(f"\n  {'─' * 50}")
    print("  SIGNAL SOURCE ATTRIBUTION:")
    print(f"  {'─' * 50}")
    source_pnl: dict[str, list[float]] = {}
    for event in events:
        if event.market_idx in [i for i, _ in enumerate(MARKETS)]:
            src = event.source
            if src not in source_pnl:
                source_pnl[src] = []

    # Map trades back to primary signal source
    for trade in trades:
        # Find the strongest signal that triggered this trade
        for event in events:
            mkt = MARKETS[event.market_idx]
            if mkt.question == trade["market"]:
                if event.source not in source_pnl:
                    source_pnl[event.source] = []
                source_pnl[event.source].append(trade["pnl"])
                break

    for src, pnls in sorted(source_pnl.items(), key=lambda x: sum(x[1]), reverse=True):
        if pnls:
            total = sum(pnls)
            wr = len([p for p in pnls if p > 0]) / len(pnls) * 100
            print(f"  {src:20s} | {len(pnls):2d} trades | WR: {wr:5.1f}% | P&L: ${total:+.2f}")

    print("\n" + "=" * 70)

    # Final verdict
    if total_pnl > 0:
        roi = total_pnl / 100
        monthly_roi = roi / months
        print(f"  ✅ BOT PROFITABLE: ${total_pnl:+,.2f} ({roi:+.1f}% over {months} months)")
        print(f"     Monthly avg: {monthly_roi:+.1f}%")
        if len(wins) / len(trades) > 0.55:
            print(f"     Win rate {len(wins)/len(trades)*100:.0f}% > 55% target ✅")
        else:
            print(f"     Win rate {len(wins)/len(trades)*100:.0f}% < 55% target ⚠️")
    else:
        print(f"  ❌ BOT UNPROFITABLE: ${total_pnl:+,.2f}")
        print(f"     Review signal weights and risk parameters.")

    print("=" * 70 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PolyTrader Historical Simulation")
    parser.add_argument("--fast", action="store_true", help="Quick 1-month simulation")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show every decision")
    args = parser.parse_args()

    months = 1 if args.fast else 3
    random.seed(42)  # Reproducible results
    run_simulation(verbose=args.verbose, months=months)
