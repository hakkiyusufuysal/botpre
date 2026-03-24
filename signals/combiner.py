"""
Signal Combiner — Decision Engine
Combines signals from all data sources and produces trade decisions.
Handles both ENTRY and EXIT decisions for fully autonomous operation.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class TradeAction(Enum):
    LONG = "long"          # Buy YES shares (new position)
    SHORT = "short"        # Buy NO shares (new position)
    CLOSE_LONG = "close_long"    # Sell YES shares (exit long)
    CLOSE_SHORT = "close_short"  # Sell NO shares (exit short)
    HOLD = "hold"          # No action


@dataclass
class Signal:
    """Unified signal from any data source."""
    source: str              # "tweet", "capitol_trades", "geopolitical", "mirofish"
    direction: str           # "long", "short", "neutral"
    strength: float          # 0.0 to 1.0
    confidence: float        # 0.0 to 1.0
    polymarket_keywords: list[str]  # Keywords to match Polymarket markets
    affected_sectors: list[str]
    reasoning: str
    urgency: str             # "immediate", "hours", "days"
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    raw_data: Optional[dict] = None


@dataclass
class TradeDecision:
    """Final trade decision after combining all signals."""
    action: TradeAction
    market_query: str           # Query to find Polymarket market
    market_id: str = ""         # Specific market/token ID (for exits)
    combined_score: float = 0.0 # -1.0 to 1.0
    confidence: float = 0.0     # 0.0 to 1.0
    position_size_pct: float = 0.0  # % of capital to use
    signals_used: list[Signal] = field(default_factory=list)
    reasoning: str = ""
    urgency: str = "hours"
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class OpenPositionInfo:
    """Info about an open position, used by combiner to decide exits."""
    market_id: str
    market_question: str
    side: str               # "YES" or "NO"
    entry_price: float
    current_price: float
    unrealized_pnl_pct: float
    sectors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    signal_source: str = ""


class SignalCombiner:
    """Combines signals from multiple sources into trade decisions.
    Produces both ENTRY (buy) and EXIT (sell) decisions."""

    def __init__(self, weights: Optional[dict] = None, min_score: float = 0.6):
        # Weights MUST match config/settings.py signal_weights
        self.weights = weights or {
            "tweet": 0.25,
            "capitol_trades": 0.10,          # Stale info (30-45d lag)
            "geopolitical": 0.25,
            "mirofish": 0.15,
            "financial_data": 0.10,          # Sector ETFs, Fear&Greed
            "cross_sentiment": 0.05,         # Reddit/HN
            "ensemble": 0.10,                # LLM ensemble
        }
        self.min_score = min_score
        self._signal_buffer: list[Signal] = []
        self._recent_decisions: list[TradeDecision] = []

    def add_signal(self, signal: Signal):
        """Add a signal to the buffer."""
        self._signal_buffer.append(signal)
        logger.info(
            f"Signal added: {signal.source} | {signal.direction} | "
            f"strength={signal.strength:.2f} | {signal.reasoning[:60]}"
        )

    def evaluate(self, open_positions: Optional[list[OpenPositionInfo]] = None) -> list[TradeDecision]:
        """Evaluate all buffered signals and produce trade decisions.
        Checks open positions for exit signals too."""
        if not self._signal_buffer:
            return []

        decisions = []

        # === STEP 1: Check if any open positions should be CLOSED ===
        if open_positions:
            exit_decisions = self._evaluate_exits(open_positions)
            decisions.extend(exit_decisions)

        # === STEP 2: Evaluate new entry signals ===
        signal_groups = self._group_signals()
        for group_key, signals in signal_groups.items():
            decision = self._evaluate_entry(group_key, signals)
            if decision and abs(decision.combined_score) >= self.min_score:
                decisions.append(decision)
                self._recent_decisions.append(decision)

        # Clear processed signals
        self._signal_buffer.clear()

        return decisions

    def _evaluate_exits(self, open_positions: list[OpenPositionInfo]) -> list[TradeDecision]:
        """Check if any open position should be closed based on new signals."""
        exits = []

        for position in open_positions:
            exit_decision = self._should_exit(position)
            if exit_decision:
                exits.append(exit_decision)
                logger.info(
                    f"EXIT signal: {exit_decision.action.value} | "
                    f"{position.market_question[:50]} | {exit_decision.reasoning}"
                )

        return exits

    def _should_exit(self, position: OpenPositionInfo) -> Optional[TradeDecision]:
        """Determine if a position should be closed."""
        # Collect signals related to this position
        related_signals = []
        for signal in self._signal_buffer:
            # Check keyword overlap
            signal_keys = set(k.lower() for k in signal.polymarket_keywords + signal.affected_sectors)
            position_keys = set(k.lower() for k in position.keywords + position.sectors)
            if signal_keys & position_keys:  # Intersection
                related_signals.append(signal)

        if not related_signals:
            return None

        # Calculate current signal direction for this position's market
        total_weight = 0.0
        weighted_score = 0.0
        reasons = []

        for signal in related_signals:
            weight = self.weights.get(signal.source, 0.1)
            direction_mult = 1.0 if signal.direction == "long" else -1.0 if signal.direction == "short" else 0.0
            score = direction_mult * signal.strength * signal.confidence
            weighted_score += score * weight
            total_weight += weight
            reasons.append(f"[{signal.source}] {signal.reasoning}")

        if total_weight == 0:
            return None

        current_score = weighted_score / total_weight

        # === EXIT CONDITIONS ===

        # Condition 1: REVERSAL — Signal now points opposite to our position
        if position.side == "YES" and current_score <= -0.4:
            return TradeDecision(
                action=TradeAction.CLOSE_LONG,
                market_query="",
                market_id=position.market_id,
                combined_score=current_score,
                confidence=abs(current_score),
                reasoning=f"REVERSAL: Signals turned bearish while holding YES | " + " | ".join(reasons),
                urgency="immediate",
            )

        if position.side == "NO" and current_score >= 0.4:
            return TradeDecision(
                action=TradeAction.CLOSE_SHORT,
                market_query="",
                market_id=position.market_id,
                combined_score=current_score,
                confidence=abs(current_score),
                reasoning=f"REVERSAL: Signals turned bullish while holding NO | " + " | ".join(reasons),
                urgency="immediate",
            )

        # Condition 2: CONFIDENCE DECAY — Our original thesis is weakening
        if position.side == "YES" and -0.1 < current_score < 0.2:
            # Was bullish, now barely positive or neutral
            if position.unrealized_pnl_pct > 10:
                return TradeDecision(
                    action=TradeAction.CLOSE_LONG,
                    market_query="",
                    market_id=position.market_id,
                    combined_score=current_score,
                    confidence=0.5,
                    reasoning=f"LOCK PROFIT: Thesis weakening, taking +{position.unrealized_pnl_pct:.1f}% profit",
                    urgency="hours",
                )

        if position.side == "NO" and -0.2 < current_score < 0.1:
            if position.unrealized_pnl_pct > 10:
                return TradeDecision(
                    action=TradeAction.CLOSE_SHORT,
                    market_query="",
                    market_id=position.market_id,
                    combined_score=current_score,
                    confidence=0.5,
                    reasoning=f"LOCK PROFIT: Thesis weakening, taking +{position.unrealized_pnl_pct:.1f}% profit",
                    urgency="hours",
                )

        return None

    def _group_signals(self) -> dict[str, list[Signal]]:
        """Group signals by overlapping keywords/sectors."""
        groups: dict[str, list[Signal]] = {}

        for signal in self._signal_buffer:
            keys = signal.polymarket_keywords or signal.affected_sectors or ["general"]
            for key in keys:
                key = key.lower()
                if key not in groups:
                    groups[key] = []
                groups[key].append(signal)

        return groups

    def _evaluate_entry(self, group_key: str, signals: list[Signal]) -> Optional[TradeDecision]:
        """Evaluate signals using Bayesian log-odds updating.

        Each signal shifts log-odds from the prior (0.5). Multiple agreeing
        signals produce MORE extreme probabilities — correct behavior that
        simple weighted averaging misses (Science Advances, 2024).
        """
        import math

        if not signals:
            return None

        # Start with uninformative prior: 50/50 → log-odds = 0
        log_odds = 0.0
        all_reasons = []
        highest_urgency = "days"
        urgency_rank = {"immediate": 3, "hours": 2, "days": 1}
        max_confidence = 0.0

        for signal in signals:
            weight = self.weights.get(signal.source, 0.1)

            # Convert signal to implied probability
            # Confidence shrinks toward prior (0.5): high confidence = bigger move
            if signal.direction == "long":
                raw_prob = 0.5 + signal.strength * 0.4  # Max: 0.9
            elif signal.direction == "short":
                raw_prob = 0.5 - signal.strength * 0.4  # Min: 0.1
            else:
                continue

            # Shrink toward prior based on confidence
            signal_prob = 0.5 * (1 - signal.confidence) + raw_prob * signal.confidence
            signal_prob = max(0.05, min(0.95, signal_prob))

            # Bayesian update: add weighted log-odds
            signal_log_odds = math.log(signal_prob / (1 - signal_prob))
            log_odds += weight * signal_log_odds

            max_confidence = max(max_confidence, signal.confidence)
            all_reasons.append(f"[{signal.source}] {signal.reasoning}")

            if urgency_rank.get(signal.urgency, 0) > urgency_rank.get(highest_urgency, 0):
                highest_urgency = signal.urgency

        # Convert back to probability, then to [-1, 1] score
        combined_prob = 1.0 / (1.0 + math.exp(-log_odds))
        combined_score = (combined_prob - 0.5) * 2.0

        if combined_score >= self.min_score:
            action = TradeAction.LONG
        elif combined_score <= -self.min_score:
            action = TradeAction.SHORT
        else:
            return None  # Not strong enough

        # Position sizing: modified Kelly Criterion for binary markets
        # Our estimated probability comes from signal analysis
        # Edge = our_prob - market_implied_prob
        # For now, use combined_score as a proxy for edge magnitude
        # Real Kelly: f = (p/price - 1) / (1/price - 1) where p=our prob, price=market price
        # Since we don't have market price here, use conservative linear scaling
        # Actual Kelly is applied in execution when we know the market price
        edge = abs(combined_score) - self.min_score  # Edge above threshold
        position_size = max(0.01, min(0.05, edge * 0.25))  # Very conservative

        # Signal agreement bonus
        agreeing_sources = sum(
            1 for s in signals
            if (s.direction == "long" and combined_score > 0) or
               (s.direction == "short" and combined_score < 0)
        )
        agreement_bonus = min(0.2, agreeing_sources * 0.05)
        final_confidence = min(1.0, max_confidence + agreement_bonus)

        return TradeDecision(
            action=action,
            market_query=group_key,
            combined_score=combined_score,
            confidence=final_confidence,
            position_size_pct=position_size,
            signals_used=signals,
            reasoning=" | ".join(all_reasons),
            urgency=highest_urgency,
        )

    @property
    def recent_decisions(self) -> list[TradeDecision]:
        return self._recent_decisions[-50:]
