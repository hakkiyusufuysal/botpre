"""
Financial Data Aggregator
Pulls data from multiple free financial APIs to enrich trading signals.
Sources: Yahoo Finance (via yfinance), Alpha Vantage, Financial Modeling Prep.
No MCP server required — direct API integration for reliability.
"""
import asyncio
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class StockSignal:
    """Signal derived from stock market data related to a prediction market."""
    ticker: str
    name: str
    price: float
    change_pct: float           # Daily change %
    volume_ratio: float         # Volume vs 20-day avg (>1.5 = unusual)
    sector: str
    related_keywords: list[str]  # Polymarket search keywords
    insider_activity: str       # "buying", "selling", "neutral"
    signal_direction: str       # "long", "short", "neutral"
    strength: float             # 0.0 to 1.0


@dataclass
class MacroIndicator:
    """Macro economic indicator."""
    name: str
    value: float
    previous: float
    change_pct: float
    impact: str                 # "hawkish", "dovish", "neutral"
    affected_sectors: list[str]


class FinancialDataAggregator:
    """Aggregates financial data from multiple free sources."""

    def __init__(self, alpha_vantage_key: Optional[str] = None, fmp_key: Optional[str] = None):
        self.av_key = alpha_vantage_key or os.getenv("ALPHA_VANTAGE_API_KEY", "")
        self.fmp_key = fmp_key or os.getenv("FMP_API_KEY", "")

    async def get_sector_signals(self) -> list[StockSignal]:
        """Get signals from sector ETFs that relate to prediction markets."""
        # Key sector ETFs that correlate with prediction market events
        sector_etfs = {
            "XLE": {"sector": "energy", "keywords": ["oil", "energy", "opec", "iran"]},
            "XLF": {"sector": "finance", "keywords": ["fed", "interest rate", "banking"]},
            "XLV": {"sector": "healthcare", "keywords": ["fda", "healthcare", "drug"]},
            "ITA": {"sector": "defense", "keywords": ["war", "defense", "military", "iran"]},
            "QQQ": {"sector": "tech", "keywords": ["ai", "technology", "regulation"]},
            "GLD": {"sector": "gold", "keywords": ["war", "inflation", "geopolitical"]},
            "USO": {"sector": "oil", "keywords": ["oil", "iran", "opec", "hormuz"]},
            "TLT": {"sector": "bonds", "keywords": ["fed", "interest rate", "inflation"]},
        }

        signals = []
        for ticker, info in sector_etfs.items():
            try:
                data = await self._fetch_quote(ticker)
                if not data:
                    continue

                change_pct = data.get("change_pct", 0)
                volume_ratio = data.get("volume_ratio", 1.0)

                # Determine direction
                if change_pct > 1.5 and volume_ratio > 1.3:
                    direction = "long"
                    strength = min(1.0, abs(change_pct) / 5)
                elif change_pct < -1.5 and volume_ratio > 1.3:
                    direction = "short"
                    strength = min(1.0, abs(change_pct) / 5)
                else:
                    direction = "neutral"
                    strength = 0.0

                signals.append(StockSignal(
                    ticker=ticker,
                    name=data.get("name", ticker),
                    price=data.get("price", 0),
                    change_pct=change_pct,
                    volume_ratio=volume_ratio,
                    sector=info["sector"],
                    related_keywords=info["keywords"],
                    insider_activity="neutral",
                    signal_direction=direction,
                    strength=strength,
                ))
            except Exception as e:
                logger.debug(f"Failed to get {ticker}: {e}")

        return [s for s in signals if s.signal_direction != "neutral"]

    async def get_insider_trades(self, ticker: str) -> str:
        """Check recent insider trading activity for a stock."""
        if not self.fmp_key:
            return "neutral"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"https://financialmodelingprep.com/api/v4/insider-trading",
                    params={"symbol": ticker, "limit": 20, "apikey": self.fmp_key},
                )
                if resp.status_code != 200:
                    return "neutral"

                trades = resp.json()
                buys = sum(1 for t in trades if t.get("transactionType") == "P-Purchase")
                sells = sum(1 for t in trades if t.get("transactionType") == "S-Sale")

                if buys > sells * 2:
                    return "buying"
                elif sells > buys * 2:
                    return "selling"
                return "neutral"
        except Exception:
            return "neutral"

    async def get_congress_trades_fmp(self, limit: int = 20) -> list[dict]:
        """Get congress trades via Financial Modeling Prep API (backup source)."""
        if not self.fmp_key:
            return []

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Senate trades
                resp = await client.get(
                    "https://financialmodelingprep.com/api/v4/senate-trading",
                    params={"limit": limit, "apikey": self.fmp_key},
                )
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.debug(f"FMP congress trades failed: {e}")
        return []

    async def get_economic_calendar(self) -> list[MacroIndicator]:
        """Get upcoming economic events that impact prediction markets."""
        if not self.fmp_key:
            return []

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://financialmodelingprep.com/api/v3/economic_calendar",
                    params={"apikey": self.fmp_key},
                )
                if resp.status_code != 200:
                    return []

                events = resp.json()
                indicators = []
                for event in events[:20]:
                    actual = event.get("actual")
                    previous = event.get("previous")
                    if actual is None or previous is None:
                        continue

                    try:
                        actual_f = float(actual)
                        prev_f = float(previous)
                    except (TypeError, ValueError):
                        continue

                    change = ((actual_f - prev_f) / abs(prev_f) * 100) if prev_f != 0 else 0
                    name = event.get("event", "")

                    # Determine impact
                    if "interest" in name.lower() or "rate" in name.lower():
                        impact = "hawkish" if actual_f > prev_f else "dovish"
                        sectors = ["finance", "bonds", "real estate"]
                    elif "inflation" in name.lower() or "cpi" in name.lower():
                        impact = "hawkish" if actual_f > prev_f else "dovish"
                        sectors = ["consumer", "finance"]
                    elif "employment" in name.lower() or "jobs" in name.lower():
                        impact = "hawkish" if actual_f > prev_f else "dovish"
                        sectors = ["labor", "consumer"]
                    elif "gdp" in name.lower():
                        impact = "hawkish" if actual_f > prev_f else "dovish"
                        sectors = ["economy"]
                    else:
                        impact = "neutral"
                        sectors = ["economy"]

                    indicators.append(MacroIndicator(
                        name=name,
                        value=actual_f,
                        previous=prev_f,
                        change_pct=change,
                        impact=impact,
                        affected_sectors=sectors,
                    ))

                return indicators
        except Exception as e:
            logger.debug(f"Economic calendar failed: {e}")
            return []

    async def get_fear_greed_index(self) -> tuple[int, str]:
        """Get CNN Fear & Greed Index (proxy for market sentiment).
        Returns: (score 0-100, label)
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata")
                if resp.status_code == 200:
                    data = resp.json()
                    score = int(data.get("fear_and_greed", {}).get("score", 50))
                    label = data.get("fear_and_greed", {}).get("rating", "Neutral")
                    return score, label
        except Exception:
            pass
        return 50, "Neutral"

    async def _fetch_quote(self, ticker: str) -> Optional[dict]:
        """Fetch stock quote from Yahoo Finance API (unofficial)."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                    params={"interval": "1d", "range": "5d"},
                    headers={"User-Agent": "PolyTrader/1.0"},
                )
                if resp.status_code != 200:
                    return None

                data = resp.json()
                result = data.get("chart", {}).get("result", [{}])[0]
                meta = result.get("meta", {})
                price = meta.get("regularMarketPrice", 0)
                prev_close = meta.get("previousClose", price)

                # Volume analysis
                indicators = result.get("indicators", {}).get("quote", [{}])[0]
                volumes = indicators.get("volume", [])
                if volumes and len(volumes) > 1:
                    recent_vol = volumes[-1] or 0
                    avg_vol = sum(v or 0 for v in volumes[:-1]) / max(len(volumes) - 1, 1)
                    volume_ratio = recent_vol / max(avg_vol, 1)
                else:
                    volume_ratio = 1.0

                change_pct = ((price - prev_close) / prev_close * 100) if prev_close > 0 else 0

                return {
                    "name": meta.get("shortName", ticker),
                    "price": price,
                    "change_pct": change_pct,
                    "volume_ratio": volume_ratio,
                }
        except Exception as e:
            logger.debug(f"Yahoo quote failed for {ticker}: {e}")
            return None
