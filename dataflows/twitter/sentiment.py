"""
Tweet Sentiment Analysis Module
Analyzes tweet sentiment and extracts trading signals.
"""
import logging
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from openai import OpenAI

from .scraper import Tweet

logger = logging.getLogger(__name__)


class SignalDirection(Enum):
    LONG = "long"
    SHORT = "short"
    NEUTRAL = "neutral"


@dataclass
class TweetSignal:
    tweet: Tweet
    sentiment_score: float  # -1.0 to 1.0
    direction: SignalDirection
    affected_sectors: list[str]
    affected_markets: list[str]  # Polymarket market keywords
    confidence: float  # 0.0 to 1.0
    reasoning: str
    urgency: str  # "immediate", "hours", "days"


# High-impact accounts get higher weight
ACCOUNT_WEIGHTS = {
    "elonmusk": 0.95,
    "realDonaldTrump": 1.0,
    "POTUS": 1.0,
    "JeromePowell": 0.9,
    "SecYellen": 0.85,
    "GaryGensler": 0.8,
    "CathieDWood": 0.7,
    "saborman": 0.75,
}

# Keywords that indicate market-moving content
MARKET_KEYWORDS = {
    "tariff": ["trade", "economy", "china"],
    "nuclear": ["energy", "iran", "war"],
    "bitcoin": ["crypto", "btc", "digital currency"],
    "tesla": ["ev", "electric vehicle", "tsla"],
    "doge": ["dogecoin", "crypto", "meme"],
    "fed": ["interest rate", "inflation", "monetary policy"],
    "war": ["defense", "oil", "geopolitical"],
    "sanction": ["iran", "russia", "trade"],
    "ai": ["technology", "artificial intelligence", "nvidia"],
    "oil": ["energy", "opec", "gas"],
    "rate": ["fed", "inflation", "bonds"],
}


class TweetSentimentAnalyzer:
    """Analyzes tweet sentiment using LLM and keyword matching."""

    def __init__(self, openai_api_key: Optional[str] = None):
        self.client = OpenAI(api_key=openai_api_key) if openai_api_key else OpenAI()

    def analyze(self, tweet: Tweet) -> TweetSignal:
        """Analyze a tweet and produce a trading signal."""
        # Quick keyword pre-filter
        if not self._has_market_relevance(tweet.text):
            return TweetSignal(
                tweet=tweet,
                sentiment_score=0.0,
                direction=SignalDirection.NEUTRAL,
                affected_sectors=[],
                affected_markets=[],
                confidence=0.0,
                reasoning="No market-relevant content detected",
                urgency="none",
            )

        # LLM analysis for market-relevant tweets
        return self._llm_analyze(tweet)

    def _has_market_relevance(self, text: str) -> bool:
        """Quick check if tweet has any market-relevant keywords."""
        text_lower = text.lower()
        all_keywords = set()
        for keyword, related in MARKET_KEYWORDS.items():
            all_keywords.add(keyword)
            all_keywords.update(related)

        return any(kw in text_lower for kw in all_keywords)

    def _llm_analyze(self, tweet: Tweet) -> TweetSignal:
        """Use LLM for deep sentiment analysis."""
        account_weight = ACCOUNT_WEIGHTS.get(tweet.username, 0.5)

        prompt = f"""You are a financial sentiment analyst for prediction markets.
Analyze this tweet from @{tweet.username} (influence weight: {account_weight}):

"{tweet.text}"

Respond in this exact JSON format:
{{
    "sentiment_score": <float -1.0 to 1.0, negative=bearish, positive=bullish>,
    "direction": "<long|short|neutral>",
    "affected_sectors": ["<sector1>", "<sector2>"],
    "affected_markets": ["<polymarket market keyword 1>", "<keyword 2>"],
    "confidence": <float 0.0 to 1.0>,
    "reasoning": "<one sentence explanation>",
    "urgency": "<immediate|hours|days>"
}}

Consider:
- @{tweet.username}'s historical impact on markets
- Whether this is new information or repetition
- The specificity of the claim (vague vs concrete)
- Potential Polymarket markets this could affect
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

            # Validate and clamp all values from LLM
            sentiment = max(-1.0, min(1.0, float(result.get("sentiment_score", 0.0))))
            raw_confidence = max(0.0, min(1.0, float(result.get("confidence", 0.5))))
            adjusted_confidence = raw_confidence * account_weight

            direction_str = result.get("direction", "neutral")
            if direction_str not in ("long", "short", "neutral"):
                direction_str = "neutral"

            urgency_str = result.get("urgency", "hours")
            if urgency_str not in ("immediate", "hours", "days"):
                urgency_str = "hours"

            return TweetSignal(
                tweet=tweet,
                sentiment_score=sentiment,
                direction=SignalDirection(direction_str),
                affected_sectors=result.get("affected_sectors", [])[:10],
                affected_markets=result.get("affected_markets", [])[:10],
                confidence=adjusted_confidence,
                reasoning=str(result.get("reasoning", ""))[:500],
                urgency=urgency_str,
            )

        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            return self._fallback_analyze(tweet)

    def _fallback_analyze(self, tweet: Tweet) -> TweetSignal:
        """Simple keyword-based fallback when LLM fails."""
        text_lower = tweet.text.lower()
        score = 0.0
        sectors = []

        positive_words = ["great", "amazing", "bullish", "growth", "up", "moon", "buy", "love"]
        negative_words = ["bad", "terrible", "bearish", "crash", "down", "sell", "hate", "war", "sanction"]

        for word in positive_words:
            if word in text_lower:
                score += 0.15

        for word in negative_words:
            if word in text_lower:
                score -= 0.15

        score = max(-1.0, min(1.0, score))

        for keyword, related_sectors in MARKET_KEYWORDS.items():
            if keyword in text_lower:
                sectors.extend(related_sectors)

        direction = SignalDirection.NEUTRAL
        if score > 0.2:
            direction = SignalDirection.LONG
        elif score < -0.2:
            direction = SignalDirection.SHORT

        return TweetSignal(
            tweet=tweet,
            sentiment_score=score,
            direction=direction,
            affected_sectors=list(set(sectors)),
            affected_markets=[],
            confidence=0.3,  # Low confidence for fallback
            reasoning="Keyword-based analysis (LLM unavailable)",
            urgency="hours",
        )
