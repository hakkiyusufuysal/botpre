"""
Performance Attribution Module
Tracks which signal sources contribute to profits and losses.
Enables dynamic weight adjustment based on actual performance.
"""
import logging
from collections import defaultdict
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SourceStats:
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    total_pnl: float = 0.0
    total_pnl_pct: float = 0.0

    @property
    def win_rate(self) -> float:
        return (self.wins / self.total_trades * 100) if self.total_trades > 0 else 0.0

    @property
    def avg_pnl(self) -> float:
        return self.total_pnl / self.total_trades if self.total_trades > 0 else 0.0


class PerformanceAttribution:
    """Tracks performance by signal source and enables adaptive weighting."""

    def __init__(self):
        self._source_stats: dict[str, SourceStats] = defaultdict(SourceStats)

    def record_trade(self, signal_sources: str, pnl: float, pnl_pct: float):
        """Record a closed trade's P&L attributed to its signal sources."""
        sources = [s.strip() for s in signal_sources.split(",") if s.strip()]
        if not sources:
            sources = ["unknown"]

        # Split P&L equally across contributing sources
        split_pnl = pnl / len(sources)
        split_pnl_pct = pnl_pct / len(sources)

        for source in sources:
            stats = self._source_stats[source]
            stats.total_trades += 1
            stats.total_pnl += split_pnl
            stats.total_pnl_pct += split_pnl_pct
            if split_pnl > 0:
                stats.wins += 1
            else:
                stats.losses += 1

    def get_stats(self) -> dict[str, SourceStats]:
        return dict(self._source_stats)

    def suggest_weights(self, current_weights: dict[str, float]) -> dict[str, float]:
        """Suggest adjusted weights based on actual performance.
        Sources with higher win rates get more weight.
        Only adjusts after minimum 10 trades per source.
        """
        min_trades = 10
        eligible = {
            src: stats for src, stats in self._source_stats.items()
            if stats.total_trades >= min_trades and src in current_weights
        }

        if not eligible:
            return current_weights  # Not enough data

        # Score each source by risk-adjusted return
        scores = {}
        for src, stats in eligible.items():
            # Simple score: win_rate * avg_return_magnitude
            if stats.avg_pnl > 0:
                scores[src] = stats.win_rate * abs(stats.avg_pnl)
            else:
                scores[src] = max(0.05, stats.win_rate / 100)  # Minimum weight

        total_score = sum(scores.values())
        if total_score == 0:
            return current_weights

        # Normalize to sum to 1.0
        suggested = {}
        for src in current_weights:
            if src in scores:
                suggested[src] = scores[src] / total_score
            else:
                suggested[src] = current_weights[src]

        # Blend: 70% suggested + 30% original (don't swing too aggressively)
        blended = {}
        for src in current_weights:
            orig = current_weights[src]
            new = suggested.get(src, orig)
            blended[src] = orig * 0.3 + new * 0.7

        # Re-normalize
        total = sum(blended.values())
        return {src: w / total for src, w in blended.items()}

    def print_report(self):
        """Print attribution report."""
        print("\n" + "=" * 60)
        print("  PERFORMANCE ATTRIBUTION BY SIGNAL SOURCE")
        print("=" * 60)

        for source, stats in sorted(self._source_stats.items(), key=lambda x: x[1].total_pnl, reverse=True):
            emoji = "+" if stats.total_pnl >= 0 else ""
            print(
                f"  {source:20s} | {stats.total_trades:3d} trades | "
                f"WR: {stats.win_rate:5.1f}% | "
                f"P&L: {emoji}${stats.total_pnl:8.2f} | "
                f"Avg: {emoji}${stats.avg_pnl:6.2f}"
            )

        print("=" * 60 + "\n")
