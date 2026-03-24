"""
Backtesting Engine
Test trading strategies on historical Polymarket data before risking real capital.
Simulates the full signal → decision → execution → exit pipeline.
"""
import csv
import json
import logging
import statistics as stats_module
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from paper_trading.engine import PaperTradingEngine, PortfolioStats
from signals.combiner import SignalCombiner, Signal, TradeAction, OpenPositionInfo
from signals.attribution import PerformanceAttribution

logger = logging.getLogger(__name__)


@dataclass
class HistoricalEvent:
    """A historical signal event for backtesting."""
    timestamp: datetime
    source: str           # "tweet", "capitol_trades", "geopolitical"
    direction: str        # "long", "short"
    strength: float
    confidence: float
    keywords: list[str]
    sectors: list[str]
    reasoning: str

    # For resolution
    market_question: str = ""
    market_id: str = ""
    market_price_at_signal: float = 0.5
    market_final_price: float = 0.5  # What price resolved to


@dataclass
class BacktestResult:
    """Results from a backtest run."""
    start_date: str
    end_date: str
    initial_balance: float
    final_balance: float
    total_return_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    sharpe_ratio: float
    max_drawdown_pct: float
    avg_win: float
    avg_loss: float
    best_trade: float
    worst_trade: float
    profit_factor: float  # gross_wins / gross_losses
    avg_holding_period_hours: float
    attribution: dict  # P&L by signal source

    def print_report(self):
        print("\n" + "=" * 65)
        print("  BACKTEST RESULTS")
        print("=" * 65)
        print(f"  Period:          {self.start_date} → {self.end_date}")
        print(f"  Initial Balance: ${self.initial_balance:,.2f}")
        print(f"  Final Balance:   ${self.final_balance:,.2f}")
        print(f"  Total Return:    {self.total_return_pct:+.2f}%")
        print("-" * 65)
        print(f"  Total Trades:    {self.total_trades}")
        print(f"  Win Rate:        {self.win_rate:.1f}% ({self.winning_trades}W / {self.losing_trades}L)")
        print(f"  Profit Factor:   {self.profit_factor:.2f}")
        print(f"  Sharpe Ratio:    {self.sharpe_ratio:.2f}")
        print(f"  Max Drawdown:    {self.max_drawdown_pct:.1f}%")
        print(f"  Avg Win:         ${self.avg_win:+.2f}")
        print(f"  Avg Loss:        ${self.avg_loss:+.2f}")
        print(f"  Best Trade:      ${self.best_trade:+.2f}")
        print(f"  Worst Trade:     ${self.worst_trade:+.2f}")
        print(f"  Avg Hold Time:   {self.avg_holding_period_hours:.1f} hours")
        print("-" * 65)
        print("  ATTRIBUTION:")
        for src, pnl in sorted(self.attribution.items(), key=lambda x: x[1], reverse=True):
            print(f"    {src:20s} → ${pnl:+.2f}")
        print("=" * 65 + "\n")


