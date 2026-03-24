"""
Multi-Source Tweet Fetcher
Falls back through multiple sources to ensure tweet reliability.
Includes health monitoring for each source.
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

from .scraper import Tweet, TweetMonitor, NITTER_INSTANCES

logger = logging.getLogger(__name__)


@dataclass
class SourceHealth:
    """Tracks health of a data source."""
    name: str
    consecutive_failures: int = 0
    total_requests: int = 0
    total_failures: int = 0
    last_success: Optional[float] = None
    last_failure: Optional[float] = None

    @property
    def failure_rate(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return self.total_failures / self.total_requests

    @property
    def is_healthy(self) -> bool:
        return self.consecutive_failures < 5

    @property
    def seconds_since_success(self) -> float:
        if self.last_success is None:
            return float("inf")
        return time.time() - self.last_success

    def record_success(self):
        self.total_requests += 1
        self.consecutive_failures = 0
        self.last_success = time.time()

    def record_failure(self):
        self.total_requests += 1
        self.total_failures += 1
        self.consecutive_failures += 1
        self.last_failure = time.time()


class ResilientTweetFetcher:
    """Fetches tweets from multiple sources with health monitoring.

    Priority order:
    1. Nitter RSS (free, ~30s delay)
    2. Apify Capitol Trades Scraper (cheap, ~1min delay)
    3. RSS bridge services (free, ~2min delay)
    """

    def __init__(self, apify_token: Optional[str] = None):
        self.apify_token = apify_token
        self._health: dict[str, SourceHealth] = {
            "nitter": SourceHealth(name="nitter"),
            "apify": SourceHealth(name="apify"),
            "rss_bridge": SourceHealth(name="rss_bridge"),
        }
        self._alert_callbacks: list = []

    def on_source_down(self, callback):
        """Register callback when a source goes down."""
        self._alert_callbacks.append(callback)

    async def fetch_tweets(self, username: str) -> list[Tweet]:
        """Fetch tweets with automatic fallback."""
        # Try sources in priority order
        sources = [
            ("nitter", self._fetch_nitter),
            ("apify", self._fetch_apify),
            ("rss_bridge", self._fetch_rss_bridge),
        ]

        for source_name, fetch_fn in sources:
            health = self._health[source_name]
            if not health.is_healthy:
                # Skip unhealthy sources, but retry every 5 minutes
                if health.seconds_since_success < 300:
                    continue

            try:
                tweets = await fetch_fn(username)
                if tweets:
                    health.record_success()
                    return tweets
                else:
                    health.record_failure()
            except Exception as e:
                health.record_failure()
                logger.warning(f"{source_name} failed for @{username}: {e}")

                if health.consecutive_failures == 5:
                    await self._alert_source_down(source_name)

        logger.error(f"ALL tweet sources failed for @{username}")
        return []

    async def _fetch_nitter(self, username: str) -> list[Tweet]:
        """Fetch via Nitter RSS."""
        for instance in NITTER_INSTANCES:
            try:
                url = f"{instance}/{username}/rss"
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, follow_redirects=True)
                if resp.status_code == 200 and "<item>" in resp.text:
                    monitor = TweetMonitor()
                    return monitor._parse_rss(resp.text, username)
            except Exception:
                continue
        return []

    async def _fetch_apify(self, username: str) -> list[Tweet]:
        """Fetch via Apify Twitter scraper."""
        if not self.apify_token:
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Start Apify actor run
                resp = await client.post(
                    "https://api.apify.com/v2/acts/apidojo~tweet-scraper/runs",
                    params={"token": self.apify_token},
                    json={
                        "handles": [username],
                        "tweetsDesired": 10,
                        "proxyConfig": {"useApifyProxy": True},
                    },
                )
                if resp.status_code != 201:
                    return []

                run_id = resp.json().get("data", {}).get("id")
                if not run_id:
                    return []

                # Wait for completion (max 30s)
                for _ in range(6):
                    await asyncio.sleep(5)
                    status_resp = await client.get(
                        f"https://api.apify.com/v2/actor-runs/{run_id}",
                        params={"token": self.apify_token},
                    )
                    status = status_resp.json().get("data", {}).get("status")
                    if status == "SUCCEEDED":
                        break
                    elif status in ("FAILED", "ABORTED"):
                        return []

                # Get results
                dataset_id = resp.json().get("data", {}).get("defaultDatasetId")
                items_resp = await client.get(
                    f"https://api.apify.com/v2/datasets/{dataset_id}/items",
                    params={"token": self.apify_token},
                )

                tweets = []
                for item in items_resp.json():
                    tweets.append(Tweet(
                        username=username,
                        text=item.get("full_text", item.get("text", "")),
                        timestamp=datetime.now(timezone.utc),
                        tweet_id=str(item.get("id", "")),
                    ))
                return tweets

        except Exception as e:
            logger.warning(f"Apify fetch failed: {e}")
            return []

    async def _fetch_rss_bridge(self, username: str) -> list[Tweet]:
        """Fetch via RSS-Bridge instances."""
        bridges = [
            f"https://rss-bridge.org/bridge01/?action=display&bridge=TwitterBridge&context=By+username&u={username}&format=Atom",
        ]

        for url in bridges:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, follow_redirects=True)
                if resp.status_code == 200:
                    monitor = TweetMonitor()
                    return monitor._parse_rss(resp.text, username)
            except Exception:
                continue
        return []

    async def _alert_source_down(self, source_name: str):
        """Alert when a source goes down."""
        logger.warning(f"ALERT: Tweet source '{source_name}' is DOWN (5 consecutive failures)")
        for cb in self._alert_callbacks:
            try:
                if asyncio.iscoroutinefunction(cb):
                    await cb(source_name)
                else:
                    cb(source_name)
            except Exception:
                pass

    def get_health_report(self) -> dict[str, dict]:
        """Get health status of all sources."""
        return {
            name: {
                "healthy": h.is_healthy,
                "failure_rate": f"{h.failure_rate:.1%}",
                "consecutive_failures": h.consecutive_failures,
                "seconds_since_success": h.seconds_since_success,
            }
            for name, h in self._health.items()
        }
