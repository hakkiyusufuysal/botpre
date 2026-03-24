"""
Multi-Timeframe Signal Analyzer
Ensures signals across different timeframes align before trading.
Short-term (tweets: minutes), medium-term (news/congress: days),
long-term (simulation: weeks) should agree for highest confidence.
"""
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


@dataclass
class TimeframeSignal:
    direction: str      # "long", "short", "neutral"
    strength: float     # 0.0 to 1.0
    timestamp: datetime
    source: str


class MultiTimeframe:
    """Tracks signals across timeframes and checks alignment."""

    def __init__(self):
        # Short-term: last 30 minutes of signals
        self._short: deque[TimeframeSignal] = deque(maxlen=50)
        # Medium-term: last 24 hours
        self._medium: deque[TimeframeSignal] = deque(maxlen=100)
        # Long-term: last 7 days
        self._long: deque[TimeframeSignal] = deque(maxlen=200)

        self._timeframe_map = {
            "tweet": "short",
            "cross_sentiment": "short",
            "geopolitical": "medium",
            "capitol_trades": "medium",
            "mirofish": "long",
            "ensemble": "long",
        }

    def add_signal(self, source: str, direction: str, strength: float):
        """Add a signal and route to appropriate timeframe."""
        sig = TimeframeSignal(
            direction=direction,
            strength=strength,
            timestamp=datetime.now(timezone.utc),
            source=source,
        )

        tf = self._timeframe_map.get(source, "medium")
        if tf == "short":
            self._short.append(sig)
        elif tf == "medium":
            self._medium.append(sig)
        else:
            self._long.append(sig)

    def get_alignment(self, keyword: str = "") -> dict:
        """Check if timeframes are aligned.

        Returns:
            {
                "short_bias": float (-1 to 1),
                "medium_bias": float (-1 to 1),
                "long_bias": float (-1 to 1),
                "aligned": bool,
                "alignment_score": float (0 to 1),
                "recommendation": str
            }
        """
        now = datetime.now(timezone.utc)

        short_bias = self._calc_bias(self._short, now, minutes=30)
        medium_bias = self._calc_bias(self._medium, now, hours=24)
        long_bias = self._calc_bias(self._long, now, days=7)

        # All biases same sign = aligned
        biases = [b for b in [short_bias, medium_bias, long_bias] if b != 0]
        if not biases:
            aligned = False
            alignment_score = 0.0
        elif len(biases) == 1:
            aligned = True
            alignment_score = abs(biases[0])
        else:
            all_positive = all(b > 0 for b in biases)
            all_negative = all(b < 0 for b in biases)
            aligned = all_positive or all_negative
            alignment_score = min(abs(b) for b in biases) if aligned else 0.0

        # Recommendation
        if aligned and alignment_score > 0.3:
            direction = "long" if biases[0] > 0 else "short"
            recommendation = f"STRONG {direction.upper()}: All timeframes agree"
        elif short_bias != 0 and medium_bias != 0 and short_bias * medium_bias > 0:
            direction = "long" if short_bias > 0 else "short"
            recommendation = f"MODERATE {direction.upper()}: Short+medium agree"
        elif short_bias != 0:
            direction = "long" if short_bias > 0 else "short"
            recommendation = f"WEAK {direction.upper()}: Only short-term signal"
        else:
            recommendation = "HOLD: No clear alignment"

        return {
            "short_bias": short_bias,
            "medium_bias": medium_bias,
            "long_bias": long_bias,
            "aligned": aligned,
            "alignment_score": alignment_score,
            "recommendation": recommendation,
        }

    def get_confidence_multiplier(self) -> float:
        """Returns multiplier based on timeframe alignment.
        Fully aligned = 1.3x, partially = 1.0x, conflicting = 0.6x
        """
        alignment = self.get_alignment()
        if alignment["aligned"] and alignment["alignment_score"] > 0.3:
            return 1.3
        elif alignment["aligned"]:
            return 1.1
        elif alignment["alignment_score"] == 0:
            return 1.0  # No data
        else:
            return 0.6  # Conflicting signals

    def _calc_bias(self, signals: deque, now: datetime, minutes: int = 0, hours: int = 0, days: int = 0) -> float:
        """Calculate directional bias for a timeframe window."""
        cutoff = now - timedelta(minutes=minutes, hours=hours, days=days)
        recent = [s for s in signals if s.timestamp >= cutoff]

        if not recent:
            return 0.0

        weighted_sum = 0.0
        total_weight = 0.0
        for sig in recent:
            mult = 1.0 if sig.direction == "long" else -1.0 if sig.direction == "short" else 0.0
            weighted_sum += mult * sig.strength
            total_weight += sig.strength

        if total_weight == 0:
            return 0.0
        return max(-1.0, min(1.0, weighted_sum / total_weight))
