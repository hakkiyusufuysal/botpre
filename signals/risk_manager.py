"""
Advanced Risk Manager
Market regime detection, volatility-based sizing, drawdown recovery,
position scaling, and order book depth checks.
"""
import logging
import statistics as stats_module
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class MarketRegime:
    """Detects current market regime from recent signals and price action."""

    VOLATILE = "volatile"
    CALM = "calm"
    TRENDING_UP = "trending_up"
    TRENDING_DOWN = "trending_down"

    def __init__(self, window_size: int = 50):
        self._signal_scores: deque[float] = deque(maxlen=window_size)
        self._price_changes: deque[float] = deque(maxlen=window_size)
        self._current_regime: str = self.CALM

    def update(self, signal_score: float, price_change_pct: float = 0.0):
        """Feed new data point."""
        self._signal_scores.append(abs(signal_score))
        self._price_changes.append(price_change_pct)
        self._current_regime = self._detect()

    def _detect(self) -> str:
        if len(self._signal_scores) < 10:
            return self.CALM

        avg_strength = stats_module.mean(self._signal_scores)
        volatility = stats_module.stdev(self._signal_scores) if len(self._signal_scores) > 1 else 0

        # Check price trend
        if len(self._price_changes) >= 10:
            recent = list(self._price_changes)[-10:]
            trend = sum(recent)
            if trend > 5:
                return self.TRENDING_UP
            elif trend < -5:
                return self.TRENDING_DOWN

        # Volatility check
        if volatility > 0.3 or avg_strength > 0.7:
            return self.VOLATILE

        return self.CALM

    @property
    def regime(self) -> str:
        return self._current_regime

    @property
    def position_size_multiplier(self) -> float:
        """Adjust position size based on regime."""
        return {
            self.VOLATILE: 0.5,        # Half size in volatile markets
            self.CALM: 1.0,            # Normal size
            self.TRENDING_UP: 1.2,     # Slightly larger in trends
            self.TRENDING_DOWN: 0.7,   # Smaller when falling
        }.get(self._current_regime, 1.0)


class VolatilityTracker:
    """Tracks per-market volatility for position sizing."""

    def __init__(self):
        self._market_prices: dict[str, deque[float]] = {}

    def update(self, market_id: str, price: float):
        if market_id not in self._market_prices:
            self._market_prices[market_id] = deque(maxlen=100)
        self._market_prices[market_id].append(price)

    def get_volatility(self, market_id: str) -> float:
        """Get annualized volatility for a market (0-1 scale)."""
        prices = self._market_prices.get(market_id)
        if not prices or len(prices) < 5:
            return 0.5  # Default medium volatility

        returns = []
        price_list = list(prices)
        for i in range(1, len(price_list)):
            if price_list[i-1] > 0:
                returns.append((price_list[i] - price_list[i-1]) / price_list[i-1])

        if not returns:
            return 0.5

        return min(1.0, stats_module.stdev(returns) * (252 ** 0.5))

    def get_size_multiplier(self, market_id: str) -> float:
        """Lower vol = bigger position, higher vol = smaller position."""
        vol = self.get_volatility(market_id)
        if vol < 0.2:
            return 1.3   # Low vol: slightly larger
        elif vol < 0.5:
            return 1.0   # Normal
        elif vol < 0.8:
            return 0.7   # High vol: smaller
        else:
            return 0.4   # Very high vol: much smaller


class DrawdownRecovery:
    """Manages position sizing during drawdown periods."""

    def __init__(self, initial_balance: float):
        self._peak_equity: float = initial_balance
        self._current_equity: float = initial_balance
        self._recovery_mode: bool = False
        self._recovery_threshold: float = 0.15  # Enter recovery at 15% drawdown
        self._exit_threshold: float = 0.05      # Exit recovery at 5% from peak

    def update(self, current_equity: float):
        self._current_equity = current_equity
        self._peak_equity = max(self._peak_equity, current_equity)

        drawdown_pct = (self._peak_equity - current_equity) / self._peak_equity

        if drawdown_pct >= self._recovery_threshold:
            if not self._recovery_mode:
                logger.warning(
                    f"ENTERING RECOVERY MODE: drawdown={drawdown_pct:.1%} "
                    f"(peak=${self._peak_equity:,.0f} → current=${current_equity:,.0f})"
                )
            self._recovery_mode = True
        elif drawdown_pct <= self._exit_threshold:
            if self._recovery_mode:
                logger.info("EXITING RECOVERY MODE: near new high")
            self._recovery_mode = False

    @property
    def in_recovery(self) -> bool:
        return self._recovery_mode

    @property
    def drawdown_pct(self) -> float:
        if self._peak_equity <= 0:
            return 0.0
        return (self._peak_equity - self._current_equity) / self._peak_equity

    @property
    def size_multiplier(self) -> float:
        """In recovery: half position sizes. Graduated return to normal."""
        if not self._recovery_mode:
            return 1.0

        dd = self.drawdown_pct
        if dd > 0.25:
            return 0.25  # Quarter size at 25%+ drawdown
        elif dd > 0.15:
            return 0.5   # Half size at 15-25% drawdown
        else:
            return 0.75  # 75% size during mild recovery


class PositionScaler:
    """Manages position scaling (pyramiding into winners)."""

    def __init__(self, max_adds: int = 2, add_threshold_pct: float = 10.0):
        self._add_counts: dict[str, int] = {}
        self.max_adds = max_adds
        self.add_threshold_pct = add_threshold_pct

    def should_add(self, market_id: str, unrealized_pnl_pct: float) -> bool:
        """Should we add to this winning position?"""
        adds = self._add_counts.get(market_id, 0)
        if adds >= self.max_adds:
            return False

        # Only add at each threshold level
        required_pnl = self.add_threshold_pct * (adds + 1)
        return unrealized_pnl_pct >= required_pnl

    def record_add(self, market_id: str):
        self._add_counts[market_id] = self._add_counts.get(market_id, 0) + 1

    def reset(self, market_id: str):
        self._add_counts.pop(market_id, None)

    def get_add_size_pct(self, add_number: int) -> float:
        """Each subsequent add is smaller: 50%, 30%, 20% of original."""
        sizes = [0.5, 0.3, 0.2]
        if add_number < len(sizes):
            return sizes[add_number]
        return 0.1


def check_orderbook_depth(orderbook: dict, side: str, required_amount: float) -> tuple[bool, float]:
    """Check if orderbook has enough depth for the desired trade.

    Returns: (has_depth: bool, available_amount: float)
    """
    orders = orderbook.get("asks" if side == "BUY" else "bids", [])

    total_available = 0.0
    for order in orders:
        price = float(order.get("price", 0))
        size = float(order.get("size", 0))
        total_available += price * size

    has_depth = total_available >= required_amount
    if not has_depth:
        logger.warning(
            f"Insufficient orderbook depth: need ${required_amount:.2f}, "
            f"available ${total_available:.2f}"
        )
    return has_depth, total_available
