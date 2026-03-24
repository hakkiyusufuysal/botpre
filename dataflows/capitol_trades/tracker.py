"""
Capitol Trades Tracker Module
Monitors US politician stock trades for trading signals.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class PoliticianTrade:
    politician: str
    party: str
    chamber: str  # "Senate" or "House"
    committees: list[str]
    asset: str
    ticker: Optional[str]
    trade_type: str  # "buy" or "sell"
    amount_low: float
    amount_high: float
    filed_date: datetime
    trade_date: datetime
    sector: str = ""
    description: str = ""

    @property
    def midpoint_amount(self) -> float:
        return (self.amount_low + self.amount_high) / 2

    @property
    def is_significant(self) -> bool:
        """Trades > $100K are more likely informed."""
        return self.midpoint_amount > 100_000


@dataclass
class CapitolTradeSignal:
    trade: PoliticianTrade
    signal_strength: float  # 0.0 to 1.0
    direction: str  # "long" or "short"
    reasoning: str
    related_sectors: list[str]
    committee_relevance: bool  # Is trade in politician's committee sector?


# Committee-to-sector mapping
COMMITTEE_SECTOR_MAP = {
    "Armed Services": ["defense", "military", "aerospace"],
    "Energy and Commerce": ["energy", "oil", "gas", "nuclear", "utilities"],
    "Financial Services": ["banking", "finance", "crypto", "fintech"],
    "Intelligence": ["defense", "cybersecurity", "surveillance"],
    "Foreign Affairs": ["defense", "geopolitical", "trade"],
    "Commerce, Science, and Transportation": ["tech", "ai", "telecom", "space"],
    "Health, Education, Labor, and Pensions": ["healthcare", "pharma", "biotech"],
    "Agriculture": ["agriculture", "food", "commodities"],
    "Judiciary": ["tech", "antitrust", "regulation"],
    "Appropriations": ["government", "defense", "infrastructure"],
}

# Sector-to-Polymarket keyword mapping
SECTOR_POLYMARKET_KEYWORDS = {
    "defense": ["war", "military", "iran", "nato", "defense"],
    "energy": ["oil", "energy", "nuclear", "opec", "gas"],
    "tech": ["ai", "technology", "regulation", "antitrust"],
    "crypto": ["bitcoin", "crypto", "regulation", "sec"],
    "healthcare": ["fda", "healthcare", "pharma", "drug"],
    "trade": ["tariff", "china", "trade war", "sanctions"],
}


class CapitolTradesTracker:
    """Tracks politician trades and generates signals."""

    def __init__(self, min_trade_amount: float = 50_000):
        self.min_trade_amount = min_trade_amount
        self._seen_trades: set[str] = set()
        self.base_url = "https://bff.capitoltrades.com"

    async def fetch_recent_trades(self, limit: int = 50) -> list[PoliticianTrade]:
        """Fetch recent trades from Capitol Trades."""
        trades = []

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{self.base_url}/trades",
                    params={
                        "page": 1,
                        "pageSize": limit,
                        "txType": "buy,sell",
                    },
                    headers={"User-Agent": "PolyTrader/1.0"},
                )

                if resp.status_code == 200:
                    data = resp.json()
                    for item in data.get("data", []):
                        try:
                            trade = self._parse_trade(item)
                            if trade and trade.midpoint_amount >= self.min_trade_amount:
                                trades.append(trade)
                        except Exception as e:
                            logger.debug(f"Failed to parse trade: {e}")

        except Exception as e:
            logger.error(f"Failed to fetch Capitol Trades: {e}")
            # Fallback: try Apify or other source
            trades = await self._fallback_fetch(limit)

        return trades

    def analyze_trade(self, trade: PoliticianTrade) -> CapitolTradeSignal:
        """Analyze a politician trade for trading signals."""
        signal_strength = 0.0
        reasons = []

        # Factor 1: Trade size (larger = stronger signal)
        if trade.midpoint_amount > 500_000:
            signal_strength += 0.3
            reasons.append("Very large trade (>$500K)")
        elif trade.midpoint_amount > 100_000:
            signal_strength += 0.2
            reasons.append("Large trade (>$100K)")
        else:
            signal_strength += 0.1

        # Factor 2: Committee relevance
        committee_relevance = False
        trade_sectors = self._infer_sectors(trade)

        for committee in trade.committees:
            committee_sectors = COMMITTEE_SECTOR_MAP.get(committee, [])
            if any(s in committee_sectors for s in trade_sectors):
                committee_relevance = True
                signal_strength += 0.3
                reasons.append(f"Trade in committee sector ({committee})")
                break

        # Factor 3: Chamber (Senators generally have more insider access)
        if trade.chamber == "Senate":
            signal_strength += 0.1
            reasons.append("Senate member (higher access)")

        # Factor 4: Party leadership / key positions
        # This would need additional data about politician's rank

        # Factor 5: Timing relative to known events
        # This would need integration with news data

        signal_strength = min(1.0, signal_strength)

        direction = "long" if trade.trade_type == "buy" else "short"

        return CapitolTradeSignal(
            trade=trade,
            signal_strength=signal_strength,
            direction=direction,
            reasoning="; ".join(reasons),
            related_sectors=trade_sectors,
            committee_relevance=committee_relevance,
        )

    def get_polymarket_keywords(self, signal: CapitolTradeSignal) -> list[str]:
        """Map a trade signal to Polymarket market search keywords."""
        keywords = []
        for sector in signal.related_sectors:
            keywords.extend(SECTOR_POLYMARKET_KEYWORDS.get(sector, []))
        return list(set(keywords))

    def _parse_trade(self, data: dict) -> Optional[PoliticianTrade]:
        """Parse API response into PoliticianTrade."""
        politician_data = data.get("politician", {})
        asset_data = data.get("asset", {})

        trade_id = f"{politician_data.get('slug', '')}_{data.get('txDate', '')}_{asset_data.get('assetTicker', '')}"
        if trade_id in self._seen_trades:
            return None
        self._seen_trades.add(trade_id)

        amount_str = data.get("amount", "")
        amount_low, amount_high = self._parse_amount_range(amount_str)

        # Parse actual dates from API
        filed_date = self._parse_date(data.get("filedDate")) or datetime.now(timezone.utc)
        trade_date = self._parse_date(data.get("txDate")) or datetime.now(timezone.utc)

        # Skip stale trades: filter on TRADE DATE, not filing date
        # STOCK Act allows 30-45 days between trade and disclosure
        # By filing time, info is likely priced in
        days_since_trade = (datetime.now(timezone.utc) - trade_date).days
        if days_since_trade > 5:
            name = politician_data.get("firstName", "") + " " + politician_data.get("lastName", "")
            logger.debug(f"Skipping stale trade from {name}: traded {days_since_trade} days ago")
            return None

        return PoliticianTrade(
            politician=politician_data.get("firstName", "") + " " + politician_data.get("lastName", ""),
            party=politician_data.get("party", ""),
            chamber=politician_data.get("chamber", ""),
            committees=[c.get("name", "") for c in politician_data.get("committees", [])],
            asset=asset_data.get("assetName", ""),
            ticker=asset_data.get("assetTicker"),
            trade_type=data.get("txType", "").lower(),
            amount_low=amount_low,
            amount_high=amount_high,
            filed_date=filed_date,
            trade_date=trade_date,
            sector=asset_data.get("sector", ""),
        )

    @staticmethod
    def _parse_date(date_str: Optional[str]) -> Optional[datetime]:
        """Parse date string from API."""
        if not date_str:
            return None
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%m/%d/%Y"):
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
        return None

    def _parse_amount_range(self, amount_str: str) -> tuple[float, float]:
        """Parse amount ranges like '$1,001 - $15,000'."""
        numbers = re.findall(r"[\d,]+", str(amount_str))
        if len(numbers) >= 2:
            low = float(numbers[0].replace(",", ""))
            high = float(numbers[1].replace(",", ""))
            return low, high
        elif len(numbers) == 1:
            val = float(numbers[0].replace(",", ""))
            return val, val
        return 0.0, 0.0

    def _infer_sectors(self, trade: PoliticianTrade) -> list[str]:
        """Infer sectors from trade data."""
        sectors = []
        if trade.sector:
            sectors.append(trade.sector.lower())

        asset_lower = (trade.asset + " " + (trade.ticker or "")).lower()
        sector_keywords = {
            "defense": ["raytheon", "lockheed", "northrop", "boeing", "lmt", "rtx", "noc", "gd"],
            "energy": ["exxon", "chevron", "conocophillips", "xom", "cvx", "oil", "gas", "solar"],
            "tech": ["apple", "google", "microsoft", "nvidia", "meta", "aapl", "googl", "msft", "nvda"],
            "crypto": ["bitcoin", "coinbase", "coin", "btc"],
            "healthcare": ["pfizer", "moderna", "unitedhealth", "pfe", "mrna"],
            "finance": ["jpmorgan", "goldman", "jpm", "gs", "bank"],
        }

        for sector, keywords in sector_keywords.items():
            if any(kw in asset_lower for kw in keywords):
                sectors.append(sector)

        return list(set(sectors)) if sectors else ["unknown"]

    async def _fallback_fetch(self, limit: int) -> list[PoliticianTrade]:
        """Fallback data source if main API fails."""
        logger.warning("Using fallback data source for Capitol Trades")
        return []
