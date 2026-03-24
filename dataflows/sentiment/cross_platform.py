"""
Cross-Platform Sentiment Aggregator
Aggregates sentiment from Reddit, YouTube, Hacker News, and news sites.
Provides broader market sentiment beyond just Twitter.
"""
import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class PlatformSignal:
    platform: str           # "reddit", "hackernews", "youtube"
    query: str
    sentiment_score: float  # -1.0 to 1.0
    volume: int             # Number of posts/comments found
    top_posts: list[str]    # Top relevant post titles
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def weighted_score(self) -> float:
        """Volume-weighted sentiment: more posts = higher confidence."""
        volume_weight = min(1.0, self.volume / 50)  # Saturates at 50 posts
        return self.sentiment_score * volume_weight


class CrossPlatformSentiment:
    """Aggregates sentiment across multiple platforms."""

    def __init__(self, openai_api_key: Optional[str] = None):
        self._openai_key = openai_api_key

    async def get_sentiment(self, query: str) -> list[PlatformSignal]:
        """Get sentiment for a query across all platforms."""
        tasks = [
            self._reddit_sentiment(query),
            self._hackernews_sentiment(query),
            self._reddit_prediction_markets(query),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        signals = [r for r in results if isinstance(r, PlatformSignal)]
        return signals

    async def get_aggregate_score(self, query: str) -> tuple[float, float]:
        """Get aggregate sentiment score and confidence.

        Returns: (score: -1 to 1, confidence: 0 to 1)
        """
        signals = await self.get_sentiment(query)
        if not signals:
            return 0.0, 0.0

        total_weight = 0.0
        weighted_sum = 0.0
        for sig in signals:
            weight = sig.volume  # More posts = more weight
            weighted_sum += sig.sentiment_score * weight
            total_weight += weight

        if total_weight == 0:
            return 0.0, 0.0

        score = weighted_sum / total_weight
        confidence = min(1.0, total_weight / 100)  # Saturates at 100 total posts
        return score, confidence

    async def _reddit_sentiment(self, query: str) -> PlatformSignal:
        """Fetch sentiment from Reddit."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://www.reddit.com/search.json",
                    params={"q": query, "sort": "new", "limit": 25, "t": "week"},
                    headers={"User-Agent": "PolyTrader/1.0"},
                )
                if resp.status_code != 200:
                    return PlatformSignal("reddit", query, 0.0, 0, [])

                data = resp.json()
                posts = data.get("data", {}).get("children", [])

                titles = []
                upvote_sentiment = 0.0
                for post in posts:
                    pdata = post.get("data", {})
                    title = pdata.get("title", "")
                    titles.append(title)
                    score = pdata.get("score", 0)
                    # Simple heuristic: high upvotes on relevant post = engagement
                    upvote_sentiment += min(score, 100) / 100

                # Keyword sentiment analysis
                all_text = " ".join(titles).lower()
                pos_words = ["bullish", "moon", "buy", "great", "positive", "growth", "win", "pass"]
                neg_words = ["bearish", "crash", "sell", "terrible", "negative", "war", "fail", "ban"]

                pos_count = sum(1 for w in pos_words if w in all_text)
                neg_count = sum(1 for w in neg_words if w in all_text)
                total = pos_count + neg_count
                if total > 0:
                    sentiment = (pos_count - neg_count) / total
                else:
                    sentiment = 0.0

                return PlatformSignal(
                    platform="reddit",
                    query=query,
                    sentiment_score=max(-1.0, min(1.0, sentiment)),
                    volume=len(posts),
                    top_posts=titles[:5],
                )
        except Exception as e:
            logger.debug(f"Reddit sentiment failed: {e}")
            return PlatformSignal("reddit", query, 0.0, 0, [])

    async def _hackernews_sentiment(self, query: str) -> PlatformSignal:
        """Fetch sentiment from Hacker News."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://hn.algolia.com/api/v1/search_by_date",
                    params={"query": query, "tags": "story", "hitsPerPage": 20},
                )
                if resp.status_code != 200:
                    return PlatformSignal("hackernews", query, 0.0, 0, [])

                data = resp.json()
                hits = data.get("hits", [])

                titles = [h.get("title", "") for h in hits if h.get("title")]
                points = [h.get("points", 0) or 0 for h in hits]

                all_text = " ".join(titles).lower()
                pos_words = ["bullish", "growth", "innovation", "breakthrough", "positive"]
                neg_words = ["crash", "war", "crisis", "collapse", "ban", "fraud"]

                pos_count = sum(1 for w in pos_words if w in all_text)
                neg_count = sum(1 for w in neg_words if w in all_text)
                total = pos_count + neg_count
                sentiment = (pos_count - neg_count) / total if total > 0 else 0.0

                return PlatformSignal(
                    platform="hackernews",
                    query=query,
                    sentiment_score=max(-1.0, min(1.0, sentiment)),
                    volume=len(hits),
                    top_posts=titles[:5],
                )
        except Exception as e:
            logger.debug(f"HN sentiment failed: {e}")
            return PlatformSignal("hackernews", query, 0.0, 0, [])

    async def _reddit_prediction_markets(self, query: str) -> PlatformSignal:
        """Check r/Polymarket and r/predictit for market-specific sentiment."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://www.reddit.com/r/Polymarket/search.json",
                    params={"q": query, "restrict_sr": "on", "sort": "new", "limit": 15, "t": "month"},
                    headers={"User-Agent": "PolyTrader/1.0"},
                )
                if resp.status_code != 200:
                    return PlatformSignal("reddit_polymarket", query, 0.0, 0, [])

                data = resp.json()
                posts = data.get("data", {}).get("children", [])
                titles = [p.get("data", {}).get("title", "") for p in posts]

                all_text = " ".join(titles).lower()
                pos_words = ["yes", "buy", "long", "bullish", "likely", "will happen"]
                neg_words = ["no", "sell", "short", "bearish", "unlikely", "won't"]

                pos_count = sum(1 for w in pos_words if w in all_text)
                neg_count = sum(1 for w in neg_words if w in all_text)
                total = pos_count + neg_count
                sentiment = (pos_count - neg_count) / total if total > 0 else 0.0

                return PlatformSignal(
                    platform="reddit_polymarket",
                    query=query,
                    sentiment_score=max(-1.0, min(1.0, sentiment)),
                    volume=len(posts),
                    top_posts=titles[:5],
                )
        except Exception as e:
            logger.debug(f"Reddit PM sentiment failed: {e}")
            return PlatformSignal("reddit_polymarket", query, 0.0, 0, [])
