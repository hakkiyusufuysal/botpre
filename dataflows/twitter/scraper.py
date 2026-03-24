"""
Twitter/X Scraping Module
Monitors specific accounts for new tweets without using X API.
Uses Nitter instances and RSS feeds as fallback.
"""
import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

NITTER_INSTANCES = [
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
    "https://nitter.1d4.us",
]


@dataclass
class Tweet:
    username: str
    text: str
    timestamp: datetime
    tweet_id: str
    has_media: bool = False
    retweet: bool = False
    reply: bool = False
    raw_html: str = ""

    @property
    def hash(self) -> str:
        return hashlib.md5(f"{self.username}:{self.tweet_id}".encode()).hexdigest()


@dataclass
class TweetMonitor:
    """Monitors Twitter accounts for new tweets via scraping."""

    tracked_accounts: list[str] = field(default_factory=list)
    poll_interval: int = 30
    seen_tweets: set[str] = field(default_factory=set)
    _running: bool = False
    _callbacks: list = field(default_factory=list)

    def on_new_tweet(self, callback):
        """Register callback for new tweets: callback(tweet: Tweet)"""
        self._callbacks.append(callback)

    async def start(self):
        """Start monitoring loop."""
        self._running = True
        logger.info(f"Tweet monitor started. Tracking: {self.tracked_accounts}")

        while self._running:
            for account in self.tracked_accounts:
                try:
                    tweets = await self._fetch_recent_tweets(account)
                    for tweet in tweets:
                        if tweet.hash not in self.seen_tweets:
                            self.seen_tweets.add(tweet.hash)
                            logger.info(f"New tweet from @{account}: {tweet.text[:80]}...")
                            for cb in self._callbacks:
                                try:
                                    await cb(tweet) if asyncio.iscoroutinefunction(cb) else cb(tweet)
                                except Exception as e:
                                    logger.error(f"Callback error: {e}")
                except Exception as e:
                    logger.warning(f"Failed to fetch tweets for @{account}: {e}")

            await asyncio.sleep(self.poll_interval)

    def stop(self):
        self._running = False

    async def _fetch_recent_tweets(self, username: str) -> list[Tweet]:
        """Fetch recent tweets via Nitter RSS."""
        tweets = []

        for instance in NITTER_INSTANCES:
            try:
                url = f"{instance}/{username}/rss"
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, follow_redirects=True)

                if resp.status_code == 200:
                    tweets = self._parse_rss(resp.text, username)
                    if tweets:
                        return tweets
            except Exception:
                continue

        # Fallback: direct scrape
        return await self._scrape_direct(username)

    def _parse_rss(self, rss_xml: str, username: str) -> list[Tweet]:
        """Parse Nitter RSS feed."""
        tweets = []
        # Simple XML parsing without lxml dependency
        items = re.findall(r"<item>(.*?)</item>", rss_xml, re.DOTALL)

        for item in items[:10]:  # Last 10 tweets
            title_match = re.search(r"<title>(.*?)</title>", item, re.DOTALL)
            link_match = re.search(r"<link>(.*?)</link>", item)
            pubdate_match = re.search(r"<pubDate>(.*?)</pubDate>", item)
            desc_match = re.search(r"<description>(.*?)</description>", item, re.DOTALL)

            if title_match and link_match:
                text = self._clean_html(title_match.group(1))
                link = link_match.group(1)
                tweet_id = link.split("/")[-1].replace("#m", "")

                timestamp = datetime.now(timezone.utc)
                if pubdate_match:
                    try:
                        from email.utils import parsedate_to_datetime
                        timestamp = parsedate_to_datetime(pubdate_match.group(1))
                    except Exception:
                        pass

                is_rt = text.startswith("RT by")
                is_reply = text.startswith("R to")

                tweets.append(Tweet(
                    username=username,
                    text=text,
                    timestamp=timestamp,
                    tweet_id=tweet_id,
                    retweet=is_rt,
                    reply=is_reply,
                    has_media="<img" in (desc_match.group(1) if desc_match else ""),
                ))

        return tweets

    async def _scrape_direct(self, username: str) -> list[Tweet]:
        """Fallback: scrape X.com directly (basic)."""
        # This is a placeholder - direct X scraping requires
        # browser automation (Playwright/Selenium) due to JS rendering
        logger.warning(f"Nitter failed for @{username}, direct scrape not implemented yet")
        return []

    @staticmethod
    def _clean_html(text: str) -> str:
        """Remove HTML tags from text."""
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        text = re.sub(r"&#39;", "'", text)
        text = re.sub(r"&quot;", '"', text)
        return text.strip()


async def fetch_latest_tweets(username: str) -> list[Tweet]:
    """One-shot fetch of recent tweets for a user."""
    monitor = TweetMonitor(tracked_accounts=[username])
    return await monitor._fetch_recent_tweets(username)
