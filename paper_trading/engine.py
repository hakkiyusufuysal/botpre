"""
Paper Trading Engine
Simulates trades against live Polymarket prices with zero financial risk.
Tracks portfolio, P&L, and performance metrics.
"""
import json
import logging
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Position:
    market_id: str
    market_question: str
    side: str           # "YES" or "NO"
    entry_price: float
    size: float         # Number of shares
    current_price: float = 0.0
    peak_price: float = 0.0       # Highest price seen (for trailing stop)
    opened_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    signal_source: str = ""
    signal_reasoning: str = ""
    sectors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)

    @property
    def cost_basis(self) -> float:
        return self.entry_price * self.size

    @property
    def current_value(self) -> float:
        return self.current_price * self.size

    @property
    def unrealized_pnl(self) -> float:
        return self.current_value - self.cost_basis

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.cost_basis == 0:
            return 0.0
        return (self.unrealized_pnl / self.cost_basis) * 100

    @property
    def drawdown_from_peak_pct(self) -> float:
        """How much price has dropped from its peak."""
        if self.peak_price == 0:
            return 0.0
        return ((self.peak_price - self.current_price) / self.peak_price) * 100


@dataclass
class ClosedTrade:
    market_id: str
    market_question: str
    side: str
    entry_price: float
    exit_price: float
    size: float
    pnl: float
    pnl_pct: float
    opened_at: datetime
    closed_at: datetime
    signal_source: str
    signal_reasoning: str
    close_reason: str  # "take_profit", "stop_loss", "manual", "resolved"


@dataclass
class PortfolioStats:
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_pnl: float
    total_pnl_pct: float
    avg_win: float
    avg_loss: float
    best_trade: float
    worst_trade: float
    sharpe_ratio: float
    max_drawdown: float
    current_balance: float
    open_positions: int


