"""
Signal Combiner — Decision Engine
Combines signals from all data sources and produces trade decisions.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class TradeAction(Enum):
    LONG = "long"      # Buy YES shares
    SHORT = "short"    # Buy NO shares
    HOLD = "hold"      # No action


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
    combined_score: float       # -1.0 to 1.0
    confidence: float           # 0.0 to 1.0
    position_size_pct: float    # % of capital to use
    signals_used: list[Signal]
    reasoning: str
    urgency: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SignalCombiner:
    """Combines signals from multiple sources into trade decisions."""

    def __init__(self, weights: Optional[dict] = None, min_score: float = 0.6):
        self.weights = weights or {
            "tweet": 0.25,
            "capitol_trades": 0.30,
            "geopolitical": 0.25,
            "mirofish": 0.20,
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

    def evaluate(self) -> list[TradeDecision]:
        """Evaluate all buffered signals and produce trade decisions."""
        if not self._signal_buffer:
            return []

        # Group signals by market/sector overlap
        signal_groups = self._group_signals()
        decisions = []

        for group_key, signals in signal_groups.items():
            decision = self._evaluate_group(group_key, signals)
            if decision and abs(decision.combined_score) >= self.min_score:
                decisions.append(decision)
                self._recent_decisions.append(decision)

        # Clear processed signals
        self._signal_buffer.clear()

        return decisions

    def _group_signals(self) -> dict[str, list[Signal]]:
        """Group signals by overlapping keywords/sectors."""
        groups: dict[str, list[Signal]] = {}

        for signal in self._signal_buffer:
            # Use the first keyword as group key, or sector
            keys = signal.polymarket_keywords or signal.affected_sectors or ["general"]
            for key in keys:
                key = key.lower()
                if key not in groups:
                    groups[key] = []
                groups[key].append(signal)

        return groups

    def _evaluate_group(self, group_key: str, signals: list[Signal]) -> Optional[TradeDecision]:
        """Evaluate a group of related signals."""
        if not signals:
            return None

        # Calculate weighted combined score
        total_weight = 0.0
        weighted_score = 0.0
        max_confidence = 0.0
        all_reasons = []
        highest_urgency = "days"
        urgency_rank = {"immediate": 3, "hours": 2, "days": 1}

        for signal in signals:
            weight = self.weights.get(signal.source, 0.1)

            # Direction to score: long=positive, short=negative
            direction_multiplier = 1.0 if signal.direction == "long" else -1.0 if signal.direction == "short" else 0.0

            score = direction_multiplier * signal.strength * signal.confidence
            weighted_score += score * weight
            total_weight += weight
            max_confidence = max(max_confidence, signal.confidence)
            all_reasons.append(f"[{signal.source}] {signal.reasoning}")

            if urgency_rank.get(signal.urgency, 0) > urgency_rank.get(highest_urgency, 0):
                highest_urgency = signal.urgency

        if total_weight == 0:
            return None

        combined_score = weighted_score / total_weight

        # Determine action
        if combined_score >= self.min_score:
            action = TradeAction.LONG
        elif combined_score <= -self.min_score:
            action = TradeAction.SHORT
        else:
            action = TradeAction.HOLD

        if action == TradeAction.HOLD:
            return None

        # Position sizing using modified Kelly Criterion
        edge = abs(combined_score)
        win_prob = 0.5 + edge / 2  # Rough estimate
        odds = 1.0  # Binary market, roughly 1:1
        kelly = (win_prob * odds - (1 - win_prob)) / odds
        position_size = max(0.01, min(0.10, kelly * 0.25))  # Quarter Kelly, capped at 10%

        # Signal agreement bonus: if multiple sources agree, increase confidence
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
        return self._recent_decisions[-50:]  # Keep last 50
