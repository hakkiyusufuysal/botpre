"""
Dynamic World State
Replaces hardcoded geopolitical context with a rolling summary
generated from recent signals and news.
"""
import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


@dataclass
class WorldEvent:
    title: str
    impact: str        # "positive", "negative", "neutral"
    sector: str
    timestamp: datetime


class WorldState:
    """Maintains a dynamic summary of current world state
    based on processed signals and news."""

    def __init__(self, max_events: int = 50, summary_window_hours: int = 48):
        self._events: deque[WorldEvent] = deque(maxlen=max_events)
        self._summary_window = timedelta(hours=summary_window_hours)
        self._cached_summary: str = ""
        self._cache_time: datetime = datetime.min.replace(tzinfo=timezone.utc)

    def add_event(self, title: str, impact: str, sector: str):
        """Record a world event from processed news/signals."""
        self._events.append(WorldEvent(
            title=title,
            impact=impact,
            sector=sector,
            timestamp=datetime.now(timezone.utc),
        ))
        # Invalidate cache
        self._cached_summary = ""

    def get_summary(self) -> str:
        """Get current world state summary for LLM context."""
        # Return cached if fresh (< 5 minutes)
        now = datetime.now(timezone.utc)
        if self._cached_summary and (now - self._cache_time).seconds < 300:
            return self._cached_summary

        cutoff = now - self._summary_window
        recent = [e for e in self._events if e.timestamp >= cutoff]

        if not recent:
            self._cached_summary = "No significant recent events tracked."
            self._cache_time = now
            return self._cached_summary

        # Group by sector
        sectors: dict[str, list[WorldEvent]] = {}
        for event in recent:
            if event.sector not in sectors:
                sectors[event.sector] = []
            sectors[event.sector].append(event)

        # Build summary
        lines = [f"World state as of {now.strftime('%Y-%m-%d %H:%M UTC')}:"]
        for sector, events in sorted(sectors.items()):
            neg_count = sum(1 for e in events if e.impact == "negative")
            pos_count = sum(1 for e in events if e.impact == "positive")
            mood = "bearish" if neg_count > pos_count else "bullish" if pos_count > neg_count else "mixed"

            latest = sorted(events, key=lambda e: e.timestamp, reverse=True)
            headlines = [e.title[:80] for e in latest[:3]]

            lines.append(f"- {sector.upper()} ({mood}): {'; '.join(headlines)}")

        self._cached_summary = "\n".join(lines)
        self._cache_time = now
        return self._cached_summary

    def get_sector_mood(self, sector: str) -> str:
        """Get mood for a specific sector."""
        now = datetime.now(timezone.utc)
        cutoff = now - self._summary_window
        recent = [
            e for e in self._events
            if e.timestamp >= cutoff and e.sector.lower() == sector.lower()
        ]

        if not recent:
            return "neutral"

        neg = sum(1 for e in recent if e.impact == "negative")
        pos = sum(1 for e in recent if e.impact == "positive")

        if pos > neg:
            return "bullish"
        elif neg > pos:
            return "bearish"
        return "neutral"