class BacktestEngine:
    """Runs backtests on historical data."""

    def __init__(
        self,
        initial_balance: float = 10_000.0,
        signal_weights: Optional[dict] = None,
        min_score: float = 0.6,
        stop_loss_pct: float = 15.0,
        take_profit_pct: float = 40.0,
    ):
        self.initial_balance = initial_balance
        self.signal_weights = signal_weights or {
            "tweet": 0.25, "capitol_trades": 0.30,
            "geopolitical": 0.25, "mirofish": 0.20,
        }
        self.min_score = min_score
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct

    def run(self, events: list[HistoricalEvent]) -> BacktestResult:
        """Run backtest on a list of historical events."""
        # Sort by timestamp
        events = sorted(events, key=lambda e: e.timestamp)
        if not events:
            return self._empty_result()

        # Initialize components
        engine = PaperTradingEngine(
            initial_balance=self.initial_balance,
            db_path=":memory:",  # In-memory SQLite for backtesting
        )
        combiner = SignalCombiner(weights=self.signal_weights, min_score=self.min_score)
        attribution = PerformanceAttribution()

        # Track equity curve for Sharpe/drawdown
        equity_curve = [self.initial_balance]
        trade_pnls = []
        holding_periods = []

        for event in events:
            # Create signal from historical event
            signal = Signal(
                source=event.source,
                direction=event.direction,
                strength=event.strength,
                confidence=event.confidence,
                polymarket_keywords=event.keywords,
                affected_sectors=event.sectors,
                reasoning=event.reasoning,
                urgency="hours",
                timestamp=event.timestamp,
            )
            combiner.add_signal(signal)

            # Build open position info for exit evaluation
            open_positions = [
                OpenPositionInfo(
                    market_id=mid, market_question=pos.market_question,
                    side=pos.side, entry_price=pos.entry_price,
                    current_price=pos.current_price,
                    unrealized_pnl_pct=pos.unrealized_pnl_pct,
                    sectors=pos.sectors, keywords=pos.keywords,
                    signal_source=pos.signal_source,
                )
                for mid, pos in engine.positions.items()
            ]

            decisions = combiner.evaluate(open_positions=open_positions)

            for decision in decisions:
                if decision.action in (TradeAction.CLOSE_LONG, TradeAction.CLOSE_SHORT):
                    if decision.market_id in engine.positions:
                        pos = engine.positions[decision.market_id]
                        trade = engine.close_position(decision.market_id, pos.current_price, "signal_exit")
                        if trade:
                            trade_pnls.append(trade.pnl)
                            attribution.record_trade(trade.signal_source, trade.pnl, trade.pnl_pct)
                            dt = (trade.closed_at - trade.opened_at).total_seconds() / 3600
                            holding_periods.append(dt)

                elif decision.action in (TradeAction.LONG, TradeAction.SHORT):
                    if not event.market_id:
                        continue
                    side = "YES" if decision.action == TradeAction.LONG else "NO"
                    price = event.market_price_at_signal
                    if price <= 0 or price >= 1:
                        continue

                    from dataflows.polymarket.client import PolymarketClient
                    kelly = PolymarketClient.kelly_size(
                        estimated_prob=0.5 + decision.combined_score / 2,
                        market_price=price if side == "YES" else 1 - price,
                        fraction=0.25,
                    )
                    amount = min(engine.balance * kelly, engine.balance * 0.05)
                    if amount < 1:
                        continue

                    engine.open_position(
                        market_id=event.market_id,
                        market_question=event.market_question,
                        side=side, price=price, amount=amount,
                        signal_source=event.source,
                        sectors=event.sectors, keywords=event.keywords,
                    )

            # Update position prices with random walk (NO look-ahead bias)
            # Price does NOT know the final outcome; it walks randomly
            # with slight drift toward final only near resolution
            import random
            for mid, pos in engine.positions.items():
                # Random walk: noise proportional to distance from 0/1
                vol = pos.current_price * (1 - pos.current_price) * 0.1
                noise = random.gauss(0, vol)
                new_price = max(0.01, min(0.99, pos.current_price + noise))
                engine.update_prices({mid: new_price})

            # Check auto exits
            closed = engine.check_auto_exits(
                stop_loss_pct=self.stop_loss_pct,
                take_profit_pct=self.take_profit_pct,
            )
            for trade in closed:
                trade_pnls.append(trade.pnl)
                attribution.record_trade(trade.signal_source, trade.pnl, trade.pnl_pct)
                dt = (trade.closed_at - trade.opened_at).total_seconds() / 3600
                holding_periods.append(dt)

            # Record equity
            equity = engine.balance + sum(p.current_value for p in engine.positions.values())
            equity_curve.append(equity)

        # Close remaining positions at last known price
        for mid in list(engine.positions.keys()):
            pos = engine.positions[mid]
            trade = engine.close_position(mid, pos.current_price, "backtest_end")
            if trade:
                trade_pnls.append(trade.pnl)
                attribution.record_trade(trade.signal_source, trade.pnl, trade.pnl_pct)

        return self._compute_result(
            events, engine, trade_pnls, equity_curve, holding_periods, attribution,
        )

    def run_from_csv(self, csv_path: str) -> BacktestResult:
        """Load historical events from CSV and run backtest.

        CSV format: timestamp,source,direction,strength,confidence,keywords,
                    sectors,reasoning,market_question,market_id,
                    market_price_at_signal,market_final_price
        """
        events = []
        path = Path(csv_path)
        if not path.exists():
            logger.error(f"CSV not found: {csv_path}")
            return self._empty_result()

        with open(path, "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    events.append(HistoricalEvent(
                        timestamp=datetime.fromisoformat(row["timestamp"]),
                        source=row["source"],
                        direction=row["direction"],
                        strength=float(row["strength"]),
                        confidence=float(row["confidence"]),
                        keywords=[k.strip() for k in row.get("keywords", "").split(";") if k.strip()],
                        sectors=[s.strip() for s in row.get("sectors", "").split(";") if s.strip()],
                        reasoning=row.get("reasoning", ""),
                        market_question=row.get("market_question", ""),
                        market_id=row.get("market_id", ""),
                        market_price_at_signal=float(row.get("market_price_at_signal", 0.5)),
                        market_final_price=float(row.get("market_final_price", 0.5)),
                    ))
                except Exception as e:
                    logger.warning(f"Skipping CSV row: {e}")

        return self.run(events)

    def _compute_result(
        self, events, engine, trade_pnls, equity_curve, holding_periods, attribution,
    ) -> BacktestResult:
        final_balance = engine.balance
        wins = [p for p in trade_pnls if p > 0]
        losses = [p for p in trade_pnls if p <= 0]
        gross_wins = sum(wins) if wins else 0
        gross_losses = abs(sum(losses)) if losses else 1

        # Sharpe on equity returns
        if len(equity_curve) > 2:
            returns = [
                (equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1]
                for i in range(1, len(equity_curve)) if equity_curve[i-1] > 0
            ]
            if len(returns) > 1 and stats_module.stdev(returns) > 0:
                sharpe = (stats_module.mean(returns) / stats_module.stdev(returns)) * (252 ** 0.5)
            else:
                sharpe = 0.0
        else:
            sharpe = 0.0

        # Max drawdown
        peak = equity_curve[0]
        max_dd = 0.0
        for eq in equity_curve:
            peak = max(peak, eq)
            if peak > 0:
                dd = (peak - eq) / peak * 100
                max_dd = max(max_dd, dd)

        attr_dict = {src: s.total_pnl for src, s in attribution.get_stats().items()}

        return BacktestResult(
            start_date=events[0].timestamp.isoformat()[:10] if events else "",
            end_date=events[-1].timestamp.isoformat()[:10] if events else "",
            initial_balance=self.initial_balance,
            final_balance=final_balance,
            total_return_pct=((final_balance - self.initial_balance) / self.initial_balance) * 100,
            total_trades=len(trade_pnls),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=(len(wins) / len(trade_pnls) * 100) if trade_pnls else 0,
            sharpe_ratio=sharpe,
            max_drawdown_pct=max_dd,
            avg_win=stats_module.mean(wins) if wins else 0,
            avg_loss=stats_module.mean(losses) if losses else 0,
            best_trade=max(trade_pnls) if trade_pnls else 0,
            worst_trade=min(trade_pnls) if trade_pnls else 0,
            profit_factor=gross_wins / gross_losses if gross_losses > 0 else 0,
            avg_holding_period_hours=stats_module.mean(holding_periods) if holding_periods else 0,
            attribution=attr_dict,
        )

    def _empty_result(self) -> BacktestResult:
        return BacktestResult(
            start_date="", end_date="", initial_balance=self.initial_balance,
            final_balance=self.initial_balance, total_return_pct=0, total_trades=0,
            winning_trades=0, losing_trades=0, win_rate=0, sharpe_ratio=0,
            max_drawdown_pct=0, avg_win=0, avg_loss=0, best_trade=0, worst_trade=0,
            profit_factor=0, avg_holding_period_hours=0, attribution={},
        )
