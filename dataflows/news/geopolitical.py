"""
Geopolitical News Monitor
Tracks geopolitical events that impact prediction markets.
"""
import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx
from openai import OpenAI

logger = logging.getLogger(__name__)

# RSS feeds for geopolitical news
NEWS_RSS_FEEDS = [
    ("Reuters World", "https://feeds.reuters.com/reuters/worldNews"),
    ("Reuters Politics", "https://feeds.reuters.com/reuters/politicsNews"),
    ("AP News", "https://rsshub.app/apnews/topics/world-news"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
]


@dataclass
class NewsItem:
    title: str
    description: str
    source: str
    url: str
    published: datetime
    categories: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return f"{self.title}. {self.description}"


@dataclass
class GeopoliticalSignal:
    news: NewsItem
    impact_score: float  # -1.0 to 1.0 (negative=bearish, positive=bullish)
    affected_sectors: list[str]
    affected_regions: list[str]
    polymarket_keywords: list[str]
    confidence: float
    reasoning: str
    urgency: str  # "immediate", "hours", "days"


# Geopolitical event impact mapping
GEOPOLITICAL_IMPACT = {
    "war": {"sectors": ["defense", "oil", "gold"], "base_impact": -0.7},
    "ceasefire": {"sectors": ["defense", "oil"], "base_impact": 0.5},
    "sanctions": {"sectors": ["energy", "finance", "trade"], "base_impact": -0.4},
    "tariff": {"sectors": ["trade", "manufacturing", "tech"], "base_impact": -0.5},
    "nuclear": {"sectors": ["energy", "defense"], "base_impact": -0.6},
    "oil": {"sectors": ["energy", "transportation"], "base_impact": -0.3},
    "interest rate": {"sectors": ["finance", "real estate", "tech"], "base_impact": -0.3},
    "inflation": {"sectors": ["consumer", "finance"], "base_impact": -0.3},
    "election": {"sectors": ["policy", "regulation"], "base_impact": 0.0},
    "trade deal": {"sectors": ["trade", "manufacturing"], "base_impact": 0.5},
    "peace": {"sectors": ["defense", "oil", "trade"], "base_impact": 0.6},
    "coup": {"sectors": ["geopolitical", "defense"], "base_impact": -0.5},
    "missile": {"sectors": ["defense", "oil"], "base_impact": -0.6},
    "strait": {"sectors": ["oil", "shipping", "energy"], "base_impact": -0.5},
    "opec": {"sectors": ["energy", "oil"], "base_impact": -0.2},
}

# Region impact multipliers
REGION_MULTIPLIERS = {
    "iran": 1.2,
    "china": 1.3,
    "russia": 1.1,
    "taiwan": 1.4,
    "north korea": 1.0,
    "middle east": 1.2,
    "europe": 0.9,
    "hormuz": 1.5,  # Strait of Hormuz = high oil impact
}


class GeopoliticalMonitor:
    """Monitors geopolitical events for trading signals."""

    def __init__(self, keywords: Optional[list[str]] = None, openai_api_key: Optional[str] = None):
        self.keywords = keywords or list(GEOPOLITICAL_IMPACT.keys())
        self.client = OpenAI(api_key=openai_api_key) if openai_api_key else OpenAI()
        self._seen_urls: set[str] = set()

    async def fetch_news(self) -> list[NewsItem]:
        """Fetch news from RSS feeds."""
        all_news = []

        async with httpx.AsyncClient(timeout=10.0) as client:
            tasks = [self._fetch_feed(client, name, url) for name, url in NEWS_RSS_FEEDS]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, list):
                    all_news.extend(result)

        # Filter for geopolitical relevance
        relevant = [n for n in all_news if self._is_relevant(n)]
        return relevant

    async def _fetch_feed(self, client: httpx.AsyncClient, source: str, url: str) -> list[NewsItem]:
        """Fetch and parse a single RSS feed."""
        try:
            resp = await client.get(url, follow_redirects=True)
            if resp.status_code != 200:
                return []
            return self._parse_rss(resp.text, source)
        except Exception as e:
            logger.debug(f"Failed to fetch {source}: {e}")
            return []

    def _parse_rss(self, xml: str, source: str) -> list[NewsItem]:
        """Parse RSS XML into NewsItem list."""
        items = []
        entries = re.findall(r"<item>(.*?)</item>", xml, re.DOTALL)

        for entry in entries[:20]:
            title = self._extract_tag(entry, "title")
            desc = self._extract_tag(entry, "description")
            link = self._extract_tag(entry, "link")
            pubdate = self._extract_tag(entry, "pubDate")

            if not title or not link:
                continue

            if link in self._seen_urls:
                continue
            self._seen_urls.add(link)

            timestamp = datetime.now(timezone.utc)
            if pubdate:
                try:
                    from email.utils import parsedate_to_datetime
                    timestamp = parsedate_to_datetime(pubdate)
                except Exception:
                    pass

            # Clean HTML
            desc = re.sub(r"<[^>]+>", "", desc or "")

            items.append(NewsItem(
                title=title,
                description=desc,
                source=source,
                url=link,
                published=timestamp,
            ))

        return items

    def _extract_tag(self, xml: str, tag: str) -> str:
        match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", xml, re.DOTALL)
        if match:
            text = match.group(1).strip()
            # Handle CDATA
            cdata = re.match(r"<!\[CDATA\[(.*?)\]\]>", text, re.DOTALL)
            if cdata:
                return cdata.group(1).strip()
            return text
        return ""

    def _is_relevant(self, news: NewsItem) -> bool:
        """Check if news is geopolitically relevant."""
        text = news.full_text.lower()
        return any(kw in text for kw in self.keywords)

    def analyze_news(self, news: NewsItem) -> GeopoliticalSignal:
        """Analyze a news item for geopolitical trading signals."""
        text_lower = news.full_text.lower()

        # Keyword-based scoring: use strongest match, not sum (avoids saturation)
        impacts = []
        sectors = []
        for keyword, info in GEOPOLITICAL_IMPACT.items():
            if keyword in text_lower:
                impacts.append(info["base_impact"])
                sectors.extend(info["sectors"])

        # Use the strongest impact + small bonus for additional matches
        if not impacts:
            base_impact = 0.0
        else:
            sorted_impacts = sorted(impacts, key=abs, reverse=True)
            base_impact = sorted_impacts[0]
            for extra in sorted_impacts[1:3]:  # Up to 2 bonus matches
                base_impact += extra * 0.15  # 15% of additional matches

        # Region multiplier
        multiplier = 1.0
        regions = []
        for region, mult in REGION_MULTIPLIERS.items():
            if region in text_lower:
                multiplier = max(multiplier, mult)
                regions.append(region)

        impact = max(-1.0, min(1.0, base_impact * multiplier))
        sectors = list(set(sectors))

        # Map to Polymarket keywords
        poly_keywords = []
        for sector in sectors:
            from ..capitol_trades.tracker import SECTOR_POLYMARKET_KEYWORDS
            poly_keywords.extend(SECTOR_POLYMARKET_KEYWORDS.get(sector, []))

        return GeopoliticalSignal(
            news=news,
            impact_score=impact,
            affected_sectors=sectors,
            affected_regions=regions,
            polymarket_keywords=list(set(poly_keywords)),
            confidence=min(0.8, abs(impact)),
            reasoning=f"Geopolitical event affecting {', '.join(sectors)} in {', '.join(regions or ['global'])}",
            urgency="immediate" if abs(impact) > 0.5 else "hours",
        )

    def analyze_with_llm(self, news: NewsItem) -> GeopoliticalSignal:
        """Deep LLM analysis for high-impact events."""
        prompt = f"""You are a geopolitical risk analyst for prediction markets.
Analyze this news for market impact:

Title: {news.title}
Description: {news.description}
Source: {news.source}

Current context: Iran-US military conflict ongoing, Strait of Hormuz disrupted.

Respond in JSON:
{{
    "impact_score": <float -1.0 to 1.0>,
    "affected_sectors": ["<sector1>", "<sector2>"],
    "affected_regions": ["<region1>"],
    "polymarket_keywords": ["<keyword for finding relevant Polymarket markets>"],
    "confidence": <float 0.0 to 1.0>,
    "reasoning": "<one sentence>",
    "urgency": "<immediate|hours|days>"
}}
"""
        try:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
            )

            import json
            result = json.loads(response.choices[0].message.content)

            return GeopoliticalSignal(
                news=news,
                impact_score=result.get("impact_score", 0.0),
                affected_sectors=result.get("affected_sectors", []),
                affected_regions=result.get("affected_regions", []),
                polymarket_keywords=result.get("polymarket_keywords", []),
                confidence=result.get("confidence", 0.5),
                reasoning=result.get("reasoning", ""),
                urgency=result.get("urgency", "hours"),
            )
        except Exception as e:
            logger.error(f"LLM geopolitical analysis failed: {e}")
            return self.analyze_news(news)
