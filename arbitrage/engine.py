"""
Arbitrage Engine
Detects price discrepancies between Polymarket and other prediction markets.
Also detects internal arbitrage within Polymarket (multi-outcome markets
where probabilities don't sum to 100%).
"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class ArbitrageOpportunity:
    type: str                   # "cross_platform", "internal_parity", "time_decay"
    market_question: str
    platform_a: str
    platform_b: str
    price_a: float
    price_b: float
    spread: float               # Absolute price difference
    spread_pct: float           # Percentage spread
    expected_profit_pct: float  # After estimated costs
    confidence: float
    action: str                 # "buy_a_sell_b" or "buy_b_sell_a"
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_profitable(self) -> bool:
        """Profitable after ~2% transaction costs on each side."""
        return self.expected_profit_pct > 0


class ArbitrageEngine:
    """Detects arbitrage opportunities across and within prediction markets."""

    def __init__(self, min_spread_pct: float = 5.0, transaction_cost_pct: float = 2.0):
        self.min_spread_pct = min_spread_pct
        self.tx_cost_pct = transaction_cost_pct
        self.kalshi_base = "https://api.elections.kalshi.com/trade-api/v2"

    async def scan_internal_arbitrage(self, markets: list) -> list[ArbitrageOpportunity]:
        """Find internal parity violations within Polymarket.

        In multi-outcome markets, outcome probabilities should sum to ~100%.
        If they sum to significantly more or less, there's an arbitrage.
        """
        opportunities = []

        # Group markets by event (markets with related questions)
        # For binary markets: YES + NO should = $1.00
        for market in markets:
            if len(market.outcome_prices) == 2:
                yes_price = market.outcome_prices[0]
                no_price = market.outcome_prices[1]
                total = yes_price + no_price

                # If total > 1.02, you can sell both sides for guaranteed profit
                # If total < 0.98, you can buy both sides for guaranteed profit
                if total > 1.0 + self.min_spread_pct / 100:
                    spread = total - 1.0
                    profit = (spread - self.tx_cost_pct * 2 / 100) * 100
                    if profit > 0:
                        opportunities.append(ArbitrageOpportunity(
                            type="internal_parity",
                            market_question=market.question,
                            platform_a="polymarket_yes",
                            platform_b="polymarket_no",
                            price_a=yes_price,
                            price_b=no_price,
                            spread=spread,
                            spread_pct=spread * 100,
                            expected_profit_pct=profit,
                            confidence=0.9,
                            action=f"sell_both (YES@{yes_price:.3f} + NO@{no_price:.3f} = {total:.3f})",
                        ))
                elif total < 1.0 - self.min_spread_pct / 100:
                    spread = 1.0 - total
                    profit = (spread - self.tx_cost_pct * 2 / 100) * 100
                    if profit > 0:
                        opportunities.append(ArbitrageOpportunity(
                            type="internal_parity",
                            market_question=market.question,
                            platform_a="polymarket_yes",
                            platform_b="polymarket_no",
                            price_a=yes_price,
                            price_b=no_price,
                            spread=spread,
                            spread_pct=spread * 100,
                            expected_profit_pct=profit,
                            confidence=0.9,
                            action=f"buy_both (YES@{yes_price:.3f} + NO@{no_price:.3f} = {total:.3f})",
                        ))

        return opportunities

    async def scan_cross_platform(
        self,
        polymarket_markets: list,
    ) -> list[ArbitrageOpportunity]:
        """Detect price discrepancies between Polymarket and Kalshi.

        WARNING: This is CONVERGENCE TRADING, not risk-free arbitrage.
        Cannot execute atomically across platforms. Execution risk is high.
        Use only as SIGNAL for directional conviction, not for hedged trades.
        """
        opportunities = []

        # Fetch Kalshi markets
        kalshi_markets = await self._fetch_kalshi_markets()
        if not kalshi_markets:
            return []

        # Match markets by keyword similarity
        for pm_market in polymarket_markets:
            pm_q = pm_market.question.lower()
            pm_price = pm_market.outcome_prices[0] if pm_market.outcome_prices else 0.5

            for km in kalshi_markets:
                km_q = km.get("title", "").lower()
                km_price = km.get("yes_price", 0.5)

                # Simple keyword overlap matching
                pm_words = set(pm_q.split())
                km_words = set(km_q.split())
                overlap = len(pm_words & km_words)
                total_words = len(pm_words | km_words)

                if total_words > 0 and overlap / total_words > 0.4:
                    # Found a potential match
                    spread = abs(pm_price - km_price)
                    spread_pct = spread * 100

                    if spread_pct >= self.min_spread_pct:
                        profit_pct = spread_pct - (self.tx_cost_pct * 2)

                        if profit_pct > 0:
                            if pm_price < km_price:
                                action = "buy_polymarket_sell_kalshi"
                            else:
                                action = "buy_kalshi_sell_polymarket"

                            opportunities.append(ArbitrageOpportunity(
                                type="cross_platform",
                                market_question=pm_market.question,
                                platform_a="polymarket",
                                platform_b="kalshi",
                                price_a=pm_price,
                                price_b=km_price,
                                spread=spread,
                                spread_pct=spread_pct,
                                expected_profit_pct=profit_pct,
                                confidence=0.6,  # Lower confidence due to matching uncertainty
                                action=action,
                            ))

        return sorted(opportunities, key=lambda x: x.expected_profit_pct, reverse=True)

    async def _fetch_kalshi_markets(self) -> list[dict]:
        """Fetch active markets from Kalshi."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{self.kalshi_base}/markets",
                    params={"status": "open", "limit": 200},
                    headers={"Accept": "application/json"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    markets = data.get("markets", [])
                    return [
                        {
                            "title": m.get("title", ""),
                            "ticker": m.get("ticker", ""),
                            "yes_price": m.get("yes_ask", 50) / 100,  # Kalshi uses cents
                            "volume": m.get("volume", 0),
                        }
                        for m in markets
                    ]
        except Exception as e:
            logger.debug(f"Kalshi fetch failed: {e}")

        return []

    async def scan_all(self, polymarket_markets: list) -> list[ArbitrageOpportunity]:
        """Run all arbitrage scans."""
        internal, cross = await asyncio.gather(
            self.scan_internal_arbitrage(polymarket_markets),
            self.scan_cross_platform(polymarket_markets),
            return_exceptions=True,
        )

        results = []
        if isinstance(internal, list):
            results.extend(internal)
        if isinstance(cross, list):
            results.extend(cross)

        if results:
            logger.info(f"Found {len(results)} arbitrage opportunities")
            for opp in results[:3]:
                logger.info(
                    f"  {opp.type}: {opp.market_question[:50]} | "
                    f"spread={opp.spread_pct:.1f}% | profit={opp.expected_profit_pct:.1f}%"
                )

        return sorted(results, key=lambda x: x.expected_profit_pct, reverse=True)