class PaperTradingEngine:
    """Paper trading engine with SQLite persistence."""

    def __init__(self, initial_balance: float = 10_000.0, db_path: str = "./paper_trades.db"):
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.positions: dict[str, Position] = {}
        self.closed_trades: list[ClosedTrade] = []
        self.daily_pnl: list[float] = []
        self.db_path = db_path
        self._init_db()
        self._load_state()

    def _init_db(self):
        """Initialize SQLite database."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market_id TEXT,
                market_question TEXT,
                side TEXT,
                entry_price REAL,
                exit_price REAL,
                size REAL,
                pnl REAL,
                pnl_pct REAL,
                opened_at TEXT,
                closed_at TEXT,
                signal_source TEXT,
                signal_reasoning TEXT,
                close_reason TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_state (
                id INTEGER PRIMARY KEY,
                balance REAL,
                positions_json TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def _load_state(self):
        """Load portfolio state from DB."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT balance, positions_json FROM portfolio_state WHERE id=1")
        row = c.fetchone()
        if row:
            self.balance = row[0]
            positions_data = json.loads(row[1]) if row[1] else {}
            for mid, pdata in positions_data.items():
                self.positions[mid] = Position(**pdata)
        # Load closed trades
        c.execute("SELECT * FROM trades ORDER BY closed_at DESC LIMIT 500")
        for row in c.fetchall():
            self.closed_trades.append(ClosedTrade(
                market_id=row[1], market_question=row[2], side=row[3],
                entry_price=row[4], exit_price=row[5], size=row[6],
                pnl=row[7], pnl_pct=row[8],
                opened_at=datetime.fromisoformat(row[9]),
                closed_at=datetime.fromisoformat(row[10]),
                signal_source=row[11], signal_reasoning=row[12],
                close_reason=row[13],
            ))
        conn.close()

    def _save_state(self):
        """Persist portfolio state."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        positions_json = json.dumps({
            mid: {
                "market_id": p.market_id, "market_question": p.market_question,
                "side": p.side, "entry_price": p.entry_price, "size": p.size,
                "current_price": p.current_price, "peak_price": p.peak_price,
                "opened_at": p.opened_at.isoformat(),
                "signal_source": p.signal_source,
                "signal_reasoning": p.signal_reasoning,
                "sectors": p.sectors, "keywords": p.keywords,
            }
            for mid, p in self.positions.items()
        })
        c.execute(
            "INSERT OR REPLACE INTO portfolio_state (id, balance, positions_json, updated_at) VALUES (1, ?, ?, ?)",
            (self.balance, positions_json, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        conn.close()

    def open_position(
        self,
        market_id: str,
        market_question: str,
        side: str,
        price: float,
        amount: float,
        signal_source: str = "",
        signal_reasoning: str = "",
        sectors: Optional[list[str]] = None,
        keywords: Optional[list[str]] = None,
    ) -> Optional[Position]:
        """Open a paper trading position."""
        if amount > self.balance:
            logger.warning(f"Insufficient balance: need ${amount:.2f}, have ${self.balance:.2f}")
            return None

        if market_id in self.positions:
            logger.warning(f"Already have position in {market_id}")
            return None

        size = amount / price  # Number of shares
        self.balance -= amount

        position = Position(
            market_id=market_id,
            market_question=market_question,
            side=side,
            entry_price=price,
            size=size,
            current_price=price,
            peak_price=price,
            signal_source=signal_source,
            signal_reasoning=signal_reasoning,
            sectors=sectors or [],
            keywords=keywords or [],
        )
        self.positions[market_id] = position
        self._save_state()

        logger.info(
            f"OPENED {side} | {market_question[:50]} | "
            f"price=${price:.3f} | size={size:.1f} shares | cost=${amount:.2f}"
        )
        return position

    def close_position(self, market_id: str, exit_price: float, reason: str = "manual") -> Optional[ClosedTrade]:
        """Close a paper trading position."""
        if market_id not in self.positions:
            logger.warning(f"No position found for {market_id}")
            return None

        pos = self.positions[market_id]
        proceeds = exit_price * pos.size
        pnl = proceeds - pos.cost_basis
        pnl_pct = (pnl / pos.cost_basis) * 100 if pos.cost_basis > 0 else 0.0

        self.balance += proceeds

        trade = ClosedTrade(
            market_id=pos.market_id,
            market_question=pos.market_question,
            side=pos.side,
            entry_price=pos.entry_price,
            exit_price=exit_price,
            size=pos.size,
            pnl=pnl,
            pnl_pct=pnl_pct,
            opened_at=pos.opened_at,
            closed_at=datetime.now(timezone.utc),
            signal_source=pos.signal_source,
            signal_reasoning=pos.signal_reasoning,
            close_reason=reason,
        )
        self.closed_trades.append(trade)

        # Save to DB
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute(
            "INSERT INTO trades (market_id, market_question, side, entry_price, exit_price, size, pnl, pnl_pct, opened_at, closed_at, signal_source, signal_reasoning, close_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (trade.market_id, trade.market_question, trade.side, trade.entry_price,
             trade.exit_price, trade.size, trade.pnl, trade.pnl_pct,
             trade.opened_at.isoformat(), trade.closed_at.isoformat(),
             trade.signal_source, trade.signal_reasoning, trade.close_reason),
        )
        conn.commit()
        conn.close()

        del self.positions[market_id]
        self._save_state()

        emoji = "+" if pnl >= 0 else ""
        logger.info(
            f"CLOSED {pos.side} | {pos.market_question[:50]} | "
            f"P&L: {emoji}${pnl:.2f} ({emoji}{pnl_pct:.1f}%) | reason={reason}"
        )
        return trade

    def update_prices(self, price_updates: dict[str, float]):
        """Update current prices and track peak for trailing stop."""
        for market_id, price in price_updates.items():
            if market_id in self.positions:
                pos = self.positions[market_id]
                pos.current_price = price
                if price > pos.peak_price:
                    pos.peak_price = price
        self._save_state()

    def check_auto_exits(
        self,
        stop_loss_pct: float = 15.0,
        take_profit_pct: float = 40.0,
        trailing_stop_pct: float = 20.0,
        trailing_activation_pct: float = 15.0,
    ) -> list[ClosedTrade]:
        """Auto-close positions based on multiple exit conditions.

        Exit conditions:
        1. Stop-loss: Close if unrealized loss exceeds stop_loss_pct
        2. Take-profit: Close if unrealized gain exceeds take_profit_pct
        3. Trailing stop: After gaining trailing_activation_pct, close if
           price drops trailing_stop_pct from peak
        4. Near-expiry: Close if market is expiring soon (TODO)
        """
        closed = []
        for market_id, pos in list(self.positions.items()):
            close_reason = None

            # 1. Hard stop-loss
            if pos.unrealized_pnl_pct <= -stop_loss_pct:
                close_reason = "stop_loss"

            # 2. Take-profit
            elif pos.unrealized_pnl_pct >= take_profit_pct:
                close_reason = "take_profit"

            # 3. Trailing stop — only activates after position is in profit
            elif pos.unrealized_pnl_pct >= trailing_activation_pct:
                if pos.drawdown_from_peak_pct >= trailing_stop_pct:
                    close_reason = "trailing_stop"

            # 4. Price approaching resolution (binary: near 0 or 1)
            elif pos.current_price >= 0.95 and pos.side == "YES":
                close_reason = "near_resolution_win"
            elif pos.current_price <= 0.05 and pos.side == "YES":
                close_reason = "near_resolution_loss"
            elif pos.current_price >= 0.95 and pos.side == "NO":
                close_reason = "near_resolution_loss"
            elif pos.current_price <= 0.05 and pos.side == "NO":
                close_reason = "near_resolution_win"

            if close_reason:
                trade = self.close_position(market_id, pos.current_price, close_reason)
                if trade:
                    closed.append(trade)

        return closed

    def get_stats(self) -> PortfolioStats:
        """Calculate portfolio performance statistics."""
        if not self.closed_trades:
            return PortfolioStats(
                total_trades=0, winning_trades=0, losing_trades=0,
                win_rate=0.0, total_pnl=0.0, total_pnl_pct=0.0,
                avg_win=0.0, avg_loss=0.0, best_trade=0.0, worst_trade=0.0,
                sharpe_ratio=0.0, max_drawdown=0.0,
                current_balance=self.balance, open_positions=len(self.positions),
            )

        wins = [t for t in self.closed_trades if t.pnl > 0]
        losses = [t for t in self.closed_trades if t.pnl <= 0]
        pnls = [t.pnl for t in self.closed_trades]
        total_pnl = sum(pnls)

        # Sharpe ratio (simplified)
        if len(pnls) > 1:
            import statistics
            mean_pnl = statistics.mean(pnls)
            std_pnl = statistics.stdev(pnls)
            sharpe = (mean_pnl / std_pnl) * (252 ** 0.5) if std_pnl > 0 else 0.0
        else:
            sharpe = 0.0

        # Max drawdown
        cumulative = []
        running = 0.0
        for pnl in pnls:
            running += pnl
            cumulative.append(running)
        peak = 0.0
        max_dd = 0.0
        for val in cumulative:
            peak = max(peak, val)
            dd = (peak - val) / max(peak, 1.0)
            max_dd = max(max_dd, dd)

        return PortfolioStats(
            total_trades=len(self.closed_trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=len(wins) / len(self.closed_trades) * 100,
            total_pnl=total_pnl,
            total_pnl_pct=(total_pnl / self.initial_balance) * 100,
            avg_win=statistics.mean([t.pnl for t in wins]) if wins else 0.0,
            avg_loss=statistics.mean([t.pnl for t in losses]) if losses else 0.0,
            best_trade=max(pnls),
            worst_trade=min(pnls),
            sharpe_ratio=sharpe,
            max_drawdown=max_dd * 100,
            current_balance=self.balance + sum(p.current_value for p in self.positions.values()),
            open_positions=len(self.positions),
        )

    def print_dashboard(self):
        """Print a summary dashboard."""
        stats = self.get_stats()
        total_value = self.balance + sum(p.current_value for p in self.positions.values())

        print("\n" + "=" * 60)
        print("  POLYTRADER PAPER TRADING DASHBOARD")
        print("=" * 60)
        print(f"  Balance:        ${self.balance:,.2f}")
        print(f"  Portfolio Value: ${total_value:,.2f}")
        print(f"  Total P&L:      ${stats.total_pnl:,.2f} ({stats.total_pnl_pct:+.1f}%)")
        print(f"  Win Rate:       {stats.win_rate:.1f}% ({stats.winning_trades}W / {stats.losing_trades}L)")
        print(f"  Sharpe Ratio:   {stats.sharpe_ratio:.2f}")
        print(f"  Max Drawdown:   {stats.max_drawdown:.1f}%")
        print("-" * 60)

        if self.positions:
            print("  OPEN POSITIONS:")
            for mid, pos in self.positions.items():
                emoji = "+" if pos.unrealized_pnl >= 0 else ""
                print(
                    f"    {pos.side:3s} | {pos.market_question[:40]:40s} | "
                    f"P&L: {emoji}${pos.unrealized_pnl:.2f} ({emoji}{pos.unrealized_pnl_pct:.1f}%)"
                )
        else:
            print("  No open positions")

        print("=" * 60 + "\n")
